# M26 — actual normal production-stage profile (baseline only)

All five public pinned RVT exports were made sequentially with the final M24 ordinary GNU executable and fixed SOURCE_DATE_EPOCH=946684800, geometry, diagnostic/provenance/takeoff/color and profile flags. The three ordinary options exactly match every prior historical artifact (12/12 hashes), the two combined flags (`--revit-property-sets --revit-set-placement --recover-quantities`) establish new same-option baseline evidence only. For combined options the existing ordinary artifact hash is not the oracle; all eight newly observed hashes and local outputs are recorded for a future exact paired comparison, not release-qualified. The runs used one process at a time; CPU affinity 9, measured one-minute load 0.36–0.94, but no guarantee of physical host isolation. No new code and no speed-up claim.

Normal executable SHA-256: `25e2a833f7386fa014a0bcb258fed32299dbb9fe1bb1cd4dc7cf1f89921aa7c2`; final M24 normal release evidence SHA `3df526cd567e9dbb8e0ff02dfe4353e5eb12e242f427f4b2770cb99db3d4c527` (29/116 exact and no errors). See aggregate for all input pins, flags, four artifact digests, peak RSS, load measurements and timings.

| Case | Wall s | CPU s | RSS KiB | Decode/build s (% CLI) | Saved mesh s | Native psets s | Finalize s | STEP s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Office | 43.089 | 47.392 | 1,116,592 | 32.798 (76.4%) | 4.080 | 3.053 | 0.082 | 1.230 |
| Housing | 29.388 | 31.200 | 1,061,932 | 22.900 (78.1%) | 4.249 | 1.210 | 0.013 | 0.321 |
| HVAC | 36.237 | 40.730 | 1,516,304 | 22.398 (62.0%) | 2.097 | 9.833 | 0.019 | 1.566 |
| Housing combined placement | 34.324 | 36.283 | 1,056,440 | 25.793 (75.3%) | 4.573 | 1.247 | 1.574 | 0.362 |
| Office combined placement | 46.444 | 50.981 | 1,109,660 | 29.320 (63.4%) | 3.906 | 2.962 | 6.496 | 1.640 |

Combined-placement finalize includes attachment plus other operations; do not equate the entire stage or observed difference to one operation or a measured overhead.

Ordinary three summed CLI timings: decode/build 78.096s (72.0%), native psets 14.096s (13.0%), saved mesh 10.426s (9.6%), STEP 3.117s (2.9%), remainder small. This is an aggregate description of these three runs, not a workload-weighted production average.

**Recommend:** prioritize finer instrumentation inside decode/build, then bounded deterministic native record decode parallelism if that is the actual hotspot; avoid global cache widening, maintain stable partition/caller order, cancellation, hard process budgets and exact artifact comparisons. HVAC pset attachment is the strongest secondary hotspot (~27% CLI); independently investigate native read/definition traversal reuse without changing selected-owner/failure semantics. Explicit placement's finalization lane is worth separately instrumenting, especially office. Housing saved mesh is a secondary target (~14.5%). STEP serialization is not the leading latency target (1.1–4.3% ordinary); output-size optimizations may still matter for transfer/storage but require separate evidence.

All three historical matching generated artifact sets were removed only after comparing hashes; the two new combined-option outputs remain local, never publish raw IFC/sidecars/model data. Resource caps: 4GiB virtual memory, 512MiB per file, 300s CPU/wall, 1.25GiB free reserve. Combined run additionally required previous observed output bytes plus 64MiB margin before launch. Both completed with reserve intact. Single observations cannot establish repeatable conversion speed improvement or p95. A future candidate must satisfy multiple quiet paired same-option exact runs with memory/cancellation checks.

Reproduction: `run_profile.py` and `run_combined.py` in the local M26 investigation directory reuse the existing M25 benchmark child/pin helpers, with historical normal expected-hash verification. Run profile first in an empty local output directory, combined only after the historical gate succeeds and reserve permits; rename output directory or adapt fixed path to avoid replacing an existing result.
