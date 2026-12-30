#!/usr/bin/env python3
"""M18 public-source comparison: keep raw local runs local, publish aggregates only."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

TARGETS = {
    "office": (1448650, 1764626, 1764999, 2318627, 2607190, 2634594, 2634765, 3117816),
    "housing": (1496176, 1550897, 1566651, 1715502, 1961431, 1974894, 1975382),
}
SOURCE_PINS = {
    "office": "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906",
    "housing": "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c",
}
def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while block := f.read(1024 * 1024):
            h.update(block)
    return h.hexdigest()

def need(condition, message):
    if not condition:
        raise ValueError(message)

def parse(path, model, enabled):
    groups = defaultdict(lambda: {"selection": [], "carrier": [], "face": []})
    release = []
    for line, raw in enumerate(Path(path).read_text().splitlines(), 1):
        try:
            row = json.loads(raw)
        except ValueError as e:
            raise ValueError(f"{path}:{line}: invalid JSON") from e
        if row["kind"] == "release":
            release.append(row)
        else:
            need(row["kind"] in ("selection", "carrier", "face"), f"{path}: unexpected row kind")
            groups[row["root"]][row["kind"]].append(row)
    need(len(release) == 1 and release[0]["hermite_recovery_switch"] is enabled, "wrong probe switch or release header")
    need(set(groups) == set(TARGETS[model]), "wrong or incomplete root set")
    for root, group in groups.items():
        need(len(group["selection"]) == 1, f"{root}: missing/duplicate selection")
        selection = group["selection"][0]
        need(selection["selected"] == len(group["carrier"]), f"{root}: missing carriers")
        need(all(c["finite_transform"] and not c["hidden"] and not c["filtered"] for c in group["carrier"]), f"{root}: nonvisible or nonfinite selected carrier")
        need(all(c["unique_within_root"] for c in group["carrier"]), f"{root}: repeated source carrier occurrence")
        need(len({(f["owner"], f["carrier"], f["face_index"]) for f in group["face"]}) == len(group["face"]), f"{root}: duplicate direct face")
        carriers = {(c["owner"], c["index"]) for c in group["carrier"] if c["class"] == "Geometry"}
        need(all((f["owner"], f["carrier"]) in carriers for f in group["face"]), f"{root}: unresolved face carrier")
        need(all(p["finite_positions"] and p["finite_normals"] and p["valid_indices"] for p in selection["primitives"]), f"{root}: invalid primitive")
    return release[0], groups

def outcome(rows):
    hermite = [r for r in rows if r["surface"] == "HermiteSurf"]
    # A direct face pass does not qualify its whole source carrier: the
    # normal graphics decoder is transactional at the carrier level.
    refusal = Counter(r["refusal"] for r in hermite if r["refusal"] is not None)
    other = Counter(r["refusal"] for r in rows if r["surface"] != "HermiteSurf" and r["refusal"] is not None)
    return {"all_direct_faces": len(rows), "hermite_faces": len(hermite),
            "hermite_passes": sum(r["refusal"] is None for r in hermite),
            "hermite_triangles": sum(t for r in hermite for v,t in r["parts"]),
            "hermite_refusals": dict(refusal), "other_face_refusals": dict(other)}

def pair(model, off, on, rvt):
    need(sha256(rvt) == SOURCE_PINS[model], f"{model}: RVT pin mismatch")
    release, a = parse(off, model, False)
    trial, b = parse(on, model, True)
    need((release["saved"],release["layout"]) == (trial["saved"],trial["layout"]), f"{model}: release drift")
    result = {"saved_release": release["saved"], "layout_release": release["layout"],
              "source_sha256": SOURCE_PINS[model], "roots": len(a)}
    counts = {}
    results = {}
    for key, group in [("off",a),("on",b)]:
        faces = [r for s in group.values() for r in s["face"]]
        selections = [s["selection"][0] for s in group.values()]
        counts[key] = outcome(faces)
        counts[key]["selected_carriers"] = sum(len(s["carrier"]) for s in group.values())
        counts[key]["emitted_primitives"] = sum(len(s["primitives"]) for s in selections)
        counts[key]["emitted_triangles"] = sum(p["triangles"] for s in selections for p in s["primitives"])
        counts[key]["unbounded_faces"] = sum(s["unbounded"] for s in selections)
        # Exact upstream safety and unrelated omissions stay visible. Do not call
        # 'zero unsupported Hermite' a complete body if another refusal replaced it.
        counts[key]["roots_with_diagnostics"] = sum(bool(s["diagnostics"]) for s in selections)
        counts[key]["roots_with_only_scope_diagnostic"] = sum(
            s["diagnostics"] == ["Hermite surface outside the coordinated repair scope"] for s in selections)
        counts[key]["roots_without_diagnostics"] = sum(not s["diagnostics"] for s in selections)
        counts[key]["collapsed_ruled_roots"] = sum(s["collapsed_ruled_profile"] for s in selections)
    result["counts"] = counts
    gains = losses = unchanged = 0
    for root, prev in a.items():
        curr=b[root]
        pa,pb=prev["selection"][0],curr["selection"][0]
        need(pa["root_sha"] == pb["root_sha"], f"{root}: root owner drift")
        need(prev["carrier"] == curr["carrier"], f"{root}: carrier selection drift")
        key=lambda f:(f["owner"],f["carrier"],f["face_index"],f["tag"],f["surface"],f["surface_index"])
        am={key(f):f for f in prev["face"]}
        bm={key(f):f for f in curr["face"]}
        need(am.keys()==bm.keys(), f"{root}: direct face selection drift")
        for k in am:
            if am[k]["surface"] != "HermiteSurf":
                continue
            x,y=am[k]["refusal"] is None,bm[k]["refusal"] is None
            gains += not x and y
            losses += x and not y
            unchanged += x==y
    result["hermite_direct_face_pass_transitions"]={"new_pass":gains,"lost_pass":losses,"unchanged":unchanged}
    # A first Hermite refusal can mask later unsupported parametric curves.
    # Count exact profile occurrences and distinct native owner/index identities,
    # keeping the shape-admission checks separate from any meshing/IFC claim.
    by_curve = {}
    nurbs_occurrences = nurbs_admitted = 0
    affected_roots = set()
    source_profiles_present = all("profiles" in r for s in b.values() for r in s["face"])
    if source_profiles_present:
        for root, group in b.items():
            prev={key(f):f for f in a[root]["face"]}
            for face in group["face"]:
                need("profiles" in prev[key(face)], f"{root}: off profile census missing")
                need(face["profiles"]==prev[key(face)]["profiles"], f"{root}: profile pointer drift")
                for p in face["profiles"]:
                    if p.get("class") != "GNurbSpline":
                        continue
                    nurbs_occurrences+=1
                    nurbs_admitted+=bool(p["m12_nurbs_lab_shape_admission"])
                    affected_roots.add(root)
                    k=(face["owner"],p["index"])
                    canonical={name:val for name,val in p.items() if name not in ("field",)}
                    need(k not in by_curve or canonical==by_curve[k], f"{root}: source curve field drift")
                    by_curve[k]=canonical
        result["gnurbspline_source_profiles"]={
            "source_profile_occurrences":nurbs_occurrences,
            "roots_with_selected_profile":len(affected_roots),
            "unique_native_owner_curve_indices":len(by_curve),
            "m12_shape_admission_occurrences":nurbs_admitted,
            "m12_shape_admission_unique_curves":sum(bool(p["m12_nurbs_lab_shape_admission"]) for p in by_curve.values()),
            "degrees":dict(Counter(str(p["degree"]) for p in by_curve.values())),
            "closed_flags":dict(Counter(str(p["closed"]) for p in by_curve.values())),
        }
    else:
        result["gnurbspline_source_profiles"] = None
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--office", nargs=3, required=True, metavar=("RVT","OFF_JSONL","ON_JSONL"))
    p.add_argument("--housing", nargs=3, required=True, metavar=("RVT","OFF_JSONL","ON_JSONL"))
    args=p.parse_args()
    print(json.dumps({
        m: pair(m, paths[1], paths[2], paths[0])
        for m,paths in [("office",args.office),("housing",args.housing)]
    }, indent=2, sort_keys=True))

if __name__=="__main__":
    main()

