//! Standalone contracts against actual roofing circular-profile geometry source.
//! rustc --edition 2024 bimcollect/native_roofing_circle_contract.rs -o /tmp/roofing-contract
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
mod covering {
    include!("native_roofing_circle_contract_import.rs");
}
use covering::measure;
use entities::BrepTriangle as T;

fn cylinder(
    n: u32,
    r: f64,
    depth: f64,
    offset: [f64; 3],
    rotation: f64,
) -> (Vec<[f64; 3]>, Vec<T>) {
    let mut points = Vec::new();
    let mut triangles = Vec::new();
    for z in [0., depth] {
        for i in 0..n {
            let a = std::f64::consts::TAU * f64::from(i) / f64::from(n) + rotation;
            points.push([
                offset[0] + r * a.cos(),
                offset[1] + r * a.sin(),
                offset[2] + z,
            ]);
        }
    }
    points.extend([
        [offset[0], offset[1], offset[2]],
        [offset[0], offset[1], offset[2] + depth],
    ]);
    for i in 0..n {
        let j = (i + 1) % n;
        triangles.extend([
            T(2 * n, j, i),
            T(2 * n + 1, n + i, n + j),
            T(i, j, n + j),
            T(i, n + j, n + i),
        ]);
    }
    (points, triangles)
}
fn extend(v: &mut Vec<[f64; 3]>, t: &mut Vec<T>, (points, triangles): (Vec<[f64; 3]>, Vec<T>)) {
    let base = v.len() as u32;
    v.extend(points);
    t.extend(
        triangles
            .into_iter()
            .map(|T(a, b, c)| T(a + base, b + base, c + base)),
    );
}
fn pair(r2: f64, x: f64, n: u32) -> (Vec<[f64; 3]>, Vec<T>) {
    let (mut v, mut t) = cylinder(n, 0.5, 0.2, [0.; 3], 0.);
    extend(&mut v, &mut t, cylinder(n, r2, 0.4, [x, 0., 0.2], 0.2));
    (v, t)
}
fn main() {
    if let Some(path) = std::env::args().nth(1) {
        let text = std::fs::read_to_string(path).unwrap();
        let mut lines = text.lines();
        let count = lines.next().unwrap().parse::<usize>().unwrap();
        let mut vertices = Vec::new();
        for line in lines.by_ref().take(count) {
            let row: Vec<f64> = line
                .split_whitespace()
                .map(|s| s.parse().unwrap())
                .collect();
            vertices.push([row[0], row[1], row[2]]);
        }
        let triangles: Vec<T> = lines
            .map(|line| {
                let row: Vec<u32> = line
                    .split_whitespace()
                    .map(|s| s.parse().unwrap())
                    .collect();
                T(row[0], row[1], row[2])
            })
            .collect();
        println!(
            "profile_area_feet_squared={:?}",
            measure(&vertices, &triangles)
        );
        return;
    }

    let (mut v, mut t) = pair(0.5, 2., 48);
    let expected = std::f64::consts::PI * 0.25;
    assert!((measure(&v, &t).unwrap() - expected).abs() < 1e-10);
    extend(&mut v, &mut t, cylinder(64, 0.5, 0.6, [4., 0.2, 0.], 0.7));
    assert!((measure(&v, &t).unwrap() - expected).abs() < 1e-10);
    let (v, t) = cylinder(48, 0.5, 0.2, [0.; 3], 0.);
    assert!(measure(&v, &t).is_none());
    let (v, t) = pair(0.6, 2., 48);
    assert!(measure(&v, &t).is_none());
    let (v, t) = pair(0.5, 0.8, 48);
    assert!(measure(&v, &t).is_none());
    let (v, t) = pair(0.5, 1., 48);
    assert!(measure(&v, &t).is_none());
    let (v, t) = pair(0.5, 2., 12);
    assert!(measure(&v, &t).is_none());
    let (v, mut t) = pair(0.5, 2., 48);
    t.pop();
    assert!(measure(&v, &t).is_none());
    let (v, mut t) = pair(0.5, 2., 48);
    for tri in t.iter_mut().skip(48 * 4) {
        let T(a, b, c) = *tri;
        *tri = T(a, c, b);
    }
    assert!(measure(&v, &t).is_none());
    let (mut v, t) = pair(0.5, 2., 48);
    // Radially distort one side station.
    v[0][0] += 0.01;
    v[48][0] += 0.01;
    assert!(measure(&v, &t).is_none());
    let (mut v, t) = pair(0.5, 2., 48);
    // Slanted top plane.
    for p in &mut v[48..96] {
        p[2] += 0.01 * p[0];
    }
    assert!(measure(&v, &t).is_none());
    let (mut v, t) = pair(0.5, 2., 48);
    // Taper one shell.
    for p in &mut v[48..96] {
        p[0] *= 0.9;
        p[1] *= 0.9;
    }
    assert!(measure(&v, &t).is_none());
    println!(
        "12 contracts passed: invariant cap agreement, closed separation, complete ring and refusal cases"
    );
}
