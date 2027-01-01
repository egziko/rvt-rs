//! `rvt-ifc` — convert a Revit file to IFC4.
//!
//! Writes the project, its storeys and the elements rvt-rs decodes as typed
//! IFC4 entities, each with its body where the geometry is recovered and its
//! bounding box where it is not (`docs/support-matrix.json` rates each
//! category). The same input gives the same bytes, apart from the time in
//! the header and the owner history, which `SOURCE_DATE_EPOCH` fixes.

#[path = "../allocator.rs"]
mod allocator;
#[path = "rvt_ifc/output.rs"]
mod output;
use output::{ArtifactBatch, ArtifactPaths};

use clap::{Parser, ValueEnum};
use rvt::{
    RevitFile,
    ifc::{
        ExportDiagnostics, ExportKind, ExportOptions, ExportQualityMode, SavedMeshChoice,
        run_export_with_limits,
        saved_meshes::SavedMeshLimits,
        step_writer::{StepOptions, write_step_to, write_step_to_with_space_materials},
    },
    walker::WalkerLimits,
};
use std::{io::Write, num::NonZeroUsize, path::PathBuf};

#[derive(Debug, Clone, Copy, ValueEnum)]
#[value(rename_all = "kebab-case")]
enum CliExportQualityMode {
    Scaffold,
    TypedNoGeometry,
    Geometry,
    Strict,
}

impl From<CliExportQualityMode> for ExportQualityMode {
    fn from(value: CliExportQualityMode) -> Self {
        match value {
            CliExportQualityMode::Scaffold => Self::Scaffold,
            CliExportQualityMode::TypedNoGeometry => Self::TypedNoGeometry,
            CliExportQualityMode::Geometry => Self::Geometry,
            CliExportQualityMode::Strict => Self::Strict,
        }
    }
}

