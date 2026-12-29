# Reproducing M8 missing-only regressions

Public models only. The base fork commit is
`90b11044aec81a5577951518b238ae73568606c9`.
Use separate frozen baseline and candidate checkouts. Build the exact baseline
with Rust 1.101.0, locked cargo dependencies, CI profile and default features,
in the same Linux x86_64 environment. Its verified SHA-256 is
`b1ab100355536c16e88a2d440f4eec87843ecc7beef13574edca9c079f67092a`.
Do not substitute another executable. Copy both binaries to immutable paths
before running if sharing a target directory.

Set `BASELINE`, `CANDIDATE`, `FIXTURES`, `BASELINE_BIN`, and `CANDIDATE_BIN`
to absolute paths. The fetcher reads the public model manifests at pinned
revisions and verifies every artifact SHA-256 and size. The two 2019 controls
are from the M7 controls JSON. The optional 25th fixture is the separate
2027-office public source pair from the holdout manifest; it is not part of
the 11-model historical core denominator.

```sh
bash "$CANDIDATE/bimcollect/fetch_m8_fixtures.sh" "$CANDIDATE" "$FIXTURES" all
python -m venv "$FIXTURES/venv"
"$FIXTURES/venv/bin/pip" install ifcopenshell==0.9.0.post1

PY="$FIXTURES/venv/bin/python"
RUN="$CANDIDATE/bimcollect/run_m8_regression.py"
common=(--fixture-root "$FIXTURES" --repo "$CANDIDATE" \
  --historical-results "$BASELINE/bimcollect/benchmark-results" \
  --stable-oracle "$BASELINE/bimcollect" --python "$PY" \
  --extra-office-2027 --jobs 2)

"$PY" "$RUN" manifest "${common[@]}"
"$PY" "$RUN" convert "${common[@]}" --mode prior-on --binary "$BASELINE_BIN"
"$PY" "$RUN" convert "${common[@]}" --mode prior-off --binary "$BASELINE_BIN"
"$PY" "$RUN" audit "${common[@]}" --mode prior-on
"$PY" "$RUN" convert "${common[@]}" --mode candidate-on --binary "$CANDIDATE_BIN"
"$PY" "$RUN" convert "${common[@]}" --mode candidate-off --binary "$CANDIDATE_BIN"
"$PY" "$RUN" audit "${common[@]}" --mode candidate-on
"$PY" -m unittest discover -s "$CANDIDATE/bimcollect" -p 'test_*.py'
"$PY" "$CANDIDATE/bimcollect/summarize_m8_run.py" \
  "$FIXTURES/audit-candidate-on.json" "$CANDIDATE/bimcollect/benchmark-results" \
  --historical-results "$BASELINE/bimcollect/benchmark-results" \
  --binary-sha256 "$(sha256sum "$CANDIDATE_BIN" | cut -d' ' -f1)" \
  --m7-commit 90b11044aec81a5577951518b238ae73568606c9
```

For exactly the 24 historic public pairs, pass `historical` to the fetcher and
remove `--extra-office-2027` from the common arguments. For the extra control,
the runner requires fresh prior-on and prior-off from the exact pinned M7
baseline; its new default and opt-in outputs are then compared to those,
rather than claiming its default artifacts were part of M7 history.

The runner refuses altered default artifact hashes, prior quantities, existing
recovery provenance or supplemental evidence, and checks the non-quantity IFC
graphs. The candidate additions must be missing-only and conform to the
conventional explicit-reference or strict independent geometry oracle. New
reference-geometry checks are additional gates. Documented reference defects
and geometry-only physical measures remain separate from conventional Qto
completeness. The report files contain aggregate counts and tested hashes, not
public model files or element-level private data.
