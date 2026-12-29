//! Read-only native views, sheets and viewport metadata, independent of IFC
//! conversion and available without the `unstable-research` feature.
//!
//! `ViewCatalog` is the underlying native record catalog. For downstream
//! interchange use `ViewCatalogReport`: its JSON has a version, explicit
//! units and coverage diagnostics. Neither is a plotted Revit sheet or a
//! declaration of actual view-specific element membership.
pub use crate::research::views::{
    AnnotationCrop, Camera, CropBox, CropSides, ParameterValue, Sheet, View, ViewCatalog,
    ViewFrame, ViewKind, ViewPlane, ViewRange, Viewer, Viewport,
};

pub mod sheet_relationships;
pub use sheet_relationships::{AnnotationCropState, CropRectangle, SheetLayoutReport};

use crate::RevitFile;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};

/// Version of the independently opt-in catalog JSON sidecar.
pub const SCHEMA_VERSION: u32 = 1;

/// Serialized native coordinates, direction vectors and scale units.
#[derive(Debug, Clone, Copy, Serialize)]
pub struct SourceUnits {
    /// Origins, crop bounds, view range and camera distances are in native feet.
    pub model_length: &'static str,
    /// Viewport offset, center and label dimensions are in sheet feet.
    pub sheet_length: &'static str,
    /// A reciprocal denominator: e.g. 0.01 means scale 1:100.
    pub drawing_scale: &'static str,
    /// Frame axes are dimensionless.
    pub direction_vectors: &'static str,
    /// Native IDs are exact unsigned JSON integers; use a lossless JSON parser
    /// if the consumer cannot represent all 64-bit integer values.
    pub element_id: &'static str,
}

const SOURCE_UNITS: SourceUnits = SourceUnits {
    model_length: "ft",
    sheet_length: "ft",
    drawing_scale: "reciprocal_denominator",
    direction_vectors: "dimensionless",
    element_id: "u64_json_integer",
};

/// Known limitations intentionally retained in version 1. Values are
/// available only where native records were read; absence is not a zero.
const LIMITATIONS: &[&str] = &[
    "current_native_records_only; unread_or_unsupported_records_may_be_omitted",
    "no_view_specific_visibility_graphics_filters_or_element_membership",
    "no_exact_printed_sheet_annotation_title_block_size_or_geometry",
    "viewport_center_is_crop_projection_only_for_resolved_plan_or_section_with_active_xy_crop",
    "native_sheet_offset_reciprocal_scale_and_orientation_0_1_2_measured; other_or_uncropped_extent_not_measured",
    "annotation_margins_are_not_printed_annotation_bounds",
    "native_sheet_internal_viewport_list_is_not_placement_membership",
    "crop_absence_may_mean_disabled_or_unread",
    "sheet_parameters_text_and_integer_only",
    "view_plane_and_viewer_frame_are_native_values_not_printed_graphics",
];

/// Coverage of the native walker. The selected class set includes viewers,
/// viewport attributes and DBView helper records as well as user-visible
/// views. These counters are not a proof that the catalog is complete.
#[derive(Debug, Clone, Serialize)]
pub struct CatalogDiagnostics {
    pub selected_records_emitted: usize,
    pub complete_graph_records: usize,
    pub unsupported_graph_records: usize,
    pub refused_graph_ids: Vec<u64>,
    pub unread_partitions: Vec<u32>,
    pub routed_to_unread_partitions: Vec<u64>,
    pub selected_ids_without_records: Vec<u64>,
    pub current_records_outside_route: usize,
    pub view_count: usize,
    pub sheet_count: usize,
    pub viewport_count: usize,
    pub placed_viewport_count: usize,
    /// IDs of placed viewports for which no catalog view resolves.
    pub placed_viewports_without_catalog_view: Vec<u64>,
    /// IDs of placed viewports for which no catalog sheet resolves.
    pub placed_viewports_without_catalog_sheet: Vec<u64>,
    /// Number of raw centers withheld by the versioned report's stricter
    /// XY-crop and relationship gate.
    pub legacy_centers_withheld: usize,
}

/// Stable versioned JSON view/sheet/viewport report. The underlying fields
/// remain in native units and are flattened at the top level for linkage by
/// ElementId. Unknown fields stay absent/null as in the native catalog.
#[derive(Debug, Clone, Serialize)]
pub struct ViewCatalogReport {
    pub schema_version: u32,
    /// File's saved Revit release year.
    pub source_release: u32,
    /// Actual native record layout may predate the saved release after upgrade.
    pub layout_release: u32,
    pub source_units: SourceUnits,
    pub limitations: &'static [&'static str],
    pub diagnostics: CatalogDiagnostics,
    /// Native DBViewPlan.m_genElemId (when positive), keyed by native view
    /// id. These are raw level references, not a guessed or resolved Z match.
    pub plan_generated_level_ids: BTreeMap<u64, u64>,
    pub sheet_layout: SheetLayoutReport,
    #[serde(flatten)]
    pub catalog: ViewCatalog,
}

