# M24 native shaft quantity withholding (Revit 2027, one measured rectangular shaft)

The public structural fixture from The-Studio-of-Sadiq/Prefab-RCC-feasibility-in-BD is pinned in the M24 public corpus. Its Revit ContentGUID matches the Autodesk IFC but native Unique Document GUID/IFC VersionGUID do not; the reference is a same-content, cross-version diagnostic and contains no IfcElementQuantity. It does **not** establish same-save reference quantities.

## Native source proof

Actual current owner/route read: 9,069 unique 40-byte ElemTable rows, one native ShaftOpening and one owned VarSketch. Its 15 exact current children are four CurveElem (OST_SketchLines/owned boundary), a SketchPlane and ten LinearDimString annotations. All 27 selected source owners (shaft, sketch, 15 children, ten floor hosts) have complete bounded channel-102 graphs, the exact current routing and owner classes, and no unread streams or off-route current records. Exact four native line records and one current sketch member list form a rectangular shaft; the ten native Floor records explicitly reference both shaft and sketch and contain that shaft cross section within its vertical interval. Historical floor records lack these associations.

The first combined candidate conservatively refused because it expected all sketch-owned children to be curves. Its outputs remained byte-identical to M23 in both recovery modes. The corrected v2 gate selects precisely the four actual sketch-line owners, accepts the other bounded current children only as explicitly verified plane/dimension classes, and retains the remaining current-source/route/ownership/frame/geometry guards. No geometry or relationship reconstruction is enabled. Multiple shafts, ambiguous owners, layout disagreement and unsupported boundaries remain outside the measured lane.

## Actual M24 v2 validation

Feature binary SHA-256 `8e75d77d49ed0734b1266f8931607fa9459d9437194b40d5f1837ed01b2cefaa` vs exact prior M23 feature `5ffd2176e1497ab125cb0e44edf52235ef3ca65fa1267b4dce086a2b329441d8` on fixed same-flags source. With recovery OFF and ON independently:

- The identical ten current floor hosts each had a false exported NetVolume of 45 m³ in M23 despite their already-cut saved mesh. M24 withholds exactly those ten standard quantity values and retains each prior GrossArea 300 m², Depth 0.15 m and GrossVolume 45 m³.
- All other typed Qto and 40,632 (OFF) / 40,672 (ON) canonical IFC forward-entity fingerprints are exact after removing only the ten intended NetVolume leaves. All 12,205 root GUID/class pairs and 681 product GUID/Tag pairs preserved. No new void relationships or geometry changes.
- All 1,440 host kernel world-oriented triangle triples exactly match between the prior and corrected export, 90 shaft-interior rays remain empty and 40 material-control rays remain positive in each pair. Saved cut volume 44.55 m³. No double-cut.
- The existing takeoff review-only alternative path now exposes `closed_saved_mesh_net_body_volume` at 44.55 m³ on the ten missing target fields; max abs delta to independent IFC geometry kernel 3.98e-13 m³. Every alternative explicitly requires review. Neither automatic recovery nor ordinary conversion promotes these values to standardized Qto.
- Only the ten target takeoff rows changed. Profiled slab fields reported 30→20, missing 90→100, with review alternatives 20→30; all other scoped coverage is unchanged. Colors and diagnostics are byte-exact.
- The existing `shaft_opening_not_cut` diagnostic reason denotes withheld explicit profile-void operation, not proof that the already-cut saved body is geometrically whole; no broad assertion of all historical diagnostic semantics.

The source and IFC audits are intentionally limited to this exact fixture. Native opening relationships, general multi-shaft/other-release handling and independently qualified authoritative net volume remain unproven.

## Reproduce

1. Obtain the M24 exact pin fixture using the public corpus fetch/verify scripts. Generate current source-owner evidence with the existing reference-owner probe. Retain model files, raw source rows and generated IFC/sidecars privately.
2. Build `probe_shaft_guard.rs` as a feature-enabled companion Rust example or direct link against the exact trusted feature-enabled parser (with anyhow and serde_json). Run it on the pinned RVT and redirect stdout to a private JSONL. Run `audit_m24_shaft_source.py INPUT.rvt PRIVATE.jsonl AGGREGATE.json`; no source IDs or raw coordinates enter the aggregate. Four helper tests in `test_audit_m24_shaft_source.py` cover malformed rectangle and floor containment refusal.
3. For each M23/M24 binary and each recovery mode, run `run_m24_shaft_actual.py BINARY INPUT.rvt NEW_OUTPUT --binary-sha256 VERIFIED_BINARY_SHA`, additionally `--recover-quantities` for recovery ON. Fixed epoch, identical geometry/pset/provenance flags and bounded process limits. Use a fresh output directory each time.
4. Run `audit_m24_shaft_actual.py INPUT.rvt REFERENCE.ifc OWNER_PRIVATE.jsonl M23_OFF_DIR M24_OFF_DIR M23_ON_DIR M24_ON_DIR NEW_AGGREGATE.json --candidate-sha256 VERIFIED_M24_BINARY_SHA`. It independently checks exact typed quantity associations, complete forward graph, takeoff delta and actual kernel triangles/rays. The pinned M23 ordinary artifact digests match the earlier corpus source and output report.

Publish only this documentation, the reproducible scripts/tests and sanitized aggregate JSONs. Raw models, source-probe rows and exact per-owner reports remain local.
