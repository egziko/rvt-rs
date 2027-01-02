//! The export every front end runs: [`run_export`], with its limits
//! ([`run_export_with_limits`]) and its control
//! ([`run_export_with_limits_and_control`]).
//!
//! `rvt-ifc`, `rvt-gltf`, the Python package, the viewer's WebAssembly
//! bindings and `rvt-rs-mcp` all build their model from this one function, so the
//! steps and their order are written once: the exporter, the phase, the
//! bodies drawn from saved graphics, Revit's own property sets and their
//! placement, the base-quantity switch, and the record of streams a resource
//! limit kept unread. What each front end adds on top (writing the file,
//! refusing an incomplete export, checking the quality mode) stays with it.

#[cfg(feature = "unstable-research")]
use super::saved_meshes::SavedMeshFidelity;
use super::saved_meshes::{
    SavedMeshLimits, SavedMeshScope, attach_for_export, default_scope, note_not_offered,
    withhold_railing_boxes, withhold_toposolid_boxes,
};
use super::{
    DiagnosticRvtDocExporter, ExportDiagnostics, ExportQualityMode, IfcModel, PlaceholderExporter,
    RvtDocExporter, leave_out_base_quantities, record_unread_streams, recount_exported,
};
use crate::control::WalkerControl;
use crate::reader::UnreadStream;
use crate::walker::WalkerLimits;
use crate::{Result, RevitFile};
use std::collections::BTreeSet;
use std::fmt;

/// Which exporter builds the model.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
#[non_exhaustive]
pub enum ExportKind {
    /// [`RvtDocExporter`]: the export `rvt-ifc` runs with no switch.
    #[default]
    Document,
    /// [`DiagnosticRvtDocExporter`]: also the low-confidence schema-scan hits,
    /// as proxies with diagnostic provenance (`rvt-ifc --diagnostic-proxies`).
    /// The quality mode does not apply.
    DiagnosticProxies,
    /// [`PlaceholderExporter`]: the project alone, no storeys or elements
    /// (`rvt-ifc --placeholder`). No bodies are drawn from saved graphics.
    Placeholder,
}

/// Which bodies are drawn from the mesh Revit saved for display.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
#[non_exhaustive]
pub enum SavedMeshChoice {
    /// Every element whose body would be its record's bounding box, on Revit
    /// 2015 to 2027, the releases whose saved graphics are read
    /// ([`default_scope`]), and the walls that embed a curtain wall where
    /// Revit raised their base, on Revit 2024 to 2027, the releases whose wall
    /// records name what embeds in them (RE-340): `rvt-ifc` with no switch
    /// (#1191; doors and windows alone until then).
    #[default]
    Default,
    /// Every element whose body would be its record's bounding box (RE-342):
    /// `rvt-ifc --saved-meshes`. The same as [`Default`](Self::Default) since
    /// that takes in Revit 2015 to 2022 too (#1158).
    All,
    /// None: every element keeps its record's box, and walls that embed a
    /// curtain wall their record's body (`rvt-ifc --no-saved-meshes`).
    Off,
    /// Doors and windows only, on Revit 2015 to 2027, and the walls that embed a
    /// curtain wall as for [`Default`](Self::Default): what `Default` was until
    /// #1191, reading less of the file. No `rvt-ifc` switch selects it.
    DoorsAndWindows,
}

/// The `rvt-ifc` switches that change the model. [`Default`] is `rvt-ifc` with
/// no switch.
#[derive(Debug, Clone, PartialEq, Eq)]
#[non_exhaustive]
pub struct ExportOptions {
    /// Which exporter builds the model.
    pub kind: ExportKind,
    /// The quality mode's *content* policy (`--mode`). The mode's validation
    /// ([`ExportQualityMode::validate`]) is left to the caller, so the
    /// diagnostics can still be written when a stronger mode rejects the
    /// result.
    pub mode: ExportQualityMode,
    /// Which bodies are drawn from saved graphics.
    pub saved_meshes: SavedMeshChoice,
    /// Per-graph resource limits for the Saved mesh pass.
    pub saved_mesh_limits: SavedMeshLimits,
    /// Explicit selected native IDs for the opt-in visual surface review. No
    /// standard IFC quantity or solid-closure assertion is derived from it.
    pub review_faceted_ids: Vec<u64>,
    /// Strict direct-cell, source-proven 2024 multistory visual review; never automatic.
    pub review_multistory: bool,
    /// What the Saved mesh pass reads beyond the export's own measured
    /// behaviour ([`SavedMeshFidelity`], off by default). Available with
    /// `unstable-research`.
    #[cfg(feature = "unstable-research")]
    pub saved_mesh_fidelity: SavedMeshFidelity,
    /// Draw a family instance from its family's own extrusions where they
    /// reproduce its saved mesh (`--family-extrusions`): implies the saved
    /// graphics of every boxed element.
    pub family_extrusions: bool,
    /// Also write Revit's own parameter sets (`--revit-property-sets`).
    pub revit_property_sets: bool,
    /// Also place properties where Revit's exporter does
    /// (`--revit-set-placement`). This option places properties only, in the
    /// model it builds.
    ///
    /// The other half of `rvt-ifc --revit-set-placement` is not a setting of
    /// the model but of the writer: keeping the material Revit's export
    /// associates with an `IfcSpace`, which IFC4's
    /// `IfcRelAssociatesMaterial.AllowedElements` does not allow (#1430). It
    /// is the entry points
    /// [`write_step_with_space_materials`](super::step_writer::write_step_with_space_materials)
    /// and
    /// [`write_step_to_with_space_materials`](super::step_writer::write_step_to_with_space_materials),
    /// which `rvt-ifc` and the MCP server pick by this option. A caller of
    /// the library, Python or the wasm bindings that writes the IFC with
    /// `write_step` or `write_step_to` gets the default: no material on a
    /// space. The two are not one setting because a setting both read would
    /// be a field of [`StepOptions`](super::step_writer::StepOptions), a
    /// struct the crate's callers construct by literal (so a new field is a
    /// semver break), or of the model, which would also take the material
    /// from the glTF and the viewer, where a colour on a space's mesh is a
    /// drawing choice and not an association.
    pub revit_set_placement: bool,
    /// Leave out the base quantities (`--no-base-quantities`).
    pub no_base_quantities: bool,
    /// Collect a separate estimate-readiness report without changing IFC quantities.
    pub bimcollect_takeoff: bool,
    /// Opt in to rigorously measured missing-only quantity recovery.
    pub recover_quantities: bool,
    /// Collect elapsed wall-clock times of native export stages (native only).
    pub profile_timings: bool,
    /// Leave out the reinforcing bars and the groups of them (`--no-reinforcement`, #1829),
    /// before their lines, shapes and types are read. The diagnostics count the elements left
    /// out, as the `skipped` item `element_record_reinforcement_off`.
    pub no_reinforcement: bool,
    /// Export this project phase, by its name (exactly) or its ElementId,
    /// instead of the project's last (`--phase`,
    /// [`RevitFile::set_export_phase`]). An unknown phase is
    /// [`Error::InvalidInput`](crate::Error::InvalidInput) listing the file's
    /// phases. A phase named is exact, the last included; with none named, a
    /// project whose last phase holds no room writes the rooms of the latest
    /// phase that holds any ([`ExportDiagnostics::room_phase_fallback`], #1359).
    pub phase: Option<String>,
    /// Also list where each decoded element was read from in the diagnostics
    /// (`decoded.element_provenance`, `rvt-ifc --element-provenance`, #1325).
    /// Off by default: the table is large (`docs/export-diagnostics.md`,
    /// "Provenance table size") and never goes into the IFC. While it is
    /// on, the readers also note the copy they take each value from (#1360).
    pub element_provenance: bool,
    /// Also list each fail-closed decision per element in the diagnostics
    /// (`export_decisions`, `rvt-ifc --export-decisions`, #1326): why an
    /// element, body, opening or outline was left out, bounded per reason. Off
    /// by default; the diagnostics are then the bytes they were. It is a
    /// switch of its own, not part of `element_provenance`, because the log
    /// is bounded (at most 5,000 entries a reason) where the table grows with
    /// the model (`docs/export-diagnostics.md`, "Provenance table size"), and it
    /// needs no table in the diagnostics: where an entry's evidence is an
    /// element the walk decoded, its stream and offset are read from a table
    /// built for the purpose and dropped.
    pub export_decisions: bool,
    /// Write the project's site latitude and longitude as `IfcSite`'s
    /// `RefLatitude` and `RefLongitude`, and turn the site's placement as
    /// Revit's export turns it (`rvt-ifc --site`, #2218, RE-505).
    /// Off by default: a real project's site gives its building's address
    /// away, and reading it is a pass over the file's records.
    pub site: bool,
    /// Write the model lines of each `OST_SITE` element whose saved graphics
    /// hold them as an `IfcGeometricSet` in the element's `FootPrint`
    /// representation (#2424). Off by default: the lines are a second read of
    /// the saved graphics and only plan-view annotations carry them.
    pub site_lines: bool,
    /// Relate each family instance to the shared family instances nested in it, as the whole of
    /// an `IfcRelAggregates` (`rvt-ifc --nested-parts`, #2368). Off by default: Revit's own
    /// export writes them unrelated.
    pub nested_parts: bool,
}

impl Default for ExportOptions {
    fn default() -> Self {
        Self {
            kind: ExportKind::Document,
            mode: ExportQualityMode::Scaffold,
            saved_meshes: SavedMeshChoice::Default,
            saved_mesh_limits: SavedMeshLimits::default(),
            review_faceted_ids: Vec::new(),
            review_multistory: false,
            #[cfg(feature = "unstable-research")]
            saved_mesh_fidelity: SavedMeshFidelity::default(),
            family_extrusions: false,
            revit_property_sets: false,
            revit_set_placement: false,
            no_base_quantities: false,
            bimcollect_takeoff: false,
            recover_quantities: false,
            profile_timings: false,
            no_reinforcement: false,
            phase: None,
            element_provenance: false,
            export_decisions: false,
            site: false,
            site_lines: false,
            nested_parts: false,
        }
    }
}

