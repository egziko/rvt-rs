# Reproducing M7 regression results

Use the same local public model bytes, fixed epoch, Rust 1.101.0 locked
default-feature `ci` profile, and IfcOpenShell 0.9.0.post1. Build baseline
at `b4cdf2f5d6a4b17a52a25fd3ae8052fc6d948778` and candidate in separate
checkouts. Do not copy public or private model bytes into the repository.

```sh
cargo build --locked --profile ci --bin rvt-ifc
python -m venv /tmp/rvt-qty-venv
/tmp/rvt-qty-venv/bin/pip install ifcopenshell==0.9.0.post1
bash bimcollect/fetch_m7_fixtures.sh "$PWD" /tmp/m7-fixtures all
```

Set `BASELINE` and `CANDIDATE` to the absolute checkout paths and
`FIXTURES` to the absolute fixture root. Keep distinct baseline/candidate
binary paths. The script verifies historical SHA-256, exact previous
recovery entry evidence, conventional quantity counts, semantic non-Qto
graphs and independent per-method reference geometry.

```sh
PY=/tmp/rvt-qty-venv/bin/python
FIXTURES=/tmp/m7-fixtures
run() {
  "$PY" "$CANDIDATE/bimcollect/run_m7_regression.py" "$@" \
    --fixture-root "$FIXTURES" --repo "$CANDIDATE" \
    --historical-results "$BASELINE/bimcollect/benchmark-results" \
    --stable-oracle "$BASELINE/bimcollect" --python "$PY" --jobs 2
}
run convert --mode prior-off --binary "$BASELINE/target/ci/rvt-ifc"
run convert --mode prior-on --binary "$BASELINE/target/ci/rvt-ifc"
run audit --mode prior-on
run convert --mode candidate-off --binary "$CANDIDATE/target/ci/rvt-ifc"
run convert --mode candidate-on --binary "$CANDIDATE/target/ci/rvt-ifc"
run audit --mode candidate-on
"$PY" -m unittest discover -s "$CANDIDATE/bimcollect" -p 'test_*.py'
```

The separate two Revit 2019 controls in the holdout report were run on
the same binaries with the exact CLI options, once default and once with
`--recover-quantities`, independently checking the exported reference
identity, quantities and non-Qto geometry. They are outside the unchanged
11-pair core denominator. The result files contain aggregate source pins
and output digests, not the model data.
