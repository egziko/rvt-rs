# M57 — cold per-reader attribution in partition recovery section 4

**Research only. No converter optimization or runtime change is promoted.**
This measures the actual cold room-recovery call inside ordinary RVT-to-IFC
exports, answering the M54 warm-vs-cold attribution question. It does not
assert a speed improvement, qualify new quantities, or alter IFC units.

## Actual CLI method and scope

Baseline: exact M55 normal binary
`ebbcdd8b68f2e88d247514c56597c5a376d88a452da679e13da5fad474d4d1cb`
from runtime source of commit `52356d30138985e81530d0ddbe254231715d7bbb`.
The later M56 changes only standalone research. A temporary isolated
normal CLI compiled with the same pinned Rust 1.101.0, locked dependencies,
and CI profile has SHA-256
`2737067efc9b7ac35a2f6a02f4bac3ee1600cabd87a8af25f7234fbd052644d5`.
The aggregate-only instrumentation patch starts a span immediately after
the real section-4 progress marker and stops immediately before section 5.
It times category scan/filter, bounded links, scalar legacy rooms, number/
name, room floor finish, first-time memoized data-object table including
its Adler prefix and candidate walk, outlines and native room heights.
It also times a cold native phase filter if actually entered. There is
no timing log of owner IDs, paths, coordinates or authored parameters.

On each of four pinned public models (Nordic Office/Housing 2024, Villa
Savoye 2026 and Room/Door/Window 2025), the two binaries ran three alternating
AB/BA/AB pairs using fresh processes, fixed `SOURCE_DATE_EPOCH=0`, geometry
mode, recovery on, full provenance, diagnostics, colors and takeoff v4.
All 12 A/B pairs (24 actual successful conversions) reproduced all 48
paired artifact hashes exactly, including every intended M55 quantity.
Other project agents paused heavy CPU work during those calls; external
host scheduler noise and clock instrumentation remain uncontrolled. These
are attribution measurements, not a comparative speed test. No warmup
runs are silently excluded. Timed spans are inclusive and nested: do not
sum them as independent stages.

Median milliseconds, measured directly in each instrumented invocation:

| Scope | Office | Housing | Villa | Rooms 2025 |
|---|---:|---:|---:|---:|
| CLI wall | 2115.8 | 4053.2 | 1701.3 | 610.9 |
| CLI profile total | 2098.2 | 4029.1 | 1689.8 | 600.9 |
| Decode/build | 1671.3 | 3319.3 | 1306.1 | 479.2 |
| Actual section 4 | 104.199 | 235.361 | 73.860 | 18.510 |
| Both category scans | 9.942 | 23.598 | 7.832 | 1.854 |
| Design/phase filter | 0.002 | 0.004 | 0.002 | 0.002 |
| Legacy room scalar block scan | 37.355 | 79.463 | 0.000 | 0.001 |
| Room number/name | 8.059 | 24.371 | 9.559 | 2.795 |
| Floor finish, inclusive | 46.269 | 105.894 | 49.385 | 12.713 |
| Cold data-object table (inside finish) | 42.834 | 91.789 | 46.565 | 11.633 |
| Adler prefix (inside cold table) | 27.501 | 47.449 | 18.231 | 4.241 |
| Candidate walk (inside cold table) | 16.008 | 44.308 | 28.144 | 6.687 |
| Outlines | 0.231 | 0.200 | 2.346 | 0.881 |
| Heights | 1.491 | 3.401 | 1.487 | 0.533 |

The native phase filter was already cached in all 12 actual instrumented
exports; cold span never entered. Second-prologue assignment cache
lookups were effectively instantaneous (~0.001 ms total). The floor-finish
reader initializes the full data-object table on all 19/14/4/1 partition
streams, respectively. The earlier M54 callback-derived Villa section
value (~395 ms during other activity) did **not** reproduce as the direct
section span in this run. This is not proof of a previous mistake or a
major speedup; the observations differ in instrumentation and scheduling.
Do not subtract a warm room reconstruction measurement from the old
progress-callback value.

The entire cold object table accounts for only 1.9–2.7% of actual CLI wall
time. Its prefix subspan accounts for 0.7–1.3%, and the 2024-only scalar
block scan about 1.8–2.0%. Even removing the prefix entirely cannot produce
a robust five-percent end-to-end improvement on these four models.

## Independent cold-table algorithm probes (unmerged)