impl ExportOptions {
    /// Enable elapsed stage timing, without changing the model or diagnostics.
    #[must_use]
    pub fn with_profile_timings(mut self, enabled: bool) -> Self {
        self.profile_timings = enabled;
        self
    }

    /// Which exporter builds the model.
    #[must_use]
    pub fn with_kind(mut self, kind: ExportKind) -> Self {
        self.kind = kind;
        self
    }

    /// The quality mode's content policy.
    #[must_use]
    pub fn with_mode(mut self, mode: ExportQualityMode) -> Self {
        self.mode = mode;
        self
    }

    /// Explicit selected native element IDs for review-only faceted surfaces.
    #[must_use]
    pub fn with_review_faceted_ids(mut self, ids: Vec<u64>) -> Self {
        self.review_faceted_ids = ids;
        self
    }

    /// Enable the narrowly scoped M30 source-proven multistory review.
    #[must_use]
    pub fn with_review_multistory(mut self, enabled: bool) -> Self {
        self.review_multistory = enabled;
        self
    }

    /// Which bodies are drawn from saved graphics.
    #[must_use]
    pub fn with_saved_meshes(mut self, saved_meshes: SavedMeshChoice) -> Self {
        self.saved_meshes = saved_meshes;
        self
    }

    /// Set the fidelity switches of this export's Saved mesh pass. Available
    /// with `unstable-research`.
    #[cfg(feature = "unstable-research")]
    #[must_use]
    pub fn with_saved_mesh_fidelity(mut self, fidelity: SavedMeshFidelity) -> Self {
        self.saved_mesh_fidelity = fidelity;
        self
    }

    /// Set resource limits for this export's Saved mesh pass.
    ///
    /// The pass follows the policy set by [`with_saved_meshes`](Self::with_saved_meshes).
    #[must_use]
    pub fn with_saved_mesh_limits(mut self, limits: SavedMeshLimits) -> Self {
        self.saved_mesh_limits = limits;
        self
    }

    /// Whether a family instance is drawn from its family's own extrusions
    /// where they reproduce its saved mesh. Off by default; implies the saved
    /// graphics of every boxed element.
    #[must_use]
    pub fn with_family_extrusions(mut self, family_extrusions: bool) -> Self {
        self.family_extrusions = family_extrusions;
        self
    }

    /// Whether Revit's own parameter sets are written.
    #[must_use]
    pub fn with_revit_property_sets(mut self, revit_property_sets: bool) -> Self {
        self.revit_property_sets = revit_property_sets;
        self
    }

    /// Whether properties are placed where Revit's exporter places them.
    #[must_use]
    pub fn with_revit_set_placement(mut self, revit_set_placement: bool) -> Self {
        self.revit_set_placement = revit_set_placement;
        self
    }

    /// Whether the base quantities are left out.
    #[must_use]
    pub fn with_no_base_quantities(mut self, no_base_quantities: bool) -> Self {
        self.no_base_quantities = no_base_quantities;
        self
    }

    /// Whether to collect BIMCollect estimating evidence.
    #[must_use]
    pub fn with_bimcollect_takeoff(mut self, enabled: bool) -> Self {
        self.bimcollect_takeoff = enabled;
        self
    }

    /// Add measured missing quantities and record their source in the takeoff report.
    #[must_use]
    pub fn with_recover_quantities(mut self, enabled: bool) -> Self {
        self.recover_quantities = enabled;
        self
    }

    /// Whether the reinforcing bars are left out.
    #[must_use]
    pub fn with_no_reinforcement(mut self, no_reinforcement: bool) -> Self {
        self.no_reinforcement = no_reinforcement;
        self
    }

    /// The phase to export, by name or ElementId; `None` is the project's
    /// last.
    #[must_use]
    pub fn with_phase(mut self, phase: Option<String>) -> Self {
        self.phase = phase;
        self
    }

    /// Whether the diagnostics list where each decoded element was read from
    /// ([`ElementProvenanceTable`](super::element_provenance::ElementProvenanceTable)).
    /// Off by default; the diagnostics are then the bytes they were before
    /// the option existed.
    #[must_use]
    pub fn with_element_provenance(mut self, element_provenance: bool) -> Self {
        self.element_provenance = element_provenance;
        self
    }

    /// Whether the diagnostics list each fail-closed decision per element
    /// ([`ExportDecisionLog`](super::export_decisions::ExportDecisionLog)). Off
    /// by default; independent of
    /// [`with_element_provenance`](Self::with_element_provenance).
    #[must_use]
    pub fn with_export_decisions(mut self, export_decisions: bool) -> Self {
        self.export_decisions = export_decisions;
        self
    }

    /// Whether the site's latitude and longitude are written.
    #[must_use]
    pub fn with_site(mut self, site: bool) -> Self {
        self.site = site;
        self
    }

    /// Whether site elements' model lines are written as `FootPrint`.
    #[must_use]
    pub fn with_site_lines(mut self, site_lines: bool) -> Self {
        self.site_lines = site_lines;
        self
    }

    /// Whether a family instance is written as the whole of the ones nested in it.
    #[must_use]
    pub fn with_nested_parts(mut self, nested_parts: bool) -> Self {
        self.nested_parts = nested_parts;
        self
    }
}

/// One thing a step reports, which `rvt-ifc` prints on stderr as
/// `rvt-ifc: <note>` (the [`Display`](fmt::Display) of the note). The numbers
/// are those of the step's own report. A `...Skipped` note says the step could
/// not run, and why: the export went ahead without what the step adds.
#[derive(Debug, Clone, PartialEq, Eq)]
#[non_exhaustive]
pub enum ExportNote {
    /// Standalone family revolutions reconstructed from their saved records.
    FamilyRevolutions { added: usize },
    /// An unsupported standalone family was left unchanged.
    FamilyRevolutionsSkipped { error: String },
    /// Bodies drawn from the saved graphics of `candidates` boxed elements.
    #[non_exhaustive]
    SavedMeshes {
        /// Which bodies the step looked at.
        scope: SavedMeshScope,
        /// Elements whose body was the record's bounding box.
        candidates: usize,
        /// Of those, elements now drawn from their saved mesh.
        replaced: usize,
        /// Of those, elements keeping their box because part of their saved
        /// graphics did not decode.
        partial: usize,
        /// Triangles written in all.
        triangles: usize,
    },
    /// The final requested visual-only source IDs and the ones refused.
    /// A fully authored surface is not a certified closed solid or a Qto.
    FacetedSurfaceReview {
        recovered_ids: Vec<u64>,
        refused_ids: Vec<u64>,
    },
    /// The saved graphics could not be read; the bodies are unchanged.
    #[non_exhaustive]
    SavedMeshesSkipped {
        /// The reason.
        error: String,
    },
    /// Revit's own parameter sets, written.
    #[non_exhaustive]
    RevitPropertySets {
        /// Elements given at least one property.
        elements: usize,
        /// Type objects' types given at least one property.
        types: usize,
        /// Elements given their type's sets, their type having no type
        /// object.
        untyped_elements: usize,
        /// Properties written, on elements and types.
        properties: usize,
        /// Named parameters left out.
        left_out: usize,
    },
    /// Revit's parameter sets could not be read; none were written.
    #[non_exhaustive]
    RevitPropertySetsSkipped {
        /// The reason.
        error: String,
    },
    /// Family instances related to the ones nested in them (#2368).
    #[non_exhaustive]
    NestedParts {
        /// The instances that others are nested in.
        wholes: usize,
        /// The instances nested in them.
        parts: usize,
    },
    /// What is nested in what could not be read; none is related.
    #[non_exhaustive]
    NestedPartsSkipped {
        /// The reason.
        error: String,
    },
    /// Properties placed where Revit's exporter places them.
    #[non_exhaustive]
    RevitSetPlacement {
        /// Elements given at least one property.
        elements: usize,
        /// Properties written.
        properties: usize,
        /// Parameters of a kind not written, left out.
        left_out: usize,
    },
    /// The parameters could not be read; no property was placed.
    #[non_exhaustive]
    RevitSetPlacementSkipped {
        /// The reason.
        error: String,
    },
    /// The copies of the multistory stairs a file keeps (#1977, RE-463).
    #[non_exhaustive]
    MultistoryStairs {
        /// Multistory groups in the file.
        groups: usize,
        /// Copies written, each of a stair with its parts on a Level above.
        copies: usize,
        /// Entities the copies added.
        entities: usize,
        /// Spans and stairs left uncopied, for want of a rule that reaches
        /// them.
        left_out: usize,
    },
    /// Strict source-proven direct multistory review; no copied IFC Qto emitted.
    #[non_exhaustive]
    M30MultistoryReview { copies: usize, products: usize },
    /// The multistory stairs could not be read; no copy was written.
    #[non_exhaustive]
    MultistoryStairsSkipped {
        /// The reason.
        error: String,
    },
    /// The base quantities left out.
    #[non_exhaustive]
    BaseQuantities {
        /// How many quantities were left out.
        left_out: usize,
    },
    /// Bodies drawn from their family's own extrusions.
    #[non_exhaustive]
    FamilyExtrusions {
        /// Instances drawn from a saved mesh, alone in their Tag.
        candidates: usize,
        /// Of those, instances now drawn from their family's extrusions.
        replaced: usize,
        /// The families of the candidates whose document was found.
        families: usize,
        /// Of those, families all of whose extrusions rebuilt.
        families_rebuilt: usize,
        /// Candidates whose family was not found or not rebuilt.
        not_rebuilt: usize,
        /// Candidates with no instance transform that reads.
        unplaced: usize,
        /// Candidates whose mesh is too large to compare.
        unchecked: usize,
        /// Candidates whose mesh the extrusions do not reproduce, by volume.
        volume_differs: usize,
        /// By a vertex of the mesh off the extrusions' surface.
        vertices_differ: usize,
        /// By a sampled point of the extrusions' surface off the mesh.
        surface_differs: usize,
        /// Reproduced, but their profile cannot be written.
        unwritable: usize,
        /// Of the replaced, instances with an arc written in a profile (an
        /// arc too flat to survive the writer's rounding is written as a line
        /// and not counted).
        with_arcs: usize,
        /// Instances left alone for sharing a Tag with another entity.
        ambiguous: usize,
    },
    /// The family extrusions could not be read; the bodies are unchanged.
    #[non_exhaustive]
    FamilyExtrusionsSkipped {
        /// The reason.
        error: String,
    },
    /// Walls that embed a curtain wall, drawn from their saved graphics where
    /// Revit raised their base, on Revit 2024 to 2027 (#1385, RE-340).
    #[non_exhaustive]
    EmbedHostBodies {
        /// Walls that embed a curtain wall, drawn as plain or stepped extrusions with
        /// nothing hosted in them.
        hosts: usize,
        /// Of those, walls now drawn from their saved mesh.
        raised: usize,
        /// Of those, walls keeping their body because part of their saved
        /// graphics did not decode (RE-224).
        partial: usize,
    },
    /// The records of the walls that may embed a curtain wall could not be
    /// read; their bodies are unchanged.
    #[non_exhaustive]
    EmbedHostBodiesSkipped {
        /// The reason.
        error: String,
    },
    /// The project's last phase holds no room and no phase was named, so the
    /// rooms of the latest phase that holds any are written (#1359). Every
    /// other element is of the last phase.
    #[non_exhaustive]
    RoomPhaseFallback {
        /// The phase the rooms are written from: its name, or `ElementId <n>`.
        phase: String,
        /// The placed rooms of that phase.
        rooms: usize,
    },
    /// Ramps Revit's export writes as a container were given the
    /// `IfcRampFlight` that carries their body (#2007, RE-499).
    #[non_exhaustive]
    RampFlights {
        /// Flights written, one per container ramp.
        written: usize,
        /// Container ramps given none: no body, no Revit GlobalId to derive the
        /// flight's from, or pieces, a layer usage or opening cuts of their own.
        left_out: usize,
    },
    /// The site was asked for (`ExportOptions::site`) and its latitude and
    /// longitude were written on `IfcSite`, whose placement was turned as
    /// Revit's export turns it (RE-505). The note carries no value.
    SiteWritten,
    /// The site was asked for and none was read: a family, a release the
    /// reader does not read (before Revit 2023), or records it refuses.
    SiteNotRead,
    /// The site was written, and the project's internal origin sits away from
    /// its shared origin: Revit's shared-coordinates export moves the site by
    /// that offset, which this export does not, so the building lands that far
    /// from where that export places it (#2218). The note carries no value.
    SiteOffsetNotWritten,
}

