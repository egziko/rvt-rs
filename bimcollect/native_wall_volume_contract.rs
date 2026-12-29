//! Standalone contract using the production wall-mesh and bounded volume code.
//! rustc --edition 2024 bimcollect/native_wall_volume_contract.rs -o /tmp/wall-contract && /tmp/wall-contract
#![allow(dead_code)]
mod native_saved_mesh {
    #[derive(Clone)]
    pub struct Primitive {
        pub source_owner_id: Option<u64>,
        pub hidden: bool,
        pub filtered: bool,
        pub vertices: Vec<[f64; 3]>,
        pub normals: Vec<[f64; 3]>,
        pub triangles: Vec<[u32; 3]>,
    }
}
mod budget {
    pub fn stopped(_: &'static str) {}
}
#[path = "../src/vector_math.rs"]
mod vector_math;
mod entities {
    #[derive(Clone, Copy, Debug, PartialEq)]
    pub struct BrepTriangle(pub u32, pub u32, pub u32);
}
#[path = "../src/ifc/mesh_volume.rs"]
mod mesh_volume;
#[path = "../src/ifc/mesh_wall_quantities.rs"]
mod mesh_wall_quantities;

use mesh_wall_quantities::bounded_wall_mesh_volume as volume;
use native_saved_mesh::Primitive;
fn face(vertices: [[f64; 3]; 4], normal: [f64; 3]) -> Primitive {
    Primitive {
        source_owner_id: None,
        hidden: false,
        filtered: false,
        vertices: vertices.to_vec(),
        normals: vec![normal; 4],
        triangles: vec![[0, 1, 2], [0, 2, 3]],
    }
}
fn wall(x0: f64) -> Vec<Primitive> {
    let (x1, y0, y1, z0, z1) = (x0 + 10., 0., 1., 0., 8.);
    vec![
        face(
            [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]],
            [0., 0., -1.],
        ),
        face(
            [[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]],
            [0., 0., 1.],
        ),
        face(
            [[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]],
            [0., -1., 0.],
        ),
        face(
            [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]],
            [0., 1., 0.],
        ),
        face(
            [[x0, y0, z0], [x0, y1, z0], [x0, y1, z1], [x0, y0, z1]],
            [-1., 0., 0.],
        ),
        face(
            [[x1, y0, z0], [x1, y1, z0], [x1, y1, z1], [x1, y0, z1]],
            [1., 0., 0.],
        ),
    ]
}
fn main() {
    let f = wall(0.);
    assert!((volume(&f).unwrap() - 80.).abs() < 1e-9);
    let mut slit = f.clone();
    // A T-junction on one side of an otherwise closed wall: one
    // face subdivides its base edge while the adjacent face does not.
    slit[2].vertices.push([5., 0., 0.]);
    slit[2].normals.push([0., -1., 0.]);
    slit[2].triangles = vec![[0, 4, 2], [4, 1, 2], [0, 2, 3]];
    assert!((volume(&slit).unwrap() - 80.).abs() < 1e-9);
    let mut missing = f.clone();
    missing.remove(1);
    assert!(volume(&missing).is_none());
    let mut separate = f.clone();
    separate.extend(wall(50.));
    assert!(volume(&separate).is_none());
    let mut curved = f.clone();
    curved[2].normals[0] = [0., -0.9, 0.1];
    assert!(volume(&curved).is_none());
    let mut nonplanar = f.clone();
    nonplanar[2].vertices[2][1] = 0.2;
    assert!(volume(&nonplanar).is_none());
    let mut hidden = f.clone();
    hidden[2].hidden = true;
    assert!(volume(&hidden).is_none());
    let mut symbol = f.clone();
    symbol[2].source_owner_id = Some(1);
    assert!(volume(&symbol).is_none());
    let mut duplicate = f.clone();
    duplicate.push(f[2].clone());
    assert!(volume(&duplicate).is_none());
    assert!(volume(&[]).is_none());
    println!("10 native planar wall mesh contracts passed");
}
