//! Standalone tests of actual production sheet layout normalization without
//! rebuilding the full crate. The structs here expose only its input contract.
//! After a cargo build --profile ci, from the repository root:
//! ```sh
//! serde=$(find target/ci/build/serde -name 'libserde-*.rlib' | head -1)
//! args=(); for d in target/ci/build/*/*/out; do args+=(-L "dependency=$d"); done
//! rustc --edition 2024 --test bimcollect/native_sheet_layout_contract.rs \
//!   --extern "serde=$serde" "${args[@]}" -o /tmp/sheet-layout-contract
//! /tmp/sheet-layout-contract
//! ```
#![allow(dead_code)]

use serde::Serialize;

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
pub struct AnnotationCrop {
    pub left: f64,
    pub right: f64,
    pub top: f64,
    pub bottom: f64,
}
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct CropSides {
    pub x_min: bool,
    pub x_max: bool,
    pub y_min: bool,
    pub y_max: bool,
    pub z_min: bool,
    pub z_max: bool,
}
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct CropBox {
    pub x_min: f64,
    pub x_max: f64,
    pub y_min: f64,
    pub y_max: f64,
    pub z_min: f64,
    pub z_max: f64,
    pub active: CropSides,
}
impl CropBox {
    pub fn center(&self) -> [f64; 2] {
        [
            (self.x_min + self.x_max) / 2.,
            (self.y_min + self.y_max) / 2.,
        ]
    }
}
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum ViewKind {
    Sheet,
    Plan,
    Section,
    ThreeD,
}
#[derive(Debug, Clone)]
pub struct Viewer {
    pub crop: Option<CropBox>,
    pub annotation_crop_active: Option<bool>,
    pub annotation_crop: Option<AnnotationCrop>,
}
#[derive(Debug, Clone)]
pub struct View {
    pub id: u64,
    pub kind: ViewKind,
    pub is_template: Option<bool>,
    pub viewer: Option<Viewer>,
}
#[derive(Debug, Clone)]
pub struct Sheet {
    pub id: u64,
    pub viewport_ids: Vec<u64>,
}
#[derive(Debug, Clone)]
pub struct Viewport {
    pub id: u64,
    pub sheet_id: Option<u64>,
    pub view_id: Option<u64>,
    pub detail_number: String,
    pub offset: Option<[f64; 3]>,
    pub scale: Option<f64>,
    pub orientation: Option<i64>,
    pub label_origin: Option<[f64; 3]>,
    pub label_length: Option<f64>,
    pub center: Option<[f64; 2]>,
    pub crop: Option<CropBox>,
    pub title_visible: Option<bool>,
    pub extension_line: Option<bool>,
    pub title_family: Option<u64>,
}
#[derive(Debug, Clone)]
pub struct ViewCatalog {
    pub views: Vec<View>,
    pub sheets: Vec<Sheet>,
    pub viewports: Vec<Viewport>,
}

#[path = "../src/views/sheet_relationships.rs"]
mod actual;
use actual::normalize;

fn fixture(orientation: i64) -> ViewCatalog {
    let crop = CropBox {
        x_min: 1.,
        x_max: 5.,
        y_min: -3.,
        y_max: 1.,
        z_min: -2.,
        z_max: 2.,
        active: CropSides {
            x_min: true,
            x_max: true,
            y_min: true,
            y_max: true,
            z_min: false,
            z_max: false,
        },
    };
    ViewCatalog {
        views: vec![
            View {
                id: 2,
                kind: ViewKind::Sheet,
                is_template: None,
                viewer: None,
            },
            View {
                id: 3,
                kind: ViewKind::Plan,
                is_template: Some(false),
                viewer: Some(Viewer {
                    crop: Some(crop),
                    annotation_crop_active: Some(true),
                    annotation_crop: Some(AnnotationCrop {
                        left: 0.25,
                        right: 0.04,
                        top: 0.04,
                        bottom: 0.04,
                    }),
                }),
            },
        ],
        sheets: vec![Sheet {
            id: 2,
            viewport_ids: vec![99],
        }],
        viewports: vec![Viewport {
            id: 7,
            sheet_id: Some(2),
            view_id: Some(3),
            detail_number: "1".into(),
            offset: Some([2., 4., 0.]),
            scale: Some(0.5),
            orientation: Some(orientation),
            label_origin: None,
            label_length: None,
            center: Some([3.5, 3.5]),
            crop: Some(crop),
            title_visible: None,
            extension_line: None,
            title_family: None,
        }],
    }
}

