//! Opt-in color evidence from decoded RVT materials and the export model.
//!
//! Model-material indices are not Revit material ElementIds. A catalog join is
//! reported only when the exact material name, RGB and (when present) opacity
//! evidence identify one native material record. The join is explicitly
//! labelled rather than presented as a directly decoded material reference.
//! This module does not tessellate geometry, invent category colors, read a
//! view's overrides, or change IFC output.

use super::{
    IfcModel,
    entities::IfcEntity,
    step_writer::{self, Placement},
};
use crate::RevitFile;
use serde::Serialize;
use std::collections::BTreeMap;

const FEET_TO_METRES: f64 = 0.3048;
const TRANSPARENCY_MATCH_TOLERANCE: f64 = 1e-6;

/// A material's own native record, keyed by its Revit ElementId.
#[derive(Debug, Clone, Serialize)]
pub struct NativeMaterialColor {
    pub element_id: u32,
    pub name: String,
    pub srgb: Option<[u8; 3]>,
    pub hex: Option<String>,
    pub transparency: Option<f64>,
    pub opacity: Option<f64>,
    pub shininess: Option<u32>,
}

/// Color evidence attached to a model material or a particular assignment.
/// RGB and transparency are independent: an unknown value remains null.
#[derive(Debug, Clone, Serialize)]
pub struct MaterialColor {
    pub name: Option<String>,
    pub srgb: Option<[u8; 3]>,
    pub hex: Option<String>,
    pub transparency: Option<f64>,
    pub opacity: Option<f64>,
    pub shininess: Option<u32>,
    /// Identity inferred from one exact name/RGB/(available alpha) match,
    /// not a native ElementId stored on the model material itself.
    pub native_material_id: Option<u32>,
    pub native_match: &'static str,
    pub color_source: &'static str,
    pub alpha_source: &'static str,
}

/// One entry of the IFC model's material catalog, by its internal index.
#[derive(Debug, Clone, Serialize)]
pub struct ModelMaterialColor {
    pub material_index: usize,
    #[serde(flatten)]
    pub color: MaterialColor,
}

/// A decoded material association or a saved geometry style run.
#[derive(Debug, Clone, Serialize)]
pub struct MaterialAssignment {
    /// Element, layer, profile, constituent, display_layer, saved_mesh_part.
    pub role: &'static str,
    /// Zero-based ordinal within this role on the element.
    pub order: usize,
    pub assignment_source: &'static str,
    /// Internal model index, not a Revit ElementId. Null when unresolved or
    /// when the native layer carries independent name/color evidence only.
    pub material_index: Option<usize>,
    pub label: Option<String>,
    pub width_m: Option<f64>,
    /// Offsets into the saved mesh's original triangles, NOT IFC or GLB
    /// face/triangle indices. Null outside saved mesh part assignments.
    pub triangle_start: Option<usize>,
    pub triangle_count: Option<usize>,
    #[serde(flatten)]
    pub color: MaterialColor,
}

/// One emitted, non-opening building element and its decoded material evidence.
#[derive(Debug, Clone, Serialize)]
pub struct ElementColors {
    pub entity_index: usize,
    /// The raw IFC Tag, if present. A Tag can be shared by several entities.
    pub element_id: Option<String>,
    pub ifc_global_id: Option<String>,
    pub ifc_global_id_source: &'static str,
    pub ifc_class: String,
    pub material_assignments: Vec<MaterialAssignment>,
}

/// Coverage of decoded evidence, not a claim of complete face coloring.
#[derive(Debug, Default, Serialize)]
pub struct ColorCoverage {
    pub native_materials: usize,
    pub native_materials_with_color: usize,
    pub model_materials: usize,
    pub model_materials_with_color: usize,
    pub model_materials_with_native_match: usize,
    pub elements: usize,
    pub elements_with_color: usize,
    pub elements_with_native_match: usize,
    pub elements_with_saved_mesh_parts: usize,
    pub saved_mesh_parts: usize,
    pub saved_mesh_parts_with_color: usize,
}