#[derive(Parser)]
#[command(
    version,
    about = "Convert a Revit file to IFC4",
    after_help = "Examples:\n  \
        rvt-ifc model.rvt                     writes model.ifc next to the input\n  \
        rvt-ifc model.rvt -o out.ifc --diagnostics out.diagnostics.json\n  \
        rvt-ifc model.rvt -o out.ifc --color-report out.colors.json   native material and element color evidence\n  \
        rvt-ifc model.rvt --diagnostics out.diagnostics.json --anonymize   to post publicly\n  \
        rvt-ifc model.rvt --diagnostics out.diagnostics.json --element-provenance   list where each element was read from\n  \
        rvt-ifc model.rvt --diagnostics out.diagnostics.json --export-decisions   list why each element was left out\n  \
        rvt-ifc model.rvt --mode geometry\n  \
        rvt-ifc model.rvt --phase \"Working Drawings\"   export that phase exactly, not the last\n\n\
        SOURCE_DATE_EPOCH (Unix seconds) sets the time the IFC header and owner\n\
        history record, so two exports of the same file are the same bytes.\n\n\
        Exit status 3: part of the file was not read, over a resource limit or\n\
        because the file is cut short, so no IFC was written (the diagnostics\n\
        sidecar, if asked for, lists the streams). Re-run with --large-model for\n\
        the first, or --allow-partial to write it anyway.\n\
        A reader that stopped at its work budget is a warning: the IFC is written."
)]
struct Args {
    /// Path to a `.rvt` / `.rfa` / `.rte` / `.rft` file.
    input: PathBuf,
    /// Output path. If omitted, writes `<input>.ifc` next to the input.
    #[arg(short, long)]
    output: Option<PathBuf>,
    /// Print one JSON line of stage timings to stderr (no model data).
    #[arg(long)]
    profile_timings: bool,
    /// Use the placeholder exporter (empty project body) instead of the
    /// document exporter. Mostly useful for testing the STEP writer.
    /// Kept as `--null` for backward compatibility with earlier versions.
    #[arg(long, alias = "null", conflicts_with = "diagnostic_proxies")]
    placeholder: bool,
    /// Require a minimum export quality before writing IFC.
    ///
    /// `scaffold` preserves historical behavior and accepts a valid IFC4
    /// framework even when real elements are missing. `typed-no-geometry`
    /// requires validated typed IFC elements. `geometry` requires at least
    /// one exported element with geometry. `strict` also requires recovered
    /// project metadata, units, levels, and zero export warnings.
    #[arg(long, value_enum, default_value = "scaffold")]
    mode: CliExportQualityMode,
    /// Include low-confidence schema-scan candidates as
    /// IFCBUILDINGELEMENTPROXY entities with diagnostic provenance.
    ///
    /// Default export suppresses these candidates because they are not
    /// validated typed model elements.
    #[arg(long, conflicts_with = "placeholder")]
    diagnostic_proxies: bool,
    /// Draw every element whose body would be its record's bounding box
    /// (furniture, fixtures, equipment and the rest) from the mesh Revit
    /// saved for display (#255). This is the default on every release whose
    /// saved graphics are read, Revit 2015 to 2027 (#1158); until 0.30.0 a
    /// Revit 2015 to 2022 file needed the switch. The walls that embed a
    /// curtain wall are drawn so on Revit 2024 to 2027 where Revit raised
    /// their base (RE-340).
    #[arg(long, conflicts_with_all = ["placeholder", "no_saved_meshes"])]
    saved_meshes: bool,
    /// Limit the field values read from one Saved graphics graph.
    /// Graphs beyond the limit keep their usual fallback. The default is
    /// 8,000,000, and 1,000,000 in a 32-bit build. The selected Saved scope
    /// and other reading limits apply.
    #[arg(long, conflicts_with_all = ["placeholder", "no_saved_meshes"])]
    saved_mesh_graph_values: Option<NonZeroUsize>,
    /// Keep every element as its record's bounding box, and the walls that
    /// embed a curtain wall as their record's body, instead of the mesh Revit
    /// saved for them. Reading every box's saved graphics takes 1.04 to 1.92 times
    /// the time and 1.04 to 1.69 times the peak memory of 0.17.0 on Autodesk's
    /// samples of Revit 2023 to 2027 (#1191, #1694).
    #[arg(long, conflicts_with = "placeholder")]
    no_saved_meshes: bool,
    /// Draw a family instance from its family's own extrusions (the sketch
    /// lines they were drawn from, swept between their offsets) instead of
    /// its saved mesh, where they reproduce the mesh; every other instance
    /// keeps it (#156). An arc in a profile is written as the arc, whatever
    /// its radius, in the form Revit 24.0.5's IFC4 export gives it (#1366).
    /// Off by default. Implies `--saved-meshes`.
    /// Each instance is checked against its own mesh. Revit 2024 to 2027 files
    /// (measured on 2024 and 2025). Slower on large files.
    #[arg(long, conflicts_with_all = ["placeholder", "no_saved_meshes"])]
    family_extrusions: bool,
    /// Also write Revit's own property sets, as Revit's exporter does with
    /// "Export Revit property sets": each element's named parameters in one
    /// set per parameter group, and its type's on its type object (RE-210).
    /// Revit 2023 to 2027 files. Slower on large files.
    #[arg(long, conflicts_with = "placeholder")]
    revit_property_sets: bool,
    /// Also write properties where Revit's own exporter writes them and
    /// IFC4's definitions do not: a standard set whose entity's name begins
    /// with the element's (`Pset_StairFlightCommon` on a stair,
    /// `Pset_SpaceHeaterTypeCommon` on a space), its `Reference` only, and a
    /// text parameter named `<set>.<property>` for a property the set's IFC4
    /// definition lacks (`Pset_SpaceCommon.FloorCovering`) (RE-235). By
    /// default every property is in the set buildingSMART's IFC4 definitions
    /// put it in. It also keeps the material Revit's export associates with
    /// an `IfcSpace`, which IFC4's `IfcRelAssociatesMaterial.AllowedElements`
    /// does not allow: with it the output breaks that rule, as Revit's own
    /// export does (#1430).
    #[arg(long, conflicts_with = "placeholder")]
    revit_set_placement: bool,
    /// Write the project's site latitude and longitude as `IfcSite`'s
    /// `RefLatitude` and `RefLongitude`, and turn the site's placement, both
    /// as Revit's export does, so a turned project faces the right way on a
    /// map (RE-505). The placement stays at the internal origin.
    /// Off by default: a real project's site gives its building's address
    /// away, so an IFC shared without it says nothing of where the building
    /// is. Read from Revit 2023 saves on; a family or an earlier release
    /// writes none and the run says so.
    #[arg(long, conflicts_with = "placeholder")]
    site: bool,
    /// Write each site family's model lines as an IFC `FootPrint`
    /// representation beside its body (`IfcIndexedPolyCurve` lines and arcs
    /// in an `IfcGeometricSet` per colour), as Revit's own export does where
    /// its "Export 2D plan view elements" is on. Off by default, as there,
    /// and implies `--saved-meshes` (#2424).
    #[arg(long, conflicts_with_all = ["placeholder", "no_saved_meshes"])]
    site_lines: bool,
    /// Relate each family instance to the shared families nested in it, as an
    /// `IfcRelAggregates` from the outer instance to its parts, so that a
    /// viewer can select a chandelier with its lamps or a steel node with its
    /// plates and bolts. An outer instance that draws nothing itself is then
    /// kept, without a body. Off by default: Revit's own export writes them
    /// unrelated, and leaves the empty ones out (#2368).
    #[arg(long, conflicts_with = "placeholder")]
    nested_parts: bool,
    /// Leave out the base quantities (the `Qto_` sets: lengths, areas and
    /// widths), as Revit's exporter does when its export setup's "Export
    /// base quantities" is off. Revit's built-in IFC4 setups turn it on, and
    /// so does rvt-ifc by default (RE-242).
    #[arg(long)]
    no_base_quantities: bool,
    /// Write a BIMCollect estimating evidence JSON sidecar; preserves IFC Qto.
    #[arg(long, value_name = "PATH", conflicts_with_all = ["placeholder", "diagnostic_proxies", "no_base_quantities", "anonymize"])]
    takeoff_report: Option<PathBuf>,
    /// Fill only measured missing quantities, with provenance in the takeoff report.
    #[arg(long, requires = "takeoff_report", conflicts_with_all = ["placeholder", "diagnostic_proxies", "no_base_quantities", "anonymize"])]
    recover_quantities: bool,
    /// Explicit native ElementId for an opt-in visual review surface.
    /// Repeat for up to 64 IDs. The 2026 lane accepts only pure authored
    /// facets; a research build also accepts the complete measured M20 public
    /// 2024 fixture selection and the exact 71-root M23 public HVAC selection.
    /// Surfaces are not asserted closed or quantity verified.
    #[arg(long = "review-faceted-id", value_name = "ELEMENT_ID",
          conflicts_with_all = ["placeholder", "diagnostic_proxies", "no_saved_meshes",
            "anonymize", "family_extrusions", "site_lines", "nested_parts", "recover_quantities"])]
    review_faceted_ids: Vec<u64>,
    /// Review direct native multistory stairs of the measured Revit 2024 straight-stair profile.
    /// Requires unstable-research; no standard IFC quantities are added for copies.
    #[arg(long, conflicts_with_all = ["placeholder", "diagnostic_proxies", "no_saved_meshes", "anonymize", "family_extrusions", "site_lines", "nested_parts", "review_faceted_ids"])]
    review_multistory: bool,
    /// Exact pinned Revit 2024/2026 native legacy-terrain review (open surfaces,
    /// no new quantities/materials, never production eligible). Requires an
    /// unstable-research build, fresh IFC and all three ownership sidecars.
    #[arg(long, requires_all = ["output", "diagnostics", "element_provenance", "export_decisions", "takeoff_report", "color_report"],
        conflicts_with_all = ["placeholder", "diagnostic_proxies", "saved_meshes", "no_saved_meshes",
            "saved_mesh_graph_values", "family_extrusions", "review_faceted_ids", "review_multistory",
            "revit_property_sets", "revit_set_placement", "site", "site_lines", "nested_parts",
            "no_base_quantities", "recover_quantities", "no_reinforcement", "phase", "anonymize",
            "observation", "artifact_id", "allow_partial", "large_model", "profile_timings",
            "max_walker_scan_bytes", "max_walker_candidates", "max_walker_trial_offsets",
            "max_walker_record_decode_bytes", "max_walker_container_records", "max_stream_bytes", "max_inflate_bytes"])]
    review_terrain: bool,
    /// Explicitly selected native modern Toposolid ElementId for a bounded
    /// source-authority planar terrain review. Requires unstable-research,
    /// an exact caller-supplied source digest, and four fresh output files.
    /// This never qualifies production geometry or adds standard quantities.
    #[arg(long, value_name = "ELEMENT_ID", value_parser = parse_planar_owner,
        requires_all = ["review_source_sha256", "output", "diagnostics", "element_provenance", "export_decisions", "takeoff_report", "color_report"],
        conflicts_with_all = ["placeholder", "diagnostic_proxies", "saved_meshes", "no_saved_meshes",
            "saved_mesh_graph_values", "family_extrusions", "review_faceted_ids", "review_multistory", "review_terrain",
            "revit_property_sets", "revit_set_placement", "site", "site_lines", "nested_parts",
            "no_base_quantities", "recover_quantities", "no_reinforcement", "phase", "anonymize",
            "observation", "artifact_id", "allow_partial", "large_model", "profile_timings",
            "max_walker_scan_bytes", "max_walker_candidates", "max_walker_trial_offsets",
            "max_walker_record_decode_bytes", "max_walker_container_records", "max_stream_bytes", "max_inflate_bytes"])]
    review_planar_terrain: Option<u32>,
    /// SHA-256 of the exact source bytes selected for --review-planar-terrain
    /// (64 lowercase hexadecimal characters). Binds the input, not its
    /// geometry qualification; the independent native proof is still required.
    #[arg(long, value_name = "SHA256", value_parser = parse_planar_source_sha, requires = "review_planar_terrain")]
    review_source_sha256: Option<String>,
    /// Write a BIMCollect native material/element color evidence JSON sidecar.
    /// Includes project material names and IDs; not anonymized. Does not
    /// alter IFC geometry, quantities, or material associations.
    #[arg(long, value_name = "PATH", conflicts_with_all = ["placeholder", "diagnostic_proxies", "anonymize"])]
    color_report: Option<PathBuf>,
    /// Leave out the reinforcing bars and the groups that hold them. A structural model can
    /// have more bars than everything else together, so without them the file is a good deal
    /// smaller, for a check that needs none. How many elements were left out is in the
    /// summary and in the diagnostics (#1829).
    #[arg(long)]
    no_reinforcement: bool,
    /// Write a JSON diagnostics sidecar for bug reports and support.
    ///
    /// The sidecar includes input metadata, decoded/exported element counts,
    /// skipped low-confidence candidates, unsupported features, warnings, and
    /// an export confidence summary.
    #[arg(long, value_name = "PATH")]
    diagnostics: Option<PathBuf>,
    /// Replace every name the diagnostics sidecar takes from the project
    /// with a placeholder: the file and project names, levels, materials,
    /// sample element names and the phase a left-out room sits in, in the
    /// list of decisions too. Counts and ElementIds stay, so the sidecar can
    /// be posted publicly.
    #[arg(long, requires = "diagnostics")]
    anonymize: bool,
    /// Also list, in the diagnostics sidecar, where each decoded element was
    /// read from (#1325): the kind of record, its stream and byte offset in
    /// the inflated stream (what rvt-dump writes as Partitions_NN.decomp),
    /// where its ElementId is stored, its class and its native record. Off by
    /// default: on a large model the list is hundreds of times the rest of
    /// the sidecar (docs/export-diagnostics.md, "Provenance table size", gives
    /// the measured sizes). Never written into the IFC.
    #[arg(long, requires = "diagnostics", conflicts_with = "placeholder")]
    element_provenance: bool,
    /// Also list, in the diagnostics sidecar, each fail-closed decision per
    /// element (#1326): why an element was left out, a body is only its
    /// record's box, an opening was not cut or an outline was not read, as
    /// its ElementId, a stage and a reason code, with the stream and byte
    /// offset its record was read from where known. The `skipped` counts are
    /// made from the same decisions. Bounded at 5,000 entries a reason, with
    /// the rest counted as dropped. Off by default. Never written into the IFC.
    #[arg(long, requires = "diagnostics", conflicts_with = "placeholder")]
    export_decisions: bool,
    /// Witness mode: write an OctetProof observation of this input.
    ///
    /// The observation (docs/octetproof-spec.md §6.2) records the
    /// SHA-256 of the input bytes, the exported entity counts by IFC type,
    /// the `IfcRelFillsElement` host/filling `Tag` pairs, the
    /// `IfcBuildingStorey` name/elevation set, and a canonical hash of
    /// that payload so an independent replay can prove this witness saw
    /// the same thing. Compared against other witnesses by
    /// tools/ci/witness-verdict.py.
    #[arg(long, value_name = "PATH")]
    observation: Option<PathBuf>,
    /// Golden-artifact id to stamp into the observation (registry id).
    #[arg(long, value_name = "ID", requires = "observation")]
    artifact_id: Option<String>,
    /// Maximum decompressed Global/Latest bytes scanned by the walker.
    #[arg(long)]
    max_walker_scan_bytes: Option<usize>,
    /// Maximum schema-scan candidates retained by the walker.
    #[arg(long)]
    max_walker_candidates: Option<usize>,
    /// Maximum trial decodes attempted by the walker.
    #[arg(long)]
    max_walker_trial_offsets: Option<usize>,
    /// Maximum bytes inspected while decoding one walker candidate.
    #[arg(long)]
    max_walker_record_decode_bytes: Option<usize>,
    /// Maximum records accepted in walker reference containers.
    #[arg(long)]
    max_walker_container_records: Option<usize>,
    /// Maximum bytes of one stream read from the file (default 256 MiB). A
    /// larger stream is not read, and nothing is written unless
    /// `--allow-partial` (#1075).
    #[arg(long, value_name = "BYTES")]
    max_stream_bytes: Option<u64>,
    /// Maximum inflated bytes of one compressed member (default 256 MiB). The
    /// members of one stream may inflate to this or, whichever is larger,
    /// 16 times their stored size, at least 1 GiB and at most 4 GiB (1 GiB
    /// on a 32-bit build).
    #[arg(long, value_name = "BYTES")]
    max_inflate_bytes: Option<usize>,
    /// Export this phase, by its name (exactly) or its ElementId, instead of
    /// the project's last. A name is matched first and an ElementId only
    /// when no phase has that name, so a name made of digits wins. Revit's
    /// export shows one phase: an element that does not exist in it, and a
    /// room whose own phase is not it, are left out. A phase named is exact,
    /// the last included: without --phase, a project whose last phase holds
    /// no room writes the rooms of the latest phase that holds any, and
    /// says so (#1359), where `--phase` with the last phase writes none. An
    /// unknown phase is an error that lists the file's phases (RE-326).
    #[arg(long, value_name = "NAME|ID", conflicts_with = "placeholder")]
    phase: Option<String>,
    /// Raise the stream, inflate and walker-scan limits for large models:
    /// streams up to 2 GiB, 8 GiB inflated. A model whose largest partition
    /// is 1 GiB stored needs several GB of memory.
    #[arg(long)]
    large_model: bool,
    /// Write the IFC even when a resource limit kept part of the file from
    /// being read. The diagnostics list the streams that were not read.
    #[arg(long)]
    allow_partial: bool,
}

fn parse_planar_owner(value: &str) -> Result<u32, String> {
    if value.is_empty() || !value.bytes().all(|byte| byte.is_ascii_digit()) {
        return Err("planar terrain owner must be a positive decimal u32 ElementId".into());
    }
    match value.parse::<u32>() {
        Ok(owner) if owner > 0 => Ok(owner),
        _ => Err("planar terrain owner must be a positive decimal u32 ElementId".into()),
    }
}

fn parse_planar_source_sha(value: &str) -> Result<String, String> {
    if value.len() == 64 && value.bytes().all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f')) {
        Ok(value.to_owned())
    } else {
        Err("review source SHA-256 must contain exactly 64 lowercase hexadecimal characters".into())
    }
}

/// A resource limit kept part of the input from being read, and
/// `--allow-partial` was not given (#1075): exit status 3.
#[derive(Debug)]
struct PartialRead;

impl std::fmt::Display for PartialRead {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("no IFC written: part of the input was not read (see above)")
    }
}

impl std::error::Error for PartialRead {}

fn main() -> std::process::ExitCode {
    rvt::cli::exit_quietly_on_broken_pipe();
    match run(Args::parse()) {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(e) => {
            let _ = writeln!(std::io::stderr().lock(), "error: {e}");
            if e.downcast_ref::<PartialRead>().is_some() {
                std::process::ExitCode::from(3)
            } else {
                std::process::ExitCode::from(1)
            }
        }
    }
}