#[test]
fn native_owner_membership_not_internal_list() {
    let mut data = fixture(0);
    let report = normalize(&mut data);
    assert_eq!(report.native_sheet_viewport_ids[&2], vec![99]);
    assert_eq!(data.sheets[0].viewport_ids, vec![7]);
    assert_eq!(report.placed_membership_source, "Viewport.m_ownerDBViewId");
    assert_eq!(report.annotation_crop_by_view[&3].active, Some(true));
    assert_eq!(
        report.annotation_crop_by_view[&3].margins.unwrap().left,
        0.25
    );
}
#[test]
fn exact_rotated_bounds_and_crop_center() {
    let centers = [[3.5, 3.5], [1.5, 2.5], [2.5, 5.5]];
    let boxes = [
        [2.5, 2.5, 4.5, 4.5],
        [0.5, 1.5, 2.5, 3.5],
        [1.5, 4.5, 3.5, 6.5],
    ];
    for i in 0..3 {
        let mut data = fixture(i as i64);
        let report = normalize(&mut data);
        let r = report.crop_rectangles_by_viewport[&7];
        assert_eq!(data.viewports[0].center, Some(centers[i]));
        assert_eq!(r.center, centers[i]);
        assert_eq!(r.bounds_xyxy, boxes[i]);
        assert!(r.not_printed_viewport_extent);
        assert_eq!(report.legacy_centers_withheld, 0);
    }
}
#[test]
fn inactive_xy_does_not_project() {
    let mut data = fixture(0);
    data.viewports[0].crop.as_mut().unwrap().active.x_min = false;
    data.views[1]
        .viewer
        .as_mut()
        .unwrap()
        .crop
        .as_mut()
        .unwrap()
        .active
        .x_min = false;
    let report = normalize(&mut data);
    assert!(data.viewports[0].center.is_none());
    assert_eq!(
        report.layout_status_by_viewport[&7],
        "inactive_or_unknown_xy_crop"
    );
    assert_eq!(report.legacy_centers_withheld, 1);
    assert!(report.crop_rectangles_by_viewport.is_empty());
}
#[test]
fn dangling_owner_and_target_withhold_layout() {
    let mut data = fixture(0);
    data.viewports[0].sheet_id = Some(2200);
    let report = normalize(&mut data);
    assert_eq!(data.sheets[0].viewport_ids, vec![]);
    assert_eq!(
        report.layout_status_by_viewport[&7],
        "owner_sheet_not_resolved"
    );
    let mut data = fixture(0);
    data.viewports[0].view_id = Some(3000);
    let report = normalize(&mut data);
    assert_eq!(data.sheets[0].viewport_ids, vec![7]);
    assert_eq!(
        report.layout_status_by_viewport[&7],
        "target_view_not_resolved"
    );
}
#[test]
fn unsupported_metadata_not_guessed() {
    let mut data = fixture(0);
    data.views[1].kind = ViewKind::ThreeD;
    assert_eq!(
        normalize(&mut data).layout_status_by_viewport[&7],
        "unsupported_target_view_kind_or_template"
    );
    let mut data = fixture(3);
    assert_eq!(
        normalize(&mut data).layout_status_by_viewport[&7],
        "unsupported_orientation"
    );
    let mut data = fixture(0);
    data.viewports[0].crop = None;
    assert_eq!(
        normalize(&mut data).layout_status_by_viewport[&7],
        "missing_or_inactive_crop"
    );
    let mut data = fixture(0);
    data.viewports[0].scale = Some(-0.5);
    assert_eq!(
        normalize(&mut data).layout_status_by_viewport[&7],
        "invalid_transform"
    );
    let mut data = fixture(0);
    data.views[1]
        .viewer
        .as_mut()
        .unwrap()
        .crop
        .as_mut()
        .unwrap()
        .x_min = 2.;
    assert_eq!(
        normalize(&mut data).layout_status_by_viewport[&7],
        "view_viewport_crop_not_corroborated"
    );
}
