//! Pure geometric helpers for a crop-bounded horizontal model section.
//! No visibility, phase, detail or annotation semantics are inferred here.
pub(super) type Point = [f64; 2];
pub(super) type Segment = [Point; 2];
const EPS: f64 = 1e-8;
const COORD_LIMIT: f64 = 1e8;

pub(super) fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    (0..3).map(|i| a[i] * b[i]).sum()
}

pub(super) fn finite_xyz(v: [f64; 3]) -> bool {
    v.into_iter()
        .all(|x| x.is_finite() && x.abs() < COORD_LIMIT)
}

/// Require the floor-plan frame's measured right/up orientation and looking
/// direction. A rotated horizontal plan is allowed; a reflection or a tilted
/// (e.g. section/elevation) frame is not guessed into a plan.
pub(super) fn valid_floor_axes(
    origin: [f64; 3],
    right: [f64; 3],
    up: [f64; 3],
    look: [f64; 3],
    plane_origin: [f64; 3],
    plane_right: [f64; 3],
    plane_up: [f64; 3],
    plane_look: [f64; 3],
) -> bool {
    let close = |a: [f64; 3], b: [f64; 3]| (0..3).all(|i| (a[i] - b[i]).abs() <= 1e-6);
    [
        origin,
        right,
        up,
        look,
        plane_origin,
        plane_right,
        plane_up,
        plane_look,
    ]
    .into_iter()
    .all(finite_xyz)
        && close(right, plane_right)
        && close(up, plane_up)
        && close(plane_look, look.map(|v| -v))
        && (dot(right, right) - 1.).abs() <= EPS
        && (dot(up, up) - 1.).abs() <= EPS
        && dot(right, up).abs() <= EPS
        && right[2].abs() <= EPS
        && up[2].abs() <= EPS
        && close(look, [0., 0., -1.])
        && (right[0] * up[1] - right[1] * up[0] - 1.).abs() <= EPS
}

/// The measured old Level owns two horizontal planes (its surface and
/// the surface of its own Face). Both independently describe the same
/// datum; reject mismatching, tilted, reflected, or nonfinite copies.
pub(super) fn native_level_plane_height(
    origin: [f64; 3],
    x: [f64; 3],
    y: [f64; 3],
    other_origin: [f64; 3],
    other_x: [f64; 3],
    other_y: [f64; 3],
) -> Option<f64> {
    let equal = |a: [f64; 3], b: [f64; 3]| (0..3).all(|i| (a[i] - b[i]).abs() <= 1e-6);
    let valid = |a: [f64; 3], b: [f64; 3]| {
        (dot(a, a) - 1.).abs() <= EPS
            && (dot(b, b) - 1.).abs() <= EPS
            && dot(a, b).abs() <= EPS
            && a[2].abs() <= EPS
            && b[2].abs() <= EPS
            && (a[0] * b[1] - a[1] * b[0] - 1.).abs() <= EPS
    };
    ([origin, x, y, other_origin, other_x, other_y]
        .into_iter()
        .all(finite_xyz)
        && valid(x, y)
        && valid(other_x, other_y)
        && equal(origin, other_origin)
        && equal(x, other_x)
        && equal(y, other_y))
    .then_some(origin[2])
}

/// Measured native plan ranges are model elevations, not Level offsets:
/// the published office Level_02 and 2027 L2 catalog bottom heights equal
/// the associated nonzero Level elevations, with the cut above them.
/// Require this exact corroboration; a plan whose bottom is offset from
/// its associated level has unresolved semantics here and is withheld.
pub(super) fn native_cut_height(
    level: f64,
    bottom: f64,
    cut: f64,
    top: f64,
    depth: f64,
) -> Option<(f64, f64)> {
    ([level, bottom, cut, top, depth]
        .into_iter()
        .all(|v| v.is_finite() && v.abs() < 1e7)
        && (bottom - level).abs() <= 1e-5
        && bottom <= cut
        && cut <= top
        && top > bottom)
        .then_some((cut, cut - level))
}

#[derive(Clone, Copy, Debug)]
pub(super) struct Crop {
    pub lo: Point,
    pub hi: Point,
}

impl Crop {
    pub fn new(lo: Point, hi: Point) -> Option<Self> {
        (lo.into_iter()
            .chain(hi)
            .all(|x| x.is_finite() && x.abs() < COORD_LIMIT)
            && (0..2).all(|i| hi[i] - lo[i] > 1e-5))
        .then_some(Self { lo, hi })
    }

    /// Liang-Barsky/slab interval clipping. Never fabricate replacement
    /// edges across the crop: only portions of existing section lines.
    pub fn clip(&self, segment: Segment) -> Option<Segment> {
        let [a, b] = segment;
        if !a.into_iter().chain(b).all(f64::is_finite) {
            return None;
        }
        let d = [b[0] - a[0], b[1] - a[1]];
        let (mut begin, mut end) = (0.0_f64, 1.0_f64);
        for i in 0..2 {
            if d[i].abs() <= EPS {
                if a[i] < self.lo[i] || a[i] > self.hi[i] {
                    return None;
                }
            } else {
                let t0 = (self.lo[i] - a[i]) / d[i];
                let t1 = (self.hi[i] - a[i]) / d[i];
                begin = begin.max(t0.min(t1));
                end = end.min(t0.max(t1));
                if begin > end {
                    return None;
                }
            }
        }
        let at = |t: f64| std::array::from_fn(|i| (a[i] + t * d[i]).clamp(self.lo[i], self.hi[i]));
        let (p, q) = (at(begin), at(end));
        (!same(p, q)).then_some([p, q])
    }
}

fn same(a: Point, b: Point) -> bool {
    (a[0] - b[0]).abs() <= EPS && (a[1] - b[1]).abs() <= EPS
}

