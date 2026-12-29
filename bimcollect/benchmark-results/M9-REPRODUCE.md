# Reproduce M9 native view and selected-plan QA

Run on the pinned public test fixtures; do not commit downloaded RVT/IFC
or extracted project metadata. M8 baseline commit is
`57d16040be16dfd748464f6fdb999fda1987a428`.
The M9 regression builder uses Rust 1.101.0, the locked CI profile, and
IfcOpenShell 0.9.0.post1. A system Python with `jsonschema` validates the
Draft 2020-12 schema in addition to the independent data assertions.

Set `BASELINE` and `CANDIDATE` to local checkouts, `FIXTURES` to a writable
local output/test-data root, and `PY` to a Python virtualenv with
`ifcopenshell==0.9.0.post1`. Build the executables (separate checkouts):

```sh
cd "$BASELINE"
cargo build --locked --profile ci --features unstable-research --bin rvt-ifc --bin rvt-views --bin rvt-sheet
cd "$CANDIDATE"
cargo build --locked --profile ci --bin rvt-ifc --bin rvt-views --bin rvt-sheet
bash bimcollect/fetch_m9_fixtures.sh "$CANDIDATE" "$FIXTURES"
```

Keep immutable baseline and candidate executable copies outside each
checkout while rebuilding. The feature-built baseline `rvt-ifc` may have
a different executable SHA than M8's default build, but all output
artifact hashes must still exactly match M8. Use the independent runners:

```sh
args=(--fixture-root "$FIXTURES" --repo "$CANDIDATE" \
  --historical-results "$BASELINE/bimcollect/benchmark-results" \
  --stable-oracle "$BASELINE/bimcollect" --jobs 2)
for mode in prior-off prior-on; do
  "$PY" "$CANDIDATE/bimcollect/run_m9_regression.py" convert "${args[@]}" \
    --mode "$mode" --binary "$BASELINE/target/ci/rvt-ifc" --allow-baseline-feature-build
done
"$PY" "$CANDIDATE/bimcollect/run_m9_regression.py" audit "${args[@]}" \
  --mode prior-on --allow-baseline-feature-build
for mode in candidate-off candidate-on; do
  "$PY" "$CANDIDATE/bimcollect/run_m9_regression.py" convert "${args[@]}" \
    --mode "$mode" --binary "$CANDIDATE/target/ci/rvt-ifc"
done
"$PY" "$CANDIDATE/bimcollect/run_m9_regression.py" audit "${args[@]}" --mode candidate-on
"$PY" "$CANDIDATE/bimcollect/run_m9_views.py" prior "${args[@]}" \
  --binary "$BASELINE/target/ci/rvt-views" --extra-api-fixture
"$PY" "$CANDIDATE/bimcollect/run_m9_views.py" candidate "${args[@]}" \
  --binary "$CANDIDATE/target/ci/rvt-views" --extra-api-fixture
```

Selected-plan baseline fixtures and independent actual geometry audit:

```sh
mkdir -p "$FIXTURES/preview-baseline"
(cd "$FIXTURES/preview-baseline" && \
 SOURCE_DATE_EPOCH=946684800 "$BASELINE/target/ci/rvt-ifc" "$FIXTURES/views-2020/model.rvt" \
  --mode geometry --revit-property-sets -o model.ifc --diagnostics diagnostics.json --takeoff-report takeoff.json && \
 "$BASELINE/target/ci/rvt-sheet" "$FIXTURES/views-2020/model.rvt" -o generic.svg)
"$PY" "$CANDIDATE/bimcollect/run_m9_preview.py" --fixture-root "$FIXTURES" \
  --binary "$CANDIDATE/target/ci/rvt-sheet" --nonzero
"$PY" "$CANDIDATE/bimcollect/audit_viewports_api.py" "$FIXTURES/views-2020" \
  "$FIXTURES/candidate-views/views-2020-api.versioned.json"
"$PY" -m unittest discover -s "$CANDIDATE/bimcollect" -p 'test_*.py'
```

The native preview is a cut-and-crop geometry preview. The direct Revit
API fixture independently verifies native sheet/viewport metadata and
selected crop projections, **not** exact plotted Revit linework,
visibility, annotation graphics, or whole-view element membership. The
synthetic generator and actual IFC tessellation independently corroborate
selected section geometry. The candidate may safely omit unsupported
bodies, unresolved levels or non-native geometry rather than infer them.