/// Versioned JSON sidecar. This is not a reproduction of Revit's view display:
/// generated viewer palettes, view/filter overrides and texture images are
/// outside its scope.
#[derive(Debug, Serialize)]
pub struct ColorReport {
    pub schema_version: u32,
    pub scope: &'static str,
    pub limitations: &'static str,
    /// Recovered records do not imply complete native-catalog coverage.
    pub native_catalog_status: &'static str,
    pub native_materials: Vec<NativeMaterialColor>,
    pub model_materials: Vec<ModelMaterialColor>,
    pub elements: Vec<ElementColors>,
    pub coverage: ColorCoverage,
    /// Source owners, not ordinary material assignments or geometry counts.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub terrain_review: Option<super::terrain_review_sidecars::TerrainReviewReport>,
}

fn rgb(packed: u32) -> Option<[u8; 3]> {
    let [r, g, b, hi] = packed.to_le_bytes();
    (hi == 0).then_some([r, g, b])
}

fn hex(rgb: [u8; 3]) -> String {
    format!("#{:02X}{:02X}{:02X}", rgb[0], rgb[1], rgb[2])
}

fn valid_transparency(value: f64) -> Option<f64> {
    (value.is_finite() && (0.0..=1.0).contains(&value)).then_some(value)
}

fn width_m(value_feet: f64) -> Option<f64> {
    let value = value_feet * FEET_TO_METRES;
    (value.is_finite() && value >= 0.0).then_some(value)
}

struct Matcher<'a> {
    by_name: BTreeMap<&'a str, Vec<&'a NativeMaterialColor>>,
}

impl<'a> Matcher<'a> {
    fn new(materials: &'a [NativeMaterialColor]) -> Self {
        let mut by_name = BTreeMap::<&str, Vec<&NativeMaterialColor>>::new();
        for material in materials {
            by_name.entry(&material.name).or_default().push(material);
        }
        Self { by_name }
    }

    fn color(
        &self,
        name: Option<&str>,
        srgb: Option<[u8; 3]>,
        transparency: Option<f64>,
        source: &'static str,
    ) -> MaterialColor {
        let transparency = transparency.and_then(valid_transparency);
        let mut matched = None;
        let native_match = match (name, srgb) {
            (Some(name), Some(rgb)) if !name.is_empty() => {
                let mut candidates = self
                    .by_name
                    .get(name)
                    .into_iter()
                    .flatten()
                    .copied()
                    .filter(|candidate| {
                        candidate.srgb == Some(rgb)
                            && transparency.is_none_or(|t| {
                                candidate.transparency.is_some_and(|other| {
                                    (t - other).abs() <= TRANSPARENCY_MATCH_TOLERANCE
                                })
                            })
                    });
                match (candidates.next(), candidates.next()) {
                    (Some(candidate), None) => {
                        matched = Some(candidate);
                        if transparency.is_some() {
                            "unique_exact_name_rgb_and_transparency"
                        } else {
                            "unique_exact_name_rgb"
                        }
                    }
                    (Some(_), Some(_)) => "ambiguous",
                    _ => "unmatched",
                }
            }
            _ => "insufficient_evidence",
        };
        let value_source = if matched.is_some() {
            "native_material_record_match"
        } else {
            source
        };
        MaterialColor {
            name: name.map(str::to_owned),
            srgb,
            hex: srgb.map(hex),
            transparency,
            opacity: transparency.map(|t| 1.0 - t),
            shininess: matched.and_then(|candidate| candidate.shininess),
            native_material_id: matched.map(|candidate| candidate.element_id),
            native_match,
            color_source: if srgb.is_some() {
                value_source
            } else {
                "unknown"
            },
            alpha_source: if transparency.is_some() {
                value_source
            } else {
                "unknown"
            },
        }
    }

    fn unknown(&self) -> MaterialColor {
        self.color(None, None, None, "unknown")
    }
}