/// Intersect one triangle of actual model geometry with a horizontal plane,
/// already transformed into the plan's XY frame but retaining model Z.
/// Coplanar triangles are ambiguous at a cut; the element is withheld rather
/// than outlining incidental tessellation edges. Edge/vertex touches are
/// handled without inventing segments.
pub(super) fn triangle_section(tri: [[f64; 3]; 3], elevation: f64) -> Result<Option<Segment>, ()> {
    if !elevation.is_finite() || !tri.into_iter().all(finite_xyz) {
        return Err(());
    }
    let z = tri.map(|p| p[2] - elevation);
    if z.iter().all(|v| v.abs() <= EPS) {
        return Err(());
    }
    let mut points: Vec<Point> = Vec::with_capacity(3);
    let mut push = |p: Point| {
        if !points.iter().any(|&q| same(p, q)) {
            points.push(p)
        }
    };
    for i in 0..3 {
        let j = (i + 1) % 3;
        let a = tri[i];
        let b = tri[j];
        if z[i].abs() <= EPS {
            push([a[0], a[1]])
        }
        if (z[i] > EPS && z[j] < -EPS) || (z[i] < -EPS && z[j] > EPS) {
            let t = z[i] / (z[i] - z[j]);
            push([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]);
        }
    }
    match points.as_slice() {
        [a, b] if !same(*a, *b) => Ok(Some([*a, *b])),
        [] | [_] | [_, _] => Ok(None),
        _ => Err(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn floor_orientation_agreement() {
        let o = [4., 7., 12.];
        let r = [0., 1., 0.];
        let u = [-1., 0., 0.];
        let l = [0., 0., -1.];
        assert!(valid_floor_axes(o, r, u, l, o, r, u, [0., 0., 1.]));
        assert!(!valid_floor_axes(o, r, u, l, o, r, u, l));
        assert!(!valid_floor_axes(
            o,
            r,
            u.map(|v| -v),
            l,
            o,
            r,
            u.map(|v| -v),
            [0., 0., 1.]
        ));
        assert!(!valid_floor_axes(
            o,
            r,
            [0., 0., -1.],
            l,
            o,
            r,
            [0., 0., -1.],
            [0., 0., 1.]
        ));
    }
    #[test]
    fn old_level_own_plane_datum_agreement() {
        let o = [0., 0., 12.];
        let x = [1., 0., 0.];
        let y = [0., 1., 0.];
        assert_eq!(native_level_plane_height(o, x, y, o, x, y), Some(12.));
        assert!(native_level_plane_height(o, x, y, [0., 0., 11.], x, y).is_none());
        assert!(native_level_plane_height(o, x, y, o, x, [0., 0., 1.]).is_none());
        assert!(native_level_plane_height(o, x, y, o, x, [0., -1., 0.]).is_none());
        assert!(native_level_plane_height(o, x, y, [f64::NAN, 0., 12.], x, y).is_none());
    }
    #[test]
    fn absolute_native_cut_not_level_offset() {
        assert_eq!(native_cut_height(0., 0., 4., 7.5, 0.), Some((4., 4.)));
        assert_eq!(native_cut_height(12., 12., 16., 19.5, 12.), Some((16., 4.)));
        assert!(native_cut_height(12., 0., 4., 7.5, 0.).is_none());
        assert!(native_cut_height(12., 11., 16., 19.5, 12.).is_none());
        assert!(native_cut_height(12., 12., 11., 19.5, 12.).is_none());
        assert!(native_cut_height(12., 12., 16., f64::INFINITY, 12.).is_none());
    }
    #[test]
    fn rectangular_crop_never_extends_existing_line() {
        let c = Crop::new([-3., -2.], [5., 4.]).unwrap();
        assert_eq!(c.clip([[-4., 1.], [9., 1.]]), Some([[-3., 1.], [5., 1.]]));
        assert_eq!(c.clip([[0., -3.], [0., 8.]]), Some([[0., -2.], [0., 4.]]));
        assert!(c.clip([[7., 1.], [7., 2.]]).is_none());
        assert!(c.clip([[5., 4.], [8., 7.]]).is_none());
        assert!(Crop::new([2., 0.], [1., 1.]).is_none());
        assert!(Crop::new([f64::NAN, 0.], [1., 1.]).is_none());
    }
    #[test]
    fn triangle_section_crosses_actual_planes() {
        let t = [[0., 0., 0.], [4., 0., 4.], [0., 4., 4.]];
        let s = triangle_section(t, 2.).unwrap().unwrap();
        assert!(s.contains(&[2., 0.]) && s.contains(&[0., 2.]));
        assert!(triangle_section(t, 5.).unwrap().is_none());
        assert!(triangle_section(t, 0.).unwrap().is_none());
        let s = triangle_section(t, 4.).unwrap().unwrap();
        assert!(s.contains(&[4., 0.]) && s.contains(&[0., 4.]));
    }
    #[test]
    fn coplanar_and_invalid_mesh_refused() {
        assert!(triangle_section([[0., 0., 1.], [2., 0., 1.], [0., 2., 1.]], 1.).is_err());
        assert!(triangle_section([[0., 0., 1.], [f64::NAN, 0., 1.], [0., 2., 1.]], 1.).is_err());
    }
    #[test]
    fn slice_then_crop_retains_only_actual_segment() {
        let t = [[0., 0., 0.], [4., 0., 4.], [0., 4., 4.]];
        let s = triangle_section(t, 2.).unwrap().unwrap();
        let p = Crop::new([0.5, 0.5], [1.5, 1.5]).unwrap().clip(s).unwrap();
        assert!(p.contains(&[1.5, 0.5]) && p.contains(&[0.5, 1.5]));
    }
}
