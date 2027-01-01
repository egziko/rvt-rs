//! Explicit terrain review ownership evidence. No material, area, volume, or
//! quantity recovery is implied. Ordinary diagnostics/traversals remain the
//! pre-review baseline. No field serialized on ordinary output.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TerrainReviewReport {
    pub schema_version: u32,
    pub review_only: bool,
    pub production_eligible: bool,
    pub layout_release: u32,
    pub source_sha256: String,
    pub phase: i64,
    pub primary_owner_id: u32,
    pub existing_site_guid: String,
    pub ordinary_entity_count: usize,
    pub ordinary_step_sha256: String,
    pub source_owner_count: usize,
    pub represented_owner_count: usize,
    pub new_occurrence_count: usize,
    pub existing_site_with_review_body_count: usize,
    /// Existing represented site plus actual geographic review products.
    pub terrain_ifc_product_count: usize,
    pub mesh_carrier_count: usize,
    pub vertex_count: usize,
    pub triangle_count: usize,
    pub ordinary_counters_scope: String,
    pub owners: Vec<TerrainReviewOwner>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TerrainReviewOwner {
    pub source_element_id: u32,
    pub source_guid: String,
    pub source_class: String,
    pub name: String,
    pub role: TerrainRole,
    pub native_record: TerrainRecordWitness,
    pub graphics_record: TerrainRecordWitness,
    pub carrier: TerrainCarrier,
    pub meshes: Vec<TerrainMeshWitness>,
    pub geometry: String,
    pub material_state: String,
    pub standard_quantities_applicable: bool,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum TerrainRole {
    Ground,
    Subregion { host: u32 },
    Underpad { host: u32, pad: u32 },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TerrainRecordWitness {
    pub stream: String,
    pub channel: u64,
    pub group_marker_offset: usize,
    pub group_record_offset: usize,
    pub inflated_record_offset: Option<usize>,
    pub body_bytes: usize,
    pub body_sha256: String,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum TerrainCarrier {
    SiteItems {
        ifc_global_id: String,
        first_mesh_index: usize,
        mesh_count: usize,
    },
    Geographic {
        entity_index: usize,
        ifc_global_id: String,
        type_guid: String,
        origin_feet: [f64; 3],
        storey_index: usize,
        first_mesh_index: usize,
        mesh_count: usize,
    },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TerrainMeshWitness {
    pub vertex_count: usize,
    pub triangle_count: usize,
    /// Writer-local mesh vertices/indices digest, independent of source hashes.
    pub geometry_sha256: String,
    pub source_path: [usize; 5],
    pub graphics_path: [usize; 3],
}

#[cfg(feature = "unstable-research")]
use super::terrain_review::{AttachedCarrier, AttachedTerrain};
#[cfg(feature = "unstable-research")]
use crate::research::native_site_surface_review::{RecordWitness, Role};

#[cfg(feature = "unstable-research")]
fn witness(w: &RecordWitness) -> TerrainRecordWitness {
    TerrainRecordWitness {
        stream: w.stream.clone(),
        channel: w.channel,
        group_marker_offset: w.group_marker_offset,
        group_record_offset: w.group_record_offset,
        inflated_record_offset: w.inflated_record_offset,
        body_bytes: w.body_bytes,
        body_sha256: w.body_sha256.clone(),
    }
}

/// Attachment has already verified the registry and model identity. This
/// projection retains only the per-owner/carrier evidence, never geometry
/// arrays. One identical report in each requested sidecar; its counters are
/// not added to the ordinary BuildingElement/color/estimating denominators.
#[cfg(feature = "unstable-research")]
pub(crate) fn report(attached: &AttachedTerrain) -> TerrainReviewReport {
    let mut owners = Vec::with_capacity(attached.owners.len());
    let mut vertices = 0;
    let mut triangles = 0;
    let mut carriers = 0;
    let mut new_occurrences = 0;
    for owner in attached.owners.values() {
        let mesh_count = owner.meshes.len();
        let carrier = match &owner.carrier {
            AttachedCarrier::SiteItems { first, count } => TerrainCarrier::SiteItems {
                ifc_global_id: attached.existing_site_guid.clone(),
                first_mesh_index: *first,
                mesh_count: *count,
            },
            AttachedCarrier::Geographic {
                entity_index, occurrence_guid, type_guid, origin_feet, storey_index,
            } => {
                new_occurrences += 1;
                TerrainCarrier::Geographic {
                    entity_index: *entity_index,
                    ifc_global_id: occurrence_guid.clone(),
                    type_guid: type_guid.clone(),
                    origin_feet: *origin_feet,
                    storey_index: *storey_index,
                    first_mesh_index: 0,
                    mesh_count,
                }
            }
        };
        carriers += mesh_count;
        let meshes = owner.meshes.iter().map(|mesh| {
            vertices += mesh.vertex_count;
            triangles += mesh.triangle_count;
            TerrainMeshWitness {
                vertex_count: mesh.vertex_count,
                triangle_count: mesh.triangle_count,
                geometry_sha256: mesh.geometry_sha256.clone(),
                source_path: mesh.source_path,
                graphics_path: mesh.graphics_path,
            }
        }).collect();
        owners.push(TerrainReviewOwner {
            source_element_id: owner.id,
            source_guid: owner.source_guid.clone(),
            source_class: "SiteSurface".into(),
            name: owner.name.clone(),
            role: match owner.role {
                Role::Ground => TerrainRole::Ground,
                Role::Subregion { host } => TerrainRole::Subregion { host },
                Role::Underpad { host, pad } => TerrainRole::Underpad { host, pad },
            },
            native_record: witness(&owner.source),
            graphics_record: witness(&owner.graphics),
            carrier,
            meshes,
            geometry: "open_surface".into(),
            material_state: "no_native_material_reference".into(),
            standard_quantities_applicable: false,
        });
    }
    TerrainReviewReport {
        schema_version: 1,
        review_only: true,
        production_eligible: false,
        layout_release: attached.release,
        source_sha256: attached.source_sha256.clone(),
        phase: attached.phase,
        primary_owner_id: attached.primary_owner,
        existing_site_guid: attached.existing_site_guid.clone(),
        ordinary_entity_count: attached.ordinary_entity_count,
        ordinary_step_sha256: attached.ordinary_step_sha256.clone(),
        source_owner_count: owners.len(),
        represented_owner_count: owners.len(),
        new_occurrence_count: new_occurrences,
        existing_site_with_review_body_count: 1,
        terrain_ifc_product_count: 1 + new_occurrences,
        mesh_carrier_count: carriers,
        vertex_count: vertices,
        triangle_count: triangles,
        ordinary_counters_scope: "pre_review_ordinary_exports_only; terrain ownership and carrier counts separate; no production completeness or estimating claim".into(),
        owners,
    }
}

#[cfg(feature = "unstable-research")]
pub(crate) fn for_model(model: &super::IfcModel) -> Option<TerrainReviewReport> {
    model.review_terrain.as_ref().map(report)
}
#[cfg(not(feature = "unstable-research"))]
pub(crate) fn for_model(_model: &super::IfcModel) -> Option<TerrainReviewReport> {
    None
}

#[cfg(feature = "unstable-research")]
pub(crate) fn is_review_occurrence(model: &super::IfcModel, index: usize) -> bool {
    model.review_terrain.as_ref().is_some_and(|review| review.geographic_owner(index).is_some())
}
#[cfg(not(feature = "unstable-research"))]
pub(crate) fn is_review_occurrence(_model: &super::IfcModel, _index: usize) -> bool {
    false
}

/// Reconcile only the exact missing-owner evidence captured before attachment.
/// Other omissions/uncertainties never silently disappear. Do not call
/// recount_exported: new geographic entities are absent from the production
/// walker denominator, and the site's body is not a BuildingElement.
#[cfg(feature = "unstable-research")]
pub(crate) fn finalize_diagnostics(
    diagnostics: &mut super::ExportDiagnostics,
    attached: &AttachedTerrain,
) -> anyhow::Result<TerrainReviewReport> {
    use super::export_decisions::{DecisionStage, ExportDecision, ExportDecisionReason};
    use anyhow::{Context, ensure};
    use std::collections::BTreeSet;
    const OLD: &str = "native_site_surface_not_exported";
    const NEW: &str = "native_site_surface_exported_review_only";
    const UNPROVEN: [&str; 2] = ["native_site_surface_scope_unproven", "native_site_surface_census_unproven"];
    let review = report(attached);
    let expected = review.source_owner_count;
    ensure!(expected == 4 && review.mesh_carrier_count == 5
        && review.vertex_count == 132 && review.triangle_count == 140
        && review.new_occurrence_count == if attached.release == 2024 {0} else {3},
        "terrain registry census differs from qualified scope");
    ensure!(diagnostics.exported.total_entities == attached.ordinary_entity_count,
        "ordinary model entity count disagrees with frozen diagnostics");
    ensure!(diagnostics.terrain_review.is_none() && diagnostics.decoded.element_provenance.is_some(),
        "terrain review requires ordinary provenance and fresh diagnostics");
    ensure!(!diagnostics.is_partial() && diagnostics.work_budget_stops().is_none(),
        "terrain ordinary source read unproven");
    ensure!(!diagnostics.skipped.iter().any(|s| UNPROVEN.contains(&s.reason.as_str())),
        "terrain ordinary scope or census unproven");
    let old: Vec<_> = diagnostics.skipped.iter().filter(|s| s.reason == OLD).collect();
    ensure!(old.len() == 1 && old[0].count == expected && old[0].phase.is_none()
        && old[0].classes.len() == 1 && old[0].classes.get("SiteSurface") == Some(&expected),
        "ordinary terrain omission count disagrees");
    let log = diagnostics.export_decisions.as_mut().context("terrain review requires complete decisions")?;
    ensure!(!UNPROVEN.iter().any(|reason| log.reasons.contains_key(*reason))
        && !log.reasons.contains_key(NEW)
        && !log.entries.iter().any(|d| UNPROVEN.contains(&d.reason.as_str()) || d.reason == NEW),
        "terrain ordinary decision scope unproven");
    let reason = log.reasons.get(OLD).context("missing ordinary terrain reason")?;
    ensure!(reason.stage == DecisionStage::ElementSkipped && reason.total == expected
        && reason.recorded == expected && reason.dropped == 0,
        "ordinary terrain decision count disagrees");
    let mut seen = BTreeSet::new();
    for d in log.entries.iter().filter(|d| d.reason == OLD) {
        let id = d.element_id.context("missing terrain owner id")?;
        let owner = attached.owners.get(&id).context("unexpected terrain omission owner")?;
        ensure!(seen.insert(id) && d.stage == DecisionStage::ElementSkipped
            && d.class.as_deref() == Some("SiteSurface")
            && d.stream.as_deref() == Some(owner.source.stream.as_str())
            && d.offset == owner.source.inflated_record_offset && d.detail.is_none(),
            "ordinary terrain omission evidence disagrees");
    }
    ensure!(seen.len() == expected, "incomplete ordinary terrain decision entries");
    let old_warning = format!(
        "{expected} placed native SiteSurface owner record(s) are not exported (pre-toposolid ground). These owners may hold open terrain surfaces rather than solids; the exported geometry fraction measures only exported building elements, not terrain."
    );
    ensure!(diagnostics.warnings.iter().filter(|w| **w == old_warning).count() == 1,
        "ordinary terrain omission warning disagrees");
    // Mutate only after all guards. Preserve dropped counters and all other
    // reason entries, even if unrelated reasons reached their cap.
    diagnostics.skipped.retain(|s| s.reason != OLD);
    log.reasons.remove(OLD);
    log.entries.retain(|d| d.reason != OLD);
    log.reasons.insert(NEW.into(), ExportDecisionReason {
        stage: DecisionStage::BodyReviewOnly, total: expected, recorded: expected, dropped: 0,
    });
    let insertion = log.entries.partition_point(|d| d.reason.as_str() < NEW);
    let decisions = attached.owners.values().map(|owner| {
        let mut d = ExportDecision::new(DecisionStage::BodyReviewOnly, NEW);
        d.element_id = Some(owner.id);
        d.class = Some("SiteSurface".into());
        d.stream = Some(owner.source.stream.clone());
        d.offset = owner.source.inflated_record_offset;
        d.detail = Some("open_surface_review_only".into());
        d
    });
    log.entries.splice(insertion..insertion, decisions);
    diagnostics.warnings.retain(|w| *w != old_warning);
    diagnostics.warnings.push(
        "Native SiteSurface terrain exported for open-surface review only; production eligibility is false. Ordinary readiness score and source-coverage fractions retain their pre-review scope and are not terrain completeness claims.".into()
    );
    diagnostics.confidence.level = "review_only".into();
    diagnostics.confidence.warning_count = diagnostics.warnings.len();
    diagnostics.terrain_review = Some(review.clone());
    Ok(review)
}
