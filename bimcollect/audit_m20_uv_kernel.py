#!/usr/bin/env python3
"""Independent numerical audit of the Rust M20 UV clipping kernel.

Reuses exact source-only M19 raw/tessellation inputs; no reference IFC geometry.
Copies only the UV topology functions verbatim from the Rust mesher into a
temporary direct-link harness, not an independent surface implementation.
Python V8 analytic source evaluator separately checks each generated triangle
at all seven barycentric stations. No private/raw geometry is published.

Requires the original M19 raw and V8 mesh JSONL for each public fixture,
Python dependencies from M19, and a Rust CI target containing anyhow,
earcut and serde_json rlibs. Use --rustc with the same compiler as that target.
Writes only an aggregate to stdout; temporary geometry remains local.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import recover_m19_uv as source


HARNESS = """
use anyhow::{Result,ensure};
use std::collections::{BTreeMap,BTreeSet};
type UV=[f64;2];type XYZ=[f64;3];
const MAX_BOUNDARY:usize=4096;const MAX_CELLS:usize=65536;
const MAX_WORK:usize=50000000;const MAX_TRIANGLES:usize=200000;
"""
MAIN = r"""
fn main()->Result<()> {
 for line in std::fs::read_to_string(&std::env::args().nth(1).unwrap())?.lines() {
  let row:serde_json::Value=serde_json::from_str(line)?;
  let rings:Vec<Vec<UV>>=serde_json::from_value(row["rings"].clone())?;
  let axes:[Vec<f64>;2]=serde_json::from_value(row["axes"].clone())?;
  let(t,a)=initial_triangles(&rings)?;
  let out=clip_grid(&t,[&axes[0],&axes[1]],a)?;
  ensure!(rings.iter().flatten().all(|&p|
    out.iter().flatten().any(|q|(p[0]-q[0]).hypot(p[1]-q[1])<=1e-10)),
    "native UV station omitted");
  println!("{}",serde_json::json!({"key":row["key"],"tri":out}));
 }
 Ok(())
}
"""
BARY = np.array([[.5,.5,0],[.5,0,.5],[0,.5,.5],[1/3,1/3,1/3],
                 [.5,.25,.25],[.25,.5,.25],[.25,.25,.5]])


def compile_kernel(repo, target, rustc, temp):
    module = (repo / "src/research/native_parametric_mesh/m20_mesher.rs").read_text()
    kernel = module[module.index("fn area2"):module.index("fn triangulate(surface")]
    code = temp / "kernel.rs"
    code.write_text(HARNESS + kernel + MAIN)
    binary = temp / "kernel"
    paths = sorted(target.glob("build/*/*/out"))
    argv = [str(rustc), "--edition=2024", "-C", "opt-level=2"]
    for name in ("anyhow", "earcut", "serde_json"):
        matches = sorted(target.glob(f"build/{name}/*/out/lib{name}-*.rlib"))
        source.need(len(matches) == 1, f"need exactly one {name} rlib")
        argv += ["--extern", f"{name}={matches[0].resolve()}"]
    for d in paths:
        argv += ["-L", f"dependency={d.resolve()}"]
    subprocess.run(argv + [str(code), "-o", str(binary)], check=True, stdout=subprocess.DEVNULL)
    return binary


def audit(raw, old, binary, temp):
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
            if row["kind"] != "raw_face" or row["carrier"] not in (384,417):
                continue
            if row["carrier"] == 384 and row["face"] == 653:
                continue  # exact M19 pole port already separately validated
            key = (row["owner"], row["carrier"], row["face"])
            s = source.Surface(row, key in continuation)
            poly, lo, sc, *_ = source.ring_polygon(row,s)
            rings = [list(map(list,poly.exterior.coords[:-1]))] + [
                list(map(list,p.coords[:-1])) for p in poly.interiors]
            n = previous[key]["grid"]
            axes = [np.unique(np.r_[np.linspace(0,1,n+1),
                     (k[(k>lo[i]) & (k<lo[i]+sc[i])] - lo[i])/sc[i]]).tolist()
                    for i,k in enumerate(s.knots)]
            cases[key] = (s, lo, sc, n)
            print(json.dumps({"key":key,"rings":rings,"axes":axes}),file=out)
    output = temp / "clipped.jsonl"
    with output.open("w") as out:
        subprocess.run([binary,case_file],stdout=out,check=True)
    seen = set()
    max_sag_ft = 0.
    triangle_count = max_face_triangles = 0
    for row in map(json.loads, output.open()):
        key = tuple(row["key"])
        source.need(key in cases and key not in seen, "invalid kernel face census")
        seen.add(key)
        s,lo,sc,n = cases[key]
        uv = np.asarray(row["tri"])*sc + lo
        xyz = s.eval(uv.reshape(-1,2)).reshape(-1,3,3)
        query = np.einsum("bi,tij->tbj",BARY,uv)
        exact = s.eval(query.reshape(-1,2)).reshape(-1,len(BARY),3)
        interp = np.einsum("bi,tij->tbj",BARY,xyz)
        sag = float(np.linalg.norm(exact-interp,axis=2).max())
        source.need(sag <= .0005,"Rust clipped grid source sample bound")
        max_sag_ft = max(max_sag_ft,sag)
        triangle_count += len(uv)
        max_face_triangles = max(max_face_triangles,len(uv))
    source.need(seen == set(cases),"incomplete kernel face results")
    return {"accepted_nonpole_distinct_repair_faces":len(seen),
            "uv_triangle_count":triangle_count,"max_uv_triangles_per_face":max_face_triangles,
            "max_sampled_source_sag_ft":max_sag_ft,
            "max_sampled_source_sag_mm":max_sag_ft*source.FT_MM,
            "every_native_trim_station_retained_within_normalized_uv_1e_10":True,
            "trimmed_uv_area_and_domain_checks":True,
            "full_native_cli_verified_by_this_kernel_audit":False,
            "exact_scope_root_count":proof["exact_root_count"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo",type=Path,default=Path.cwd())
    ap.add_argument("--target",type=Path,required=True)
    ap.add_argument("--rustc",type=Path,required=True)
    ap.add_argument("--office",nargs=2,type=Path,required=True)
    ap.add_argument("--housing",nargs=2,type=Path,required=True)
    a = ap.parse_args()
    # deterministic/scoped; temporary local geometry, no external fetch.
    with tempfile.TemporaryDirectory(prefix="m20-uv-kernel-") as d:
        temp = Path(d)
        binary = compile_kernel(a.repo,a.target,a.rustc,temp)
        result = {m:audit(*getattr(a,m),binary,temp) for m in ("office","housing")}
    print(json.dumps({"scope":"pinned M19 raw source; M20 Rust UV kernel only",
                      "reference_geometry_used":False,"pole_faces_separately_validated":True,
                      "models":result},indent=2))

if __name__=="__main__":
    main()
