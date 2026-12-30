# M15 — exact oversized singleton closure reuse (research only)

## Hypothesis

The saved-graphics reader orders its owners by first shared symbol, then cuts
batches at 2,000,000 bytes of directly named shared-record bodies. A single
owner exceeding that budget still forms a batch of its own. If two adjacent
owners independently exceed the budget with identical full reference vectors,
this can cause an identical expensive native partition walk and graph decode
twice. M14's separate class-plan reuse reduced constructions but did not
establish a wall-clock improvement.

The M15 experiment retains one successful existing shared closure for the
next independently scheduled singleton. It does not merge the owners, group
callbacks, reorder the original mesh work or keep the first owner's graph
longer than the original owner-removal rule. The previously decoded shared
closure alone has a deliberately longer lifetime. The original async
meshed-owner drop / next-batch join remains.

## Exact admission

- Both original adjacent batches must be oversized singletons under the
  unchanged planner; all direct symbol sizes must be known.
- Both complete direct reference vectors and symbol sets must agree exactly,
  and neither may directly reference an owner.
- The already-executed closure walk must have emitted exactly every attempted
  shared record; all must be complete channel 103 graphs with matching
  identities, source body hashes, no graph failure, no raw body or full
  projected metadata retained. Expanded owners must be exactly the initial
  owner, and the closure may not reach any selected owner through a descendant.
- One retained closure per synchronous extraction; no cross-file, cross-pass
  or cross-projection reuse. A mismatch drops it before a new decode. Admission
  ceilings: 16 MiB source bodies, 250,000 decoded objects, 1,000,000 graph
  edges, 128 records. These are **not** hard heap-byte limits. The original
  decoded closure is moved rather than copied, and another closure is never
  built while retained. Peak RSS must be reported separately.
- Refuse value-source recording, class-only or raw-body reads, pre-2023 and
  deferred history, rendered assets, explicit mesh recovery, site-line,
  review-faceted and quantity-auxiliary passes. Cache misses remain on the
  original path. An original mesh or visit failure returns normally.
- Outer cancellation checks remain, including one before every avoided
  closure loop; the skipped decoding work no longer has internal decoding
  checkpoints. Cancellation timing cannot be identical to the old walk.

The research switch and stats are compiled only for native
`unstable-research` builds. The repository keeps the changes as an unapplied
patch; neither ordinary production conversion nor standard quantity or geometry
rules change.

## Reproduce

Use an isolated checkout of M14, exact commit
`149831f5fd15838081ba8b96509602c25c74760d`.

```sh
git apply --check bimcollect/research/m15-native-closure-reuse.patch
git apply bimcollect/research/m15-native-closure-reuse.patch
cargo build --locked --profile ci --bin rvt-ifc --features unstable-research -j 4
python bimcollect/benchmark_m15_closure_reuse.py --binary target/ci/rvt-ifc \
  --out-dir /tmp/m15-closure-ordinary --repeat 3 /path/to/Housing.rvt /path/to/Office.rvt
python bimcollect/benchmark_m15_closure_reuse.py --binary target/ci/rvt-ifc \
  --out-dir /tmp/m15-closure-stress --repeat 1 --recover --placement --provenance \
  /path/to/Housing.rvt /path/to/RE1-Mechanical.rvt
```

The runner sets `SOURCE_DATE_EPOCH=946684800` and alternates the order of
on/off runs using the same binary. The switch is
`RVT_PERF_REUSE_OVERSIZED_CLOSURE=1`; `RVT_PERF_CLOSURE_STATS=1` emits one
`rvt-native-closure-cache:` JSON line per successfully completed batch pass.
The off run counts candidate pairs but never admits, refuses or hits anything.
The on run counts each retained pair and actual cache hit separately, and
increments the avoided-walk total by the number of completed native walk
iterations saved for that exact closure. Every successful pair is checked for
identical candidate schedules, exact IFC/diagnostics/takeoff/color SHA-256,
closure bounds and consistent accounting. Optionally pass
`--default-binary` for an independent unmodified binary artifact check.
Do not compare timing with other compiles/conversions running.

A positive saved-walk count alone is not a speedup. Report the paired wall,
CPU and peak RSS numbers and whether repeats consistently improve without
regression in control models. A refusal or absence of candidates is a useful
negative result and does not justify weakening the gates. Without a reliable
speed improvement and broader compatibility evidence the patch stays research
only. Native RVT-to-IFC reference comparisons are not necessary for the
byte-identical output regression but remain necessary for unrelated geometry
and quantity improvements.

## Measured result

The isolated combined research binary used the witness patch with its
environment switch disabled during ordinary timing. The original M14 default
binary was independently reproduced exactly. In five ordinary input groups,
two alternating off/on pairs and one unpatched control each gave 25 runs.
Two additional independent RE1 stress groups (recovery, placement,
provenance) gave six runs; stress timings overlapped a separate audit and
are **not** comparable performance measurements. All 31 runs passed all
124 IFC/diagnostics/takeoff/color artifact hashes against their per-group
unpatched controls. Both stress passes refused reuse, as intended.

| Public RVT | Off median s | On median s | Wall change | Avoided walks per on run |
|---|---:|---:|---:|---:|
| RE1 Mechanical | 1.004 | 1.045 | +4.07% | 0 |
| RE1 Plumbing | 0.892 | 0.994 | +11.48% | 0 |
| RE1 Electrical | 2.300 | 2.191 | -4.74% | 0 |
| Nordic Housing | 28.638 | 26.693 | -6.79% | 8 |
| Nordic Office | 36.349 | 37.863 | +4.16% | 0 |

On both Housing repeats eight eligible adjacent singleton closures were
reused, skipping eight actual shared-read iterations with no map/order
change. The separate wall reductions were 11.95% and 1.10%; median CPU fell
6.14%, peak RSS median fell 0.24%. Largest retained closure: 4,766,514
source body bytes, 39,999 graph objects, 39,998 graph edges. Office and small
controls had no cache hits, and no-hit timing varied. Office median was
4.16% slower with the switch on. This is a promising targeted mechanism,
not a general speed guarantee. More repetitions and larger independent
architectural and MEP sources, memory and cancellation/owner gates are
required before promotion. No default conversion code changed.

[Full public benchmark](benchmark-results/M15-CLOSURE-REUSE-PUBLIC-RESULTS.json).
