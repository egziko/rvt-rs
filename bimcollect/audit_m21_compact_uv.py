#!/usr/bin/env python3
"""Compare M21 compact UV kernel against M20 clipping over public pinned trims.

Uses the existing source-only raw/M19 mesh fixtures, not reference IFC. Builds
only the verbatim Rust UV kernel, then independently checks 7 sampled source
points per triangle with the M19 analytic evaluator. Native CLI/IFC writer
gates and actual M20→M21 performance timings are separate evidence.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import subprocess

import numpy as np
from shapely import points, distance
from shapely.geometry import Polygon

import audit_m20_uv_kernel as base
import recover_m19_uv as source

MAIN = r"""
fn main()->Result<()> {
 for line in std::fs::read_to_string(&std::env::args().nth(1).unwrap())?.lines() {
  let row:serde_json::Value=serde_json::from_str(line)?;
  let rings:Vec<Vec<UV>>=serde_json::from_value(row["rings"].clone())?;
  let axes:[Vec<f64>;2]=serde_json::from_value(row["axes"].clone())?;
  let(t,a)=initial_triangles(&rings)?;
  let old=clip_grid(&t,[&axes[0],&axes[1]],a)?;
  let new=clip_grid_compact(&t,&rings,[&axes[0],&axes[1]],a);
  let (out,reason)=match new{
      Ok(Some(v))=>{ensure!(v.len()<old.len(),"compact grew");(v,"accepted".to_string())},
      Ok(None)=>(old.clone(),"not smaller/not applicable".to_string()),
      Err(e)=>(old.clone(),e.to_string())
  };
  ensure!(rings.iter().flatten().all(|&p|
    out.iter().flatten().any(|q|(p[0]-q[0]).hypot(p[1]-q[1])<=1e-10)),
    "native UV station omitted");
  println!("{}",serde_json::json!({"key":row["key"],"old":old,"tri":out,"reason":reason}));
 }
 Ok(())
}
"""


def audit(raw: Path, old: Path, binary: Path, temp: Path) -> dict:
    rows = [json.loads(s) for s in raw.open()]
    proof = source.validate_raw(rows)
    continuation, _ = source.validate_continuations(rows)
    source.refine_measured_plane_intersections(rows)
    source.refine_measured_revolution_intersections(rows)
    previous = {(r["owner"], r["carrier"], r["face"]): r for r in map(json.loads, old.open())
                if r["kind"] == "source_face_mesh"}
    cases = {}
    case_file = temp / "cases.jsonl"
    with case_file.open("w") as out:
        for row in rows:
            if row["kind"] != "raw_face" or row["carrier"] not in (384, 417):
                continue
            if row["carrier"] == 384 and row["face"] == 653:
                continue
            key = (row["owner"], row["carrier"], row["face"])
            s = source.Surface(row, key in continuation)
            poly, lo, sc, *_ = source.ring_polygon(row, s)
            rings = [list(map(list, poly.exterior.coords[:-1]))] + [
                list(map(list, p.coords[:-1])) for p in poly.interiors]
            n = previous[key]["grid"]
            axes = [np.unique(np.r_[np.linspace(0,1,n+1),
                     (k[(k>lo[i]) & (k<lo[i]+sc[i])] - lo[i])/sc[i]]).tolist()
                    for i,k in enumerate(s.knots)]
            cases[key] = (s, lo, sc, rings)
            print(json.dumps({"key":key,"rings":rings,"axes":axes}), file=out)
    output = temp / "clipped.jsonl"
    with output.open("w") as out:
        subprocess.run([binary,case_file], stdout=out, check=True)
    seen = set()
    max_sag = max_area_error = max_outside_distance = 0.
    before = after = compact_faces = station_count = max_triangles = 0
    reasons = {}
    for row in map(json.loads, output.open()):
        key = tuple(row["key"])
        source.need(key in cases and key not in seen, "invalid face census")
        seen.add(key)
        s,lo,sc,rings = cases[key]
        tri = np.asarray(row["tri"])
        old_tri = np.asarray(row["old"])
        before += len(old_tri)
        after += len(tri)
        max_triangles = max(max_triangles, len(tri))
        compact_faces += int(len(tri) < len(old_tri))
        reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1
        # Exact retention of every authored station previously represented
        # exactly; retain original fallback tolerance for already-near ones.
        old_vertices = {tuple(p) for p in old_tri.reshape(-1,2)}
        new_vertices = {tuple(p) for p in tri.reshape(-1,2)}
        for r in rings:
            for p in r:
                v = tuple(p)
                if v in old_vertices:
                    station_count += 1
                    source.need(v in new_vertices, "previous exact station lost")
        # Independent normalized trim area and containment of all triangle
        # vertices, edge midpoints, and interior samples.
        poly = Polygon(rings[0], rings[1:])
        d = tri[:,1]-tri[:,0]
        e = tri[:,2]-tri[:,0]
        ta = (d[:,0]*e[:,1]-d[:,1]*e[:,0]) * .5
        source.need(np.all(ta>0), "nonpositive UV triangle")
        area_error = abs(float(ta.sum())-poly.area)
        source.need(area_error <= max(1e-12,poly.area*1e-9), "independent trim area")
        max_area_error = max(max_area_error, area_error)
        sampled_uv = np.einsum("bi,tij->tbj",base.BARY,tri)
        outside = float(distance(points(np.concatenate([tri.reshape(-1,2),sampled_uv.reshape(-1,2)])),poly).max())
        source.need(outside<=1e-12, "triangle sample outside trim")
        max_outside_distance=max(max_outside_distance,outside)
        uv=tri*sc+lo
        xyz=s.eval(uv.reshape(-1,2)).reshape(-1,3,3)
        q=np.einsum("bi,tij->tbj",base.BARY,uv)
        exact=s.eval(q.reshape(-1,2)).reshape(-1,len(base.BARY),3)
        interp=np.einsum("bi,tij->tbj",base.BARY,xyz)
        sag=float(np.linalg.norm(exact-interp,axis=2).max())
        source.need(sag<=.0005, "independent source sag")
        max_sag=max(max_sag,sag)
    source.need(seen==set(cases),"incomplete face results")
    return {"faces":len(seen),"compact_faces":compact_faces,"reason_counts":reasons,
            "before_uv_triangles":before,"after_uv_triangles":after,
            "reduction_percent":100*(before-after)/before,
            "max_uv_triangles_per_face":max_triangles,
            "exact_previously_represented_native_stations_preserved":station_count,
            "max_normalized_uv_area_error":max_area_error,
            "max_normalized_uv_sample_outside_distance":max_outside_distance,
            "max_sampled_source_sag_ft":max_sag,"max_sampled_source_sag_mm":max_sag*source.FT_MM,
            "exact_scope_root_count":proof["exact_root_count"]}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo",type=Path,default=Path.cwd())
    ap.add_argument("--target",type=Path,required=True)
    ap.add_argument("--rustc",type=Path,required=True)
    ap.add_argument("--serde-json-rlib",type=Path,help="select explicit matching locked CI rlib when multiple features built")
    ap.add_argument("--office",nargs=2,type=Path,required=True)
    ap.add_argument("--housing",nargs=2,type=Path,required=True)
    a=ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="m21-compact-uv-") as d:
        temp=Path(d)
        module=(a.repo/"src/research/native_parametric_mesh/m20_mesher.rs").read_text()
        kernel=module[module.index("fn area2"):module.index("fn triangulate(surface")]
        code=temp/"kernel.rs"
        code.write_text(base.HARNESS+kernel+MAIN)
        binary=temp/"kernel"
        argv=[str(a.rustc),"--edition=2024","-C","opt-level=2"]
        for name in ("anyhow","earcut","serde_json"):
            matches=sorted(a.target.glob(f"build/{name}/*/out/lib{name}-*.rlib"))
            if name=="serde_json" and a.serde_json_rlib:
                source.need(a.serde_json_rlib.resolve() in [m.resolve() for m in matches],"serde_json rlib outside target")
                matches=[a.serde_json_rlib]
            source.need(len(matches)==1,f"need exactly one matching {name} rlib")
            argv += ["--extern",f"{name}={matches[0].resolve()}"]
        for p in sorted(a.target.glob("build/*/*/out")):
            argv += ["-L",f"dependency={p.resolve()}"]
        subprocess.run(argv+[str(code),"-o",str(binary)],check=True,stdout=subprocess.DEVNULL)
        result={m:audit(*getattr(a,m),binary,temp) for m in ("office","housing")}
    print(json.dumps({"scope":"pinned source-only M19 raw; M20/M21 Rust UV kernels",
                      "reference_geometry_used":False,
                      "full_native_cli_verified_by_this_kernel_audit":False,
                      "models":result},indent=2))
if __name__=="__main__":
    main()