impl ViewCatalogReport {
    /// Read the native catalog once, preserving coverage and relationship
    /// uncertainty. A failure to read native records is an error, not an
    /// apparently successful empty list.
    pub fn read(file: &mut RevitFile) -> anyhow::Result<Self> {
        let source_release = file.basic_file_info()?.version;
        let (catalog, summary) = crate::research::views::read_with_summary(file)?;
        Ok(Self::from_native(source_release, catalog, summary))
    }

    fn from_native(
        source_release: u32,
        mut catalog: ViewCatalog,
        summary: crate::native_document::Summary,
    ) -> Self {
        let plan_generated_level_ids = catalog
            .views
            .iter()
            .filter_map(|view| view.generated_level_id.map(|level| (view.id, level)))
            .collect();
        let view_ids: BTreeSet<_> = catalog.views.iter().map(|view| view.id).collect();
        let sheet_ids: BTreeSet<_> = catalog.sheets.iter().map(|sheet| sheet.id).collect();
        let mut missing_view = Vec::new();
        let mut missing_sheet = Vec::new();
        let mut placed = 0;
        for viewport in &catalog.viewports {
            if let Some(sheet_id) = viewport.sheet_id {
                placed += 1;
                if !viewport.view_id.is_some_and(|id| view_ids.contains(&id)) {
                    missing_view.push(viewport.id);
                }
                if !sheet_ids.contains(&sheet_id) {
                    missing_sheet.push(viewport.id);
                }
            }
        }
        // Owner-derived placement and measured crop projection are restricted
        // to the versioned report copy; raw stdout remains unchanged.
        let sheet_layout = sheet_relationships::normalize(&mut catalog);
        let withheld = sheet_layout.legacy_centers_withheld;
        // Reader's counters are selected-class coverage, not raw file totals.
        let mut refused_graph_ids = summary.refused_graph_ids;
        refused_graph_ids.sort_unstable();
        refused_graph_ids.dedup();
        let mut selected_ids_without_records = summary.selected_ids_without_records;
        selected_ids_without_records.sort_unstable();
        selected_ids_without_records.dedup();
        Self {
            schema_version: SCHEMA_VERSION,
            source_release,
            layout_release: summary.revit_version,
            source_units: SOURCE_UNITS,
            limitations: LIMITATIONS,
            diagnostics: CatalogDiagnostics {
                selected_records_emitted: summary.emitted_records,
                complete_graph_records: summary.complete_graph_records,
                unsupported_graph_records: summary.unsupported_graph_records,
                refused_graph_ids,
                unread_partitions: summary.unread_partitions.into_iter().collect(),
                routed_to_unread_partitions: summary
                    .routed_to_unread_partitions
                    .into_iter()
                    .collect(),
                selected_ids_without_records,
                current_records_outside_route: summary.current_records_outside_route,
                view_count: catalog.views.len(),
                sheet_count: catalog.sheets.len(),
                viewport_count: catalog.viewports.len(),
                placed_viewport_count: placed,
                placed_viewports_without_catalog_view: missing_view,
                placed_viewports_without_catalog_sheet: missing_sheet,
                legacy_centers_withheld: withheld,
            },
            plan_generated_level_ids,
            sheet_layout,
            catalog,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> ViewCatalog {
        let crop = CropBox {
            x_min: -2.,
            x_max: 2.,
            y_min: -1.,
            y_max: 3.,
            z_min: -1.,
            z_max: 1.,
            active: CropSides {
                x_min: true,
                x_max: true,
                y_min: true,
                y_max: true,
                z_min: false,
                z_max: false,
            },
        };
        let view = View {
            id: 8,
            class: "DBViewPlan".into(),
            kind: ViewKind::Plan,
            name: "Ground".into(),
            description: None,
            scale: Some(0.01),
            plane: None,
            viewer: Some(Viewer {
                crop_center: Some(crop.center()),
                crop: Some(crop),
                annotation_crop_active: None,
                annotation_crop: None,
                reflected: None,
                camera: None,
                frame: None,
            }),
            view_range: None,
            template_id: None,
            is_template: Some(false),
            generated_level_id: Some(3),
            sheet_number: None,
        };
        let sheet_view = View {
            id: 9,
            class: "DBViewDrafting".into(),
            kind: ViewKind::Sheet,
            name: "Plan".into(),
            description: None,
            scale: None,
            plane: None,
            viewer: None,
            view_range: None,
            template_id: None,
            is_template: Some(false),
            generated_level_id: None,
            sheet_number: Some("A01".into()),
        };
        let sheet = Sheet {
            id: 9,
            number: "A01".into(),
            name: "Plan".into(),
            date: None,
            drawn_by: None,
            checked_by: None,
            designed_by: None,
            approved_by: None,
            issue_date: None,
            scheduled: None,
            viewport_ids: vec![11],
            revision_ids: vec![],
            parameters: BTreeMap::new(),
        };
        let viewport = Viewport {
            id: 10,
            sheet_id: Some(9),
            view_id: Some(8),
            detail_number: "1".into(),
            offset: Some([1., 2., 0.]),
            scale: Some(0.01),
            orientation: Some(0),
            label_origin: None,
            label_length: None,
            center: Some([1., 2.01]),
            crop: Some(crop),
            title_visible: None,
            extension_line: None,
            title_family: None,
        };
        ViewCatalog {
            views: vec![view, sheet_view],
            sheets: vec![sheet],
            viewports: vec![viewport],
        }
    }

    #[test]
    fn report_versions_units_and_links() {
        let summary = crate::native_document::Summary {
            revit_version: 2020,
            emitted_records: 3,
            ..Default::default()
        };
        let value =
            serde_json::to_value(ViewCatalogReport::from_native(2024, fixture(), summary)).unwrap();
        assert_eq!(value["schema_version"], 1);
        assert_eq!(value["source_release"], 2024);
        assert_eq!(value["layout_release"], 2020);
        assert_eq!(value["source_units"]["model_length"], "ft");
        assert_eq!(value["diagnostics"]["placed_viewport_count"], 1);
        assert_eq!(value["views"][0]["id"], 8);
        assert_eq!(value["plan_generated_level_ids"]["8"], 3);
        assert!(value["views"][0].get("generated_level_id").is_none());
        assert_eq!(value["sheets"][0]["viewport_ids"][0], 10);
        assert_eq!(
            value["sheet_layout"]["native_sheet_viewport_ids"]["9"][0],
            11
        );
        assert_eq!(
            value["sheet_layout"]["crop_rectangles_by_viewport"]["10"]["not_printed_viewport_extent"],
            true
        );
        assert_eq!(
            value["viewports"][0]["center"],
            serde_json::json!([1.0, 2.01])
        );
        assert_eq!(value["diagnostics"]["legacy_centers_withheld"], 0);
        assert!(value["catalog"].is_null());
        let mut turned = fixture();
        turned.viewports[0].orientation = Some(1);
        turned.viewports[0].center = None;
        let report = ViewCatalogReport::from_native(2024, turned, Default::default());
        assert_eq!(report.catalog.viewports[0].center, Some([1.01, 2.]));
        assert_eq!(report.diagnostics.legacy_centers_withheld, 0);
    }

    #[test]
    fn report_withholds_ambiguous_centers_without_changing_raw_catalog() {
        let mut raw = fixture();
        raw.viewports[0].crop.as_mut().unwrap().active.x_max = false;
        raw.views[0].viewer.as_mut().unwrap().crop = raw.viewports[0].crop;
        let report = ViewCatalogReport::from_native(2024, raw.clone(), Default::default());
        assert!(report.catalog.viewports[0].center.is_none());
        assert!(raw.viewports[0].center.is_some());
        assert_eq!(report.diagnostics.legacy_centers_withheld, 1);
        assert!(!report.catalog.viewports[0].crop.unwrap().active.x_max);
        for mode in 0..5 {
            let mut raw = fixture();
            match mode {
                0 => raw.viewports[0].orientation = Some(3),
                1 => raw.viewports[0].scale = Some(0.),
                2 => raw.views[0].viewer = None,
                3 => raw.views.clear(),
                _ => raw.sheets.clear(),
            }
            let report = ViewCatalogReport::from_native(2024, raw, Default::default());
            assert!(report.catalog.viewports[0].center.is_none());
            assert_eq!(report.diagnostics.legacy_centers_withheld, 1);
            assert_eq!(
                report
                    .diagnostics
                    .placed_viewports_without_catalog_view
                    .len(),
                usize::from(mode == 3)
            );
            assert_eq!(
                report
                    .diagnostics
                    .placed_viewports_without_catalog_sheet
                    .len(),
                usize::from(mode == 4)
            );
        }
    }
}
