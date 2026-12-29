//! Versioned native sheet placement metadata. The historical research catalog
//! is not changed until this normalization is explicitly applied.
use super::{AnnotationCrop, ViewCatalog, ViewKind, Viewport};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Debug, Clone, Copy, Serialize)]
pub struct AnnotationCropState {
    /// Native Viewer.m_bAnnotationCropActive; absent means unread/unknown.
    pub active: Option<bool>,
    /// Native offsets in sheet feet, only for a measured active crop.
    pub margins: Option<AnnotationCrop>,
}

/// Crop projection into native sheet coordinates. This is not the printed
/// viewport extent: annotation can extend beyond the crop asymmetrically.
#[derive(Debug, Clone, Copy, Serialize)]
pub struct CropRectangle {
    pub center: [f64; 2],
    /// [minimum x, minimum y, maximum x, maximum y] in sheet feet.
    pub bounds_xyxy: [f64; 4],
    pub orientation: i64,
    pub units: &'static str,
    pub method: &'static str,
    /// Always true; an annotation-influenced printed box is not measured.
    pub not_printed_viewport_extent: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct SheetLayoutReport {
    /// Source of the normalized Sheet.viewport_ids field.
    pub placed_membership_source: &'static str,
    /// Raw native sheet record's viewport IDs from the legacy catalog.
    /// #2503 measured these as the sheet's internal viewport, not placement
    /// membership on 31 sample saves. Never use them as an owner list.
    pub native_sheet_viewport_ids: BTreeMap<u64, Vec<u64>>,
    /// View IDs with a decoded viewer and its annotation crop state/margins.
    pub annotation_crop_by_view: BTreeMap<u64, AnnotationCropState>,
    /// Crop projections only where owner, target, native crop and transform
    /// resolve under the measured plan/section rule.
    pub crop_rectangles_by_viewport: BTreeMap<u64, CropRectangle>,
    /// Per viewport reason when projection is withheld, or measured method.
    pub layout_status_by_viewport: BTreeMap<u64, &'static str>,
    /// Count of prior raw centers withheld by the strict stable report.
    pub legacy_centers_withheld: usize,
}

/// Apply the measured point-to-sheet transform (#2502/#2503). Input is a
/// point in the view's coordinate frame, output is native sheet feet.
/// This transform on its own does not prove actual printable membership.
pub fn point_on_sheet(viewport: &Viewport, [x, y]: [f64; 2]) -> Option<[f64; 2]> {
    let (offset, scale) = (viewport.offset?, viewport.scale?);
    if !offset.iter().all(|v| v.is_finite())
        || !scale.is_finite()
        || scale <= 0.0
        || !x.is_finite()
        || !y.is_finite()
    {
        return None;
    }
    let (x, y) = (x * scale, y * scale);
    let (x, y) = match viewport.orientation? {
        0 => (x, y),
        1 => (y, -x),
        2 => (-y, x),
        _ => return None,
    };
    let point = [offset[0] + x, offset[1] + y];
    point.iter().all(|v| v.is_finite()).then_some(point)
}

/// Normalize the stable sidecar's sheet placement relationships and derived
/// crop centers. The caller must opt into this operation on the report
/// copy; the historical unversioned JSON remains untouched.
pub fn normalize(catalog: &mut ViewCatalog) -> SheetLayoutReport {
    let native_sheet_viewport_ids = catalog
        .sheets
        .iter()
        .map(|sheet| (sheet.id, sheet.viewport_ids.clone()))
        .collect();
    // #2503: owner is native placement evidence, sheet's own internal
    // viewport IDs are not. Retain owner-only links even if their target is
    // unread; downstream layout still needs both endpoints.
    let mut owned = BTreeMap::<u64, BTreeSet<u64>>::new();
    for viewport in &catalog.viewports {
        if let Some(owner) = viewport.sheet_id {
            owned.entry(owner).or_default().insert(viewport.id);
        }
    }
    for sheet in &mut catalog.sheets {
        sheet.viewport_ids = owned
            .remove(&sheet.id)
            .unwrap_or_default()
            .into_iter()
            .collect();
    }
    let sheet_ids: BTreeSet<_> = catalog.sheets.iter().map(|sheet| sheet.id).collect();
    let views: BTreeMap<_, _> = catalog.views.iter().map(|view| (view.id, view)).collect();
    let annotation_crop_by_view = catalog
        .views
        .iter()
        .filter_map(|view| {
            let viewer = view.viewer.as_ref()?;
            Some((
                view.id,
                AnnotationCropState {
                    active: viewer.annotation_crop_active,
                    margins: viewer.annotation_crop,
                },
            ))
        })
        .collect();
    let mut crop_rectangles_by_viewport = BTreeMap::new();
    let mut layout_status_by_viewport = BTreeMap::new();
    let mut legacy_centers_withheld = 0;
    for viewport in &mut catalog.viewports {
        let old = viewport.center;
        let result: Result<CropRectangle, &'static str> = (|| {
            let owner = viewport.sheet_id.ok_or("internal_or_unplaced")?;
            if !sheet_ids.contains(&owner)
                || !views
                    .get(&owner)
                    .is_some_and(|view| view.kind == ViewKind::Sheet)
            {
                return Err("owner_sheet_not_resolved");
            }
            let view_id = viewport.view_id.ok_or("target_view_not_resolved")?;
            let view = views.get(&view_id).ok_or("target_view_not_resolved")?;
            if !matches!(view.kind, ViewKind::Plan | ViewKind::Section)
                || view.is_template == Some(true)
            {
                return Err("unsupported_target_view_kind_or_template");
            }
            let crop = viewport.crop.ok_or("missing_or_inactive_crop")?;
            if view.viewer.as_ref().and_then(|viewer| viewer.crop) != Some(crop) {
                return Err("view_viewport_crop_not_corroborated");
            }
            let a = crop.active;
            if !(a.x_min && a.x_max && a.y_min && a.y_max) {
                return Err("inactive_or_unknown_xy_crop");
            }
            if ![crop.x_min, crop.x_max, crop.y_min, crop.y_max]
                .iter()
                .all(|v| v.is_finite())
                || crop.x_min >= crop.x_max
                || crop.y_min >= crop.y_max
            {
                return Err("invalid_xy_crop");
            }
            let orientation = viewport.orientation.ok_or("missing_orientation")?;
            if !matches!(orientation, 0..=2) {
                return Err("unsupported_orientation");
            }
            let center = point_on_sheet(viewport, crop.center()).ok_or("invalid_transform")?;
            let mut lo = [f64::INFINITY; 2];
            let mut hi = [f64::NEG_INFINITY; 2];
            for x in [crop.x_min, crop.x_max] {
                for y in [crop.y_min, crop.y_max] {
                    let p = point_on_sheet(viewport, [x, y]).ok_or("invalid_transform")?;
                    for i in 0..2 {
                        lo[i] = lo[i].min(p[i]);
                        hi[i] = hi[i].max(p[i]);
                    }
                }
            }
            if !(lo[0] < hi[0] && lo[1] < hi[1]) {
                return Err("degenerate_projection");
            }
            Ok(CropRectangle {
                center,
                bounds_xyxy: [lo[0], lo[1], hi[0], hi[1]],
                orientation,
                units: "ft_on_sheet",
                method: "native_offset_plus_rotated_reciprocal_scale_xy_crop",
                not_printed_viewport_extent: true,
            })
        })();
        let status = match result {
            Ok(rect) => {
                viewport.center = Some(rect.center);
                crop_rectangles_by_viewport.insert(viewport.id, rect);
                "projected_crop_not_printed_box"
            }
            Err(status) => {
                viewport.center = None;
                status
            }
        };
        if old.is_some() && viewport.center.is_none() {
            legacy_centers_withheld += 1;
        }
        layout_status_by_viewport.insert(viewport.id, status);
    }
    SheetLayoutReport {
        placed_membership_source: "Viewport.m_ownerDBViewId",
        native_sheet_viewport_ids,
        annotation_crop_by_view,
        crop_rectangles_by_viewport,
        layout_status_by_viewport,
        legacy_centers_withheld,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn viewport(orientation: Option<i64>) -> Viewport {
        Viewport {
            id: 1,
            sheet_id: Some(2),
            view_id: Some(3),
            detail_number: "1".into(),
            offset: Some([2., 4., 0.]),
            scale: Some(0.5),
            orientation,
            label_origin: None,
            label_length: None,
            center: None,
            crop: None,
            title_visible: None,
            extension_line: None,
            title_family: None,
        }
    }
    #[test]
    fn measured_rotation_and_translation() {
        assert_eq!(point_on_sheet(&viewport(Some(0)), [6., 2.]), Some([5., 5.]));
        assert_eq!(point_on_sheet(&viewport(Some(1)), [6., 2.]), Some([3., 1.]));
        assert_eq!(point_on_sheet(&viewport(Some(2)), [6., 2.]), Some([1., 7.]));
        assert!(point_on_sheet(&viewport(Some(3)), [6., 2.]).is_none());
        assert!(point_on_sheet(&viewport(None), [6., 2.]).is_none());
    }
    #[test]
    fn invalid_transforms_refuse() {
        let mut vp = viewport(Some(0));
        vp.scale = Some(0.);
        assert!(point_on_sheet(&vp, [6., 2.]).is_none());
        vp.scale = Some(f64::INFINITY);
        assert!(point_on_sheet(&vp, [6., 2.]).is_none());
        vp.scale = Some(0.5);
        assert!(point_on_sheet(&vp, [f64::NAN, 2.]).is_none());
        vp.offset = Some([0., f64::INFINITY, 0.]);
        assert!(point_on_sheet(&vp, [6., 2.]).is_none());
    }
}
