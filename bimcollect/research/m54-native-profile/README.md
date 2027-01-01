# M54 native record and partition-recovery performance research

This directory is an isolated experiment, **not referenced by the ordinary
converter or production worker**. The baseline is the exact M52 schema-4
runtime, branch commit `021053a95b35b6395d2d9a48662057b513f8c495`; M53 adds
only research. The previous M53 marker scan was not a meaningful overall
speedup. This work measures actual native parsing and recovery stages first.

- `instrumentation.patch`: temporary normal CLI instrumentation. It reports
  aggregate timings and call counts only under `--profile-timings`, with
  optional existing progress callbacks giving the partition-recovery section
  boundaries. It is for a disposable local source tree, never production.
- `candidate.patch`: isolated removal of a redundant full raw type-material
  scan, guarded by unchanged complete cached partition-copy identity. No
  quantity or material interpretation changes.
- `candidate-testgen.py`: extracts the exact candidate cache-witness methods
  into a small synthetic test harness; five tests cover identity preservation,
  no retained strong references, missing/reallocated (even equal bytes),
  reordered/changed inventory, unread input, and pre-refinement membership
  equivalence. This tests only the guard, not a full Revit reader; the actual
  CLI parity suite separately exercises the full converter.
- `material-pass-probe.rs` / `room-projection-probe.rs`: stand-alone probes
  linked to the existing feature library for repeat raw pass and projected
  room-height graph measurements. No raw model IDs/coordinates are emitted.
- `room-stage-probe.rs`, `data-object-cost-probe.rs` and `room-block-probe.rs`: independent warm sub-step and cold data-object-table attribution, and an exploratory scalar block candidate kept unmerged.
- `benchmark.py`: generic exact-fixture pinned, quiet-host repeat runner.
- `public-results.json`: aggregate timing, source hashes, artifact parity and
  proof counts. It contains no model data.
- `REPORT.md`: measured result, limitations and recommendation.

## Reproduce locally

Use a disposable source-only checkout at the exact baseline commit, the
pinned official Rust 1.101.0/Cargo.lock dependency set, and the existing CI
profile. Build original `cargo build --locked --offline --profile ci --bin
rvt-ifc` and preserve that binary. Build a separate instrumented checkout
applying `instrumentation.patch`; run actual CLI with fixed
`SOURCE_DATE_EPOCH=0` and:

```sh
rvt-ifc PUBLIC_MODEL.rvt -o model.ifc --mode geometry \
  --diagnostics diagnostics.json --element-provenance --export-decisions \
  --takeoff-report takeoff.json --color-report color.json \
  --recover-quantities --profile-timings
```

Keep all raw artifacts/logs private and compare their SHA-256 hashes exactly
against the original. The instrumentation writes `m54-native-probe:` and
`m54-section-probe:` JSON lines to stderr. The former counts elapsed nested
scopes within decode/build; the latter records existing `PartitionRecovery`
progress markers and microseconds since export start. Derive adjacent-section
durations from the first occurrence of each marker; do not infer durations
for missing markers or treat nested timings as additive. The launch without
section callback provided the detailed native scope results; the callback
build supplied separate section analysis. Both produced exact artifacts.

From another baseline checkout apply `candidate.patch`, build the **normal**
CLI with unchanged profile and compare to uninstrumented normal baseline.
Use the exact public fixture SHA-256 from the results JSON and quiet AB/BA
pairs, with the same arguments, epoch and output filenames for both. Warm up
once and run six alternating pairs per fixture, using Linux wait4 wall time,
user+system CPU and peak RSS. Refuse any artifact mismatch or failed normal
run. Test recovery-off as well and include budget-limit refusal/partial
controls. The included generic runner pins M54 artifact digests and public inputs, and requires quiet-host confirmation. Use `benchmark.py --baseline /path/to/A --candidate /path/to/B --source office=/path/to/office.rvt --source housing=/path/to/housing.rvt --source villa=/path/to/villa.rvt --source rooms-2025=/path/to/rooms.rvt --pairs 6 --confirm-quiet --out /fresh/local/output`.

For synthetic method tests, copy `candidate-testgen.py` beside a
`candidate/` source-only checkout containing the patch, invoke it, and
compile/run the resulting test harness using `rustc --edition=2024 --test`.
For the standalone probes, link `rustc --edition=2024 -O` against a
matching feature-enabled rvt library, with its exact Cargo dependencies
(`-L dependency`, `--extern rvt`, `--extern anyhow`, and for the graph/room-stage probes
`--extern serde_json`, for the room-block probe `--extern memchr`). The room probe accepts positive numeric source room
IDs selected locally from the actual IFCSPACE takeoff rows. It compares full
and projected graph identities, statuses, class/order/spans, edges, face
counts and height bits. Do not publish input IDs or raw outputs; the two
probes output aggregate counts and timings.

Sources: the exact previously pinned Nordic BIM4LCA 2024 office and housing
terrain models (CC BY-SA 4.0), Villa Savoye 2026 (CC BY 4.0), and Apache-2.0
Revit 2025 room/stair and other public author fixtures. Their metadata was
audited separately for quantity qualification; this benchmark only checks
byte-for-byte converter parity, not truth of underlying quantities.