The baseline object scanner deliberately bounds false overlapping Adler
ranges by computing prefix marks. The independent source probe counts
all checksum-candidate byte coverage without unbounded hash rescans. For
the four real input buffers it finds identical baseline objects and
demonstrates why switching to direct checksum per candidate is not safe
as an unrestricted optimization:

| Input | Inflated bytes | Sum candidate checksum bytes | Ratio | False candidates | Verified objects |
|---|---:|---:|---:|---:|---:|
| Office | 49,666,423 | 99,786,541 | 2.01 | 469 | 25,221 |
| Housing | 103,287,324 | 1,369,480,597 | 13.26 | 1,095 | 65,250 |
| Villa | 43,275,520 | 431,124,737 | 9.96 | 1,894 | 48,264 |
| Rooms 2025 | 12,088,927 | 12,076,992 | 1.00 | 60 | 12,301 |

A standalone mandatory-zero-word gap search preserves the exact table on
all four real inputs, but its six alternating paired microtimings are
mixed (+7.6%, +0.5%, −15.3%, −9.4% paired medians). It is not a runtime
candidate. The second standalone experiment replaces only the construction
of the 256-byte prefix checkpoints with a running SIMD Adler state, then
derives the same prefix sums. Its invariant, for a prefix of length
`n`, bytes `d_i`, and Adler state `A, B`, all modulo 65521, is
`sum=A-1` and `weighted=n*A-B`:
`B=n+n*sum-weighted`. The existing checksum/end checks and bounded
candidate walk are otherwise untouched. All 151,036 source objects are
compared including their offsets and ends (exact counts in the table). No geometry or IFC values enter this check.
A separate deterministic 64-buffer control checks 41,036 exact prefix
and interval comparisons against scalar and direct independent Adler
checksums; all pass. Six alternating paired *standalone* microtimings
on each real buffer set, taken during the profiling converter compile,
show median table reductions of 35.2%, 26.9%, 22.2%, 26.8%. These are
contended exploratory timings, not conversion timings. The measured
prefix is too small a share to justify a new candidate converter build
or production change. No runtime test binary for either microcandidate
was built and neither experiment is applied to the fork.

## Reproduction

Use a fresh isolated source-only checkout of the exact M55 runtime
commit (do not copy private models), pinned toolchain and locked offline
dependencies. Apply `instrumentation.patch` only to that isolated
checkout; it was checked against the baseline source. Build with
`cargo build --locked --offline --profile ci --bin rvt-ifc` in an
isolated target directory. The generic local runner requires explicit
quiet-host confirmation, verifies all four exact public source digests
and preserves hashes of the actual IFC, diagnostics, takeoff and colors:

```sh
python profile.py --baseline /path/to/pinned-normal/rvt-ifc \
  --instrumented /path/to/instrumented/rvt-ifc \
  --source office=/path/to/pinned-office.rvt \
  --source housing=/path/to/pinned-housing.rvt \
  --source villa=/path/to/pinned-villa.rvt \
  --source rooms-2025=/path/to/pinned-rooms.rvt \
  --out /path/to/fresh-local-output --confirm-quiet
```

The runner's help, no-execution guard and syntax were verified; the
actual measurements used the equivalent local runner. For the three
standalone table probes, compile the included Rust sources with the
matching M55 `unstable-research` library and its locked dependency
rlib search directories, along with `anyhow`, and `memchr` or
`simd_adler32` for the associated probe. Execute each only against
the exact pinned public model paths; `simd-prefix-probe --self-test`
runs its synthetic controls without a model. All outputs besides local
actual IFC artifacts are aggregate results. No test models are bundled.
`RESULTS.json` provides binary/source pins, measured scope medians,
individual timing observations and exact output digests. The final
SIMD probe source adds the independent synthetic invariant test to the
same algorithm used in the initial actual microtimings.

## Next priority

The direct profile rules out pursuing this narrow checksum optimization
as meaningful total conversion acceleration. Measure exclusive CPU cost
across the larger partition-recovery stage groups, separating reader
calls from cold input inflation and repeated native material/type
refinement. Use a larger approved public project where possible (e.g.
the pinned licensed Nordic MEP project) with quiet paired end-to-end
benchmarks, exact four-artifact and refusal behavior and peak RSS.
Avoid re-running this cold room microexperiment, previous dense tags,
duplicate material scan or warm graph projection unless new evidence
shows materially different workload share. This report is not a
qualification or production performance result.