impl ExportNote {
    /// The note with the project's own text replaced, as
    /// [`ExportDiagnostics::anonymize`] replaces it in the diagnostics: the
    /// phase a room fallback is written from. Every other note carries none.
    #[must_use]
    pub fn anonymized(&self) -> Self {
        match self {
            Self::RoomPhaseFallback { rooms, .. } => Self::RoomPhaseFallback {
                phase: crate::redact::ANONYMIZED.to_string(),
                rooms: *rooms,
            },
            other => other.clone(),
        }
    }

    /// Whether this is the room fallback of #1359.
    pub fn is_room_phase_fallback(&self) -> bool {
        matches!(self, Self::RoomPhaseFallback { .. })
    }

    /// Why the step did not run, for the `...Skipped` notes; `None` for a
    /// step that ran.
    pub fn skipped(&self) -> Option<&str> {
        match self {
            Self::SavedMeshesSkipped { error }
            | Self::FamilyRevolutionsSkipped { error }
            | Self::FamilyExtrusionsSkipped { error }
            | Self::RevitPropertySetsSkipped { error }
            | Self::NestedPartsSkipped { error }
            | Self::RevitSetPlacementSkipped { error }
            | Self::MultistoryStairsSkipped { error }
            | Self::EmbedHostBodiesSkipped { error } => Some(error),
            _ => None,
        }
    }
}

impl fmt::Display for ExportNote {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::FamilyRevolutions { added } => write!(
                f,
                "{added} standalone family revolution bodies decoded from native records"
            ),
            Self::FamilyRevolutionsSkipped { error } => {
                write!(f, "family revolution bodies unchanged: {error}")
            }
            Self::SavedMeshes {
                scope,
                candidates,
                replaced,
                partial,
                triangles,
            } => {
                let what = if *scope == SavedMeshScope::All {
                    "bounding-box bodies"
                } else {
                    "door and window bounding-box bodies"
                };
                write!(
                    f,
                    "{replaced} of {candidates} {what} drawn from their saved graphics ({triangles} triangles); {partial} kept their box, their saved graphics not decoding whole"
                )
            }
            Self::FacetedSurfaceReview {
                recovered_ids,
                refused_ids,
            } => {
                write!(
                    f,
                    "visual-only authored surfaces, not certified solids or quantities: recovered IDs {recovered_ids:?}; refused IDs {refused_ids:?}"
                )
            }
            Self::SavedMeshesSkipped { error } => {
                write!(f, "saved graphics not read, bodies unchanged: {error}")
            }
            Self::RevitPropertySets {
                elements,
                types,
                untyped_elements,
                properties,
                left_out,
            } => write!(
                f,
                "Revit property sets on {elements} elements and {types} types, and type sets on {untyped_elements} elements of types with no type object ({properties} properties, {left_out} named parameters left out)"
            ),
            Self::RevitPropertySetsSkipped { error } => {
                write!(f, "Revit property sets not written: {error}")
            }
            Self::NestedParts { wholes, parts } => write!(
                f,
                "{parts} nested family instances related to the {wholes} they are placed in"
            ),
            Self::NestedPartsSkipped { error } => {
                write!(f, "nested family instances not related: {error}")
            }
            Self::RevitSetPlacement {
                elements,
                properties,
                left_out,
            } => write!(
                f,
                "{properties} properties on {elements} elements written where Revit's exporter writes them ({left_out} parameters of a kind not written left out)"
            ),
            Self::RevitSetPlacementSkipped { error } => write!(
                f,
                "properties not placed as Revit's exporter places them: {error}"
            ),
            Self::MultistoryStairs {
                groups,
                copies,
                entities,
                left_out,
            } => write!(
                f,
                "{copies} multistory stair copies written in {groups} groups ({entities} entities; their GlobalIds are derived from their originals', not Revit's; {left_out} spans or stairs left uncopied)"
            ),
            Self::M30MultistoryReview { copies, products } => write!(f, "{copies} direct native multistory stair copies ({products} building products) in explicit visual review; no quantities added for copies"),
            Self::MultistoryStairsSkipped { error } => {
                write!(f, "multistory stairs written once: {error}")
            }
            Self::BaseQuantities { left_out } => {
                write!(f, "{left_out} base quantities left out")
            }
            Self::FamilyExtrusions {
                candidates,
                replaced,
                families,
                families_rebuilt,
                not_rebuilt,
                unplaced,
                unchecked,
                volume_differs,
                vertices_differ,
                surface_differs,
                unwritable,
                with_arcs,
                ambiguous,
            } => write!(
                f,
                "{replaced} of {candidates} saved-mesh bodies drawn from their family's extrusions ({families} families found, {families_rebuilt} rebuilt; {not_rebuilt} had no rebuilt family, {unplaced} no instance transform, {unchecked} a mesh too large to compare; the extrusions did not reproduce the mesh of {volume_differs} by volume, {vertices_differ} by vertices and {surface_differs} by surface; {unwritable} reproduced but not writable; {with_arcs} of the drawn ones have an arc written in a profile; {ambiguous} left alone for sharing a Tag)"
            ),
            Self::FamilyExtrusionsSkipped { error } => {
                write!(f, "family extrusions not read, bodies unchanged: {error}")
            }
            Self::EmbedHostBodies {
                hosts,
                raised,
                partial,
            } => write!(
                f,
                "{raised} of {hosts} walls that embed a curtain wall drawn from their saved graphics, Revit having raised their base; {partial} kept their body, their saved graphics not decoding whole"
            ),
            Self::EmbedHostBodiesSkipped { error } => write!(
                f,
                "walls that embed a curtain wall not read, bodies unchanged: {error}"
            ),
            Self::RoomPhaseFallback { phase, rooms } => write!(
                f,
                "the project's last phase holds no room, so the {rooms} room(s) of {phase:?}, the latest phase that holds any, are written; every other element is of the last phase. Naming the export phase (rvt-ifc --phase, Python's phase=, the MCP phase argument) is exact: naming the last writes no room"
            ),
            Self::RampFlights { written, left_out } => write!(
                f,
                "{written} ramp flights written, each carrying its container ramp's body ({left_out} container ramps given none)"
            ),
            Self::SiteWritten => write!(
                f,
                "the site's latitude and longitude are written on IfcSite, and its placement is turned as Revit's export turns it"
            ),
            Self::SiteNotRead => write!(
                f,
                "no site was read (a family, a release before Revit 2023, or records the reader refuses), so IfcSite carries no latitude or longitude"
            ),
            Self::SiteOffsetNotWritten => write!(
                f,
                "the project's internal origin sits away from its shared origin: Revit's shared-coordinates export moves the site by that offset, which this export does not, so the building lands that far from where that export places it"
            ),
        }
    }
}

