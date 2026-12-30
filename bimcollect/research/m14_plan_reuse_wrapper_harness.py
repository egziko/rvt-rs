#!/usr/bin/env python3
"""Extract the exact M14 lease wrapper for a small stand-alone lifecycle test.

The stub only supplies PlanCache's public counters and construction API. This
does not test the real schema decoder; use actual CLI artifact equality and
probe_1335_projected_graphs for that. The wrapper logic and tests themselves
are sourced byte-for-byte from the isolated checkout.
"""
from pathlib import Path
import sys
s=(Path(sys.argv[1])/"src/research/native_document.rs").read_text()
start=s.index("pub(crate) mod plan_reuse {")
end=s.index("\nfn extract_records(",start)
stub=r"""
#![allow(dead_code)]
struct RevitFile;
mod native_parameters {
    #[derive(Default)]
    pub struct PlanCache;
    impl PlanCache {
        pub fn with_limit(_: usize)->Self {Self}
        pub fn builds(&self)->usize {0}
        pub fn clears(&self)->usize {0}
        pub fn entries(&self)->usize {0}
        pub fn cost(&self)->usize {0}
    }
}
"""
Path(sys.argv[2]).write_text(stub+"\n"+s[start:end]+"\n")