fn run(args: Args) -> anyhow::Result<()> {
    if args.review_planar_terrain.is_some() || args.review_source_sha256.is_some() {
        #[cfg(not(feature = "unstable-research"))]
        anyhow::bail!("--review-planar-terrain requires an unstable-research build");
        #[cfg(feature = "unstable-research")]
        anyhow::ensure!(args.review_planar_terrain.is_some() && args.review_source_sha256.is_some()
            && matches!(args.mode, CliExportQualityMode::Scaffold),
            "--review-planar-terrain requires a selected owner, exact source digest, and the default scaffold content mode");
    }
    if args.review_terrain {
        #[cfg(not(feature = "unstable-research"))]
        anyhow::bail!("--review-terrain requires an unstable-research build");
        #[cfg(feature = "unstable-research")]
        anyhow::ensure!(matches!(args.mode, CliExportQualityMode::Scaffold),
            "--review-terrain requires the default scaffold content mode; ordinary geometry is independently validated");
    }
    let timestamp = source_date_epoch()?;
    if !args.review_terrain && args.review_planar_terrain.is_none() {
        // A missing input's default output has the same missing parent.
        // Name the source before ArtifactPaths canonicalizes that parent;
        // keep the reader's I/O error format and follow ordinary input
        // symlinks as the reader does. The full read remains after the
        // output alias/scratch preflight and still checks the source itself.
        std::fs::metadata(&args.input).map_err(|e| {
            rvt::Error::Io(std::io::Error::new(
                e.kind(),
                format!("{}: {e}", args.input.display()),
            ))
        })?;
    }
    let out_path = args.output.clone().unwrap_or_else(|| {
        let mut p = args.input.clone();
        p.set_extension("ifc");
        p
    });
    // Before the export, which can take minutes: the IFC would replace the file
    // it was read from.
    if rvt::cli::same_file(&out_path, &args.input) {
        anyhow::bail!(
            "refusing to overwrite the input {}; pass -o <path>",
            args.input.display()
        );
    }
    let ifc_path = ArtifactPaths::new(&out_path)?;
    let diagnostics_path = args.diagnostics.as_deref().map(ArtifactPaths::new).transpose()?;
    let takeoff_path = args.takeoff_report.as_deref().map(ArtifactPaths::new).transpose()?;
    let color_path = args.color_report.as_deref().map(ArtifactPaths::new).transpose()?;
    let observation_path = args.observation.as_deref().map(ArtifactPaths::new).transpose()?;
    let paths = [Some(&ifc_path), diagnostics_path.as_ref(), takeoff_path.as_ref(), color_path.as_ref(), observation_path.as_ref()];
    output::check_paths(&args.input, &paths.into_iter().flatten().collect::<Vec<_>>())?;
    #[cfg(feature = "unstable-research")]
    if let Some(owner) = args.review_planar_terrain {
        // No generic writer or ordinary refusal-diagnostics path can follow
        // this opt-in route. The caller-supplied digest is verified against
        // the very owned bytes the native proof reads.
        let control = rvt::control::WalkerControl::default();
        return run_planar_terrain_review(&args, owner, timestamp, &ifc_path,
            diagnostics_path.as_ref(), takeoff_path.as_ref(), color_path.as_ref(), &control);
    }
    #[cfg(feature = "unstable-research")]
    if args.review_terrain {
        // No ordinary run, refusal-diagnostics-only path, or generic writer
        // can follow this explicit review route.
        return run_terrain_review(&args, timestamp, &ifc_path, diagnostics_path.as_ref(), takeoff_path.as_ref(), color_path.as_ref());
    }
    let profile_start = args.profile_timings.then(std::time::Instant::now);
    let mut rf = RevitFile::open_with_limits(
        &args.input,
        rvt::cli::open_limits(
            args.max_stream_bytes,
            args.max_inflate_bytes,
            args.large_model,
        ),
    )?;
    #[cfg(feature = "unstable-research")]
    if !args.review_faceted_ids.is_empty() && rf.basic_file_info()?.version == 2024 {
        use sha2::{Digest, Sha256};
        use std::io::Read;
        let ids = args.review_faceted_ids.iter().copied().collect::<std::collections::BTreeSet<_>>();
        anyhow::ensure!(ids.len()==args.review_faceted_ids.len(), "M20 repeated selected root");
        let m23 = rvt::research::native_saved_scene::m23_review_expected_file_sha(&ids);
        let expected = rvt::research::native_saved_scene::m20_review_expected_file_sha(&ids)
            .or(m23).ok_or_else(|| anyhow::anyhow!("M20 requires the exact complete selected public root set"))?;
        let limits = rvt::cli::open_limits(args.max_stream_bytes,args.max_inflate_bytes,args.large_model);
        // Reopen from the very buffer whose hash has been checked, so a
        // concurrent file edit cannot substitute different source bytes.
        // No hashing or extra file read on ordinary exports.
        let mut file = std::fs::File::open(&args.input)?.take(limits.max_file_bytes.saturating_add(1));
        let mut bytes = Vec::new();
        file.read_to_end(&mut bytes)?;
        anyhow::ensure!((bytes.len() as u64)<=limits.max_file_bytes,"M20 source file budget exceeded");
        let actual: String = Sha256::digest(&bytes).iter().map(|b|format!("{b:02x}")).collect();
        anyhow::ensure!(actual==expected,
            "M20 requires the exact pinned public source file hash");
        rf = if m23.is_some() {
            RevitFile::open_m23_review_bytes_with_limits(bytes, limits)?
        } else {
            RevitFile::open_bytes_with_limits(bytes, limits)?
        };
    }
    let open_ms = profile_start.map(|t| t.elapsed().as_secs_f64() * 1000.0);
    let export_start = args.profile_timings.then(std::time::Instant::now);
    let quality_mode = ExportQualityMode::from(args.mode);
    let run = run_export_with_limits(
        &mut rf,
        &export_options(&args),
        walker_limits_from_args(&args),
    )?;
    let export_ms = export_start.map(|t| t.elapsed().as_secs_f64() * 1000.0);
    let mut profile = run.timings_ms;
    let model = run.model;
    let diagnostics = run.diagnostics;
    let takeoff = run.takeoff_report;
    for note in &run.notes {
        // The room fallback names a phase, the project's own text.
        if args.anonymize {
            let _ = writeln!(std::io::stderr().lock(), "rvt-ifc: {}", note.anonymized());
        } else {
            let _ = writeln!(std::io::stderr().lock(), "rvt-ifc: {note}");
        }
    }

    // A reader that stopped at its work budget leaves out what it would have
    // read, and the export is still written, with this warning (Griffin,
    // 2026-11-12, "Write it, with a warning").
    if let Some(stops) = diagnostics.work_budget_stops() {
        let _ = writeln!(std::io::stderr().lock(), 
            "rvt-ifc: warning: {} reader(s) stopped at a work budget, so the export leaves out what they would have read:",
            stops.len()
        );
        for line in rvt::cli::work_budget_report(stops) {
            let _ = writeln!(std::io::stderr().lock(), "{line}");
        }
    }
    if diagnostics.is_partial() {
        if !run.unread.is_empty() {
            let _ = writeln!(std::io::stderr().lock(), 
                "rvt-ifc: {} stream(s) not read whole, so the export is missing what they hold:",
                run.unread.len()
            );
            for line in rvt::cli::unread_stream_report(&run.unread) {
                let _ = writeln!(std::io::stderr().lock(), "{line}");
            }
        }
        if !args.allow_partial {
            if let Some(path) = &diagnostics_path {
                write_refusal_diagnostics(path, &diagnostics, args.anonymize)?;
            }
            return Err(PartialRead.into());
        }
        let _ = writeln!(std::io::stderr().lock(), "rvt-ifc: writing the incomplete export (--allow-partial)");
    }

    if let Err(err) = quality_mode.validate(&diagnostics) {
        if let Some(path) = &diagnostics_path {
            write_refusal_diagnostics(path, &diagnostics, args.anonymize)?;
        }
        anyhow::bail!("{err}");
    }

    warn_about_export_quality(&diagnostics);

    // Only the opt-in sidecar consults native material/color evidence. Do so
    // after the normal quality gate and before releasing the reader's caches.
    let color_report = args.color_report.as_ref().map(|_| {
        let start = args.profile_timings.then(std::time::Instant::now);
        let report = rvt::ifc::bimcollect_colors::report(&mut rf, &model);
        if let Some(start) = start {
            profile.insert("color_report", start.elapsed().as_secs_f64() * 1000.0);
        }
        report
    });

    let writer_start = args.profile_timings.then(std::time::Instant::now);
    let options = StepOptions { timestamp };
    // The witness observation reads the text back; otherwise it is written as
    // it is built, after the file handle and the partitions it holds inflated
    // are released (#1075).
    let mut observed_step = None;
    let mut batch = ArtifactBatch::default();
    drop(rf);
    let written = if args.observation.is_some() {
        // The observation consumes exact STEP bytes; keep the existing path.
        let mut bytes = Vec::new();
        if args.revit_set_placement {
            write_step_to_with_space_materials(&model, &options, &mut bytes)?;
        } else {
            write_step_to(&model, &options, &mut bytes)?;
        }
        let step = String::from_utf8(bytes)?;
        batch.stage_bytes(&ifc_path, step.as_bytes())?;
        let written = step.len() as u64;
        observed_step = Some(step);
        written
    } else {
        // Stream to a file created exclusively, not a preexisting .partial.
        batch.stage(&ifc_path, |file| {
            let written = if args.revit_set_placement {
                write_step_to_with_space_materials(&model, &options, file)?
            } else {
                write_step_to(&model, &options, file)?
            };
            Ok(written)
        })?
    };
    let writer_ms = writer_start.map(|t| t.elapsed().as_secs_f64() * 1000.0);
    let sidecars_start = args.profile_timings.then(std::time::Instant::now);
    // Serialize and stage every requested output before publishing any of
    // them. IFC is the final commit marker, not the first output installed.
    let mut sidecars = Vec::new();
    if let Some(path) = &diagnostics_path {
        let json = diagnostics_bytes(&diagnostics, args.anonymize)?;
        batch.stage_bytes(path, &json)?;
        sidecars.push(("diagnostics", json.len(), &path.final_path));
    }
    if let (Some(path), Some(report)) = (&takeoff_path, &takeoff) {
        let json = serde_json::to_vec_pretty(report)?;
        batch.stage_bytes(path, &json)?;
        sidecars.push(("takeoff evidence", json.len(), &path.final_path));
    }
    if let (Some(path), Some(report)) = (&color_path, &color_report) {
        let json = serde_json::to_vec_pretty(report)?;
        batch.stage_bytes(path, &json)?;
        sidecars.push(("color evidence", json.len(), &path.final_path));
    }
    if let (Some(path), Some(step)) = (&observation_path, &observed_step) {
        let json = observation_bytes(&args.input, args.artifact_id.as_deref(), &diagnostics, step)?;
        batch.stage_bytes(path, &json)?;
        sidecars.push(("observation", json.len(), &path.final_path));
    }
    // Prepare all fallible status computations before the commit marker.
    // Profiling includes staging and summary preparation, not publication or
    // writing to stderr. Logging failures must not turn an installed IFC
    // into a failed conversion.
    let summary = export_summary(
        &diagnostics,
        args.diagnostics.is_some(),
        is_family_file(&args.input),
    );
    let profile_json = if let (Some(total), Some(open), Some(export), Some(writer), Some(sidecars)) =
        (profile_start, open_ms, export_ms, writer_ms, sidecars_start)
    {
        profile.insert("open", open);
        profile.insert("export_total", export);
        profile.insert("step_writer", writer);
        profile.insert(
            "sidecars_and_summary",
            sidecars.elapsed().as_secs_f64() * 1000.0,
        );
        profile.insert("total", total.elapsed().as_secs_f64() * 1000.0);
        Some(serde_json::to_string(&profile)?)
    } else {
        None
    };
    batch.commit(&ifc_path)?;
    let mut stderr = std::io::stderr().lock();
    let _ = writeln!(stderr, "rvt-ifc: wrote {written} bytes to {}", out_path.display());
    for line in summary {
        let _ = writeln!(stderr, "{line}");
    }
    for (label, bytes, path) in sidecars {
        let _ = writeln!(stderr, "rvt-ifc: wrote {label} {bytes} bytes to {}", path.display());
    }
    if model.project_name.is_none() {
        let _ = writeln!(
            stderr,
            "note: no project name extracted; output IFC uses \"Untitled\". \
             Title typically comes from PartAtom — this file may not have one."
        );
    }
    if let Some(json) = profile_json {
        let _ = writeln!(stderr, "rvt-ifc-profile: {json}");
    }
    Ok(())
}