/// The model of an export, its diagnostics and what the run noted.
#[derive(Debug)]
#[non_exhaustive]
pub struct ExportRun {
    /// The model to write the IFC (or glTF) from.
    pub model: IfcModel,
    /// What was read, approximated and left out, as `rvt-ifc --diagnostics`
    /// writes it. It already counts the saved meshes, the property
    /// placement, the base quantities and the unread streams.
    pub diagnostics: ExportDiagnostics,
    /// Streams a resource limit kept from being read whole
    /// ([`RevitFile::unread_streams`]), after every step: the model is
    /// missing what they hold. The caller decides whether to write it.
    pub unread: Vec<UnreadStream>,
    /// What the steps reported, in step order.
    pub notes: Vec<ExportNote>,
    /// Optional quantity coverage and review alternatives.
    pub takeoff_report: Option<super::bimcollect_takeoff::TakeoffReport>,
    /// Sequential, non-overlapping export stages (milliseconds), when requested.
    pub timings_ms: std::collections::BTreeMap<&'static str, f64>,
}

/// The model `rvt-ifc` writes the IFC from, built as `rvt-ifc` builds it, under
/// the default walker limits and with no control. See
/// [`run_export_with_limits_and_control`] for the steps.
///
/// # Errors
///
/// As [`run_export_with_limits_and_control`].
///
/// # Examples
///
/// ```
/// use rvt::RevitFile;
/// use rvt::ifc::{ExportOptions, run_export};
///
/// let mut rf = RevitFile::open("corpus/tier1/architectural-2024/architectural-2024.rvt")?;
/// let run = run_export(&mut rf, &ExportOptions::default())?;
/// println!("{} entities", run.model.entities.len());
/// for note in &run.notes {
///     println!("{note}");
/// }
/// # Ok::<(), Box<dyn std::error::Error>>(())
/// ```
pub fn run_export(rf: &mut RevitFile, options: &ExportOptions) -> Result<ExportRun> {
    run_export_with_limits(rf, options, WalkerLimits::default())
}

/// [`run_export`] under the resource limits of `limits`, with no control.
///
/// # Errors
///
/// As [`run_export_with_limits_and_control`].
pub fn run_export_with_limits(
    rf: &mut RevitFile,
    options: &ExportOptions,
    limits: WalkerLimits,
) -> Result<ExportRun> {
    run_export_with_limits_and_control(rf, options, limits, &WalkerControl::default())
}

/// The model `rvt-ifc` writes the IFC from, built as `rvt-ifc` builds it:
///
/// 1. the phase, when `options.phase` names one (before anything is read);
/// 2. the exporter `options.kind` names, under `limits`;
/// 3. the element provenance table in the diagnostics, when asked, from the
///    walk step 2 made;
/// 4. the bodies drawn from saved graphics, for the Document and
///    DiagnosticProxies kinds;
/// 5. Revit's parameter sets and their placement, when asked;
/// 6. the base quantities left out, when asked;
/// 7. the log of per-element decisions in the diagnostics, when asked, from the
///    decisions step 2 made and the final model;
/// 8. the unread streams recorded in the diagnostics, which steps 4 and 5 may
///    have added to.
///
/// The saved graphics, the parameter sets and the placement only add to the
/// export: when one cannot be read, the export goes ahead without it and the
/// note says so. A cancelled `control` ends the run with
/// [`Error::Cancelled`](crate::Error::Cancelled) and nothing is kept;
/// `control` also receives the walk's progress. The document exporter and the
/// steps after it use it; the diagnostic-proxies and placeholder exporters
/// take none, as before.
///
/// A handle may be exported at one phase and then at another: choosing a
/// different phase drops the memoised walk that holds what the phase leaves
/// out ([`RevitFile::set_export_phase`]), so each export is the one a handle
/// opened for that phase gives, and giving the phase the handle already has
/// keeps what it read. `options.phase` of `None` leaves the handle's phase as
/// it is; [`RevitFile::clear_export_phase`] goes back to the default, the
/// project's last with the rooms' fallback where the last holds no room
/// ([`RevitFile::room_phase_fallback`], #1359), which a phase named, the last
/// included, does not have.
///
/// # Errors
///
/// The errors of reading the file, as
/// [`RvtDocExporter::export_with_diagnostics`] lists them; a phase the file
/// does not have as [`Error::InvalidInput`](crate::Error::InvalidInput);
/// [`Error::Cancelled`](crate::Error::Cancelled) once `control` is cancelled.
pub fn run_export_with_limits_and_control(
    rf: &mut RevitFile,
    options: &ExportOptions,
    limits: WalkerLimits,
    control: &WalkerControl,
) -> Result<ExportRun> {
    // A reader that stops at its work budget in any step is kept with the
    // file, and the diagnostics report every stop it holds (#1833): a step
    // that reads back what an earlier export memoised stops nowhere itself.
    if options.review_multistory {
        #[cfg(not(feature = "unstable-research"))]
        return Err(crate::Error::InvalidInput("M30 direct multistory review requires an unstable-research build".into()));
        #[cfg(feature = "unstable-research")]
        if options.kind != ExportKind::Document
            || matches!(options.saved_meshes, SavedMeshChoice::Off | SavedMeshChoice::DoorsAndWindows)
            || !options.review_faceted_ids.is_empty() || options.family_extrusions
            || options.site_lines || options.site || options.nested_parts
            || options.phase.is_some() || options.saved_mesh_fidelity.rendered_content
            || std::env::vars_os().any(|(k,_)|k.to_string_lossy().starts_with("RVT_"))
        {
            return Err(crate::Error::InvalidInput("M30 requires an ordinary complete document export, saved graphics and no ambient research switches".into()));
        }
    }
    if options.recover_quantities
        && (!options.bimcollect_takeoff
            || options.no_base_quantities
            || options.kind != ExportKind::Document)
    {
        return Err(crate::Error::InvalidInput("quantity recovery requires document export and takeoff evidence, with base quantities enabled".into()));
    }
    if !options.review_faceted_ids.is_empty() {
        let ids: BTreeSet<_> = options.review_faceted_ids.iter().copied().collect();
        let saved_release = rf.basic_file_info()?.version;
        let layout_release = rf.layout_release()?;
        let m20 = saved_release == 2024 && layout_release == 2024
            && crate::native_saved_scene::m20_review_expected_file_sha(&ids).is_some();
        let m23 = saved_release == 2024 && layout_release == 2024
            && crate::native_saved_scene::m23_review_expected_file_sha(&ids).is_some();
        if m23 && (!rf.m23_review_source_verified() || std::env::vars_os().any(|(k,_)|k.to_string_lossy().starts_with("RVT_"))) {
            return Err(crate::Error::InvalidInput(
                "M23 requires its verified pinned-byte constructor and ordinary saved graphics without ambient RVT_ switches".into()));
        }
        if ids.len() != options.review_faceted_ids.len()
            || ids.contains(&0)
            || (ids.len() > 64 && !m23)
            || options.kind != ExportKind::Document
            || matches!(
                options.saved_meshes,
                SavedMeshChoice::Off | SavedMeshChoice::DoorsAndWindows
            )
            || options.recover_quantities
            || options.family_extrusions
            || options.site_lines
            || options.nested_parts
            || (!(saved_release == 2026 && layout_release == 2026) && !m20 && !m23)
        {
            return Err(crate::Error::InvalidInput(
                "visual faceted review requires 1–64 unique positive native IDs, a 2026 document with 2026 layout or the complete measured M20 2024 pinned fixture selection (research build), and ordinary saved graphics; incompatible with recovery, family extrusions, nested parts or site lines".into()));
        }
    }
    let stops = crate::budget::Notes::open();
    let run = run_export_steps(rf, options, limits, control);
    rf.keep_budget_stops(stops.close());
    let mut run = run?;
    super::record_work_budget_stops(&mut run.diagnostics, rf.budget_stops());
    Ok(run)
}

