#[path = "../src/ifc/bimcollect_roofing_circle_mesh.rs"]
mod roofing_circle_mesh;
pub(super) fn measure(v: &[[f64; 3]], t: &[super::entities::BrepTriangle]) -> Option<f64> {
    roofing_circle_mesh::invariant_circle_profile_area(v, t)
}
