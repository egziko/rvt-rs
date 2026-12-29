#!/usr/bin/env python3
"""Run the exact cut-floor Rust helpers without rebuilding the whole crate.

Optionally add the real mesh witness from the public, read-only attach probe.
No fixture coordinates are embedded in this script or in production recovery.
"""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

def generate(repo: Path, probe: Path | None) -> str:
    source = (repo / "src/ifc/bimcollect_opening_slab_recovery.rs").read_text()
    helper = source[source.index("struct CutFloorPending"):source.index("/// Read only the few unresolved")]
    tests = source[source.index("    fn voided_rectangular_shell"):source.index("    fn dim(field:")]
    # Only data structures are stubbed. All geometric operations and tests
    # below are the actual source, including the welded mesh closure check.
    stub = """
#![allow(dead_code)]
mod native_saved_mesh {
    #[derive(Default)]
    pub struct Primitive {
        pub source_owner_id: Option<u64>, pub object_index: usize, pub face_tag: i64,
        pub render_style_id: i64, pub material_id: Option<i64>, pub vertices: Vec<[f64;3]>,
        pub normals: Vec<[f64;3]>, pub triangles: Vec<[u32;3]>, pub hidden: bool, pub filtered: bool,
        pub regions: Vec<Primitive>
    }
    #[derive(Default)] pub struct GraphicsMeshes {
        pub primitives: Vec<Primitive>, pub diagnostics: Vec<String>, pub unbounded_faces: usize,
        pub empty_trim_faces: usize, pub has_collapsed_ruled_profile: bool, pub excluded_rendered_assets: usize, pub quantity_auxiliary_faces: usize
    }
}
mod native_graphics_traversal { pub const VIEW_COMPONENT_DIAGNOSTIC: &str = "view component"; }
mod budget {pub fn stopped(_: &'static str) {}}
"""
    for module, relative in (
        ("vector_math", "src/vector_math.rs"),
        ("mesh_volume", "src/ifc/mesh_volume.rs"),
    ):
        stub += f'#[path={json.dumps(str(repo / relative))}] mod {module};\n'
    stub += """
mod entities {
    #[derive(Clone,Copy,Debug,PartialEq)] pub struct BrepTriangle(pub u32,pub u32,pub u32);
}
mod slab {
struct Proposal;
fn positive(v:f64)->Option<f64>{(v.is_finite() && v>0.).then_some(v)}
"""
    if probe:
        log = probe.read_text()
        old = next(line for line in log.splitlines() if line.startswith("OLD "))
        outer = ast.literal_eval(re.search(r"points: (\[.*?\]), voids:", old).group(1))
        holes = ast.literal_eval(re.search(r"voids: (\[.*?\]) \}", old).group(1))
        row = next(line for line in log.splitlines() if line.startswith("MESH vertices"))
        points, triangles = row.removeprefix("MESH vertices ").split(" triangles ", 1)
        points = ast.literal_eval(points)
        triangles = ast.literal_eval(triangles.replace("BrepTriangle",""))
        number = lambda x: repr(float(x))
        rings = "vec![" + ",".join(
            "vec![" + ",".join(f"({number(x)},{number(y)})" for x, y in ring) + "]"
            for ring in [outer, *holes]
        ) + "]"
        vs = "vec![" + ",".join("[" + ",".join(number(x) for x in p) + "]" for p in points) + "]"
        ts = "vec![" + ",".join("T(" + ",".join(str(i) for i in t) + ")" for t in triangles) + "]"
        net_area = number(re.search(r'GrossArea", value: AreaSquareFeet\((.*?)\)', log).group(1))
        thickness = number(re.search(r'height_feet: ([0-9.eE+-]+)', old).group(1))
        tests += f"""
    #[test]
    fn actual_native_public_slab() {{
        use super::super::entities::BrepTriangle as T;
        let rings = {rings};
        let v = {vs};
        let t = {ts};
        let volume = cut_floor_mesh_agrees(&v, &t, &rings, {net_area}, 0., {thickness});
        println!("actual native volume (m³): {{:?}}", volume.map(|x| x*0.3048_f64.powi(3)));
        assert!(volume.is_some());
    }}
"""
    return stub + helper + "\n#[cfg(test)] mod tests { use super::*;\n" + tests + "\n}}\n"

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rustc", default=os.environ.get("RUSTC", "rustc"))
    p.add_argument("--probe-log", type=Path)
    args = p.parse_args()
    repo = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="rvt-cut-floor-contract-") as td:
        root = Path(td)
        source = root / "contract.rs"
        source.write_text(generate(repo, args.probe_log))
        binary = root / "contract"
        subprocess.run([args.rustc, "--edition", "2024", "--test", str(source), "-o", str(binary)], check=True)
        return subprocess.run([str(binary), "--nocapture"]).returncode
if __name__ == "__main__":
    raise SystemExit(main())