/// [`run_export_with_limits_and_control`]'s steps.
fn run_export_steps(
    rf: &mut RevitFile,
    options: &ExportOptions,
    limits: WalkerLimits,
    control: &WalkerControl,
) -> Result<ExportRun> {
    // Timing is explicitly opt-in; std's monotonic clock is unavailable in
    // browser wasm. Avoid clock reads, allocation and stage progress changes
    // on the normal path.
    let mut tick =
        (options.profile_timings && !cfg!(target_arch = "wasm32")).then(std::time::Instant::now);
    let mut timings_ms = std::collections::BTreeMap::new();
    let mut finish_stage = |name| {
        if let Some(previous) = tick {
            let now = std::time::Instant::now();
            timings_ms.insert(name, now.duration_since(previous).as_secs_f64() * 1000.0);
            tick = Some(now);
        }
    };
    if let Some(phase) = &options.phase {
        rf.set_export_phase(phase)?;
    }
    rf.set_reinforcement_off(options.no_reinforcement);
    rf.set_quantity_recovery_enabled(options.recover_quantities);
    // #1360: the readers note the copy they take each value from only when the
    // table that lists them is asked for.
    rf.record_value_sources(options.element_provenance && options.kind != ExportKind::Placeholder);
    // #1389: the frames of a Revit 2008 to 2023 file that stop are listed only
    // for the log of decisions; their counts are kept either way.
    rf.record_frame_decisions(options.export_decisions);
    finish_stage("options_setup");
    let result = match options.kind {
        ExportKind::Document => RvtDocExporter.export_with_diagnostics_mode_limits_and_control(
            rf,
            options.mode,
            limits,
            control,
        )?,
        ExportKind::DiagnosticProxies => {
            DiagnosticRvtDocExporter.export_with_diagnostics_and_limits(rf, limits)?
        }
        ExportKind::Placeholder => PlaceholderExporter.export_with_diagnostics(rf)?,
    };
    finish_stage("decode_and_build");
    let mut model = result.model;
    if options.recover_quantities {
        model.native_wall_quantity_evidence = Some(Default::default());
    }
    let mut diagnostics = result.diagnostics;
    let mut decisions = result.decisions;
    let mut notes = Vec::new();
    // #1359: the rooms of an earlier phase, written because the last phase
    // holds none.
    if let Some(fallback) = &diagnostics.room_phase_fallback {
        notes.push(ExportNote::RoomPhaseFallback {
            phase: fallback.phase.clone(),
            rooms: fallback.rooms,
        });
    }

    finish_stage("initialize_export");
    // #1325: built from the walk the exporter just made, which the handle
    // memoised, before the steps below touch the handle again. The log of
    // decisions (#1326) reads the same table for the place of an element's
    // record, so where it is asked for without the table in the diagnostics
    // the table is built here and kept apart, then dropped.
    let mut log_provenance = None;
    if options.kind != ExportKind::Placeholder {
        if options.element_provenance {
            control.check()?;
            diagnostics.decoded.element_provenance =
                Some(super::element_provenance::build(rf, limits));
        } else if options.export_decisions {
            control.check()?;
            log_provenance = Some(super::element_provenance::build(rf, limits));
        }
    }

    finish_stage("element_provenance");
    // Collect native alternatives while the production walk is still cached.
    let mut native_2025_mitres = super::bimcollect_quantity_recovery::Native2025Mitres::new();
    let mut takeoff_evidence = if options.bimcollect_takeoff && options.kind == ExportKind::Document
    {
        let elements = crate::walker::walk_shared(
            rf,
            crate::walker::PRODUCTION_ELEMENT_MIN_SCORE,
            limits,
            control,
        )?;
        let mut evidence = super::bimcollect_takeoff::collect(&elements);
        if options.recover_quantities && model.global_ids.revit_version == Some(2025)
            && rf.layout_release().ok() == Some(2025) && rf.unread_streams().is_empty() && rf.budget_stops().is_empty()
        {
            native_2025_mitres = super::bimcollect_quantity_recovery::collect_native_2025_mitres(&elements);
        }
        if options.recover_quantities && model.global_ids.revit_version == Some(2023) {
            super::bimcollect_takeoff::collect_2023_wall_location_review(
                rf,
                &elements,
                &mut evidence,
            );
        }
        if options.recover_quantities && model.global_ids.revit_version == Some(2024) {
            super::bimcollect_covering_recovery::collect_wall_type_widths(&elements, &mut evidence);
        }
        Some(evidence)
    } else {
        None
    };

    finish_stage("collect_takeoff");
    // #1977: the groups of the multistory stairs are read here, while the
    // handle still holds the partitions' inflated copies, which the
    // saved-graphics pass below lets go: a read after it inflates the whole
    // file again for these records alone.
    #[cfg(feature = "unstable-research")]
    let m30_multistory = if options.review_multistory {
        Some(super::m30_multistory_review::read(rf, &model).map_err(|error| {
            crate::Error::InvalidInput(format!("M30 source preflight refused; no IFC written: {error:#}"))
        })?)
    } else { None };
    let multistory = if options.kind == ExportKind::Document && !options.review_multistory {
        super::multistory_stairs::read(rf, &model)
    } else {
        Ok(None)
    };

    // RE-565: a wall's layers don't go on past a floor that covers its whole end. Before the
    // saved graphics, whose pass writes a wall's quantities by the height it's drawn with.
    if super::wall_columns::end_layers_at_floors(&mut model) > 0 {
        recount_exported(&mut diagnostics, &model);
    }

    finish_stage("pre_mesh_geometry");
    let scope = match (options.kind, options.saved_meshes) {
        (ExportKind::Placeholder, _) | (_, SavedMeshChoice::Off) => None,
        (_, SavedMeshChoice::All) => Some(SavedMeshScope::All),
        (_, SavedMeshChoice::Default | SavedMeshChoice::DoorsAndWindows)
            if options.family_extrusions =>
        {
            Some(SavedMeshScope::All)
        }
        (_, SavedMeshChoice::Default) => default_scope(rf),
        (_, SavedMeshChoice::DoorsAndWindows) => {
            default_scope(rf).map(|_| SavedMeshScope::DoorsAndWindows)
        }
    };
    // The elements that draw nothing, by index, where the saved graphics are read.
    let mut draw_nothing: BTreeSet<usize> = BTreeSet::new();
    if let Some(scope) = scope {
        #[cfg(feature = "unstable-research")]
        let rendered_content = options.saved_mesh_fidelity.rendered_content;
        #[cfg(not(feature = "unstable-research"))]
        let rendered_content = false;
        match attach_for_export(
            rf,
            &mut model,
            scope,
            options.saved_mesh_limits,
            rendered_content,
            options.site_lines,
            &options.review_faceted_ids,
            control,
        ) {
            Ok(report) => {
                draw_nothing.extend(&report.draw_nothing);
                recount_exported(&mut diagnostics, &model);
                if report.candidates > 0 {
                    notes.push(ExportNote::SavedMeshes {
                        scope,
                        candidates: report.candidates,
                        replaced: report.replaced,
                        partial: report.partial,
                        triangles: report.triangles,
                    });
                }
                if report.embed_hosts > 0 {
                    notes.push(ExportNote::EmbedHostBodies {
                        hosts: report.embed_hosts,
                        raised: report.embed_raised,
                        partial: report.embed_partial,
                    });
                }
                if let Some(error) = report.embed_error {
                    notes.push(ExportNote::EmbedHostBodiesSkipped { error });
                }
            }
            Err(error) => {
                control.check()?;
                if model.global_ids.revit_version == Some(2024)
                    && (crate::native_saved_scene::m20_review_expected_file_sha(
                        &options.review_faceted_ids.iter().copied().collect()).is_some()
                    || crate::native_saved_scene::m23_review_expected_file_sha(
                        &options.review_faceted_ids.iter().copied().collect()).is_some())
                {
                    return Err(crate::Error::InvalidInput(format!(
                        "2024 selected native visual review refused; no IFC written: {error:#}"
                    )));
                }
                notes.push(ExportNote::SavedMeshesSkipped {
                    error: error.to_string(),
                });
                // #1645: the boxes the pass was to look at keep their body, and say why.
                if note_not_offered(&mut model, "pass_failed") > 0 {
                    recount_exported(&mut diagnostics, &model);
                }
            }
        }
    } else if options.kind != ExportKind::Placeholder {
        // #1645: no pass was offered, so each box says why it is one: the caller
        // turned the pass off, or the release's saved graphics are not read.
        let why = if matches!(options.saved_meshes, SavedMeshChoice::Off) {
            "saved_meshes_off"
        } else if rf.basic_file_info().is_ok() {
            "release_outside_2015_to_2027"
        } else {
            "release_not_read"
        };
        if note_not_offered(&mut model, why) > 0 {
            recount_exported(&mut diagnostics, &model);
        }
    }

    finish_stage("saved_meshes");
    // #2368: a family instance is the whole of the ones nested in it, where that's asked for.
    if options.nested_parts && options.kind != ExportKind::Placeholder {
        match super::nested_parts::attach(rf, &mut model, &mut draw_nothing) {
            Ok(report) => {
                recount_exported(&mut diagnostics, &model);
                notes.push(ExportNote::NestedParts {
                    wholes: report.wholes,
                    parts: report.parts,
                });
            }
            Err(error) => {
                control.check()?;
                notes.push(ExportNote::NestedPartsSkipped {
                    error: format!("{error:#}"),
                });
            }
        }
    }
    // RE-557: one that draws nothing is no element of Revit's export.
    let left_out = super::left_out::leave_out(&mut model, &draw_nothing);
    if !left_out.is_empty() {
        super::record_left_out(
            &mut diagnostics.skipped,
            &mut decisions,
            super::left_out::DRAWS_NOTHING_REASON,
            None,
            left_out,
            super::ClassesBy::Class,
        );
        recount_exported(&mut diagnostics, &model);
    }

    // #1635 (RE-509), RE-524: a railing or a toposolid the pass did not draw from
    // its mesh is written with no body rather than its record box.
    if withhold_railing_boxes(&mut model) + withhold_toposolid_boxes(rf, &mut model) > 0 {
        recount_exported(&mut diagnostics, &model);
    }

    // RE-565: a wall's layers don't go on past a floor that covers its whole end.
    if super::wall_columns::end_layers_at_floors(&mut model) > 0 {
        recount_exported(&mut diagnostics, &model);
    }
    // RE-522: a wall gives way to the columns joined to it. After the saved
    // meshes, which stand a wall of one layer where Revit cut it already.
    if let Some(columns) = rf.wall_columns() {
        if super::wall_columns::cut_walls_at_columns(&mut model, &columns) > 0 {
            recount_exported(&mut diagnostics, &model);
        }
    }
    // RE-558: an opening is the solid its door's or window's family cuts.
    if let Some(solids) = rf.opening_solids() {
        super::opening_solids::attach(&mut model, &solids);
    }
    // RE-521: a wall's layers don't go on past an opening that takes its end.
    if super::wall_columns::end_layers_at_openings(&mut model) > 0 {
        recount_exported(&mut diagnostics, &model);
    }

    if options.family_extrusions && options.kind != ExportKind::Placeholder {
        match super::family_extrusions::attach_with_control(rf, &mut model, control) {
            Ok(report) => {
                recount_exported(&mut diagnostics, &model);
                notes.push(ExportNote::FamilyExtrusions {
                    candidates: report.candidates,
                    replaced: report.replaced,
                    families: report.families,
                    families_rebuilt: report.families_rebuilt,
                    not_rebuilt: report.not_rebuilt,
                    unplaced: report.unplaced,
                    unchecked: report.unchecked,
                    volume_differs: report.volume_differs,
                    vertices_differ: report.vertices_differ,
                    surface_differs: report.surface_differs,
                    unwritable: report.unwritable,
                    with_arcs: report.with_arcs,
                    ambiguous: report.ambiguous,
                });
            }
            Err(error) => {
                control.check()?;
                notes.push(ExportNote::FamilyExtrusionsSkipped {
                    error: format!("{error:#}"),
                });
            }
        }
    }

    // The standalone form has validated geometry but no measured IFC product
    // category. Modes requiring mapped types must not gain a proxy here.
    if options.kind == ExportKind::Document && options.mode == ExportQualityMode::Scaffold {
        match super::family_revolutions::attach(rf, &mut model, control) {
            Ok(0) => {}
            Ok(added) => {
                recount_exported(&mut diagnostics, &model);
                diagnostics.warnings.retain(|warning| {
                    warning != "No building elements were exported; output is scaffold-only."
                });
                diagnostics.confidence = super::export_confidence_summary(
                    diagnostics.mode,
                    &diagnostics.exported,
                    diagnostics.confidence.has_project_metadata,
                    0,
                    diagnostics.warnings.len(),
                    diagnostics.confidence.unexported_element_records,
                    diagnostics.skipped.iter()
                        .filter(|item| item.reason == "native_site_surface_not_exported")
                        .map(|item| item.count).sum(),
                );
                notes.push(ExportNote::FamilyRevolutions { added });
            }
            Err(error) => {
                control.check()?;
                notes.push(ExportNote::FamilyRevolutionsSkipped {
                    error: format!("{error:#}"),
                });
            }
        }
    }

    finish_stage("post_mesh_geometry");
    let mut native_dimensions = super::bimcollect_takeoff::NativeDimensionRead {
        status: "read_failed",
        ..Default::default()
    };
    if options.revit_property_sets {
        match super::revit_property_sets::attach_counting_local_only(
            rf,
            &mut model,
            takeoff_evidence.as_ref().map(|_| &mut native_dimensions),
        ) {
            Ok((report, local_only_values)) => {
                // The sets are entities of the model: the counts follow them,
                // as after every other step that changes the model.
                recount_exported(&mut diagnostics, &model);
                diagnostics.revit_property_sets_local_only_values = Some(local_only_values);
                notes.push(ExportNote::RevitPropertySets {
                    elements: report.elements,
                    types: report.types,
                    untyped_elements: report.untyped_elements,
                    properties: report.properties,
                    left_out: report.left_out,
                });
            }
            Err(error) => {
                control.check()?;
                notes.push(ExportNote::RevitPropertySetsSkipped {
                    error: format!("{error:#}"),
                });
            }
        }
    }

    finish_stage("revit_parameter_sets");
    if options.revit_set_placement {
        match super::revit_set_placement::attach(rf, &mut model) {
            Ok(report) => {
                recount_exported(&mut diagnostics, &model);
                notes.push(ExportNote::RevitSetPlacement {
                    elements: report.elements,
                    properties: report.properties,
                    left_out: report.left_out,
                });
            }
            Err(error) => {
                control.check()?;
                notes.push(ExportNote::RevitSetPlacementSkipped {
                    error: format!("{error:#}"),
                });
            }
        }
    }

    // #2007: a container ramp's body moves to its one IfcRampFlight, after
    // every step above that sets or replaces a body.
    let flights = super::ramp_flights::attach(&mut model);
    if flights.written > 0 {
        recount_exported(&mut diagnostics, &model);
    }
    if flights.written > 0 || flights.left_out > 0 {
        notes.push(ExportNote::RampFlights {
            written: flights.written,
            left_out: flights.left_out,
        });
    }

    if options.site {
        match rf.site_location() {
            Some(site) => {
                model.site_reference = Some(super::SiteReference::new(
                    site.latitude_degrees,
                    site.longitude_degrees,
                    site.internal_x_axis_turn_degrees,
                ));
                notes.push(ExportNote::SiteWritten);
                // The offset is not written yet (#2218); say so rather than
                // let a turned, located site pass for Revit's placement.
                if site
                    .internal_origin_in_shared_feet
                    .iter()
                    .any(|v| v.abs() > 1e-6)
                {
                    notes.push(ExportNote::SiteOffsetNotWritten);
                }
            }
            None => notes.push(ExportNote::SiteNotRead),
        }
    }

    // #1977: Revit's export writes a multistory stair once per storey. The
    // groups were read above; the copies are written after the passes above, so
    // that a copy is its original as they left it, and before the base
    // quantities are left out, which reaches the copies too.
    // In the explicit review lane, preserve the original single-owner quantity
    // recovery before introducing repeated tags. The normal path still runs
    // recovery in its historic position, unchanged. The reviewed copies are
    // added before final provenance/decisions/diagnostics and takeoff reports.
    #[cfg(feature = "unstable-research")]
    let m30_recovered = if let Some(review) = m30_multistory {
        control.check()?;
        if takeoff_evidence.is_some() && !options.revit_property_sets {
            match super::bimcollect_takeoff::read_native_dimensions(rf, &model) {
                Ok(read) => native_dimensions = read,
                Err(_) => control.check()?,
            }
        }
        let recovered = if options.recover_quantities {
            takeoff_evidence.as_ref().map(|e| {
                super::bimcollect_quantity_recovery::recover(rf, &mut model, e, &native_dimensions, Vec::new(), &native_2025_mitres)
            }).unwrap_or_default()
        } else { Vec::new() };
        let (copies, products) = super::m30_multistory_review::attach(&mut model, review)
            .map_err(|error| crate::Error::InvalidInput(format!("M30 source geometry/identity review refused; no IFC written: {error:#}")))?;
        recount_exported(&mut diagnostics, &model);
        notes.push(ExportNote::M30MultistoryReview { copies, products });
        Some(recovered)
    } else { None };
    #[cfg(not(feature = "unstable-research"))]
    let m30_recovered = None;
    match multistory {
        Ok(Some(read)) => {
            let report = super::multistory_stairs::attach(&mut model, &read);
            if report.copies > 0 {
                recount_exported(&mut diagnostics, &model);
            }
            // A file whose groups need no copy and leave nothing out has
            // nothing to say, and its diagnostics stay as they were.
            if report.copies > 0 || !report.left_out.is_empty() {
                notes.push(ExportNote::MultistoryStairs {
                    groups: report.groups,
                    copies: report.copies,
                    entities: report.entities,
                    left_out: report.left_out.values().sum(),
                });
            }
        }
        Ok(None) => {}
        Err(error) => {
            control.check()?;
            notes.push(ExportNote::MultistoryStairsSkipped {
                error: format!("{error:#}"),
            });
        }
    }

    // Correct the specifically measured 2027 uncut provisional rectangle
    // quantity defect before final diagnostics. New modern slab quantities
    // remain opt-in and use the separate missing-only recovery apply path.
    let modern_slab_review = if !options.no_base_quantities
        && options.kind == ExportKind::Document
        && !options.review_multistory
        && options.review_faceted_ids.is_empty()
        && matches!(model.global_ids.revit_version, Some(2026|2027))
    {
        control.check()?;
        let result = super::m34_modern_slab_recovery::reconcile(rf, &mut model, options.recover_quantities, control);
        control.check()?;
        if result.corrected != 0 { recount_exported(&mut diagnostics, &model); }
        result
    } else { super::m34_modern_slab_recovery::Review::default() };
    let super::m34_modern_slab_recovery::Review {
        proposals: modern_slab_proposals, corrections: modern_slab_corrections, scope_refusal: modern_slab_scope_refusal, ..
    } = modern_slab_review;

    if options.no_base_quantities {
        let left_out = leave_out_base_quantities(&mut model);
        recount_exported(&mut diagnostics, &model);
        notes.push(ExportNote::BaseQuantities { left_out });
    }

    // #1360: the model is final, so the bodies the saved graphics and the
    // family extrusions replaced name their own sources.
    if let Some(table) = diagnostics.decoded.element_provenance.as_mut() {
        super::element_provenance::attach_value_sources(table, rf, &model);
    }

    // #1326: the decisions the `skipped` counts were made from, and those
    // behind the final model's box bodies and outlines.
    if options.export_decisions && options.kind != ExportKind::Placeholder {
        control.check()?;
        let mut all = decisions;
        all.extend(super::model_decisions(&model));
        let table = diagnostics
            .decoded
            .element_provenance
            .as_ref()
            .or(log_provenance.as_ref());
        let log = super::export_decisions::ExportDecisionLog::build(all, table);
        diagnostics.export_decisions = Some(log);
    }

    // #1075: the steps above may have read more streams than the export did.
    record_unread_streams(&mut diagnostics, rf.unread_streams());
    let unread = rf.unread_streams().to_vec();
    finish_stage("finalize_model");
    // A takeoff-only native evidence read is separate from the export. Its
    // resource reads must not change the already-finalized IFC diagnostics.
    if takeoff_evidence.is_some() && !options.revit_property_sets && !options.review_multistory {
        control.check()?;
        match super::bimcollect_takeoff::read_native_dimensions(rf, &model) {
            Ok(read) => native_dimensions = read,
            Err(_) => control.check()?,
        }
    }
    let recovered = if let Some(entries) = m30_recovered {
        entries
    } else if options.recover_quantities {
        control.check()?;
        let entries = takeoff_evidence
            .as_ref()
            .map(|e| {
                super::bimcollect_quantity_recovery::recover(rf, &mut model, e, &native_dimensions, modern_slab_proposals, &native_2025_mitres)
            })
            .unwrap_or_default();
        if !entries.is_empty() {
            recount_exported(&mut diagnostics, &model);
        }
        entries
    } else {
        Vec::new()
    };
    let suppressed = if options.recover_quantities && !options.no_base_quantities
        && options.kind == ExportKind::Document && !options.review_multistory
        && options.review_faceted_ids.is_empty() && model.global_ids.revit_version==Some(2024)
    {
        control.check()?;
        let result=super::m34_modern_slab_recovery::suppress_2024_unresolved_rectangles(rf,&mut model,&recovered,control);
        control.check()?;
        if !result.is_empty(){recount_exported(&mut diagnostics,&model);}
        result
    } else if options.recover_quantities && !options.no_base_quantities
        && options.kind == ExportKind::Document && !options.review_multistory
        && options.review_faceted_ids.is_empty() && model.global_ids.revit_version==Some(2026)
    {
        control.check()?;
        let mut result=super::m62_wall_opening_suppression::suppress(rf,&mut model,&recovered,control);
        result.extend(super::m64_cut_slab_suppression::suppress(rf,&mut model,&recovered,control));
        control.check()?;
        if !result.is_empty(){recount_exported(&mut diagnostics,&model);}
        result
    }else{Vec::new()};
    #[cfg(feature = "unstable-research")]
    if options.review_multistory {
        super::m30_multistory_review::verify_no_copied_qto(&model).map_err(|error| {
            crate::Error::InvalidInput(format!("M30 copied quantity refusal; no IFC written: {error:#}"))
        })?;
    }
    // Mixed-release nominal evidence is review only. Calling after the
    // recovery producer makes it impossible to promote these observations
    // into a standard quantity, even if a future producer accepts its name.
    if options.recover_quantities
        && let Some(e) = takeoff_evidence.as_mut()
    {
        control.check()?;
        super::bimcollect_takeoff::collect_mixed_2024_opening_alias_review(rf, &model, e);
        control.check()?;
    }

    let takeoff_report = takeoff_evidence.as_ref().map(|e| {
        let mut report = super::bimcollect_takeoff::report(&model, e, &native_dimensions);
        report.recovered_quantities = recovered;
        report.corrected_quantities = modern_slab_corrections;
        report.suppressed_quantities = suppressed;
        report.modern_slab_quantity_scope_refusal = modern_slab_scope_refusal;
        if options.recover_quantities {
            report.supplemental_review_quantities =
                super::bimcollect_quantity_recovery::supplemental(&model);
        }
        report
    });
    finish_stage("build_takeoff_report");
    if !options.review_faceted_ids.is_empty() {
        use super::entities::{IfcEntity, PropertyValue, SolidShape};
        let requested: BTreeSet<u64> = options.review_faceted_ids.iter().copied().collect();
        let m20 = model.global_ids.revit_version == Some(2024)
            && crate::native_saved_scene::m20_review_expected_file_sha(&requested).is_some();
        let m23 = model.global_ids.revit_version == Some(2024)
            && crate::native_saved_scene::m23_review_expected_file_sha(&requested).is_some();
        let expected_source = if m20 { crate::native_saved_scene::M20_REVIEW_BODY_SOURCE }
            else if m23 { crate::native_saved_scene::M23_REVIEW_BODY_SOURCE }
            else { "research_review_native_faceted_surface" };
        let recovered_ids: Vec<u64> = model.entities.iter().filter_map(|e| {
            let IfcEntity::BuildingElement {
                type_guid: Some(tag), solid_shape: Some(shape),
                property_set: Some(set), ifc_type, ..
            } = e else { return None };
            // M20 conservatively partitions the exact same open source facets
            // into native carrier items. Preserve this fail-closed final guard:
            // only 3/4 nonempty, finite, in-bounds tessellated leaves, with the
            // independently witnessed extra empty carrier in the marker.
            // The older M12 branch still requires one triangulated face set.
            let shape_ok = if m20 || m23 {
                if let SolidShape::Compound(items) = shape {
                    (if m23 {ifc_type=="IFCVALVE" && items.len()==8} else {matches!(items.len(), 3 | 4)})
                        && set.properties.iter().any(|p|
                            p.name == "GeometryReviewNativeCarrierCount"
                                && matches!(&p.value, PropertyValue::Integer(n)
                                    if *n == (items.len() + 1) as i64))
                        && items.iter().all(|item| matches!(item,
                            SolidShape::TriangulatedFaceSet { vertices_feet, triangles }
                            if !vertices_feet.is_empty() && !triangles.is_empty()
                                && vertices_feet.iter().flatten().all(|v| v.is_finite())
                                && triangles.iter().all(|t| [t.0,t.1,t.2].into_iter()
                                    .all(|i| (i as usize) < vertices_feet.len()))))
                } else {
                    false
                }
            } else {
                matches!(shape, SolidShape::TriangulatedFaceSet { .. })
            };
            let id = tag.parse::<u64>().ok()?;
            (shape_ok && requested.contains(&id) && set.properties.iter().any(|p|
                p.name == "BodySource" && matches!(&p.value, PropertyValue::Text(s) if s == expected_source)))
                .then_some(id)
        }).collect();
        let recovered: BTreeSet<_> = recovered_ids.iter().copied().collect();
        if (m20 || m23) && (recovered != requested || (m23 && recovered_ids.len() != requested.len())) {
            return Err(crate::Error::InvalidInput(format!(
                "{} review requires every requested source body; no IFC written; refused {:?}",
                if m23 {"M23"} else {"M20"},
                requested.difference(&recovered).collect::<Vec<_>>()
            )));
        }
        notes.push(ExportNote::FacetedSurfaceReview {
            recovered_ids: recovered.iter().copied().collect(),
            refused_ids: requested.difference(&recovered).copied().collect(),
        });
    }
    super::finalize_toposolid_coverage(&mut diagnostics);
    Ok(ExportRun {
        model,
        diagnostics,
        unread,
        notes,
        takeoff_report,
        timings_ms,
    })
}


