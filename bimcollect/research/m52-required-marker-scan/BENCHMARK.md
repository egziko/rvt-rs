# M52 performance investigation: selective required-marker scan

Status: isolated candidate; measured scanner-level improvement but no reliable end-to-end acceleration. Conservative recommendation: retain as research, not a production runtime change.

## Baseline and attribution

Exact M49 normal Rust 1.101.0 binary `361925154006c3029f7a2f1ff51dde4f5062433ca6d524aa555d7f00a18e7653`; M50/M51 added no runtime changes. On the restored public release-2024 Office and Housing terrain models with recovery and four artifacts enabled, the initial profile measured 1.574 s / 3.758 s decode-and-build of 1.899 s / 4.480 s converter profile totals (83% / 84%). These initial profiles may overlap other work and are not performance acceptance evidence.

Sampling instruction addresses with a local SIGPROF sampler on the full Housing conversion identified byte-sequence searches as a significant hotspot; approximate stack-word attribution included the batched category-record locator and the ID-object locator. This is approximate profiling, not a complete stack unwinding or production performance claim. Separate exploratory ID-object-scan alternatives (single-byte filter or repeated per-ID search) showed no robust benefit on real Housing partitions and are not included.

## Isolated change

The batched category frame locator previously grouped desired category IDs by their six high bytes, searched every suffix occurrence, then checked the low bytes. A valid frame is already required to have the exact release-specific bounding-box marker at +0x50 and the category at +0x12. Scanning the mandatory marker once and selecting by full category value produces the same candidates for the existing validation, avoiding broad suffix false matches. No decoded geometry, quantities, units, owner declarations, reference checks, block limits or second-prologue assignment semantics change. Search advances by one after a hit, preserving overlapping matches for arbitrary supplied markers. Duplicate requested categories and stable offset order are maintained.

The exact candidate normal binary is `b4367c53ea79f3d1bddcd08aab9e959d1d694d2c2a83ee653a51d6f9bb26d202`. Two differential source tests passed via the exact candidate routine linked to the existing public reference decoder; controls include all four markers, overlapping synthetic marker bytes, category duplicates, odd offsets, missing declarations, corrupt prologues, nonfinite boxes, truncation, deliberately duplicated assigned/first-prologue frames and 100 deterministic randomized comparisons. Full integrated test-target build is separate.

## Independent actual-partition comparison

Each row compares the candidate routine against the original compiled batched routine for all recovered categories and three smaller request profiles, using actual declared IDs and second-prologue assignments. All records compare exactly. Scan-only measurements are exploratory, made during other agent work; not a whole-converter speed claim.

| Public model | Inflated partitions | Inflated bytes | Compared record rows | Broad suffix hits | Exact marker hits | Old / new scan-only seconds (four passes) |
|---|---:|---:|---:|---:|---:|---:|
| Office 2024 | 19 | 49,666,423 | 256 | 40,503 | 1,250 | 0.02272 / 0.01458 |
| Housing 2024 | 14 | 103,287,324 | 2,211 | 72,243 | 5,907 | 0.04436 / 0.02879 |
| Villa Savoye 2026 | 4 | 43,275,520 | 502 | 38,727 | 1,009 | 0.02163 / 0.01236 |

Total 2,969 compared rows, 151,473 broad candidate hits vs 8,166 marker hits (94.61% fewer). The initial actual converter Office smoke produced byte-identical IFC, diagnostics, takeoff and color artifacts. No private model data or per-element records are included.

Independent static reviewer confirmed equivalence in both directions, including overlap enumeration, offset safety, duplicate category requests and stable assigned-frame ordering. The arbitrary caller-supplied all-zero synthetic marker can produce a dense search stream (still linear and bounded by input); real supported release markers are nonzero and sparse. No claimed speed guarantee for arbitrary synthetic markers.


## Quiet end-to-end conversion and independent regression

All other participating agents confirmed suspension of heavy CPU work during the timed window. Measurements use Linux wait4 wall/user/system CPU and per-child peak RSS; the exact locked CI build profile, unchanged native args, and fixed SOURCE_DATE_EPOCH=0. All conversions requested the actual IFC and diagnostics (including native provenance and decisions), takeoff, and color artifacts with quantity recovery on. Each model had an A/B warmup and four alternating AB/BA measured pairs. A first Villa result straddled the five-percent regression policy, so an explicitly reported follow-up used six additional reverse-start AB/BA pairs and a new warmup. The follow-up was triggered by that result, not a pre-registered experiment. No measured run was dropped. Independent actual CLI parity also ran fourteen additional A/B cases (recovery-off across all nine public models and recovery-on on five additional 2025 room/stair models).

| Public model | Measured pairs | Wall median A / B (s) | Paired wall median change | CPU median A / B (s) | Paired CPU median change | RSS paired median change | Decode/build paired median change |
|---|---:|---:|---:|---:|---:|---:|---:|
| office | 4 | 1.4698 / 1.4686 | -2.04% | 1.6389 / 1.6407 | -2.40% | +0.21% | -0.33% |
| housing | 4 | 3.5867 / 3.5221 | -2.27% | 3.9382 / 3.8432 | -2.58% | -0.24% | -0.81% |
| rooms-2025 | 4 | 0.4919 / 0.4985 | -0.65% | 0.4968 / 0.5036 | -0.91% | +0.51% | -7.50% |
| villa | 10 | 1.4682 / 1.4946 | +3.45% | 1.6524 / 1.6264 | -1.06% | -0.15% | +0.59% |

Negative percentages favor the candidate. The initial four Villa measured pairs gave +5.17% paired-median wall change, its six-pair follow-up +0.74%, all ten combined +3.45%. The combined wall median A vs B increased 1.80%; single pair changes ranged -11.20% to +8.06%. Other models also showed pair-to-pair changes in both directions, up to +15.12% and -14.07%; these values do not establish a repeatable whole-converter speedup. No reproducible >5% median degradation emerged, but no robust material whole-conversion improvement emerged either.

Actual CLI parity: 22 measured A/B pairs + 5 warmup pairs + 14 independent non-timed A/B pairs = 41 matched pairs, 164 exact artifact comparisons / 328 output SHA observations (82 actual successful conversions). Separate initial Office smoke also matched all four. No quantity, geometry, diagnostic or color bytes changed. The ordinary four-artifact parity is limited to these public models and settings; no private-model or incumbent VPS speed claim, no broad cross-version malformed release suite, no general production admission.

Local source report digests (public-results.json consolidates the same timings and hashes without duplicate per-run artifact maps; only approved public fixture names, SHA256 and aggregate timing; no raw geometry or IDs):
- Paired run SHA256 `ee3a2a8cffc7df76e4ced0faf77fc790237a1fb83fced5b5b0f1abd9922d9ab8`
- Villa repeat SHA256 `d144b80ab1442cb6ffa2d1dcb792f3ab4fd2c6e2cdcb0bed4449cb4cffe793e4`
- Additional parity SHA256 `935d88d71e5e1eb6ea9aa1fd86487171d0244d33195026c2a436527ec9843345`

Decision: keep this strong algorithm-level proof and candidate as a research artifact, not an advertised production speed improvement. Investigate the larger native parameter/record framing decode path next; optimize only after stage-specific profiling and meaningful end-to-end evidence. This avoids replacing verified release code for a marginal, timing-noise-limited change.
