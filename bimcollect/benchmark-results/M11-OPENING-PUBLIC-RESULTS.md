# M11 strict opening review: public regression results

The opt-in mixed 2024-save/2023-layout opening witness is additive review
evidence only. It cannot feed the standard quantity recovery producer.
See the [source audit and exact identity contract](../M11-OPENING-DIMENSION-AUDIT.md).

## Actual conversion regression

Built the candidate with Rust 1.101.0, locked `ci` profile, default features,
Linux x86-64. Rebuilt the M10 baseline to its exact recorded binary SHA-256.
The [M10 results](M10-RECOVERY-RESULTS.json) pin all input and artifact bytes.
The [M11 aggregate](M11-OPENING-PUBLIC-RESULTS.json) records actual candidate
IFC, diagnostics and takeoff hashes for each public same-save model pair.

| Outcome | Actual result |
| --- | ---: |
| Public RVT/native IFC paired input pins verified | 25/25 |
| Default IFC, diagnostics, takeoff artifacts equal to M10 | 75/75 |
| Opt-in IFC, diagnostics, takeoff artifacts equal to M10 | 75/75 |
| Previous standard IFC quantities or geometry changed | 0 |
| Unapproved review-only changes on public pairs | 0 |

Candidate executable SHA-256:
`bd28687ae18ef82851bde8904703ef1f7de9da02f7f2252b712a39534a51fecb`.
Aggregate SHA-256:
`1023e130f4b2b72b104ee2a19c5e756e8e602d81563b70e648f9cc8ce73eb31f`.
Exact bytes preserve the independently measured M10 public reference
and quantity evidence; they are not new accuracy claims. The mixed-layout
positive witness is separately validated locally on the actual source
and actual generated IFC, with an independent raw owner census and delta
audit. Its derived private reports and model artifacts are not published.

The 2026 house/office holdouts independently corroborate all 29 selected
opening identities, 58 native nominal dimensions and 29 same-source
rectangular areas against their explicit same-save native IFC Qto values
(87/87). All 87 already existed before this milestone; do not count them
as new standard quantities. A separate 2023 local-only reference lacks
explicit standard Qto; 36/38 strictly accepted nominal property values
match, while two instance values are withheld for ambiguous stored scope.
A nominal native property is not an independently verified standard Qto.

## Reproduce the public gate

Use the pinned fixtures restored by `bimcollect/fetch_m9_fixtures.sh`, a
candidate and exact M10 baseline binary, and the optional source witness
probe. Install IfcOpenShell 0.9.0.post1 in the audit environment.

```sh
python bimcollect/run_m11_opening_regression.py "$FIXTURES" \
  --binary "$CANDIDATE_IFC" --baseline "$M10_IFC" \
  --probe "$OPENING_WITNESS_PROBE" --output-root "$NEW_OUTPUT_DIR" --jobs 2
```

The gate will reject any changed default bytes or opt-in IFC/diagnostics
and independently audit any opt-in takeoff-only changes against raw
source witnesses before accepting them. No public takeoff deltas occurred
in this run, so the source probe was not invoked by this regression runner.
The separate positive source audit verifies every review alternative,
conflict and coverage recomputation without permitting standard quantity
change. Fourteen Rust source-contract tests, 22 Python source-audit tests
and five independent delta tests passed. Keep native/reference source and
generated artifacts in authorized local test directories; publish only
source, synthetic tests and approved public aggregate results.