/// The explicit research-only, all-four-artifacts entry point is deliberately
/// separate from ExportOptions/run_export. No review-bearing model escapes to
/// a generic STEP, glTF, JSON, Python, MCP or wasm front end.
#[cfg(feature = "unstable-research")]
#[doc(hidden)]
pub struct TerrainReviewArtifacts {
    pub ifc: Vec<u8>,
    pub diagnostics: Vec<u8>,
    pub takeoff: Vec<u8>,
    pub colors: Vec<u8>,
}

#[cfg(feature = "unstable-research")]
#[doc(hidden)]
pub const TERRAIN_REVIEW_MAX_SOURCE_BYTES: usize = crate::research::native_site_surface_review::MAX_FILE;

/// Produce a complete bounded STEP-only review of the two licensed, pinned
/// legacy-terrain files. Runs the ordinary pipeline *first*, with the exact
/// default geometry and all ordinary evidence. Attaches the review registry to
/// that same parsed document's model only after ordinary metrics/quantities,
/// then reconciles the dedicated ownership evidence in all three sidecars.
/// No incomplete/model-only result or generic review-bearing model is returned.
#[cfg(feature = "unstable-research")]
#[doc(hidden)]
pub fn render_pinned_terrain_review(
    bytes: Vec<u8>,
    step: &super::step_writer::StepOptions,
    control: &WalkerControl,
) -> anyhow::Result<TerrainReviewArtifacts> {
    use anyhow::{Context, ensure};
    control.check()?;
    let source_budget_notes = crate::budget::Notes::open();
    let verified = crate::research::native_site_surface_review::read_verified(
        bytes, crate::reader::OpenLimits::default(), control,
    )?;
    let source_stops = source_budget_notes.close();
    ensure!(source_stops.is_empty(), "terrain source read budget stopped");
    let (mut rf, registry) = verified.into_parts();
    let options = ExportOptions::default()
        .with_element_provenance(true)
        .with_export_decisions(true)
        .with_bimcollect_takeoff(true);
    let mut run = run_export_with_limits_and_control(
        &mut rf, &options, WalkerLimits::default(), control,
    )?;
    control.check()?;
    ensure!(!run.diagnostics.is_partial() && run.diagnostics.work_budget_stops().is_none()
        && run.unread.is_empty() && rf.unread_streams().is_empty() && rf.budget_stops().is_empty(),
        "terrain ordinary export did not read the source completely");
    ensure!(run.diagnostics.formats_latest_integrity.as_ref().is_some_and(|f|
        f.integrity_status == crate::compression::FormatsIntegrityStatus::Ok && !f.schema_scan_truncated),
        "terrain ordinary schema integrity unproven");
    ExportQualityMode::Geometry.validate(&run.diagnostics)?;
    let takeoff = run.takeoff_report.as_mut().context("terrain ordinary takeoff report absent")?;
    ensure!(takeoff.modern_slab_quantity_scope_refusal.is_none() && takeoff.terrain_review.is_none(),
        "terrain ordinary slab/quantity scope unproven");
    // No ordinary metrics, provenance or quantity pass is allowed below this
    // boundary: owner coverage is separate, not a BuildingElement denominator.
    super::terrain_review::attach(&mut run.model, registry)?;
    control.check()?;
    let attached = run.model.review_terrain.as_ref().context("terrain attachment absent")?;
    let marker = super::terrain_review_sidecars::finalize_diagnostics(&mut run.diagnostics, attached)?;
    takeoff.terrain_review = Some(marker.clone());

    let color_budget_notes = crate::budget::Notes::open();
    let colors = super::bimcollect_colors::report(&mut rf, &run.model);
    ensure!(color_budget_notes.close().is_empty() && rf.unread_streams().is_empty() && rf.budget_stops().is_empty(),
        "terrain color evidence read incomplete");
    ensure!(run.diagnostics.terrain_review.as_ref() == Some(&marker)
        && takeoff.terrain_review.as_ref() == Some(&marker)
        && colors.terrain_review.as_ref() == Some(&marker)
        && marker.review_only && !marker.production_eligible,
        "terrain review sidecar ownership evidence differs");
    control.check()?;
    drop(rf);

    // The checked writer verifies ordinary STEP fingerprint and all mesh
    // digests before output. Keep the tiny pinned review and JSON in memory;
    // caller stages/publishes all four together, IFC last.
    let mut ifc = Vec::new();
    let written = super::step_writer::write_terrain_review_to(&run.model, step, &mut ifc)?;
    ensure!(written == ifc.len() as u64 && !ifc.is_empty() && ifc.len() <= 2 * 1024 * 1024,
        "terrain IFC output budget exceeded");
    control.check()?;
    let diagnostics = serde_json::to_vec_pretty(&run.diagnostics)?;
    let takeoff = serde_json::to_vec_pretty(takeoff)?;
    let colors = serde_json::to_vec_pretty(&colors)?;
    ensure!([&diagnostics, &takeoff, &colors].iter().all(|b| !b.is_empty() && b.len() <= 4 * 1024 * 1024),
        "terrain sidecar output budget exceeded");
    control.check()?;
    Ok(TerrainReviewArtifacts { ifc, diagnostics, takeoff, colors })
}

