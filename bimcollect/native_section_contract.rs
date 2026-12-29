//! Lightweight standalone contract against the real mesh-volume source.
//! Run: rustc --edition 2024 bimcollect/native_section_contract.rs -o /tmp/native-section-contract && /tmp/native-section-contract
#![allow(dead_code)]
mod native_saved_mesh {
    pub struct Primitive {
        pub normals: Vec<[f64; 3]>,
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
use entities::BrepTriangle as T;
use mesh_volume::{
    native_prism_section_area as section, native_stringer_prism_quantities as stringer,
};
fn box_mesh() -> (Vec<[f64; 3]>, Vec<T>) {
    let v = vec![
        [0., 0., 0.],
        [1., 0., 0.],
        [1., 2., 0.],
        [0., 2., 0.],
        [0., 0., 10.],
        [1., 0., 10.],
        [1., 2., 10.],
        [0., 2., 10.],
    ];
    let t = vec![
        T(0, 2, 1),
        T(0, 3, 2),
        T(4, 5, 6),
        T(4, 6, 7),
        T(0, 1, 5),
        T(0, 5, 4),
        T(1, 2, 6),
        T(1, 6, 5),
        T(2, 3, 7),
        T(2, 7, 6),
        T(3, 0, 4),
        T(3, 4, 7),
    ];
    (v, t)
}
fn main() {
    let (mut v, t) = box_mesh();
    let z = [0., 0., 1.];
    assert!((section(&v, &t, z).unwrap() - 2.).abs() < 1e-10);
    assert!((section(&v, &t, [0., 0., -2.]).unwrap() - 2.).abs() < 1e-10);
    v[5][2] = 11.;
    v[6][2] = 11.;
    assert!((section(&v, &t, z).unwrap() - 2.).abs() < 1e-10);
    v[0][2] = -1.;
    v[3][2] = -1.;
    assert!((section(&v, &t, z).unwrap() - 2.).abs() < 1e-10);
    assert!(section(&v, &t[..11], z).is_none());
    assert!(section(&v, &t, [0., 0., 0.]).is_none());
    let (mut v, t) = box_mesh();
    v[5][0] = 0.8;
    v[6][0] = 0.8;
    assert!(section(&v, &t, z).is_none());
    let (mut v, mut t) = box_mesh();
    let (v2, t2) = box_mesh();
    v.extend(v2.into_iter().map(|p| [p[0] + 3., p[1], p[2]]));
    t.extend(t2.into_iter().map(|T(a, b, c)| T(a + 8, b + 8, c + 8)));
    assert!(section(&v, &t, z).is_none());
    let (mut v, t) = box_mesh();
    let measured = stringer(&v, &t, z).unwrap();
    assert!((measured.cross_section_area - 2.).abs() < 1e-10);
    assert!((measured.outer_surface_area - 60.).abs() < 1e-10);
    assert!((measured.surface_area - 64.).abs() < 1e-10);
    assert!((measured.volume - 20.).abs() < 1e-10);
    assert!(stringer(&v, &t[..11], z).is_none());
    v[5][2] = 11.;
    v[6][2] = 11.;
    // A mitre can supply a perpendicular section but not the right-prism quantities.
    assert!(section(&v, &t, z).is_some());
    assert!(stringer(&v, &t, z).is_none());
    println!("11 contracts passed: 8 member sections and 3 stringer right-prism cases");
}
