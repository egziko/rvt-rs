# M52 required-marker scan (research only)

This is an isolated, unmerged performance experiment. No files here are imported or invoked by the ordinary converter, viewer, production worker or quantity recovery pipeline. It proves a simpler selective scanner and exact parity on the documented public controls, but does not establish repeatable meaningful end-to-end speedup.

- `candidate.patch`: complete source diff, including two deterministic differential tests. Applies to the runtime source in M49 `c8060a6cc48af967c4e7b5e7dd98e255421509bc` (M50/M51 changed only research/documentation); do not apply to a live deployment.
- `BENCHMARK.md`: measured evidence, limitations and decision.
- `public-results.json`: aggregate actual run metrics/hashes from the approved licensed public fixtures, without source coordinates, native IDs or model content.
- `benchmark.py`: generic local repeat procedure for the exact public inputs pinned in the paired report; no download, no network, no automatic promotion.

Reproduce in a disposable source-only checkout using the exact locked compiler and dependencies:

1. Build the unmodified source with `cargo build --locked --offline --profile ci --bin rvt-ifc`; preserve that normal CLI as the baseline.
2. From a separate disposable checkout of the same source pin, apply `git apply /path/to/candidate.patch`. Run `cargo fmt --check` as applicable and `cargo test --locked --offline --profile ci --lib marker_scan_tests` to exercise the two included differential tests; build the normal candidate with the same command/profile. The experiment's source tests were also run through a direct extracted routine linked to the unchanged original decoder. The standalone candidate build and all actual CLI tests ran successfully.
3. Obtain the public licensed input fixtures independently; verify exact SHA-256 in `public-results.json`. Do not use or upload private customer models. On a quiet machine, use `benchmark.py --baseline /path/to/A --candidate /path/to/B --source office=/path/to/office.rvt --source housing=/path/to/housing.rvt --source villa=/path/to/villa.rvt --source rooms-2025=/path/to/rooms.rvt --pairs 4 --confirm-quiet --out /fresh/local/output`. An independent repeat for Villa uses only the villa source, six pairs and `--candidate-first`. The script prints aggregate timing plus four-artifact hash parity and leaves warmup outputs/logs locally; never publish those model artifacts.
4. Treat the result as limited scanner evidence, not a production release decision. Leave default runtime untouched unless a separately authorized candidate passes all production gates and a meaningful repeated acceleration is established.

The exact public references were BIM4LCA Nordic Office/Housing architecture terrain files (CC BY-SA 4.0; only already-authorized public data used), the independently identified Villa Savoye Revit 2026 pair, and the public author-uploaded Revit 2025 room/stair examples (Apache-2.0; `research/r2025-models.tsv` pinned archive SHA `8673d803fb0b9b6aa20d08448eeed16eb34222566bfaf7a2dc761c064dc30d6a`). The scripts require exact inputs, not names alone.