#[cfg(feature = "unstable-research")]
fn run_terrain_review(
    args: &Args, timestamp: Option<i64>, ifc_path: &ArtifactPaths,
    diagnostics_path: Option<&ArtifactPaths>, takeoff_path: Option<&ArtifactPaths>,
    color_path: Option<&ArtifactPaths>,
) -> anyhow::Result<()> {
    use anyhow::Context;
    use std::io::Read;
    let diagnostics_path = diagnostics_path.context("terrain review requires --diagnostics")?;
    let takeoff_path = takeoff_path.context("terrain review requires --takeoff-report")?;
    let color_path = color_path.context("terrain review requires --color-report")?;
    anyhow::ensure!(args.output.is_some() && args.element_provenance && args.export_decisions
        && args.observation.is_none() && !args.allow_partial,
        "terrain review requires explicit output and all ownership sidecars");
    anyhow::ensure!(ifc_path.final_path.extension().and_then(|s|s.to_str()).is_some_and(|s|s.eq_ignore_ascii_case("ifc")),
        "terrain review output must be an IFC file");
    for path in [ifc_path, diagnostics_path, takeoff_path, color_path] { path.require_fresh()?; }
    // Read once from a bounded buffer; the exact bytes consumed by the
    // parser are verified within the native review constructor.
    let max = rvt::ifc::TERRAIN_REVIEW_MAX_SOURCE_BYTES;
    let metadata = std::fs::symlink_metadata(&args.input)?;
    anyhow::ensure!(metadata.is_file() && metadata.len() <= max as u64,
        "terrain review requires a bounded ordinary RVT file");
    let opened = std::fs::File::open(&args.input)?;
    anyhow::ensure!(opened.metadata()?.is_file(), "terrain review source is not an ordinary file");
    let mut source = opened.take(max as u64 + 1);
    let mut bytes = Vec::new();
    source.read_to_end(&mut bytes)?;
    anyhow::ensure!(bytes.len() <= max, "terrain review input budget exceeded");
    let control = rvt::control::WalkerControl::default();
    let review = rvt::ifc::render_pinned_terrain_review(bytes, &StepOptions { timestamp }, &control)?;
    control.check()?;
    let mut batch = ArtifactBatch::default();
    for (path, bytes) in [
        (ifc_path, review.ifc.as_slice()),
        (diagnostics_path, review.diagnostics.as_slice()),
        (takeoff_path, review.takeoff.as_slice()),
        (color_path, review.colors.as_slice()),
    ] {
        control.check()?;
        batch.stage_bytes(path, bytes)?;
    }
    control.check()?;
    batch.commit(ifc_path)?;
    let mut stderr = std::io::stderr().lock();
    let _ = writeln!(stderr, "rvt-ifc: review only — native open terrain; production eligible=false");
    for (label, path, len) in [
        ("IFC", ifc_path, review.ifc.len()),
        ("diagnostics", diagnostics_path, review.diagnostics.len()),
        ("takeoff evidence", takeoff_path, review.takeoff.len()),
        ("color evidence", color_path, review.colors.len()),
    ] {
        let _ = writeln!(stderr, "rvt-ifc: wrote {label} {len} bytes to {}", path.final_path.display());
    }
    Ok(())
}

/// The explicit planar review reads only a bounded regular source in the
/// trusted job directory. Keep the opened file's identity and metadata bound
/// to the checked path throughout the read; the native review additionally
/// verifies the digest of exactly these owned bytes. This is not an openat
/// transaction on an adversarially changing directory.
#[cfg(feature = "unstable-research")]
fn same_planar_source(a: &std::fs::Metadata, b: &std::fs::Metadata) -> bool {
    if !a.is_file() || !b.is_file() || a.len() != b.len() {
        return false;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        a.dev() == b.dev() && a.ino() == b.ino() && a.mtime() == b.mtime()
            && a.mtime_nsec() == b.mtime_nsec() && a.ctime() == b.ctime()
            && a.ctime_nsec() == b.ctime_nsec()
    }
    #[cfg(not(unix))]
    {
        matches!((a.created(), b.created(), a.modified(), b.modified()),
            (Ok(ac), Ok(bc), Ok(am), Ok(bm)) if ac == bc && am == bm)
    }
}

#[cfg(feature = "unstable-research")]
fn read_planar_review_source(
    path: &std::path::Path,
    max: usize,
    control: &rvt::control::WalkerControl,
) -> anyhow::Result<Vec<u8>> {
    use std::io::{ErrorKind, Read};
    control.check()?;
    let before = std::fs::symlink_metadata(path)?;
    anyhow::ensure!(before.file_type().is_file() && before.len() > 0 && before.len() <= max as u64,
        "planar terrain review requires a nonempty bounded ordinary source file, not a symbolic link");
    let opened = std::fs::File::open(path)?;
    let opened_meta = opened.metadata()?;
    anyhow::ensure!(same_planar_source(&before, &opened_meta)
        && same_planar_source(&before, &std::fs::symlink_metadata(path)?),
        "planar terrain review source changed while opening");
    // Read through the one handle, with a hard byte bound even if its size
    // changes and cancellation checks between small reads. Never reopen the
    // path to construct the RevitFile or to hash a second set of bytes.
    let mut limited = opened.take((max as u64).saturating_add(1));
    let mut bytes = Vec::new();
    bytes.try_reserve_exact(before.len().try_into()?)?;
    let mut chunk = [0_u8; 64 * 1024];
    loop {
        control.check()?;
        let n = match limited.read(&mut chunk) {
            Ok(n) => n,
            Err(e) if e.kind() == ErrorKind::Interrupted => continue,
            Err(e) => return Err(e.into()),
        };
        if n == 0 { break; }
        anyhow::ensure!(bytes.len().checked_add(n).is_some_and(|len| len <= max),
            "planar terrain review input byte budget exceeded");
        bytes.extend_from_slice(&chunk[..n]);
    }
    control.check()?;
    anyhow::ensure!(bytes.len() as u64 == before.len()
        && same_planar_source(&opened_meta, &limited.get_ref().metadata()?)
        && same_planar_source(&opened_meta, &std::fs::symlink_metadata(path)?),
        "planar terrain review source changed during read");
    Ok(bytes)
}

#[cfg(feature = "unstable-research")]
fn run_planar_terrain_review(
    args: &Args, owner: u32, timestamp: Option<i64>, ifc_path: &ArtifactPaths,
    diagnostics_path: Option<&ArtifactPaths>, takeoff_path: Option<&ArtifactPaths>,
    color_path: Option<&ArtifactPaths>, control: &rvt::control::WalkerControl,
) -> anyhow::Result<()> {
    use anyhow::Context;
    let expected_sha = args.review_source_sha256.as_deref().context("planar terrain review requires --review-source-sha256")?;
    let diagnostics_path = diagnostics_path.context("planar terrain review requires --diagnostics")?;
    let takeoff_path = takeoff_path.context("planar terrain review requires --takeoff-report")?;
    let color_path = color_path.context("planar terrain review requires --color-report")?;
    anyhow::ensure!(args.review_planar_terrain == Some(owner) && owner > 0
        && args.output.is_some() && args.element_provenance && args.export_decisions
        && args.observation.is_none() && !args.allow_partial && !args.review_terrain,
        "planar terrain review requires explicit owner and output, and all ownership sidecars");
    anyhow::ensure!(ifc_path.final_path.extension().and_then(|s|s.to_str()).is_some_and(|s|s.eq_ignore_ascii_case("ifc")),
        "planar terrain review output must be an IFC file");
    let paths = [ifc_path, diagnostics_path, takeoff_path, color_path];
    for path in paths { path.require_fresh()?; }
    control.check()?;
    let bytes = read_planar_review_source(&args.input, rvt::ifc::PLANAR_TERRAIN_REVIEW_MAX_SOURCE_BYTES, control)?;
    let review = rvt::ifc::render_planar_terrain_review(bytes, expected_sha, owner, &StepOptions { timestamp }, control)?;
    control.check()?;
    // No output name (including sidecars) may have appeared while proving
    // the geometry. Staging is private and exclusive, and commit publishes
    // IFC last, with existing rollback/no-replace guards.
    output::check_paths(&args.input, &paths)?;
    for path in paths { path.require_fresh()?; }
    let mut batch = ArtifactBatch::default();
    for (path, bytes) in [
        (ifc_path, review.ifc.as_slice()),
        (diagnostics_path, review.diagnostics.as_slice()),
        (takeoff_path, review.takeoff.as_slice()),
        (color_path, review.colors.as_slice()),
    ] {
        control.check()?;
        batch.stage_bytes(path, bytes)?;
    }
    control.check()?;
    batch.commit(ifc_path)?;
    let mut stderr = std::io::stderr().lock();
    let _ = writeln!(stderr, "rvt-ifc: review only — native planar terrain; production eligible=false");
    for (label, path, len) in [
        ("IFC", ifc_path, review.ifc.len()),
        ("diagnostics", diagnostics_path, review.diagnostics.len()),
        ("takeoff evidence", takeoff_path, review.takeoff.len()),
        ("color evidence", color_path, review.colors.len()),
    ] {
        let _ = writeln!(stderr, "rvt-ifc: wrote {label} {len} bytes to {}", path.final_path.display());
    }
    Ok(())
}

