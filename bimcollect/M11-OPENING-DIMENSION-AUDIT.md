# M11 opening dimensions: verified native source and mixed-release type aliases

This stage audits native Revit built-in nominal dimensions before the ordinary decoder deduplicates parameter IDs. It does not infer IFC quantities from nominal values, overall sizes, or opening bounds.

## Production opt-in (review-only)

An actual mixed save/layout case (Revit saved 2024, underlying native record layout 2023) identified a valid distinction between the master type and the symbol variant which draws an opening. If and only if all current identities, owner pointers/slots, and both source dimensions are corroborated, `--recover-quantities --takeoff-report ...` can add the three review-only alternatives:

* `native_master_drawn_agree_nominal_width`
* `native_master_drawn_agree_nominal_height`
* `native_master_drawn_agree_nominal_rectangle_area`

The source is `current_native_master_and_drawn_symbol_nominal_double_agreement`. Values are SI, not evaluated instance measurements; the area is a nominal rectangle calculation. The producer runs **after** standard quantity recovery so these alternatives cannot change Qto, property sets, geometry, IFC identity, units, or existing quantities. Default conversion is unchanged. Previous review alternatives are kept, and any disagreement is represented by the normal conflict-field mechanism.

The gate requires: exact actual mixed save/layout; unique emitted numeric occurrence tag; native current FamilyInstance root ID; exactly one native InstanceInfo/drawing symbol; actual IFC-type numeric ID equals that distinct drawing symbol; current drawn FamilySymbol's m_masterId explicitly names the current master FamilySymbol; same positive native family ID; no own raw Width or Height observations on the occurrence, including unresolved slots; unique validated positive Double Width and Height on both native master and drawn symbol; exact raw value equality in both dimensions. An unresolved own slot, duplicate raw source, stale type, conflicting drawn size or unsupported pointer means no addition. No stored type measurement is silently called an effective instance or standard IFC Qto.

## Reproduce the source audit

Build using the same pinned source and Rust version as the converter:

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m11_opening_dimensions
cargo test --locked --profile ci --lib native_opening_dimension_witness
python -m unittest discover -s bimcollect -p test_audit_m11_opening_dimensions.py
```

Produce a generated IFC and its JSON takeoff; preserve native parameter evidence:

```sh
SOURCE_DATE_EPOCH=946684800 target/ci/rvt-ifc input.rvt -o candidate.ifc \
  --mode geometry --revit-property-sets --takeoff-report takeoff.json --recover-quantities
python bimcollect/audit_m11_opening_dimensions.py prepare takeoff.json ids.json
target/ci/examples/probe_m11_opening_dimensions input.rvt ids.json > census.json
python bimcollect/audit_m11_opening_dimensions.py audit \
  takeoff.json candidate.ifc census.json opening-audit.json
```

The audit stage uses IfcOpenShell and the existing dimensional quantity oracle. The prepare stage has no third-party Python dependencies. The Rust probe does not require Revit or Autodesk cloud services. For an independently validated same-save native IFC export, pass `--reference original.ifc`. A separately verified native Revit property (not an IFC Qto) can be compared by an explicit exact Pset/property name triple, e.g. `--native-reference-pset Dimensões --width-reference-name Largura --height-reference-name Altura` on the locally held Portuguese Revit 2023 reference. Do not infer names from arbitrary translations or assume reference identity from filenames.

The separate source audit also reports a master nominal type value even if the currently drawn type lacks a corresponding dimension or differs. It explicitly labels it `master_type_nominal_not_effective_instance`, not an occurrence/standard Qto. The opt-in production producer is stricter: both master and drawn must independently agree exactly and both dimensions must resolve, otherwise it emits no alternatives.

For an isolated opening-only A/B using identical options and fixed source time, folders with `model.ifc`, `takeoff.json`, `diagnostics.json` and optional `colors.json` can be verified:

```sh
python bimcollect/audit_m11_opening_alias_delta.py m10_dir m11_dir census.json
```

This refuses any non-takeoff artifact byte difference, standardized Qto changes, previous review/evidence changes, unexpected review rows, and inconsistent conflict or coverage counts. Do not use it to approve unrelated geometry changes.

Use the tool locally on the exact same RVT used to create the IFC/takeoff. The audit does not cryptographically authenticate arbitrary independent files. Source and derived local reports may contain confidential element IDs and measurements; do not publish private model data or the local-only unlicensed 2023 test pair. Only source, synthetic tests, and approved public aggregate results belong in the repository.
