#!/usr/bin/env python3
"""Run the actual catalog wrapper and sheet-layout Rust contracts without recompiling the full crate.

Only the native reader entry point and coverage counters are stubs; the
native public structs, wrapper, normalization and unit tests are actual
production source from this checkout. Real RVT parsing is covered separately
by the CLI regression. Use after a locked ci build has produced dependencies.
"""
from pathlib import Path
import argparse
import subprocess
import tempfile

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    p.add_argument("--build-dir", type=Path, help="Cargo target/ci/build with compiled dependencies")
    p.add_argument("--rustc", default="rustc")
    args = p.parse_args()
    repo = args.repo.resolve()
    build = (args.build_dir or repo / "target/ci/build").resolve()
    native = (repo / "src/research/views.rs").read_text()
    structs = native[native.index("/// Every view, sheet and placed viewport read from a file."):native.index("impl ViewCatalog {")]
    wrapper = repo / "src/views.rs"
    # Keep the exact production native data types. No layout calculations
    # or JSON generation logic are recreated here.
    harness = """
#![allow(dead_code)]
#[derive(Debug)]
pub struct RevitFile;
pub struct BasicFileInfo { pub version: u32 }
impl RevitFile {
    pub fn basic_file_info(&mut self) -> anyhow::Result<BasicFileInfo> {
        anyhow::bail!("the contract does not read a real RVT")
    }
}
mod native_document {
    use std::collections::BTreeSet;
    #[derive(Debug, Default)]
    pub struct Summary {
        pub revit_version: u32,
        pub emitted_records: usize,
        pub complete_graph_records: usize,
        pub unsupported_graph_records: usize,
        pub refused_graph_ids: Vec<u64>,
        pub unread_partitions: BTreeSet<u32>,
        pub routed_to_unread_partitions: BTreeSet<u64>,
        pub selected_ids_without_records: Vec<u64>,
        pub current_records_outside_route: usize,
    }
}
mod research { pub mod views {
    use serde::Serialize;
    use std::collections::BTreeMap;
""" + structs + """
    pub(crate) fn read_with_summary(_: &mut crate::RevitFile) -> anyhow::Result<(ViewCatalog, crate::native_document::Summary)> {
        anyhow::bail!("the contract does not read a real RVT")
    }
} }
""" + "mod views;\n"
    extern = []
    for lib in ("anyhow", "serde", "serde_json"):
        paths = sorted(build.glob(f"{lib}/*/out/lib{lib}-*.rlib"))
        if len(paths) != 1:
            raise RuntimeError(f"Expected one compiled {lib} library; found {paths}")
        extern.extend(("--extern", f"{lib}={paths[0]}"))
    dependencies = [arg for path in sorted(build.glob("*/*/out")) for arg in ("-L", f"dependency={path}")]
    with tempfile.TemporaryDirectory(prefix="rvt-view-contract-") as tmp:
        source = Path(tmp) / "contract.rs"
        binary = Path(tmp) / "contract"
        source.write_text(harness)
        # Exact production files in Rust's conventional relative module
        # layout (a #[path] override changes child module lookup).
        (Path(tmp) / "views.rs").write_bytes(wrapper.read_bytes())
        (Path(tmp) / "views").mkdir()
        (Path(tmp) / "views/sheet_relationships.rs").write_bytes(
            (repo / "src/views/sheet_relationships.rs").read_bytes()
        )
        subprocess.run([args.rustc, "--edition", "2024", "--test", str(source), "-o", str(binary), *extern, *dependencies], check=True)
        subprocess.run([str(binary)], check=True)

if __name__ == "__main__":
    main()