/// The switches that change the model: the document exporter by default,
/// `--placeholder` or `--diagnostic-proxies` for the others; the saved-graphics
/// bodies are none with `--no-saved-meshes`, and otherwise every boxed one on
/// Revit 2015 to 2027 and the walls that embed a curtain wall where Revit
/// raised their base on Revit 2024 to 2027 (RE-340).
fn export_options(args: &Args) -> ExportOptions {
    let kind = if args.placeholder {
        ExportKind::Placeholder
    } else if args.diagnostic_proxies {
        ExportKind::DiagnosticProxies
    } else {
        ExportKind::Document
    };
    let saved_meshes = if args.no_saved_meshes {
        SavedMeshChoice::Off
    } else if args.saved_meshes || args.site_lines {
        SavedMeshChoice::All
    } else {
        SavedMeshChoice::Default
    };
    let limits = SavedMeshLimits::default();
    let limits = args
        .saved_mesh_graph_values
        .map_or(limits, |maximum| limits.with_max_graph_values(maximum));
    ExportOptions::default()
        .with_kind(kind)
        .with_mode(args.mode.into())
        .with_saved_meshes(saved_meshes)
        .with_saved_mesh_limits(limits)
        .with_review_faceted_ids(args.review_faceted_ids.clone())
        .with_review_multistory(args.review_multistory)
        .with_family_extrusions(args.family_extrusions)
        .with_revit_property_sets(args.revit_property_sets)
        .with_revit_set_placement(args.revit_set_placement)
        .with_site(args.site)
        .with_site_lines(args.site_lines)
        .with_nested_parts(args.nested_parts)
        .with_no_base_quantities(args.no_base_quantities)
        .with_bimcollect_takeoff(args.takeoff_report.is_some())
        .with_recover_quantities(args.recover_quantities)
        .with_profile_timings(args.profile_timings)
        .with_no_reinforcement(args.no_reinforcement)
        .with_phase(args.phase.clone())
        .with_element_provenance(args.element_provenance)
        .with_export_decisions(args.export_decisions)
}

fn walker_limits_from_args(args: &Args) -> WalkerLimits {
    let defaults = WalkerLimits::default();
    WalkerLimits {
        max_scan_bytes: args.max_walker_scan_bytes.unwrap_or(if args.large_model {
            rvt::cli::LARGE_MODEL_MAX_INFLATE_BYTES
        } else {
            defaults.max_scan_bytes
        }),
        max_candidates: args
            .max_walker_candidates
            .unwrap_or(defaults.max_candidates),
        max_trial_offsets: args
            .max_walker_trial_offsets
            .unwrap_or(defaults.max_trial_offsets),
        max_per_record_decode_bytes: args
            .max_walker_record_decode_bytes
            .unwrap_or(defaults.max_per_record_decode_bytes),
        max_container_records: args
            .max_walker_container_records
            .unwrap_or(defaults.max_container_records),
    }
}

/// The time `SOURCE_DATE_EPOCH` sets for the header, or `None` when it is
/// unset or empty (reproducible-builds.org).
fn source_date_epoch() -> anyhow::Result<Option<i64>> {
    match std::env::var("SOURCE_DATE_EPOCH") {
        Ok(value) if value.is_empty() => Ok(None),
        Ok(value) => value
            .parse()
            .map(Some)
            .map_err(|_| anyhow::anyhow!("SOURCE_DATE_EPOCH must be Unix seconds, not {value:?}")),
        Err(std::env::VarError::NotPresent) => Ok(None),
        Err(std::env::VarError::NotUnicode(value)) => Err(anyhow::anyhow!(
            "SOURCE_DATE_EPOCH must be Unix seconds, not {value:?}"
        )),
    }
}

fn diagnostics_bytes(diagnostics: &ExportDiagnostics, anonymize: bool) -> anyhow::Result<Vec<u8>> {
    Ok(if anonymize {
        let mut anonymized = diagnostics.clone();
        anonymized.anonymize();
        serde_json::to_vec_pretty(&anonymized)?
    } else {
        serde_json::to_vec_pretty(diagnostics)?
    })
}

// A quality/partial-read refusal intentionally publishes diagnostics alone.
// It must still obey exclusive staging and the same path checks.
fn write_refusal_diagnostics(path: &ArtifactPaths, diagnostics: &ExportDiagnostics, anonymize: bool) -> anyhow::Result<()> {
    let json = diagnostics_bytes(diagnostics, anonymize)?;
    let mut batch = ArtifactBatch::default();
    batch.stage_bytes(path, &json)?;
    batch.commit(path)?;
    let _ = writeln!(std::io::stderr().lock(), "rvt-ifc: wrote diagnostics {} bytes to {}", json.len(), path.final_path.display());
    Ok(())
}

/// OctetProof observation (§6.2): canonical JSON is serde_json's default
/// output — keys sorted (no `preserve_order`), no whitespace — which is
/// byte-identical to the Python witnesses' `sort_keys` + compact separators,
/// so the payload hash is comparable across languages.
fn observation_bytes(
    input: &std::path::Path,
    artifact_id: Option<&str>,
    diagnostics: &ExportDiagnostics,
    step: &str,
) -> anyhow::Result<Vec<u8>> {
    use sha2::{Digest, Sha256};
    let bytes = std::fs::read(input)?;
    let input_hash = lower_hex(&Sha256::digest(&bytes));
    // entity_counts is what an IFC reader would see in the STEP this run
    // wrote — every `#n=IFCTYPE(` constructor, not just the building-element
    // histogram in the diagnostics (which omits units, contexts, rels).
    let mut entity_counts = std::collections::BTreeMap::<String, usize>::new();
    for line in step.lines() {
        let ifc_type = line
            .strip_prefix('#')
            .and_then(|rest| rest.split_once('='))
            .and_then(|(_, after_eq)| after_eq.trim_start().split_once('('))
            .map(|(ifc_type, _)| ifc_type);
        if let Some(ifc_type) = ifc_type {
            *entity_counts.entry(ifc_type.to_string()).or_default() += 1;
        }
    }
    let payload = serde_json::json!({
        "entity_counts": entity_counts,
        "relations": relation_pairs(step),
        "storeys": storey_set(step),
        "exported_building_elements": diagnostics.exported.by_ifc_type,
        "storey_count": diagnostics.exported.storey_count,
        "material_count": diagnostics.exported.material_count,
        "building_elements_with_geometry": diagnostics.exported.building_elements_with_geometry,
    });
    let canonical = serde_json::to_string(&payload)?;
    let observation = serde_json::json!({
        "schema_version": "1.1.0",
        "witness_id": "rvt-rs",
        "witness_version": env!("CARGO_PKG_VERSION"),
        "artifact_id": artifact_id,
        "input_role": "source",
        "input_file": input.file_name().and_then(|n| n.to_str()),
        "input_hash_sha256": input_hash,
        "deterministic": true,
        "semantic_surface_covered": ["entity_counts", "relations", "storeys"],
        "observation": payload,
        "observation_hash_sha256": lower_hex(&Sha256::digest(canonical.as_bytes())),
        "unsupported_entities": diagnostics.unsupported_features,
        "warnings": diagnostics.warnings,
    });
    let mut json = serde_json::to_vec_pretty(&observation)?;
    json.push(b'\n');
    Ok(json)
}

/// Attribute index of `Tag` on every `IfcElement` subtype in IFC4.
///
/// `IfcElement` adds exactly one attribute to `IfcProduct`'s seven
/// (`GlobalId`, `OwnerHistory`, `Name`, `Description`, `ObjectType`,
/// `ObjectPlacement`, `Representation`), so the index is the same for
/// `IfcWall`, `IfcDoor`, `IfcWindow` and every other element type.
const IFC_ELEMENT_TAG_INDEX: usize = 7;

/// One STEP instance: its type keyword and its top-level attributes.
struct StepInstance<'a> {
    ifc_type: &'a str,
    attributes: Vec<&'a str>,
}

/// Split a STEP attribute list on top-level commas.
///
/// Commas inside a nested list or a quoted string do not separate
/// attributes. STEP escapes an apostrophe by doubling it, which this
/// scanner handles for free: the pair closes and immediately reopens
/// the string with nothing between the two quotes.
fn split_attributes(args: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let mut depth = 0usize;
    let mut in_string = false;
    let mut start = 0usize;
    for (index, ch) in args.char_indices() {
        match ch {
            '\'' => in_string = !in_string,
            '(' if !in_string => depth += 1,
            ')' if !in_string => depth = depth.saturating_sub(1),
            ',' if !in_string && depth == 0 => {
                out.push(args[start..index].trim());
                start = index + ch.len_utf8();
            }
            _ => {}
        }
    }
    out.push(args[start..].trim());
    out
}