/// The independent planar terrain review is deliberately not a variant of
/// the legacy pinned open-terrain attachment or any ordinary ExportOptions.
#[cfg(feature = "unstable-research")]
#[doc(hidden)]
pub const PLANAR_TERRAIN_REVIEW_MAX_SOURCE_BYTES: usize =
    crate::research::native_planar_terrain_review::MAX_FILE;

/// Append one marker to the already serialized ordinary JSON object. Preserve
/// every ordinary byte up to the final closing newline/brace, including the
/// exact serialization order and floating-point text.
#[cfg(feature = "unstable-research")]
fn append_planar_terrain_marker<T: serde::Serialize>(
    ordinary: &T,
    marker: &serde_json::Value,
) -> anyhow::Result<Vec<u8>> {
    use anyhow::ensure;
    use super::step_writer::{ReviewBytes, PLANAR_REVIEW_MAX_SIDECAR_BYTES};
    let mut bounded=ReviewBytes::new(PLANAR_REVIEW_MAX_SIDECAR_BYTES);
    serde_json::to_writer_pretty(&mut bounded,ordinary)?;
    let json=std::str::from_utf8(&bounded.bytes)?;
    ensure!(json.starts_with("{\n") && json.ends_with("\n}")
        && !json.contains("\"planar_terrain_review\"")
        && marker.is_object(), "planar terrain review sidecar marker ambiguous");
    // Marker is a bounded source-proof summary, never raw coordinates or
    // another artifact; cap it separately as a defense against record growth.
    let mut summary=ReviewBytes::new(1024 * 1024);
    serde_json::to_writer_pretty(&mut summary,marker)?;
    let summary=std::str::from_utf8(&summary.bytes)?;
    let mut addition=String::from(",\n  \"planar_terrain_review\": ");
    for (i,line) in summary.lines().enumerate() {
        if i>0 { addition.push_str("\n  "); }
        addition.push_str(line);
    }
    addition.push_str("\n}");
    let prefix=bounded.bytes.len()-2;
    ensure!(addition.len()<=PLANAR_REVIEW_MAX_SIDECAR_BYTES-prefix,
        "planar terrain review sidecar budget exceeded");
    bounded.bytes.truncate(prefix);
    std::io::Write::write_all(&mut bounded,addition.as_bytes())?;
    Ok(bounded.bytes)
}

