//! Standalone tests of the actual production topology module, without
//! recompiling the full RVT library. The boundary structs here expose only
//! the module's input contract; the real byte parser has its own crate test.
//! From the repository root after a locked ci build:
//! ```sh
//! earcut=$(find target/ci/build/earcut -name 'libearcut-*.rlib' | head -1)
//! args=(); for d in target/ci/build/*/*/out; do args+=(-L "dependency=$d"); done
//! rustc --edition 2024 -C opt-level=2 --test \
//!   bimcollect/native_room_topology_contract.rs --extern "earcut=$earcut" \
//!   "${args[@]}" -o /tmp/native-room-topology-contract
//! /tmp/native-room-topology-contract
//! ```
#![allow(dead_code)]
mod partition_room_boundaries {
    use std::collections::BTreeMap;
    #[derive(Clone, Copy)]
    pub struct RoomFace {
        pub uv_box: [f64; 4],
        pub origin: [f64; 3],
        pub u: [f64; 3],
        pub v: [f64; 3],
        pub cylinder: Option<()>,
    }
    impl RoomFace {
        pub fn plane_point(&self, uv: [f64; 2]) -> [f64; 3] {
            std::array::from_fn(|i| self.origin[i] + self.u[i] * uv[0] + self.v[i] * uv[1])
        }
    }
    #[derive(Clone, Copy)]
    pub struct SolidEdge {
        pub faces: [u32; 2],
        pub uv: [[f64; 2]; 4],
    }
    pub struct SolidTopology {
        pub faces: BTreeMap<u32, Option<RoomFace>>,
        pub edges: Vec<SolidEdge>,
    }
}
#[path = "../src/ifc/bimcollect_room_topology.rs"]
mod actual_topology;