/// Index the STEP data section by instance id. One instance per line
/// — the same assumption the `entity_counts` scan above makes, and
/// the shape `ifc::write_step` emits.
fn parse_step_instances(step: &str) -> std::collections::BTreeMap<u32, StepInstance<'_>> {
    let mut out = std::collections::BTreeMap::new();
    for line in step.lines() {
        let Some(rest) = line.strip_prefix('#') else {
            continue;
        };
        let Some((id_text, after_eq)) = rest.split_once('=') else {
            continue;
        };
        let Ok(id) = id_text.trim().parse::<u32>() else {
            continue;
        };
        let after_eq = after_eq.trim_start();
        let Some((ifc_type, args)) = after_eq.split_once('(') else {
            continue;
        };
        let Some(args) = args.trim_end().strip_suffix(';').and_then(|a| {
            let a = a.trim_end();
            a.strip_suffix(')')
        }) else {
            continue;
        };
        out.insert(
            id,
            StepInstance {
                ifc_type: ifc_type.trim(),
                attributes: split_attributes(args),
            },
        );
    }
    out
}

/// Resolve `#123` to its instance id.
fn entity_ref(attribute: &str) -> Option<u32> {
    attribute.trim().strip_prefix('#')?.trim().parse().ok()
}

/// Decode a STEP string literal, inverting `ifc::step_writer::escape`.
///
/// Returns `None` for `$` or anything that is not a quoted literal —
/// an unset `Tag` is not a string.
fn step_string(attribute: &str) -> Option<String> {
    let body = attribute.trim().strip_prefix('\'')?.strip_suffix('\'')?;
    let mut out = String::with_capacity(body.len());
    let mut chars = body.chars().peekable();
    while let Some(ch) = chars.next() {
        if ch == '\'' {
            // Doubled apostrophe — consume the second half.
            if chars.peek() == Some(&'\'') {
                chars.next();
            }
            out.push('\'');
            continue;
        }
        if ch != '\\' {
            out.push(ch);
            continue;
        }
        match chars.next() {
            Some('\\') => out.push('\\'),
            Some('X') | Some('x') => {
                let width = match chars.peek() {
                    Some('\\') => {
                        chars.next();
                        2
                    }
                    Some('2') => {
                        chars.next();
                        chars.next();
                        4
                    }
                    Some('4') => {
                        chars.next();
                        chars.next();
                        8
                    }
                    _ => return None,
                };
                loop {
                    let mut digits = String::with_capacity(width);
                    for _ in 0..width {
                        digits.push(chars.next()?);
                    }
                    let code = u32::from_str_radix(&digits, 16).ok()?;
                    out.push(char::from_u32(code)?);
                    if width == 2 {
                        break;
                    }
                    // `\X2\` / `\X4\` runs continue until the `\X0\`
                    // terminator the writer always emits.
                    if chars.peek() == Some(&'\\') {
                        chars.next();
                        chars.next();
                        chars.next();
                        chars.next();
                        break;
                    }
                }
            }
            _ => return None,
        }
    }
    Some(out)
}

/// `IfcRelFillsElement` host/filling `Tag` pairs, canonically sorted.
///
/// The chain is Revit's own: `IfcRelVoidsElement` binds an opening to
/// the element it voids, `IfcRelFillsElement` binds that opening to
/// the element that fills it, so the pair `[host Tag, filling Tag]`
/// is the door/window ↔ host-wall relation as an IFC reader sees it
/// (OctetProof §7.2, field class *relation pair sets*).
///
/// A `Tag` that is unset, or an opening with no `IfcRelVoidsElement`,
/// yields an empty string rather than dropping the pair: a missing
/// half must surface as a disagreement, never as a silent omission.
/// Duplicates are kept, so the value is a sorted multiset.
fn relation_pairs(step: &str) -> std::collections::BTreeMap<String, Vec<Vec<String>>> {
    let instances = parse_step_instances(step);
    let tag_of = |id: Option<u32>| -> String {
        id.and_then(|id| instances.get(&id))
            .and_then(|instance| instance.attributes.get(IFC_ELEMENT_TAG_INDEX))
            .and_then(|attribute| step_string(attribute))
            .unwrap_or_default()
    };
    let mut voided_by: std::collections::BTreeMap<u32, u32> = std::collections::BTreeMap::new();
    for instance in instances.values() {
        if !instance.ifc_type.eq_ignore_ascii_case("IFCRELVOIDSELEMENT") {
            continue;
        }
        // (GlobalId, OwnerHistory, Name, Description,
        //  RelatingBuildingElement, RelatedOpeningElement)
        if let (Some(host), Some(opening)) = (
            instance.attributes.get(4).and_then(|a| entity_ref(a)),
            instance.attributes.get(5).and_then(|a| entity_ref(a)),
        ) {
            voided_by.insert(opening, host);
        }
    }
    let mut pairs: Vec<Vec<String>> = Vec::new();
    for instance in instances.values() {
        if !instance.ifc_type.eq_ignore_ascii_case("IFCRELFILLSELEMENT") {
            continue;
        }
        // (GlobalId, OwnerHistory, Name, Description,
        //  RelatingOpeningElement, RelatedBuildingElement)
        let opening = instance.attributes.get(4).and_then(|a| entity_ref(a));
        let filling = instance.attributes.get(5).and_then(|a| entity_ref(a));
        let host = opening.and_then(|id| voided_by.get(&id).copied());
        pairs.push(vec![tag_of(host), tag_of(filling)]);
    }
    pairs.sort();
    let mut out = std::collections::BTreeMap::new();
    out.insert("IFCRELFILLSELEMENT".to_string(), pairs);
    out
}

/// Attribute index of `Name` on `IfcBuildingStorey` (`IfcRoot` +2).
const IFC_BUILDING_STOREY_NAME_INDEX: usize = 2;

/// Attribute index of `Elevation` on `IfcBuildingStorey`: the tenth and
/// last attribute of the IFC4 entity.
const IFC_BUILDING_STOREY_ELEVATION_INDEX: usize = 9;

/// Metres in one international foot, exactly.
const METRES_PER_FOOT: f64 = 0.3048;

/// Parse a STEP `REAL`/`INTEGER` literal.
fn step_number(attribute: &str) -> Option<f64> {
    attribute.trim().parse::<f64>().ok()
}

/// Multiplier that takes this model's declared `LENGTHUNIT` to metres.
///
/// Walks `IfcProject.UnitsInContext` → `IfcUnitAssignment.Units` and
/// resolves the first length unit: an `IfcSIUnit` contributes its SI
/// prefix, an `IfcConversionBasedUnit` its
/// `IfcMeasureWithUnit.ValueComponent` times the SI unit that measure
/// is expressed in. `None` when the model declares no length unit —
/// the caller must not guess, because a wrong scale silently moves
/// every storey.
fn length_unit_scale_to_metres(
    instances: &std::collections::BTreeMap<u32, StepInstance<'_>>,
) -> Option<f64> {
    fn si_prefix_multiplier(prefix: &str) -> f64 {
        match prefix
            .trim()
            .trim_matches('.')
            .to_ascii_uppercase()
            .as_str()
        {
            "EXA" => 1e18,
            "PETA" => 1e15,
            "TERA" => 1e12,
            "GIGA" => 1e9,
            "MEGA" => 1e6,
            "KILO" => 1e3,
            "HECTO" => 1e2,
            "DECA" => 1e1,
            "DECI" => 1e-1,
            "CENTI" => 1e-2,
            "MILLI" => 1e-3,
            "MICRO" => 1e-6,
            "NANO" => 1e-9,
            "PICO" => 1e-12,
            "FEMTO" => 1e-15,
            "ATTO" => 1e-18,
            _ => 1.0,
        }
    }
    fn enum_value(attribute: &str) -> String {
        attribute.trim().trim_matches('.').to_ascii_uppercase()
    }
    fn si_scale(instance: &StepInstance<'_>) -> Option<f64> {
        if !instance.ifc_type.eq_ignore_ascii_case("IFCSIUNIT") {
            return None;
        }
        Some(match instance.attributes.get(2) {
            Some(prefix) if prefix.trim() != "$" => si_prefix_multiplier(prefix),
            _ => 1.0,
        })
    }

    let project = instances
        .values()
        .find(|instance| instance.ifc_type.eq_ignore_ascii_case("IFCPROJECT"))?;
    let assignment = instances.get(&entity_ref(project.attributes.get(8)?)?)?;
    let units = assignment.attributes.first()?.trim();
    let units = units.strip_prefix('(')?.strip_suffix(')')?;
    for reference in split_attributes(units) {
        let Some(unit) = entity_ref(reference).and_then(|id| instances.get(&id)) else {
            continue;
        };
        let Some(unit_type) = unit.attributes.get(1).map(|a| enum_value(a)) else {
            continue;
        };
        if unit_type != "LENGTHUNIT" {
            continue;
        }
        if let Some(scale) = si_scale(unit) {
            return Some(scale);
        }
        if unit.ifc_type.eq_ignore_ascii_case("IFCCONVERSIONBASEDUNIT") {
            let measure = instances.get(&entity_ref(unit.attributes.get(3)?)?)?;
            let value = measure.attributes.first()?.trim();
            let ratio = value
                .split_once('(')
                .and_then(|(_, rest)| rest.strip_suffix(')'))
                .and_then(step_number)
                .or_else(|| step_number(value))?;
            let base = instances.get(&entity_ref(measure.attributes.get(1)?)?)?;
            return Some(ratio * si_scale(base)?);
        }
    }
    None
}

/// `IfcBuildingStorey` `[Name, Elevation]` pairs, canonically sorted.
///
/// The elevation is converted from the model's declared `LENGTHUNIT`
/// to feet and rendered with six decimals, so the field compares
/// across witnesses whose files declare different units — Revit's own
/// export of this corpus declares `FOOT` while rvt-rs writes `METRE`
/// (OctetProof §7.2, field class *storey sets*). The name is the
/// decoded `Name` string verbatim; an unset `Name` contributes an
/// empty string rather than dropping the storey, so a missing half
/// surfaces as a disagreement and never as a silent omission.
///
/// An empty list is returned when the model declares no length unit:
/// a storey whose unit is unknown is not a measurement.
fn storey_set(step: &str) -> std::collections::BTreeMap<String, Vec<Vec<String>>> {
    let instances = parse_step_instances(step);
    let mut storeys: Vec<Vec<String>> = Vec::new();
    if let Some(scale) = length_unit_scale_to_metres(&instances) {
        for instance in instances.values() {
            if !instance.ifc_type.eq_ignore_ascii_case("IFCBUILDINGSTOREY") {
                continue;
            }
            let name = instance
                .attributes
                .get(IFC_BUILDING_STOREY_NAME_INDEX)
                .and_then(|attribute| step_string(attribute))
                .unwrap_or_default();
            let elevation = instance
                .attributes
                .get(IFC_BUILDING_STOREY_ELEVATION_INDEX)
                .and_then(|attribute| step_number(attribute));
            let feet = match elevation {
                Some(value) => format_elevation_feet(value * scale / METRES_PER_FOOT),
                None => String::new(),
            };
            storeys.push(vec![name, feet]);
        }
    }
    storeys.sort();
    let mut out = std::collections::BTreeMap::new();
    out.insert("IFCBUILDINGSTOREY".to_string(), storeys);
    out
}