/// Produce a complete, explicitly selected research-only STEP review on one
/// verified owned RVT. All ordinary artifacts are prepared first and the
/// ordinary IfcModel is never modified. The separate typed STEP writer lane
/// replaces the unique selected withheld occurrence's absent representation;
/// the original coverage/admission and takeoff evidence remain pre-review.
/// No review-bearing model is returned or made available to generic readers.
#[cfg(feature = "unstable-research")]
#[doc(hidden)]
pub fn render_planar_terrain_review(
    bytes: Vec<u8>,
    expected_sha256: &str,
    owner: u32,
    step: &super::step_writer::StepOptions,
    control: &WalkerControl,
) -> anyhow::Result<TerrainReviewArtifacts> {
    use anyhow::{Context,ensure};
    control.check()?;
    let source_notes=crate::budget::Notes::open();
    let verified=crate::research::native_planar_terrain_review::read_verified(
        bytes,expected_sha256,owner,crate::reader::OpenLimits::default(),control,
    )?;
    ensure!(source_notes.close().is_empty(),"planar terrain review source read budget stopped");
    let (mut rf,proof)=verified.into_parts();
    ensure!(proof.owner==owner && proof.source_sha256==expected_sha256,
        "planar terrain review source authority changed");
    let options=ExportOptions::default()
        .with_element_provenance(true)
        .with_export_decisions(true)
        .with_bimcollect_takeoff(true);
    let run=run_export_with_limits_and_control(
        &mut rf,&options,WalkerLimits::default(),control,
    )?;
    control.check()?;
    ensure!(!run.diagnostics.is_partial() && run.diagnostics.work_budget_stops().is_none()
        && run.unread.is_empty() && rf.unread_streams().is_empty() && rf.budget_stops().is_empty()
        && run.diagnostics.exported.toposolid_bodies_withheld>0
        && run.diagnostics.export_decisions.is_some() && run.diagnostics.terrain_review.is_none(),
        "planar terrain review ordinary source/export evidence incomplete");
    ensure!(run.diagnostics.formats_latest_integrity.as_ref().is_some_and(|f|
        f.integrity_status==crate::compression::FormatsIntegrityStatus::Ok && !f.schema_scan_truncated),
        "planar terrain review ordinary schema integrity unproven");
    ExportQualityMode::Geometry.validate(&run.diagnostics)?;
    let takeoff=run.takeoff_report.as_ref().context("planar terrain review ordinary takeoff absent")?;
    ensure!(takeoff.modern_slab_quantity_scope_refusal.is_none() && takeoff.terrain_review.is_none(),
        "planar terrain review ordinary quantity scope unproven");
    let color_notes=crate::budget::Notes::open();
    let colors=super::bimcollect_colors::report(&mut rf,&run.model);
    ensure!(color_notes.close().is_empty() && rf.unread_streams().is_empty()
        && rf.budget_stops().is_empty() && colors.terrain_review.is_none(),
        "planar terrain review ordinary color evidence read incomplete");
    control.check()?;
    drop(rf);
    // No mutable access to ordinary model, diagnostics or takeoff below this
    // boundary. Review geometry and metadata are appended by private writers.
    let reviewed=super::step_writer::render_planar_review_step(
        &run.model,proof.owner,&proof.source_guid,proof.release,&proof.vertices_feet,
        &proof.triangles,step,control,
    )?;
    control.check()?;
    let marker=serde_json::json!({
        "schema_version":1,
        "review_only":true,
        "production_eligible":false,
        "authority_kind":"native_reciprocal_sketch_three_plane_history_v1",
        "ordinary_evidence_scope":"pre_review_ordinary_export",
        "owner":proof.owner,
        "source_guid":proof.source_guid,
        "source_sha256":proof.source_sha256,
        "registry_sha256":proof.registry_sha256,
        "release":proof.release,
        "phase":proof.phase,
        "record_witnesses":proof.record_witnesses,
        "face_count":proof.face_count,
        "edge_count":proof.edge_count,
        "corrected_corner_count":proof.corrected_corner_count,
        "vertex_count":proof.vertices_feet.len(),
        "triangle_count":proof.triangles.len(),
        "ordinary_step_sha256":reviewed.ordinary_step_sha256,
        "local_mesh_sha256":reviewed.local_mesh_sha256,
        "localization_origin_micrometers":reviewed.localization_origin_micrometers,
    });
    let diagnostics=append_planar_terrain_marker(&run.diagnostics,&marker)?;
    control.check()?;
    let takeoff=append_planar_terrain_marker(takeoff,&marker)?;
    control.check()?;
    let colors=append_planar_terrain_marker(&colors,&marker)?;
    control.check()?;
    Ok(TerrainReviewArtifacts{ifc:reviewed.ifc,diagnostics,takeoff,colors})
}

#[cfg(all(test,feature = "unstable-research"))]
mod planar_terrain_review_writer_tests {
    use super::*;
    #[test]
    fn planar_marker_preserves_ordinary_bytes_and_refuses_collision() {
        #[derive(serde::Serialize)]
        struct Ordinary { text:String, actual:f64, other:Vec<u32> }
        let ordinary=Ordinary{text:"escaped \"quote\" and , #".into(),actual:0.000001,other:vec![2,3]};
        let baseline=serde_json::to_vec_pretty(&ordinary).unwrap();
        let marker=serde_json::json!({"review_only":true,"production_eligible":false});
        let result=append_planar_terrain_marker(&ordinary,&marker).unwrap();
        assert_eq!(&result[..baseline.len()-2],&baseline[..baseline.len()-2]);
        let mut parsed:serde_json::Value=serde_json::from_slice(&result).unwrap();
        assert_eq!(parsed.as_object_mut().unwrap().remove("planar_terrain_review"),Some(marker.clone()));
        assert_eq!(parsed,serde_json::from_slice::<serde_json::Value>(&baseline).unwrap());
        assert!(append_planar_terrain_marker(&serde_json::json!({"planar_terrain_review":null}),&marker).is_err());
        assert!(append_planar_terrain_marker(&serde_json::json!([1]),&marker).is_err());
    }
}
