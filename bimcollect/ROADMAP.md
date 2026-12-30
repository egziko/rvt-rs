# Standalone RVT reader and converter — execution roadmap

Reviewed 2026-12-29 (Algeria time). This is the fork's development plan, not the upstream project's `ROADMAP.md` or a claim of production readiness. Work on `bimcollect-dev`; keep BIMCollect production and upstream main unchanged. The aim is a local, Revit-independent, trustworthy RVT reader that can supply accurate element properties, geometry, and estimating quantities to a downstream BIM application.

## Baseline and guardrails

- [x] M1: opt-in SI takeoff sidecar; provenance, missing quantities, reviewed alternatives; IFC output unchanged.
- [x] M2: schema v2 conflict/diagnostic separation, native slab volumes, opening evidence and repeatable regression tools. [M2 results](benchmark-results/M2-RESULTS.md): five paired public models, 14,138 unchanged non-opening IFC identities and existing dimensional Qto values, 29/29 matching slab NetVolume candidates within 1%. This validates the observed subset, not all quantities. Missing native parameter values and weak width/area candidates remain.
- [ ] Private held-out validation awaits an authorized matching RVT and native IFC export of the same model, phase and export settings. This must not block public-corpus research.

For each iteration: reproduce a concrete gap using pinned public or authorized fixtures; inspect current upstream commits/issues first; derive source-supported semantics (not a model-name hack); implement the smallest tested slice; collect before/after benchmark counts; check units, identity, geometry and IFC semantic integrity; commit to the fork; update this checklist and results. Never include client models, names, parameter dumps or credentials in the public fork. Follow upstream CLEANROOM.md; do not use undocumented proprietary internals. Read-only RVT is the scope; semantic RVT writing is excluded.

## Ordered work

### P0 — Parsing and conversion performance (prioritized before M3)

