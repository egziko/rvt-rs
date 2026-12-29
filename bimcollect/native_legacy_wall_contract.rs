//! Standalone legacy wall contract using the production saved-mesh wall and
//! recovery helpers. Lightweight model/primitive stubs provide only their
//! required interface; this checks measurement, refusal and proposal gating,
//! not native RVT decoding or IFC writing (covered by the paired fixtures).
//! Run: rustc --edition 2024 --test bimcollect/native_legacy_wall_contract.rs -o /tmp/legacy-wall-contract && /tmp/legacy-wall-contract
#![allow(dead_code)]
mod native_saved_mesh {
    #[derive(Clone)]
    pub struct Primitive {
        pub source_owner_id: Option<u64>,
        pub object_index: usize,
        pub face_tag: i64,
        pub render_style_id: i64,
        pub material_id: Option<i64>,
        pub regions: Vec<Primitive>,
        pub hidden: bool,
        pub filtered: bool,
        pub vertices: Vec<[f64; 3]>,
        pub normals: Vec<[f64; 3]>,
        pub triangles: Vec<[u32; 3]>,
    }
    #[derive(Default)]
    pub struct GraphicsMeshes {
        pub has_collapsed_ruled_profile: bool,
        pub unbounded_faces: usize,
        pub quantity_auxiliary_faces: usize,
        pub empty_trim_faces: usize,
        pub excluded_rendered_assets: usize,
        pub primitives: Vec<Primitive>,
        pub diagnostics: Vec<String>,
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
    #[derive(Clone)]
    pub struct Extrusion {
        pub width_feet: f64,
        pub depth_feet: f64,
        pub height_feet: f64,
        pub profile_override: Option<()>,
    }
    impl Extrusion {
        pub fn rectangle(width_feet: f64, depth_feet: f64, height_feet: f64) -> Self {
            Self {
                width_feet,
                depth_feet,
                height_feet,
                profile_override: None,
            }
        }
    }
    #[derive(Clone)]
    pub enum PropertyValue {
        Text(String),
        LengthFeet(f64),
        PositiveLengthFeet(f64),
        AreaSquareFeet(f64),
        VolumeCubicFeet(f64),
    }
    #[derive(Clone)]
    pub struct Property {
        pub name: String,
        pub value: PropertyValue,
    }
    #[derive(Clone)]
    pub struct PropertySet {
        pub name: String,
        pub properties: Vec<Property>,
    }
    pub enum IfcEntity {
        BuildingElement {
            ifc_type: String,
            type_guid: Option<String>,
            extrusion: Option<Extrusion>,
            solid_shape: Option<()>,
            representation_map_index: Option<usize>,
            property_set: Option<PropertySet>,
            rotation_radians: Option<f64>,
        },
        ElementPropertySet {
            element: usize,
            set: PropertySet,
        },
    }
}
use std::collections::BTreeMap;
struct GlobalIds {
    revit_version: Option<u32>,
}
struct LayerBand {
    width_feet: f64,
}
struct ElementLayers {
    stacked: bool,
    layers: Vec<LayerBand>,
}
struct IfcModel {
    global_ids: GlobalIds,
    body_pieces: BTreeMap<usize, ()>,
    entities: Vec<entities::IfcEntity>,
    element_layers: BTreeMap<u32, ElementLayers>,
    native_wall_quantity_evidence: Option<BTreeMap<u32, [f64; 9]>>,
}
mod native_graphics_traversal {
    pub const VIEW_COMPONENT_DIAGNOSTIC: &str =
        "surface-bearing component requires qualified owner/view visibility";
}
mod element_record_wall_joins {
    pub const WALL_BODY_JOIN_TRIMMED: &str = "partition_element_record_join_trimmed";
}
mod export_content {
    pub const RECORD_BBOX_BODY_SOURCE: &str = "partition_element_record_bbox";
    pub const WALL_CENTRELINE_BODY_SOURCE: &str = "partition_wall_centreline";
}
mod bimcollect_quantity_recovery {
    pub struct Proposal {
        pub element: usize,
        pub qto_set: &'static str,
        pub field: &'static str,
        pub value: f64,
        pub unit: &'static str,
        pub method: &'static str,
    }
}
#[path = "../src/ifc/bimcollect_legacy_wall_recovery.rs"]
mod bimcollect_legacy_wall_recovery;
#[path = "../src/ifc/mesh_volume.rs"]
mod mesh_volume;
#[path = "../src/ifc/mesh_wall_quantities.rs"]
mod mesh_wall_quantities;

#[cfg(test)]
mod contract {
    use super::*;
    use entities::{Extrusion, IfcEntity, Property, PropertySet, PropertyValue};
    use native_saved_mesh::{GraphicsMeshes, Primitive};
    fn p(name: &str, value: PropertyValue) -> Property {
        Property {
            name: name.into(),
            value,
        }
    }
    fn face(vertices: [[f64; 3]; 4], normal: [f64; 3]) -> Primitive {
        let n = vector_math::cross(
            vector_math::sub(vertices[1], vertices[0]),
            vector_math::sub(vertices[2], vertices[0]),
        );
        let mut triangles = vec![[0, 1, 2], [0, 2, 3]];
        if vector_math::dot(n, normal) < 0. {
            for t in &mut triangles {
                t.swap(1, 2);
            }
        }
        Primitive {
            source_owner_id: None,
            object_index: 0,
            face_tag: 0,
            render_style_id: 0,
            material_id: None,
            regions: vec![],
            hidden: false,
            filtered: false,
            vertices: vertices.to_vec(),
            normals: vec![normal; 4],
            triangles,
        }
    }
    fn model(turn: f64) -> IfcModel {
        let wall = IfcEntity::BuildingElement {
            ifc_type: "IFCWALLSTANDARDCASE".into(),
            type_guid: Some("42".into()),
            extrusion: Some(Extrusion::rectangle(10., 1., 6.)),
            solid_shape: None,
            representation_map_index: None,
            property_set: Some(PropertySet {
                name: "Native".into(),
                properties: vec![p(
                    "BodySource",
                    PropertyValue::Text(export_content::WALL_CENTRELINE_BODY_SOURCE.into()),
                )],
            }),
            rotation_radians: Some(turn),
        };
        let qs = IfcEntity::ElementPropertySet {
            element: 0,
            set: PropertySet {
                name: "Qto_WallBaseQuantities".into(),
                properties: vec![
                    p("Width", PropertyValue::PositiveLengthFeet(1.)),
                    p("Height", PropertyValue::LengthFeet(6.)),
                ],
            },
        };
        IfcModel {
            global_ids: GlobalIds {
                revit_version: Some(2020),
            },
            entities: vec![wall, qs],
            element_layers: BTreeMap::from([(
                42,
                ElementLayers {
                    stacked: false,
                    layers: vec![LayerBand { width_feet: 1. }],
                },
            )]),
            body_pieces: BTreeMap::new(),
            native_wall_quantity_evidence: Some(BTreeMap::new()),
        }
    }
    fn mesh(turn: f64) -> GraphicsMeshes {
        let mut ps = vec![
            face(
                [[0., 0., 0.], [10., 0., 0.], [10., 1., 0.], [0., 1., 0.]],
                [0., 0., -1.],
            ),
            face(
                [[0., 0., 6.], [10., 0., 6.], [10., 1., 6.], [0., 1., 6.]],
                [0., 0., 1.],
            ),
            face(
                [[0., 0., 0.], [10., 0., 0.], [10., 0., 6.], [0., 0., 6.]],
                [0., -1., 0.],
            ),
            face(
                [[0., 1., 0.], [10., 1., 0.], [10., 1., 6.], [0., 1., 6.]],
                [0., 1., 0.],
            ),
            face(
                [[0., 0., 0.], [0., 1., 0.], [0., 1., 6.], [0., 0., 6.]],
                [-1., 0., 0.],
            ),
            face(
                [[10., 0., 0.], [10., 1., 0.], [10., 1., 6.], [10., 0., 6.]],
                [1., 0., 0.],
            ),
        ];
        let (s, c) = turn.sin_cos();
        let rotate = |[x, y, z]: [f64; 3]| [x * c - y * s, x * s + y * c, z];
        for p in &mut ps {
            for v in &mut p.vertices {
                *v = rotate(*v);
                v[0] += 20.;
                v[1] += 40.;
                v[2] += 3.;
            }
            for n in &mut p.normals {
                *n = rotate(*n)
            }
        }
        GraphicsMeshes {
            primitives: ps,
            ..Default::default()
        }
    }
    fn qset(model: &mut IfcModel) -> &mut PropertySet {
        match &mut model.entities[1] {
            IfcEntity::ElementPropertySet { set, .. } => set,
            _ => unreachable!(),
        }
    }
    #[test]
    fn native_read_and_propose() {
        for turn in [0., 0.4, 1.57, 3.14] {
            let mut m = model(turn);
            let g = mesh(turn);
            let v =
                bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).unwrap();
            assert_eq!(v, [0., 0., 0., 0., 0., 0., 10., 10., 0.]);
            m.native_wall_quantity_evidence
                .as_mut()
                .unwrap()
                .insert(42, v);
            let props = bimcollect_legacy_wall_recovery::propose(&m);
            assert_eq!(props.len(), 2);
            assert_eq!(props[0].field, "Length");
            assert!((props[0].value - 3.048).abs() < 1e-12);
            assert_eq!(props[1].field, "GrossFootprintArea");
            m.global_ids.revit_version = Some(2019);
            let old = bimcollect_legacy_wall_recovery::propose(&m);
            assert_eq!(old.len(), 4);
            assert_eq!(old[2].field, "GrossSideArea");
            assert_eq!(old[3].field, "GrossVolume");
            assert!((old[2].value - 60. * 0.3048_f64.powi(2)).abs() < 1e-12);
            assert!((old[3].value - 60. * 0.3048_f64.powi(3)).abs() < 1e-12);
            qset(&mut m)
                .properties
                .push(p("GrossVolume", PropertyValue::VolumeCubicFeet(61.)));
            assert!(bimcollect_legacy_wall_recovery::propose(&m).is_empty());
            qset(&mut m).properties.pop();
            qset(&mut m)
                .properties
                .push(p("GrossSideArea", PropertyValue::AreaSquareFeet(60.)));
            assert_eq!(bimcollect_legacy_wall_recovery::propose(&m).len(), 3);
            assert!((props[1].value - 0.9290304).abs() < 1e-12);
        }
    }
    #[test]
    fn reject_bad_native_evidence() {
        let m = model(0.);
        assert!(
            bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &mesh(0.), true).is_none()
        );
        let mut g = mesh(0.);
        g.diagnostics.push("unresolved".into());
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        g.diagnostics = vec![native_graphics_traversal::VIEW_COMPONENT_DIAGNOSTIC.into()];
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        // Preserve all raw unbounded counters; only exact same-pass witness
        // multiplicity within the measured source profile may be admitted.
        let mut g = mesh(0.);
        g.unbounded_faces = 2;
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        g.quantity_auxiliary_faces = 1;
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        g.quantity_auxiliary_faces = 2;
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_some());
        g.quantity_auxiliary_faces = 3;
        g.unbounded_faces = 3;
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        // Native winding remains authoritative; a misleading old saved
        // normal cannot rewrite it. A single actually reversed triangle
        // must instead fail the exact directed-edge proof.
        let mut g = mesh(0.);
        for n in &mut g.primitives[1].normals {
            *n = n.map(|v| -v);
        }
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_some());
        g.primitives[1].triangles[0].swap(1, 2);
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        let mut g = mesh(0.);
        g.primitives[1].triangles[0][1] = 100;
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        let mut g = mesh(0.);
        g.primitives[1].hidden = true;
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        let mut g = mesh(0.);
        g.primitives[1].source_owner_id = Some(42);
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        let mut g = mesh(0.);
        g.primitives.pop();
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        let mut g = mesh(0.);
        g.primitives[1].vertices[2][2] += 0.02;
        assert!(bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &g, false).is_none());
        let mut m = model(0.);
        m.body_pieces.insert(0, ());
        assert!(
            bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &mesh(0.), false)
                .is_none()
        );
        let mut m = model(0.);
        m.element_layers
            .get_mut(&42)
            .unwrap()
            .layers
            .push(LayerBand { width_feet: 1. });
        assert!(
            bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &mesh(0.), false)
                .is_none()
        );
    }
    #[test]
    fn missing_only_and_agreement() {
        let mut m = model(0.);
        let v =
            bimcollect_legacy_wall_recovery::read_native_plan(&m, 0, 42, &mesh(0.), false).unwrap();
        m.native_wall_quantity_evidence
            .as_mut()
            .unwrap()
            .insert(42, v);
        qset(&mut m)
            .properties
            .push(p("Length", PropertyValue::LengthFeet(10.)));
        let props = bimcollect_legacy_wall_recovery::propose(&m);
        assert_eq!(props.len(), 1);
        assert_eq!(props[0].field, "GrossFootprintArea");
        qset(&mut m)
            .properties
            .push(p("Length", PropertyValue::LengthFeet(10.)));
        assert!(bimcollect_legacy_wall_recovery::propose(&m).is_empty());
        qset(&mut m).properties.truncate(2);
        qset(&mut m)
            .properties
            .push(p("GrossFootprintArea", PropertyValue::AreaSquareFeet(11.)));
        assert!(bimcollect_legacy_wall_recovery::propose(&m).is_empty());
        qset(&mut m).properties.pop();
        m.global_ids.revit_version = Some(2024);
        assert!(bimcollect_legacy_wall_recovery::propose(&m).is_empty());
    }
}