/// Render an elevation in feet at 1e-6 ft, as a string.
///
/// A string, not a JSON number, because the canonical form
/// (OctetProof §7.3) is defined over integers and strings only — two
/// runtimes must not be trusted to print the same `f64` the same way.
/// `-0` is normalised to `0`.
fn format_elevation_feet(feet: f64) -> String {
    if !feet.is_finite() {
        return String::new();
    }
    let rendered = format!("{feet:.6}");
    if rendered == "-0.000000" {
        return "0.000000".to_string();
    }
    rendered
}

/// How many IFC types the summary names before "and N more".
const SUMMARY_TYPES: usize = 6;

/// Whether `path` names a family (`.rfa`) or a family template (`.rft`), whose
/// elements are read from `Global/Latest` and not from the project element
/// records.
fn is_family_file(path: &std::path::Path) -> bool {
    path.extension()
        .and_then(|extension| extension.to_str())
        .is_some_and(|extension| {
            ["rfa", "rft"]
                .iter()
                .any(|family| extension.eq_ignore_ascii_case(family))
        })
}

/// A few lines saying what the IFC holds: building elements by IFC type,
/// what was left out on purpose, and the readiness level.
///
/// `family` is whether the input is a family file, for which the element
/// records of a project say nothing.
fn export_summary(diagnostics: &ExportDiagnostics, has_sidecar: bool, family: bool) -> Vec<String> {
    let mut lines = Vec::new();
    let exported = &diagnostics.exported;
    if exported.building_elements > 0 {
        let carried = match exported.building_elements_carried_by_parts {
            0 => String::new(),
            n => format!(" and {n} carried by their parts"),
        };
        lines.push(format!(
            "rvt-ifc: {} building element(s), {} with geometry{carried}, on {} storey(s)",
            exported.building_elements,
            exported.building_elements_with_geometry,
            exported.storey_count
        ));
        let mut types: Vec<(&String, &usize)> = exported.by_ifc_type.iter().collect();
        types.sort_by(|a, b| b.1.cmp(a.1).then_with(|| a.0.cmp(b.0)));
        let mut named: Vec<String> = types
            .iter()
            .take(SUMMARY_TYPES)
            .map(|(name, count)| format!("{count} {}", ifc_type_display(name)))
            .collect();
        if types.len() > SUMMARY_TYPES {
            named.push(format!("and {} more type(s)", types.len() - SUMMARY_TYPES));
        }
        lines.push(format!("  {}", named.join(", ")));
        // #409: say how much of the model is a stand-in box.
        if exported.bounding_box_bodies > 0 {
            lines.push(format!(
                "  {} of the bodies are their element record's bounding box: placed and sized, shape not decoded",
                exported.bounding_box_bodies
            ));
        }
        // RE-313: say how many spaces are a box, as their area is the box's.
        if exported.bounding_box_spaces > 0 {
            lines.push(format!(
                "  {} of {} spaces are their record's box: the area of their body is the box's, not the space's (SpaceOutlineSource record_box)",
                exported.bounding_box_spaces,
                exported.by_ifc_type.get("IFCSPACE").copied().unwrap_or(0)
            ));
        }
        // RE-316: rooms read from their stored solid by a rule that is not
        // the exact one.
        if exported.resolved_outline_spaces > 0 {
            lines.push(format!(
                "  {} rooms take an outline read from the faces their stored solid lists, where the exact walk did not close them (SpaceOutlineSource stored_solid_faces)",
                exported.resolved_outline_spaces
            ));
        }
        // RE-374 (#90): rooms read from their solid's edges.
        if exported.edge_outline_spaces > 0 {
            lines.push(format!(
                "  {} rooms take the outline of their stored solid's floor, read from its edges where neither the walk nor the span closed it (SpaceOutlineSource stored_solid_edges)",
                exported.edge_outline_spaces
            ));
        }
        if exported.approximate_outline_spaces > 0 {
            lines.push(format!(
                "  {} rooms take an approximate outline, a column that overlaps a wall taken off it or up to 0.02 ft short of their record box on a side: the area is within about 1% of the space's, not 0.1% (SpaceOutlineSource stored_solid_approximate)",
                exported.approximate_outline_spaces
            ));
        }
        // #1437: a space that says nothing of what it is.
        if exported.spaces_without_kind > 0 {
            lines.push(format!(
                "  {} of {} spaces have no SpaceKind: their property set is not RvtElementRecordGeometry, so the export does not say what they are",
                exported.spaces_without_kind,
                exported.by_ifc_type.get("IFCSPACE").copied().unwrap_or(0)
            ));
        }
    }
    let left_out: Vec<String> = diagnostics
        .skipped
        .iter()
        .filter_map(|item| {
            let what = match item.reason.as_str() {
                "element_record_without_volume" => "without a 3D body",
                "element_draws_nothing" => "that draw nothing of their own",
                "element_record_in_non_primary_design_option" => "in non-primary design options",
                "element_record_empty_curtain_panel" => "empty curtain panels",
                "element_record_curtain_host_panel" => {
                    "curtain panels that are the host panel of another curtain wall"
                }
                "element_record_insulation_without_host" => {
                    "insulation of ducts, pipes, fittings or accessories that are not exported"
                }
                "element_record_rebar_without_centre_line" => {
                    "reinforcing bars whose centre line is not saved or not read"
                }
                "element_record_family_instance_in_terrain" => {
                    "family instances in the terrain's category"
                }
                "element_record_space_bounded_by_link" => "MEP spaces a linked model bounds",
                "grid_line_not_straight" => "curved or sloping grid lines",
                "grid_line_beyond_limit" => "grid lines, more than any building has",
                "room_not_in_export_phase" => "rooms in a phase other than the export phase",
                "element_record_family_type_draws_nothing" => {
                    "plumbing fixtures whose type draws nothing visible"
                }
                "element_record_family_space_without_body" => {
                    "family instances written as spaces whose family draws no model form"
                }
                _ => return None,
            };
            Some(format!("{} {what}", item.count))
        })
        .collect();
    if !left_out.is_empty() {
        lines.push(format!(
            "  left out as Revit's own export leaves them out: {}",
            left_out.join(", ")
        ));
    }
    // RE-560: what Revit's export writes for these has not been measured.
    let steel = diagnostics
        .skipped
        .iter()
        .find(|item| item.reason == "element_record_steel_connection");
    if let Some(item) = steel {
        lines.push(format!(
            "  not written, though Revit's own export may have them: {} steel connections",
            item.count
        ));
    }
    // #1829: left out by --no-reinforcement, so nobody takes it for a loss.
    let bars = diagnostics
        .skipped
        .iter()
        .find(|item| item.reason == "element_record_reinforcement_off");
    if let Some(item) = bars {
        lines.push(format!(
            "  not written, as --no-reinforcement asks: {} reinforcing bar elements, each a bar or a set of bars",
            item.count
        ));
    }
    // #1389: a Revit 2008 to 2023 project none of whose element records was
    // written says where they stopped, on a line of its own (it can be the only
    // line, when nothing else was exported). A family file reads its elements
    // from `Global/Latest`, so for one it says nothing.
    if let Some(stages) = diagnostics
        .decoded
        .element_record_stages
        .as_ref()
        .filter(|_| !family)
    {
        if let Some(stopped) = &stages.stopped_at {
            lines.push(format!(
                "rvt-ifc: no element record of this Revit {} layout was written: {} marker(s) found, they stopped at {stopped} (decoded.element_record_stages in the diagnostics)",
                stages.layout_release, stages.total.markers
            ));
        }
    }
    // A scaffold-only export already warned with the same advice.
    let hint = if has_sidecar || diagnostics.confidence.level == "scaffold" {
        ""
    } else {
        ". Add --diagnostics <path> for the full report"
    };
    lines.push(format!(
        "rvt-ifc: readiness {} (score {:.2}){hint}",
        diagnostics.confidence.level, diagnostics.confidence.score
    ));
    lines
}

/// `IFCWALL` as `IfcWall`, the spelling IFC documentation and viewers use.
/// A type outside the list keeps the STEP spelling.
fn ifc_type_display(upper: &str) -> String {
    const NAMES: &[&str] = &[
        "IfcAirTerminal",
        "IfcAlarm",
        "IfcBeam",
        "IfcBuildingElementProxy",
        "IfcCableCarrierFitting",
        "IfcCableCarrierSegment",
        "IfcColumn",
        "IfcCovering",
        "IfcCurtainWall",
        "IfcDoor",
        "IfcDuctFitting",
        "IfcDuctSegment",
        "IfcElectricAppliance",
        "IfcFlowController",
        "IfcFlowTerminal",
        "IfcFooting",
        "IfcFurniture",
        "IfcLightFixture",
        "IfcMember",
        "IfcPipeFitting",
        "IfcPipeSegment",
        "IfcPlate",
        "IfcRailing",
        "IfcRamp",
        "IfcReinforcingBar",
        "IfcRoof",
        "IfcSanitaryTerminal",
        "IfcShadingDevice",
        "IfcSlab",
        "IfcSpace",
        "IfcStair",
        "IfcStairFlight",
        "IfcSystemFurnitureElement",
        "IfcTransportElement",
        "IfcValve",
        "IfcWall",
        "IfcWindow",
    ];
    NAMES
        .iter()
        .find(|name| name.eq_ignore_ascii_case(upper))
        .map_or_else(|| upper.to_string(), |name| (*name).to_string())
}