- [x] Establish sequential, stage-level timing and peak RSS for repeatable real-model conversions; record exact IFC, diagnostics and sidecar hashes with a fixed timestamp.
- [x] First experimental slice (not promoted; housing regression): eliminate redundant stream scans/copies and class-tag hashing; reduce avoidable diagnostic recounts and excess worker creation, without lowering output quality or limits.
- [x] Profile native recovery passes and duplicated partition inflation: [ablation results](benchmark-results/PERF-ABLATION-RESULTS.md).
- [x] Bounded definition retention, parameter-copy elimination, adjacent shared-symbol reuse, and oversized identical-reference batch grouping implemented and benchmarked on the experimental branch; [cache results](benchmark-results/PERF-CACHE-RESULTS.md). 56 exact CLI runs; housing grouping consistently avoided eight native walks, 8.2% lower two-run median wall time with overlap between repeats. None promoted by default.
- [x] Adapted multicore reader #2540 validated on 32 conversions and 21 ordered/cancellation contracts; [experiment results](https://github.com/egziko/rvt-rs/blob/bimcollect-perf-experiment/bimcollect/benchmark-results/PERF-PARALLEL-RESULTS.md). Housing 10.8% quicker on one sample, other models mixed; not promoted.
- [ ] Evaluate optional parallel partition scans independently and reuse decoded state for multiple output formats.
- [ ] Evaluate writer-only property/direction deduplication inspired by [#2609](https://github.com/DrunkOnJava/rvt-rs/commit/23ff35e348728e96d39f19aa044a51f5fb6f4c8c) separately, using IFC semantic graph equivalence with unchanged quantities and geometry.
- [ ] Compare memory and time in representative native release builds (including upstream's optional Linux allocator); keep output and resource safety unchanged. Test large and corrupt inputs separately.
- **Gate:** exact same IFC/diagnostics/takeoff artifacts on all existing public fixtures at a fixed timestamp. Measure stage times, median wall time and peak RSS on the same hardware, compiler, flags and input bytes; do not claim gains based on different geometry/quantity completeness. [Upstream #1075](https://github.com/DrunkOnJava/rvt-rs/issues/1075) tracks large-model memory.

### M3 — Native parameters and opening dimensions (P0, after performance slice)

- [ ] Trace saved instance/type parameter stores, actual width and height identifiers, shared-parameter GUIDs and units, and type/instance precedence. Start with existing `partition_type_parameters`, saved parameter decoding, and the parameter paths in `rvt-elements`; do not invent byte layouts.
- [ ] Reproduce office door misses (72 comparable heights/widths/areas) and housing's elevator doors and six windows. Separate nominal width/height, opening cut, overall frame, and drawn geometry. Do not subtract fixed frame dimensions.
- [x] Schema v3 native nominal Width/Height (built-in ID, actual instance/type source, raw feet/SI), generated IFC GUIDs, 10 extra quantity profiles, strict reference census. [M3 results](benchmark-results/M3-RESULTS.md): 1,214/1,214 comparable native dimensions match, 22 missing dimensions have matching review evidence; all 42,187 comparable dimensional Qto values match, but 13,619 reference measurements remain absent/unmatched. No automatic promotion.
- [ ] Continue broader typed native property values and independent native dimensions for remaining families.
- **Gate:** same five M2 fixtures pass; improve coverage of directly decoded Width/Height on target families, with 100% agreement within the stated tolerance for any value designated verified on development and at least one held-out model. Record coverage/missing, close matches, wrong values, false additions separately. If an extractor cannot meet the gate, retain review-only evidence rather than substituting it.

Upstream: [#155 parameter stores and units](https://github.com/DrunkOnJava/rvt-rs/issues/155), [#35 parameter exposure (closed)](https://github.com/DrunkOnJava/rvt-rs/issues/35), [#1158 older releases](https://github.com/DrunkOnJava/rvt-rs/issues/1158), [#227 opening geometry](https://github.com/DrunkOnJava/rvt-rs/issues/227), [#2299 type identity](https://github.com/DrunkOnJava/rvt-rs/issues/2299). #1158 notes older-release door sizes are already being investigated upstream; prioritize 2024/25 and re-evaluate upstream changes before duplicating work.

### M4 — Joined walls, slab and material takeoff (P0)

- [ ] Read wall join topology, geometry and cuts, distinguish location line, trimmed body, and final quantity definition. Compare remaining office/housing/WallJoins candidates; M2 only found at least one matching value for 464/514 and 283/342 office/housing missing wall lengths respectively, not a safe selection rule.
- [ ] Recover the remaining saved-mesh slab volume using independently checked mesh closure; measure GrossVolume vs NetVolume, multilayer areas, slab/sketch perimeter and sloped depth. Keep layer volumes separate from whole body volumes.
- [ ] Expose layer thickness, material identity, opening deductions and net/gross area evidence; check double-counting of split elements, hosted cuts and components.
- **Gate:** preserve existing correct Qto; no bounding-box-derived volume marked verified. Each new net/gross field agrees on independent paired fixtures and reconciles with the material/body totals where the semantics warrant it.

Upstream: [#1046 joined quantities](https://github.com/DrunkOnJava/rvt-rs/issues/1046), [#1208 slab dimensions and landing volumes](https://github.com/DrunkOnJava/rvt-rs/issues/1208), [#1194 remaining geometry](https://github.com/DrunkOnJava/rvt-rs/issues/1194), [#1165 missing additional cuts](https://github.com/DrunkOnJava/rvt-rs/issues/1165), [#1209 covering quantities](https://github.com/DrunkOnJava/rvt-rs/issues/1209), [#1016 quantity umbrella](https://github.com/DrunkOnJava/rvt-rs/issues/1016).

### M5 — Structural sections and native family geometry (P0/P1)

- [ ] The previous 10,003 office mullion CrossSectionArea omissions were a documented Revit exporter defect, not valid reference values. True native saved-mesh sections now available through opt-in recovery; investigate remaining stringer, beam, column and bracing native section dimensions; validate hollow, round, rectangular and steel profiles. Avoid interpreting record-box height as section depth. Separate nominal section area from IFC-export-specific quantities (V/L is not nominal area).
- [ ] Recover native family symbol bodies and instance transforms; share symbol geometry where safe. Distinguish exact, saved-mesh, repaired/partial, box and absent bodies with provenance.
- [x] V1 opt-in native material and element color evidence report: decoded sRGB/HEX, opacity, material catalog IDs, conservative source-tagged assignments and available saved-mesh parts. [Usage](COLORS.md), [validation](benchmark-results/COLOR-RESULTS.md). Default IFC, diagnostics and takeoff stay byte-identical.
- [ ] Evaluate upstream [#2494](https://github.com/DrunkOnJava/rvt-rs/commit/98a7083288c7f565962849befa14609690e6382a) for improved per-face and layer material styles as a separate semantic/geometry regression, not byte-exact performance. Add full native per-face provenance and reliable source-material associations where evidence allows. Texture references are not embedded images; view-specific overrides remain unsupported ([#1973](https://github.com/DrunkOnJava/rvt-rs/issues/1973)).
- [ ] Evaluate bounded loop stitching, orientation, mesh closure and cut geometry. Partial display surfaces must not be trusted as solids for volume or clash decisions.
- **Gate:** public concrete, steel and framed models with known section types; geometry volume, placement, profile dimensions and identifiers compared to native reference; no new unsupported geometry silently labeled exact. Publish counts of remaining boxes/open meshes and worst errors.

Upstream: [#2158 beam section bug](https://github.com/DrunkOnJava/rvt-rs/issues/2158), [#1698 housing beams](https://github.com/DrunkOnJava/rvt-rs/issues/1698), [#1839 cutback beams](https://github.com/DrunkOnJava/rvt-rs/issues/1839), [#2085 family geometry](https://github.com/DrunkOnJava/rvt-rs/issues/2085), [#2580 loop closure](https://github.com/DrunkOnJava/rvt-rs/issues/2580), [#2213 nonclosed meshes](https://github.com/DrunkOnJava/rvt-rs/issues/2213), [#1798 mullion surface](https://github.com/DrunkOnJava/rvt-rs/issues/1798).

### M6 — Reliable project semantics and reusable interface (P1)

- [ ] Inspect category/family/type and classification, stable element identifiers, type-to-instance references, host, phases/design options, level and project/site coordinates. Expose unresolved references independently instead of guessing.
- [ ] Expand estimating coverage to rooms/spaces, ceilings, MEP quantities, foundation and structural assemblies; verify class and subtype mapping. Distinguish project-wide dimensions from type values and instance overrides.
- [ ] Provide versioned streaming JSON/CSV and a documented library or CLI adapter: elements, typed properties, quantities, materials, assemblies, and geometry handles; use SI internally and preserve original units. Include French/English display aliases without relying on localized labels as IDs.
- **Gate:** repeatable outputs, stable joins from element ID to type/level/host/material, correct phases/units, explicit unsupported classes, no duplicate cost-bearing quantities. Cross-check with native IFC/reference schedules, not geometry alone.

Upstream: [#2546 localized parameter labels](https://github.com/DrunkOnJava/rvt-rs/issues/2546), [#2281 foundations](https://github.com/DrunkOnJava/rvt-rs/issues/2281), [#1207 spaces](https://github.com/DrunkOnJava/rvt-rs/issues/1207), [#96 MEP](https://github.com/DrunkOnJava/rvt-rs/issues/96), [#2581 placement offsets](https://github.com/DrunkOnJava/rvt-rs/issues/2581), [#1842 storey binding](https://github.com/DrunkOnJava/rvt-rs/issues/1842).

### M7 — Scaling, version support, automated QA (P1; groundwork starts now)

- [ ] Add pinned regression commands and CI for fast public fixtures, separate longer public corpus jobs; report invariant checks, wall time/peak RSS, memory limits, unsupported content and per-version coverage.
- [ ] Treat older and newer RVT releases as separate capabilities. Prioritize 2024/25, then 2023/26, then 2015–22/27 based on verified pairs; verify actual versions required. Test architectural, structural and MEP models, large and corrupt inputs, timeouts and cancellation.
- [ ] Profile and reduce memory on large partitions, support bounded streaming, progress/cancel, no silent empty export or partial masquerading as complete. Compare 100 MB, 400 MB and >1 GB fixtures when legitimately available.
- **Gate:** no regressions on supported versions, no silent failure, benchmark cold and repeated exports independently. Publish measured runtime and peak RSS per model size and capability matrix, not universal performance claims.

Upstream: [#421 record framing](https://github.com/DrunkOnJava/rvt-rs/issues/421), [#1190 multi-release geometry/properties](https://github.com/DrunkOnJava/rvt-rs/issues/1190), [#1075 large models](https://github.com/DrunkOnJava/rvt-rs/issues/1075), [#408 held-out validation](https://github.com/DrunkOnJava/rvt-rs/issues/408), [#1636 second-model test inventory](https://github.com/DrunkOnJava/rvt-rs/issues/1636).

### M8 — Release candidate and private pilot (P0 release gate, P2 before)

- [ ] Run approved matched private RVT/IFC pairs offline, without putting private bytes/results on the public fork; include architectural/structural/MEP examples and different released versions. If authorization or matching reference is missing, keep this gate blocked.
- [ ] Compare category counts, GUID/type identity, material layers, every scoped Qto in SI, placement, physical meshes and estimating totals for mapped categories. Track missing/different/extra separately; do not claim zero errors from absence of values.
- [ ] Document schema, supported versions, diagnostics, installation, limits and reproducibility; produce versioned testable CLI/library artifacts and a downstream adapter contract before any production pilot.
- **Gate:** no unexplained identity or unit regressions, no unverified values silently made authoritative, agreed per-category acceptance thresholds and approved validation results. Only then consider a production integration, separate from this public fork. Review and publish release notes; no upstream PR without a deliberate decision.

### Dedicated 2D views and sheets milestone (after native quantities)

- [ ] Expose the existing unstable-research native view/sheet/viewport catalog
  through a versioned sidecar or stable library API. Preserve view ElementId,
  category/kind, scale, view/section plane, range, crop flags, template, sheet
  identifier and membership, viewport details and measured placement.
- [ ] Build native selected-view plan/section/elevation rendering from the
  decoded view frame and linked actual model elements. Do not present the
  current generic model-plan SVG as an exact Revit drawing.
- [ ] Recover view-specific visibility, annotation text, dimensions, tags,
  title blocks, sheet extents and turned or uncropped viewport placement from
  actual native records. Unsupported or unresolved items stay explicit.
- [ ] Compare the selected-view geometry, placement and sheet layout with
  Revit API/PDF references on authorized paired examples; support linked
  element IDs for 2D/3D navigation. No claims of plotted-sheet fidelity until
  this acceptance gate passes.

Existing [native catalog documentation](../docs/views.md) and
`rvt-views`/`rvt-sheet` are useful starting points; the latter renders a
generic plan outline, not the actual plotted sheet. This is a separate
feature from quantity recovery and does not modify the default converter.

## KPI scoreboard (update after every tested commit)

1. Element and type identity (matched/missing/extra/duplicate).
2. Quantity correctness (within 1% relative or 1e-5 SI absolute for dimensional fields, with absolute and relative residuals; exact IDs and units); denominator is reference values, not only values emitted.
3. Quantity completeness and review-only alternatives separately; disagreements and withheld geometry.
4. Geometry quality by class and provenance: closed mesh/body volumes, dimensions, placement, fallbacks and approximations.
5. Reliability by Revit release and discipline, conversion time, peak RSS and error/cancellation behavior.

Initial target is high-confidence quantity extraction, not maximum coverage at any cost. Validate against native Revit IFC truth where available, and independent geometry/schedules where export quantities have different semantics. Existing standard IFC Qto and identity must not regress. New authoritative values require independent fixtures; no percentage is a blanket production-quality claim.

## Upstream maintenance

The fork was based on v0.31.0. Upstream is actively changing; re-check current issue status, relevant diffs, and release criteria before each milestone. Prefer small clean changes; integrate proven upstream fixes only after replaying fork regressions, rather than blind merges. Use [upstream issue tracker](https://github.com/DrunkOnJava/rvt-rs/issues), [upstream roadmap](https://github.com/DrunkOnJava/rvt-rs/blob/main/ROADMAP.md), and the checked-in clean-room evidence. Some issue bodies predate later fixes, so verify current behavior at the actual commit instead of treating old counts as current. Do not comment or assign work on upstream issues from this fork.

**Next execution:** M9 establishes a native versioned 2D view/sheet
catalog and a conservative selected-plan section preview with linked
element identities. See [M9 view results](benchmark-results/M9-VIEW-CATALOG-RESULTS.md),
[reproduction](benchmark-results/M9-REPRODUCE.md) and
[selected plan preview contract](SELECTED-PLAN-PREVIEW.md).
Next, integrate the fork's pinned Linux converter as a separate test
provider beside the existing BIMCollect RVT conversion workflow, once the
test VPS is authorized and accessible. See
[test VPS integration](TEST-VPS-INTEGRATION.md). No production switching
or deployment before an independent test acceptance decision.

M10 integrates the independently measured retired/support-face source
classifier into opt-in 2019/20 rectangular wall and 2024 layered floor
quantity recovery. The exceptional pass keeps raw unbounded-face counts
and ordinary geometry/diagnostics intact; exact source owner, class,
release and a complete native shell are required. The separately tagged
2023 wall location-line review is not automatic IFC Qto.Length: the native
location parameter and join-trimmed axis may differ. See
[M10 quantity results](benchmark-results/M10-QUANTITY-RESULTS.md),
[M10 reproduction](benchmark-results/M10-REPRODUCE.md), and
[2023 wall location review](benchmark-results/M10-WALL-LOCATION-REVIEW.md).

Next geometry priority: inspect the two public same-save sanitary-terminal
faceted topology witnesses, then scope any recovery to exact measured
symbol/instance topology and compare surface discrepancy, placement and
mesh closure to the native reference. Keep the existing collapsed ruled
surface safety gate and experimental Hermite recovery off globally.
Explicitly distinguish assemblies whose parts carry geometry from true
bounding-box fallbacks. For openings, preserve native nominal type and
instance dimensions as review evidence; prove source uniqueness before
deduplication, and do not equate nominal dimensions or geometric bounds
with standard Qto without same-release reference evidence.
Continue native per-view category/detail/template visibility and title-block
metadata research, then accurate selected plans/sections/elevations and
annotation drawing only with appropriate reference evidence. Actual printed
sheet parity and full view-specific membership remain withheld.
Optional parallel scans, writer sharing, per-face colors and configurable
IFC export units remain separate work. Preserve m/m²/m³ export defaults.
Private matched RVT/IFC acceptance is still deferred.

### M11 — Native review evidence and standalone utilities

- [x] Direct [RVT-to-Excel workbook](RVT-EXCEL.md), including explicit missing
  quantity and review-evidence sheets, generated schedules, and saved view
  metadata. No authored schedule cells or material breakdown inferred.
- [x] [Native plan extractor](RVT-PLANS.md): select exact view IDs, batch
  supported SVG cut previews, and report omissions or refusals in a manifest.
  Full plotted-view reproduction remains outside the measured contract.
- [x] [Strict opening owner census and mixed-layout type alias review](M11-OPENING-DIMENSION-AUDIT.md).
  Master and drawn FamilySymbol dimensions must agree exactly; the opt-in
  additions occur strictly after standard IFC quantity recovery. Nominal
  dimensions remain review-only, and conflicts with geometric alternatives
  are explicit. Do not promote to standard Qto without same-save references.
- [x] [Faceted surface research](benchmark-results/M11-FACETED-SURFACE-RESEARCH.md):
  independently verified the authored leaf on two matched sanitary fixtures;
  the full body fails the strict surface/closure gate. No default recovery.
  Tested alternate saved detail levels and the upstream B-spline port; both
  remained refused. Next verify per-native-carrier shell identity, closure
  and contact/overlap semantics before any new geometry or volume admission.

### Complementary utility roadmap

1. IFC schema/IDS quality checks using the optional independently packaged
   [IfcOpenShell validator](https://docs.ifcopenshell.org/ifcopenshell-python/validation.html)
   and [IfcTester](https://docs.ifcopenshell.org/ifctester.html). Syntax validity
   is not quantity or geometry accuracy.
2. Revision and quantity comparison: extend existing `rvt-diff` with changed
   verified quantities, explicit unmatched identities and optional
   [IfcDiff](https://docs.ifcopenshell.org/ifcdiff.html) support.
3. Read-only RVT/RFA file inspector, using existing `rvt-info`, `rvt-elements`
   and thumbnails rather than another parser.
4. Normalized streaming JSON/Parquet analytics via optional
   [DuckDB](https://duckdb.org/faq) (MIT), preserving units and source identity.
5. Asset and COBie handover using [IfcFM](https://docs.ifcopenshell.org/ifcfm.html)
   only where source properties genuinely satisfy the requested requirements.

Keep IfcOpenShell ecosystem tools independently packaged with applicable
LGPL notices/obligations. Optional previews or analytics must never replace
authoritative geometry or quantities. Continue test-only provider integration
once the actual Models Manager worker and authorized test VPS are available.

### M12 — Reference-gated quantity and visual fidelity work

- [x] [Native single-mitre wall quantities](M12-LEGACY-MITRE.md): eight
  independently verified footprint-area and gross-volume fields on measured
  Revit 2019 source walls; no inferred centerline or side areas.
- [x] [2026 window variant quantities](M12-WINDOW-VARIANTS.md): 42 additional
  standard Width/Height/Area fields for 14 independently matched windows with
  corroborated instance, drawn-symbol and master-source records. Do not
  interpret the ordinary ambiguous-slot case as generally resolved.
- [x] [Explicit faceted visual review](RVT-FACETED-REVIEW.md): selected native
  2026 element IDs only; recover independently proven source-authored pure
  surfaces with explicit review provenance and separate refusal reporting.
  This is not closed-solid or volume admission, and remains separate from
  estimating quantity recovery. [Carrier research](benchmark-results/M12-NURBS-CARRIER-RESEARCH.md)
  found intentional overlap and unresolved exact native adjacency; keep the
  B-spline lab guard refused until source-carrier/solid proof supports more.
- [x] [Native sheet layout](RVT-SHEETS.md), [TextNote sources](RVT-TEXT-NOTES.md)
  and [native view context](RVT-VIEW-CONTEXT.md): measured viewport placement
  and scale, stored note text/anchors, direct saved hidden IDs and graphic or
  filter settings. Full effective visibility, rendered dimensions/leaders,
  title block and actual printed sheet parity remain unverified.
- [x] [RVT revision comparison workbook](RVT-REVISION.md): exact native
  identity joins within explicitly asserted same-document lineage; observed
  native changes, compatible standard Qto deltas and incomparable counts.
  Unrelated or insufficiently anchored input pairs are refused.

Next acceptance work: obtain exact same-save Revit IFC references for the
authorized real project fixtures, investigate closed MEP bodies and exact
native carrier adjacency, and test view visibility against a real Revit
API oracle with filters, template inheritance and hidden controls. Add IFC
schema/IDS checking as a separately packaged validation utility. Keep
standard quantity authority distinct from visual-only surfaces, and retain
the test VPS approval/rollback boundary and existing export units.

### M13 — exact 2022 quantity recovery and fixture topology research

- [x] Trace missing type-owned door/window Width and Height against current
  occurrence, master/drawn symbol records, existing cut and native IFC values.
  Keep 2020 opening standard promotion research-only: a broader pinned model
  has no native Qto sets for independent validation.
- [x] Trace native layered 2022 wall Height and strict six-face room prism
  quantity evidence. Withhold the split-face room, nominal opening Area and
  wall gross/net or Length when the evidence differs or remains incomplete.
- [x] Investigate exact native carrier adjacency, collapsed ruled generator
  seams, and Hermite source faces. Archive negative gates and reproducible
  source evidence; do not relax global tolerances, enable approximate solids
  or justify engineering quantities from incomplete geometry.
- [ ] Future: exact general collinear face subdivision, source-defined spline
  edge continuity and junction conformance; verify complete, correctly oriented
  topology and bidirectional native reference distances before any promotion.
- [x] Release gate: actual final 25-pair regression, 75/75 exact default
  artifacts, 105 verified 2022 standard quantity additions across two paired
  reference models, 24/24 exact extra control artifacts.
- [ ] Private acceptance: acquire same-save native IFC reference exports with
  base quantities, validate actual MEP solids and quantities, and run the
  test-VPS integration before any production deployment.

[M13 measurements and research](benchmark-results/M13-RESULTS.md).

### M14 — native-source work without a matching reference IFC

- [x] Standalone source-supported MEP network report: distinguish reciprocal
  connector links, flow-system memberships, electrical circuit memberships,
  unresolved references and unknown source evidence. No geometric proximity
  links or IFC quantity promotions.
- [x] Standalone IFC output self-consistency audit: validate declared identity,
  schema attributes (optional), dimensional units and takeoff agreement;
  report direct indexed-mesh degenerates and open-edge evidence separately.
  Do not conflate internal consistency with native model accuracy.
- [x] Independent source-only generator seam conformance kernel and bridge:
  bounded complete opposite-winding neighbor chain, unchanged vertices and
  non-regressing topology. Retain research-only status until full-body
  native-reference and topology gates pass.
- [x] Bounded experimental class-plan reuse: 37 actual conversions, all 148
  artifact files exact. Class-plan construction decreased 64.83%, but wall-time
  regressions/overlap prevent promotion. Preserve the experimental archive.
- [x] M15 laboratory follow-up: isolate exact reuse of identical oversized
  shared graphics closures and measure repeated native partition-walk savings
  with fixed output order and semantics. Production promotion remains gated.
- [x] M15 laboratory follow-up: inspect indexed zero-area triangles and
  duplicate facets against exact pre-writer witnesses and topology rules. No
  cleanup met the full candidate gate; MEP topology remains open.

[M14 native source and quality-tool results](benchmark-results/M14-RESULTS.md).

### M15 — source-backed geometry diagnostics and measured native-read reuse

- [x] Exact decimal degeneracy audit with sparse pre-writer binary64 witness:
  all 117,952 old warnings reproduced, 117,912 created by six-decimal
  serialization; 40 already coincident pre-writer faces withheld.
- [x] Independent duplicate position/index/winding audit: 231,198 additional
  nonzero-cross duplicate-position occurrences, zero exact-index candidates;
  preserve native normal, material and shared-body associations.
- [x] Precision sensitivity simulation: 12 decimals recover 106,464 warnings
  in suspect sets but increase exact-position boundary edges 6.81×; do not
  promote a global precision change or delete source-supported surfaces.
- [x] Bounded adjacent independent singleton closure reuse: eight walks
  avoided on each Housing trial, 6.79% wall median improvement, 124 artifact
  files exact. No-hit controls vary (Office +4.16%); archive, do not promote.
- [ ] Next: locate upstream native primitive type/object/face origins and
  measure true sliver magnitude; design a locally topology-preserving
  coordinate/primitive approach with consistent repeated-mesh identity,
  source part/material provenance and native positive/negative controls.
- [ ] Next performance: extend actual repeated native-read targeting and
  test more large fixtures; control no-hit overhead before promotion.
- [ ] Validate specific MEP geometry and standard quantity recovery with
  same-save reference IFCs. Keep reference-free findings separate from
  native geometry and estimating acceptance.

[M15 geometry/precision and performance results](benchmark-results/M15-RESULTS.md).

### M16 — local native primitive investigation

- [x] Attribute all 117,952 serialized zero-area triangles to exact native
  primitive ranges and actual emitted representation ownership; 117,912
  nonzero intrinsically, 40 intrinsically collapsed railing cylinder faces.
- [x] Quantify lost prewriter facet area: 5.469 mm² over unique serialized
  warning representations, rigorous upper bound 7.089 mm²; not a native
  surface or enclosed-volume quantity.
- [x] Local coordinate-group and diagonal experiments: 10 local refinements,
  43 individual mathematical diagonal witnesses. All withheld from writing
  IFC by stronger primitive/material/intrinsic-neighbor gates.
- [x] Exact source replay of four railing cylinder grid faces and mathematical
  trim-anchor-preserving review candidate: 40 collapsed source triangles,
  240 nonzero faces identical in coordinates and order; tiny normal alias
  discrepancy measured, strict zero-change gate not passed.
- [x] Actual opt-in Office fixture conversion: remove all 40 collapsed
  triangles from one direct railing body, all other STEP lines and all
  quantity/diagnostic/color files exact; four off/no-hit controls exact.
  Explicit full intrinsic signature required, no default promotion.
- [ ] Next: wider source-backed evaluation of regular versus saved trim
  knot alignment, actual duct-cylinder source slivers and unsupported MEP
  shapes. Keep reference-dependent geometry and quantity accuracy separate.

[M16 results](benchmark-results/M16-RESULTS.md).

### M17 — actual MEP fallback review and native interfaces

- [x] Inventory 4,856 emitted MEP occurrences across seven public models:
  87 true independent record boxes, 12 model-local native type groups.
- [x] Explicit pinned 2024 mixed WC lab: two existing box approximations
  replaced by 976 source-authored triangles each; two native placements,
  all 12,664 Qto associations and every unrelated representation preserved,
  takeoff/colors exact. Review only, not a closed surface or default feature.
- [x] Native topology/source-edge witness: 505 raw pointer-span identities,
  30 reciprocal analytic edge identities per WC; 42 of 78 boundary chains
  differ, so prioritize native shared stations over welding.
- [x] Both actual Autodesk urinal fallbacks: 52 source faces and 124 exact
  reciprocal edges/860 placed triangles each. Plane/cylinder junction
  evidence strengthened; no whole-reference validation or gate widening.
- [x] Cross-release RE1 diagnostic and independent native connector pose:
  410 exact matched IFC connector identities, 224 independent source
  frames in both exports and 199 reciprocal exported links.
- [ ] Next: 15 Hermite-only sink occurrences across two types, with exact
  source and same-save Office reference. Preserve original trim stations
  and distinguish 41 mixed Hermite/trim failures.
- [ ] Next: analytic source-edge subdivision parity on the two WC
  placements, and native-authored open facet leaf limitations. No generic
  tolerance relaxation, speculative closed-body quantities or default
  production promotion before independent acceptance.

[M17 results](benchmark-results/M17-RESULTS.md).

### M18 — curved sanitary fixture blockers and native spline evidence

- [x] Exact same-save reference identity/Body validation for all 15
  initially Hermite-only sink boxes; native reference mesh compared
  without fitted registration. All record boxes extend 780 mm too far
  below the native reference bounds, distinct from whole-body pose proof.
- [x] Actual converter global-switch negative experiment: zero selected
  bodies changed; all 15,512 representations and 13,921 Qto associations
  exact; 57 refusal-only diagnostic transitions. Eight pinned default
  artifacts exact. No default or quantity change.
- [x] All 1,735 direct source faces classified; 101 additional individual
  Hermite faces decode, but whole carriers remain incomplete. All fifteen
  have deeper GNurbSpline-related failures and 476 distinct source
  spline profiles satisfy the old structural gate.
- [x] Independent raw field/loop evidence on 122 distinct Hermite faces;
  seven exact constant omitted source patch sides are potential pole
  recovery, not permission to snap arbitrary trim edges.
- [x] Seven distinct source pole-face meshes recovered (5,033 nonzero
  triangles, conservative canonical-domain bound 0.148227 mm); independent
  seven-owner sampled native IFC comparison ≤0.143669 mm. No whole Body.
- [x] Isolated NURBS lab: 476 profile evaluators passed 3,404 independent
  numerical checks; 724 additional direct faces pass (1,334/1,735 total).
  All 15 assembled sink bodies remain partial; switch-off source outputs
  and eight actual ordinary CLI artifacts exactly unchanged.
- [ ] Join exact pole-face and spline-profile evidence, resolve the
  remaining 401 direct face failures and independently validate complete
  source carrier/IFC Body coverage before review export or standard Qto.

[M18 results](benchmark-results/M18-RESULTS.md).

### M19 — complete selected sanitary fixture visual review

- [x] Recover all 791 distinct source faces in the 15 selected public
  sinks (1,735 placed face occurrences, 74 carrier occurrences), using
  exact native source geometry and provenance, no reference geometry copy.
- [x] Independently reconstruct all 476 raw NURBS curves; resolve exact
  native endpoint continuation, pole, curved plane intersections and
  revolution trim paths. Isolated Rust pole/plane direct probe validates
  25 new distinct direct faces; source-only complete mesher fills all.
- [x] Exact same-save reference coverage for all selected source bodies,
  including explicit measured coarse-reference chord calibration.
- [x] Actual full IFC review exports: 15/15 targeted sink bodies,
  608,094 serialized source triangles, 13,921 exact Qto associations,
  15,512 exact product poses/metadata, 726 tests passed.
- [ ] Promote a general production-native implementation only after
  broader independent geometry/material/quantity and performance holdouts.
  Keep current units and no estimated quantity from open review mesh.

[M19 results](benchmark-results/M19-RESULTS.md).

### M20 — native Rust sink review and held-out source recovery

- [x] Native feature-gated rvt-ifc review path: exact current public source
  pins, complete owner/face census, source-only Rust trim/spline mesher;
  no reference file or Python IFC postprocessor at conversion time.
- [x] Actual Office8/Housing7 complete native IFC review output; all
  1,261,817 oriented triangles, including exact selected map transforms,
  preserved quantities/metadata/material graphs and diagnostics.
- [x] Twelve cross-release default models 2019–2027 exact artifact control,
  prior 2026 authored review unchanged, five invalid requests refused.
- [x] All 66 additional sanitary holdouts examined, 46 complete source bodies,
  20 mixed still partial; stricter native reference qualification and
  mesh-density reduction pending, no default promotion.
- [x] Actual mapped and direct serialized triangle parity/semantic proof
  on all15; separate kernel sample max .031492 mm, 14/15 exact winding
  pass and two reversed kernel triples on one occurrence explicitly
  reported.
- [x] Exact-owner local cache: 10.8% Office / 32.9% Housing source
  extraction probe wall reduction on two paired runs; actual cached/
  uncached native IFC artifacts exact. Default timing not faster.
- [ ] Resolve downstream kernel winding and reduce recovered mesh density
  before generalizing/potential default admission across more model types.

[M20 results](benchmark-results/M20-RESULTS.md).
