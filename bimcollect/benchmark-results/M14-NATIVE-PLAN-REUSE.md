# M14: bounded native class-plan reuse (research-only)

The implementation is isolated from the default exporter. It does not skip a
native record read or deliberately change geometry, quantities or IFC output.
The exact artifact gate tests that claim.
The previous branch's decoder experiments remain separate. The target is one
repeated form of setup work identified in the native reader: class plans are
constructed once per graph class and exact field projection **within** each
native-record pass; M13 starts a fresh PlanCache for every pass. The experiment
keeps these immutable plans across sequential passes of one export.

## Exact scope and safety

- Build with `unstable-research` on a native target. Use
  `RVT_PERF_REUSE_NATIVE_PLANS=1` to opt in explicitly. Ordinary builds and
  the ordinary path are unchanged; WASM has no experiment.
- Scope is one synchronous export and exact RevitFile identity. The identity is
  only a pointer-derived key; it is never dereferenced. Nested/different-file
  passes cannot acquire the leased cache. A failed/aborted pass drops the
  retained cache, and later passes fall back to independent caches. The whole
  cache is dropped on completion/error or when the export scope unwinds.
- The cache retains *schema-derived plans*, not record bytes, decoded objects,
  private parameter values, geometry or inferred quantities. Its existing
  exact schema SHA-256 and ordered projected field lists remain the cache key.
  Every cached plan still checks its applicable recursion-depth bound.
- Retained cost is 256,000 under the existing PlanCache accounting model
  (roughly 15 MiB estimated by the existing ~60-byte/unit estimate,
  **not a hard measured allocation byte limit**). Existing projection-count,
  class-tag and decoder graph budgets are unchanged.
- `RVT_PERF_PLAN_STATS=1` writes scoped count-only JSON to stderr, allowing
  equal option comparisons. It counts construction attempts on plan misses,
  warm-cache passes, cache clears, and maxima of end-of-pass entries/cost.
  These are not reductions in native records, partitions or I/O. Count
  conclusions should use complete matched passes; incomplete scopes cannot
  establish a mechanism count for all work.

## Reproduce

In an isolated copy of the exact M13 checkout (`013b02eaccc4efa56bdbefc3ea701ab1bff0f9cc`), apply the archived patch. Do not apply it to production. Use the exact same `unstable-research` binary for off/on timing pairs, the
same public RVTs and options, alternating AB/BA order, with all four artifacts
(IFC, diagnostics JSON, takeoff JSON, native colors JSON) byte-identical at a
fixed SOURCE_DATE_EPOCH. An optional immutable M13 binary checks output
identity only, not timing (different build feature sets).

```sh
patch -p1 < bimcollect/research/m14-native-plan-reuse.patch
cargo build --locked --profile ci --features unstable-research --bin rvt-ifc
python bimcollect/benchmark_m14_plan_reuse.py \
  --binary target/ci/rvt-ifc --default-binary /path/to/m13/rvt-ifc \
  --out-dir /path/to/new-local-result-dir --repeat 3 /path/to/public-a.rvt /path/to/public-b.rvt
```

The benchmark uses Linux wait4, times complete conversions (excluding
artifact hashing), records CPU and peak RSS, captures stage times and every
sample, and fails on any artifact drift. `--placement`, `--provenance`,
and `--recover` are separate same-option correctness controls that should
never be mixed into timings of a differently configured run.

The actual same-binary observations and counts go below. A drop in construction
attempts establishes avoided work but is not itself a conversion speed claim;
report wall, CPU and RSS repetitions, note overlap or regressions, and keep the
research toggle default-off unless a broader repeated model gate succeeds.
No native IFC reference is needed for this exact-output performance experiment.


## Actual measured result (do not promote)

Five pinned public RVTs, seven fixture/configuration groups, 37 actual conversions
(13 repeat timing pairs, two combined-flag single pairs and seven immutable
M13 controls), 148 artifact files all byte-identical within each group. The
combined-flag controls enabled recovery, set placement, provenance and export
decisions. All measured native passes completed without cache eviction. The
standalone exact wrapper with a PlanCache API stub passed both lifecycle
contracts (scope ownership/nesting and failure-drop); that stub is not a
real native graph test. The actual compiled IFC CLI gates are the evidence
for real decoding/outputs.

| Fixture | Plans off → on | Wall median off → on | CPU median off → on |
|---|---:|---:|---:|
| RE1-Mechanical.rvt | 1,536 → 868 | 1.091 → 1.094 s | 1.111 → 1.093 s |
| RE1-Plumbing.rvt | 1,366 → 740 | 1.051 → 1.068 s | 1.084 → 1.083 s |
| RE1-Electrical.rvt | 1,505 → 763 | 2.660 → 2.768 s | 2.696 → 2.805 s |
| ARK_NordicLCA_Office_Concrete_As-Built.rvt | 6,066 → 1,780 | 41.265 → 43.480 s | 45.152 → 47.654 s |
| ARK_NordicLCA_Housing_Concrete_As-Built.rvt | 5,736 → 1,550 | 33.279 → 32.319 s | 34.879 → 33.751 s |

Across five standard groups the plan construction attempts decreased
16,209 → 5,701 (64.83%). Office median wall time increased 5.37% and both
pairs regressed; housing median fell 2.89%, but one pair improved and one
regressed. Small models showed no clear wall improvement. Stress controls
are correctness tests, not repeated timing claims. This does not establish
reliable end-to-end acceleration. Keep the patch research-only; target
actual repeated native stream/closure walks next, not merely fewer class-plan
constructions. [Actual complete results](M14-NATIVE-PLAN-REUSE-RESULTS.json).