fn warn_about_export_quality(diagnostics: &ExportDiagnostics) {
    if diagnostics.confidence.level == "scaffold" {
        let _ = writeln!(std::io::stderr().lock(), 
            "warning: export confidence is scaffold-only; no validated building elements were exported. \
             Re-run with `--diagnostics <path>` for a shareable readiness report."
        );
    }
    for item in &diagnostics.skipped {
        let message = match item.reason.as_str() {
            "native_site_surface_not_exported" => "placed native SiteSurface owner records are not exported as terrain",
            "native_site_surface_scope_unproven" => "current native SiteSurface owner records have unproven export scope",
            "native_site_surface_census_unproven" => "modern native terrain-owner census pass is unproven (not an owner count)",
            _ => continue,
        };
        let _ = writeln!(std::io::stderr().lock(), "warning: {} {message}; terrain completeness is not established.", item.count);
    }
    let withheld = diagnostics.exported.toposolid_bodies_withheld;
    if withheld > 0 {
        let _ = writeln!(std::io::stderr().lock(),
            "warning: {withheld} exported native Toposolid occurrence(s) have no body or drawn parts after withholding unsafe record boxes; terrain geometry is incomplete.");
    }
    let unexported = diagnostics.confidence.unexported_element_records;
    if unexported > 0 {
        let _ = writeln!(std::io::stderr().lock(), 
            "warning: {unexported} element record(s) belong to ElementIds the file's element table \
             does not declare and were not exported (RE-30, RE-35). On the one model compared with \
             Revit's export of the same save, such records were elements deleted since the file's \
             last Save As (#1838); if nothing was deleted, the IFC is likely incomplete."
        );
    }
}

/// `bytes` as lowercase hex, two digits a byte.
fn lower_hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

#[cfg(test)]
mod planar_review_cli_tests {
    use super::*;

    const SHA: &str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

    fn selection() -> Vec<&'static str> {
        vec!["rvt-ifc", "input.rvt", "--review-planar-terrain", "1", "--review-source-sha256", SHA,
            "--output", "out.ifc", "--diagnostics", "diagnostics.json", "--element-provenance",
            "--export-decisions", "--takeoff-report", "takeoff.json", "--color-report", "colors.json"]
    }

    #[test]
    fn planar_selection_requires_all_explicit_review_inputs() {
        let args = Args::try_parse_from(selection()).unwrap();
        assert_eq!(args.review_planar_terrain, Some(1));
        assert_eq!(args.review_source_sha256.as_deref(), Some(SHA));
        for (flag, values) in [("--review-planar-terrain", 1), ("--review-source-sha256", 1),
            ("--output", 1), ("--diagnostics", 1), ("--takeoff-report", 1), ("--color-report", 1),
            ("--element-provenance", 0), ("--export-decisions", 0)] {
            let mut argv = selection();
            let i = argv.iter().position(|&arg| arg == flag).unwrap();
            drop(argv.drain(i..i + 1 + values));
            assert!(Args::try_parse_from(argv).is_err(), "accepted without {flag}");
        }
        assert!(Args::try_parse_from(["rvt-ifc", "input.rvt", "--review-source-sha256", SHA]).is_err());
        let ordinary = Args::try_parse_from(["rvt-ifc", "input.rvt"]).unwrap();
        assert!(ordinary.review_planar_terrain.is_none());
        assert!(ordinary.review_source_sha256.is_none());
    }

    #[test]
    fn planar_selector_refuses_invalid_or_repeated_owner_and_digest() {
        for owner in ["0", "-1", "+1", "4294967296", "1.0", "abc", ""] {
            let mut argv = selection();
            argv[3] = owner;
            assert!(Args::try_parse_from(argv).is_err(), "accepted owner {owner:?}");
        }
        for sha in ["", "0123", "0123456789ABCDEF0123456789abcdef0123456789abcdef0123456789abcdef",
            "x123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"] {
            let mut argv = selection();
            argv[5] = sha;
            assert!(Args::try_parse_from(argv).is_err());
        }
        let mut argv = selection();
        argv.extend(["--review-planar-terrain", "1"]);
        assert!(Args::try_parse_from(argv).is_err());
        let mut argv = selection();
        argv.extend(["--review-source-sha256", SHA]);
        assert!(Args::try_parse_from(argv).is_err());
    }

    #[test]
    fn planar_selection_conflicts_with_ordinary_geometry_and_partial_modes() {
        let forbidden: &[&[&str]] = &[
            &["--placeholder"], &["--diagnostic-proxies"], &["--saved-meshes"], &["--no-saved-meshes"],
            &["--saved-mesh-graph-values", "100"], &["--family-extrusions"], &["--review-terrain"],
            &["--review-faceted-id", "1"], &["--review-multistory"], &["--revit-property-sets"],
            &["--revit-set-placement"], &["--site"], &["--site-lines"], &["--nested-parts"],
            &["--no-base-quantities"], &["--recover-quantities"], &["--no-reinforcement"],
            &["--phase", "1"], &["--anonymize"], &["--observation", "observation.json"],
            &["--artifact-id", "id"], &["--allow-partial"], &["--large-model"], &["--profile-timings"],
            &["--max-walker-scan-bytes", "1"], &["--max-walker-candidates", "1"],
            &["--max-walker-trial-offsets", "1"], &["--max-walker-record-decode-bytes", "1"],
            &["--max-walker-container-records", "1"], &["--max-stream-bytes", "1"],
            &["--max-inflate-bytes", "1"],
        ];
        for extra in forbidden {
            let mut argv = selection();
            argv.extend_from_slice(extra);
            assert!(Args::try_parse_from(argv).is_err(), "accepted conflicting {extra:?}");
        }
        for mode in ["strict", "geometry", "typed-no-geometry"] {
            let mut argv = selection();
            argv.extend(["--mode", mode]);
            let error = run(Args::try_parse_from(argv).unwrap()).unwrap_err().to_string();
            #[cfg(feature = "unstable-research")]
            assert!(error.contains("default scaffold content mode"));
            #[cfg(not(feature = "unstable-research"))]
            assert!(error.contains("requires an unstable-research build"));
        }
    }

    #[cfg(not(feature = "unstable-research"))]
    #[test]
    fn normal_build_refuses_planar_review_before_opening_input() {
        let error = run(Args::try_parse_from(selection()).unwrap()).unwrap_err().to_string();
        assert!(error.contains("requires an unstable-research build"));
    }

    #[cfg(feature = "unstable-research")]
    struct TestDir(PathBuf);

    #[cfg(feature = "unstable-research")]
    impl TestDir {
        fn new() -> Self {
            use std::time::{SystemTime, UNIX_EPOCH};
            let nonce = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
            let dir = std::env::temp_dir().join(format!("rvt-planar-review-{}-{nonce}", std::process::id()));
            std::fs::create_dir(&dir).unwrap();
            Self(dir)
        }

        fn args(&self) -> Args {
            let mut args = Args::try_parse_from(selection()).unwrap();
            args.input = self.0.join("input.rvt");
            args.output = Some(self.0.join("out.ifc"));
            args.diagnostics = Some(self.0.join("diagnostics.json"));
            args.takeoff_report = Some(self.0.join("takeoff.json"));
            args.color_report = Some(self.0.join("colors.json"));
            args
        }
    }

    #[cfg(feature = "unstable-research")]
    impl Drop for TestDir {
        fn drop(&mut self) { let _ = std::fs::remove_dir_all(&self.0); }
    }

    #[cfg(feature = "unstable-research")]
    #[test]
    fn planar_reader_requires_regular_bounded_unchanged_source_and_cancellation() {
        let d = TestDir::new();
        let source = d.0.join("input.rvt");
        let body = vec![5_u8; 64 * 1024 + 3];
        std::fs::write(&source, &body).unwrap();
        let control = rvt::control::WalkerControl::default();
        assert_eq!(read_planar_review_source(&source, body.len(), &control).unwrap(), body);
        assert!(read_planar_review_source(&source, body.len() - 1, &control).is_err());
        assert!(read_planar_review_source(&d.0, body.len(), &control).is_err());
        let cancel = rvt::control::CancelToken::new();
        cancel.cancel();
        let control = rvt::control::WalkerControl::new().with_cancel(cancel);
        assert!(read_planar_review_source(&source, body.len(), &control).is_err());
        assert_eq!(std::fs::read(&source).unwrap(), body);
        #[cfg(unix)]
        {
            let link = d.0.join("alias.rvt");
            std::os::unix::fs::symlink(&source, &link).unwrap();
            assert!(read_planar_review_source(&link, body.len(), &rvt::control::WalkerControl::default()).is_err());
        }
        let empty = d.0.join("empty.rvt");
        std::fs::write(&empty, []).unwrap();
        assert!(read_planar_review_source(&empty, body.len(), &rvt::control::WalkerControl::default()).is_err());
    }

    #[cfg(feature = "unstable-research")]
    #[test]
    fn planar_review_preflight_refuses_aliases_existing_outputs_and_wrong_extension() {
        let d = TestDir::new();
        let mut args = d.args();
        std::fs::write(&args.input, b"not a model").unwrap();
        let original = args.input.clone();
        args.output = Some(original.clone());
        assert!(run(args).is_err());
        let mut args = d.args();
        args.diagnostics = args.output.clone();
        assert!(run(args).is_err());
        let args = d.args();
        let existing = args.output.clone().unwrap();
        std::fs::write(&existing, b"keep me").unwrap();
        assert!(run(args).is_err());
        assert_eq!(std::fs::read(&existing).unwrap(), b"keep me");
        std::fs::remove_file(&existing).unwrap();
        let mut args = d.args();
        args.output = Some(d.0.join("out.txt"));
        assert!(run(args).is_err());
        assert_eq!(std::fs::read(&original).unwrap(), b"not a model");
        assert_eq!(std::fs::read_dir(&d.0).unwrap().count(), 1);
    }

    #[cfg(feature = "unstable-research")]
    #[test]
    fn planar_review_cancelled_before_reader_never_stages_outputs() {
        let d = TestDir::new();
        let args = d.args();
        std::fs::write(&args.input, b"not a model").unwrap();
        let ifc = ArtifactPaths::new(args.output.as_deref().unwrap()).unwrap();
        let diag = ArtifactPaths::new(args.diagnostics.as_deref().unwrap()).unwrap();
        let takeoff = ArtifactPaths::new(args.takeoff_report.as_deref().unwrap()).unwrap();
        let color = ArtifactPaths::new(args.color_report.as_deref().unwrap()).unwrap();
        let cancel = rvt::control::CancelToken::new();
        cancel.cancel();
        let control = rvt::control::WalkerControl::new().with_cancel(cancel);
        assert!(run_planar_terrain_review(&args, 1, Some(0), &ifc, Some(&diag), Some(&takeoff), Some(&color), &control).is_err());
        assert_eq!(std::fs::read_dir(&d.0).unwrap().count(), 1);
        assert_eq!(std::fs::read(&args.input).unwrap(), b"not a model");
    }
}
