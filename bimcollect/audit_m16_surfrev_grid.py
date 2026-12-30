#!/usr/bin/env python3
"""Read-only source-specific SurfRev grid/trim attribution of short edges."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import sys
from audit_m15_degenerate import demand
from audit_m16_native_grid import f64


def audit(probe_path,trace_path):
    probes={}
    for line in probe_path.read_text().splitlines():
        p=json.loads(line)
        if p.get("kind")!="face":continue
        r=p["replay"]
        demand(p["surface_class"]=="SurfRev" and r["rectangular"] and r["exact_grid_position_order"],
               "not exact rectangular SurfRev source replay")
        k=p["source_owner_id"],p["face_object"]
        demand(k not in probes,"duplicate probe native face")
        probes[k]=p
    demand(probes,"no source faces")
    matched=set();occurrences=set();profile=Counter();short_edges=Counter();gaps=[]
    with trace_path.open() as stream:
        for line in stream:
            if not line.startswith("M16S\t"):continue
            body=json.loads(line[5:])
            for row in body["rows"]:
                k=(row["source_owner_id"] if row["source_owner_id"] is not None else body["element_id"],row["face_object"])
                if k not in probes:continue
                p=probes[k];r=p["replay"];n,m=len(r["u"]),len(r["v"])
                demand(row["source_class"]=="SurfRev" and row["source_object"]==p["source_object"]
                       and row["face_tag"]==p["face_tag"] and row["render_style_id"]==p["render_style_id"]
                       and row["vertex_count"]==len(p["vertices"])==n*m
                       and row["triangle_count"]==len(p["triangles"]),"source face mismatch")
                occurrence=(body["entity_index"],row["primitive"])
                demand(occurrence not in occurrences,"duplicate source occurrence")
                occurrences.add(occurrence);matched.add(k)
                xyz=tuple(tuple(Fraction(f64(v)) for v in pt) for pt in p["vertices"])
                trims=[{pt[i] for pt in r["trim"]} for i in range(2)]
                seen=set()
                for q in row["suspects"]:
                    t=q["primitive_triangle"]
                    demand(t not in seen and 0<=t<len(p["triangles"])
                           and row["triangle_start"]+t==q["triangle"],"invalid triangle ordinal")
                    seen.add(t)
                    ids=tuple(v-row["vertex_start"]-1 for v in q["coord_index"])
                    a,b,c=p["triangles"][t]
                    demand(ids in ((a,b,c),(a,c,b)) and [p["vertices"][i] for i in ids]==q["intrinsic"],
                           "source intrinsic witness mismatch")
                    distances=sorted((sum((x-y)**2 for x,y in zip(xyz[i],xyz[j])),i,j)
                                     for i,j in zip(ids,ids[1:]+ids[:1]))
                    profile[r["profile"]]+=1
                    if distances[0][0]==distances[1][0]:
                        short_edges["ambiguous_equal_shortest_edges"]+=1;continue
                    d,i,j=distances[0]
                    if i%n==j%n and abs(i//n-j//n)==1:
                        axis="v";k0=1;a,b=i//n,j//n
                    elif i//n==j//n and abs(i%n-j%n)==1:
                        axis="u";k0=0;a,b=i%n,j%n
                    else:
                        short_edges["not_single_adjacent_grid_axis"]+=1;continue
                    memberships=int(r[axis][a] in trims[k0])+int(r[axis][b] in trims[k0])
                    short_edges[f"{axis}_axis_{memberships}_exact_raw_trim_samples"]+=1
                    if memberships==2:
                        gaps.append(abs(f64(r[axis][a])-f64(r[axis][b])))
    demand(matched==probes.keys(),"source probe missing actual emitted occurrence")
    return {"probe_faces":len(probes),"matched_emitted_primitive_occurrences":len(occurrences),
            "matched_intrinsic_suspect_triangles":sum(profile.values()),"surface_profiles":dict(profile),
            "shortest_intrinsic_edge_by_adjacent_grid_axis_and_trim_membership":dict(short_edges),
            "two_trim_samples_parameter_gap_min":min(gaps) if gaps else None,
            "two_trim_samples_parameter_gap_max":max(gaps) if gaps else None,
            "ifc_modified":False,"source_native_accuracy_certified":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("probe_jsonl",type=Path);p.add_argument("trace_log",type=Path)
    a=p.parse_args()
    try:print(json.dumps(audit(a.probe_jsonl,a.trace_log),indent=2,sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError) as e:sys.exit(f"M16 SurfRev source audit refused: {e}")

if __name__=="__main__":main()