fn assignment(
    matcher: &Matcher<'_>,
    model_materials: &[ModelMaterialColor],
    role: &'static str,
    order: usize,
    source: &'static str,
    index: Option<usize>,
) -> MaterialAssignment {
    let color = index
        .and_then(|i| model_materials.get(i))
        .map_or_else(|| matcher.unknown(), |m| m.color.clone());
    MaterialAssignment {
        role,
        order,
        assignment_source: source,
        material_index: index.filter(|i| *i < model_materials.len()),
        label: None,
        width_m: None,
        triangle_start: None,
        triangle_count: None,
        color,
    }
}

/// Collect decoded RVT material colors and the existing model's material
/// references. Call only on explicit request, after the export pipeline has
/// produced the model. The only native read is the existing memoized
/// material-record reader. No geometry is rebuilt and the model is unchanged.
pub fn report(rf: &mut RevitFile, model: &IfcModel) -> ColorReport {
    let native_materials: Vec<_> = crate::partition_materials::material_records(rf)
        .iter()
        .map(|(&element_id, material)| {
            let srgb = material.appearance.map(|appearance| appearance.rgb);
            let transparency = material
                .appearance
                .map(|appearance| f64::from(appearance.transparency))
                .and_then(valid_transparency);
            NativeMaterialColor {
                element_id,
                name: material.name.clone(),
                srgb,
                hex: srgb.map(hex),
                transparency,
                opacity: transparency.map(|t| 1.0 - t),
                shininess: material.appearance.map(|appearance| appearance.shininess),
            }
        })
        .collect();
    let matcher = Matcher::new(&native_materials);
    let model_materials: Vec<_> = model
        .materials
        .iter()
        .enumerate()
        .map(|(material_index, material)| ModelMaterialColor {
            material_index,
            color: matcher.color(
                Some(&material.name),
                material.color_packed.and_then(rgb),
                material.transparency,
                "decoded_model_material",
            ),
        })
        .collect();

    // One inverted index, rather than scanning all constituent sets for each
    // element. Preserve source set order and each set's own material order.
    let mut constituents = BTreeMap::<usize, Vec<usize>>::new();
    for (set_index, set) in model.material_constituent_sets.iter().enumerate() {
        for &element in &set.elements {
            constituents.entry(element).or_default().push(set_index);
        }
    }
    let placements = step_writer::placements(model);
    let mut global_ids = step_writer::element_global_ids(model);
    let mut coverage = ColorCoverage {
        native_materials: native_materials.len(),
        native_materials_with_color: native_materials.iter().filter(|m| m.srgb.is_some()).count(),
        model_materials: model_materials.len(),
        model_materials_with_color: model_materials
            .iter()
            .filter(|m| m.color.srgb.is_some())
            .count(),
        model_materials_with_native_match: model_materials
            .iter()
            .filter(|m| m.color.native_material_id.is_some())
            .count(),
        ..Default::default()
    };
    let mut elements = Vec::new();
    for (entity_index, entity) in model.entities.iter().enumerate() {
        if super::terrain_review_sidecars::is_review_occurrence(model, entity_index) {
            continue;
        }
        let IfcEntity::BuildingElement {
            ifc_type,
            type_guid,
            material_index,
            material_layer_set_index,
            material_profile_set_index,
            ..
        } = entity
        else {
            continue;
        };
        if ifc_type.eq_ignore_ascii_case("IFCOPENINGELEMENT")
            || matches!(
                placements.get(entity_index),
                Some(Some(Placement::Folded | Placement::Opening { .. }))
            )
        {
            continue;
        }

        let mut assignments = Vec::new();
        if let Some(index) = material_index {
            assignments.push(assignment(
                &matcher,
                &model_materials,
                "element",
                0,
                "model_element_material_reference",
                Some(*index),
            ));
        }
        if let Some(set) = material_layer_set_index.and_then(|i| model.material_layer_sets.get(i)) {
            for (order, layer) in set.layers.iter().enumerate() {
                let mut row = assignment(
                    &matcher,
                    &model_materials,
                    "layer",
                    order,
                    "model_layer_set_material_reference",
                    layer.material_index,
                );
                row.label = layer.name.clone();
                row.width_m = width_m(layer.thickness_feet);
                assignments.push(row);
            }
        }
        if let Some(set) =
            material_profile_set_index.and_then(|i| model.material_profile_sets.get(i))
        {
            for (order, profile) in set.profiles.iter().enumerate() {
                let mut row = assignment(
                    &matcher,
                    &model_materials,
                    "profile",
                    order,
                    "model_profile_set_material_reference",
                    Some(profile.material_index),
                );
                row.label = Some(profile.profile_name.clone());
                assignments.push(row);
            }
        }
        if let Some(sets) = constituents.get(&entity_index) {
            let mut order = 0;
            for &set_index in sets {
                let set = &model.material_constituent_sets[set_index];
                for (i, &index) in set.material_indices.iter().enumerate() {
                    let mut row = assignment(
                        &matcher,
                        &model_materials,
                        "constituent",
                        order,
                        "model_constituent_set_material_reference",
                        Some(index),
                    );
                    row.label = set.names.get(i).cloned();
                    assignments.push(row);
                    order += 1;
                }
            }
        }

        // Independent source of layer shading; do not join to an IFC layer
        // solely by position or fill in a missing color with a category
        // palette. Model layer sets may include membranes omitted here.
        if let Some(layers) = type_guid
            .as_deref()
            .and_then(|tag| tag.parse::<u32>().ok())
            .and_then(|id| model.element_layers.get(&id))
        {
            for (order, band) in layers.layers.iter().enumerate() {
                let srgb = band.color_packed.and_then(rgb);
                let color = matcher.color(
                    band.name.as_deref(),
                    srgb,
                    srgb.map(|_| band.transparency),
                    "decoded_layer_material",
                );
                assignments.push(MaterialAssignment {
                    role: "display_layer",
                    order,
                    assignment_source: "decoded_layer_shading_band",
                    material_index: None,
                    label: None,
                    width_m: width_m(band.width_feet),
                    triangle_start: None,
                    triangle_count: None,
                    color,
                });
            }
        }

        if let Some(parts) = model.part_materials.get(&entity_index) {
            let mut start = Some(0usize);
            for (order, part) in parts.iter().enumerate() {
                let mut row = assignment(
                    &matcher,
                    &model_materials,
                    "saved_mesh_part",
                    order,
                    if part.material_index.is_some() {
                        "saved_mesh_render_style_material_reference"
                    } else {
                        "saved_mesh_style_unresolved_or_element_fallback"
                    },
                    part.material_index,
                );
                row.triangle_start = start;
                row.triangle_count = Some(part.triangles);
                start = start.and_then(|start| start.checked_add(part.triangles));
                coverage.saved_mesh_parts += 1;
                coverage.saved_mesh_parts_with_color += usize::from(row.color.srgb.is_some());
                assignments.push(row);
            }
            coverage.elements_with_saved_mesh_parts += usize::from(!parts.is_empty());
        }

        coverage.elements += 1;
        coverage.elements_with_color +=
            usize::from(assignments.iter().any(|a| a.color.srgb.is_some()));
        coverage.elements_with_native_match += usize::from(
            assignments
                .iter()
                .any(|a| a.color.native_material_id.is_some()),
        );
        elements.push(ElementColors {
            entity_index,
            element_id: type_guid.clone(),
            ifc_global_id: global_ids[entity_index].take(),
            ifc_global_id_source: if model.global_ids.elements.contains_key(&entity_index) {
                "revit"
            } else {
                "exporter_generated"
            },
            ifc_class: ifc_type.clone(),
            material_assignments: assignments,
        });
    }

    ColorReport {
        schema_version: 1,
        scope: "native_material_and_decoded_geometry_assignments",
        limitations: "Decoded model material references and shading bands are evidence, not guaranteed IFC material relationships or exact displayed faces. Part runs address original saved mesh triangles before GLB reordering. Missing colors stay null; generated category colors, view/filter overrides and texture images are not extracted. An empty native catalog can mean the material records were unavailable.",
        native_catalog_status: if native_materials.is_empty() {
            "empty_or_unavailable"
        } else {
            "records_recovered_completeness_unknown"
        },
        native_materials,
        model_materials,
        elements,
        coverage,
        terrain_review: super::terrain_review_sidecars::for_model(model),
    }
}
