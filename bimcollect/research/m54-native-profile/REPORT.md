# M54 — actual native framing, graph and partition-recovery timing

**Decision: preserve the exact M52 production runtime.** The candidate removes
a redundant material scan when the native byte inputs are proven unchanged,
but the end-to-end timings do not establish a reliable acceleration. The
candidate and instrumentation remain isolated research patches. No geometry,
quantity, unit, admission, provider or deployment change is promoted.

## 1. Actual CLI scope attribution

The exact M52 normal baseline SHA-256 was
`4e579c389fb4691caa7517583ad0694070913fd1f660c6b771f7292a5d18e8b9`.
The temporary scope-only CLI SHA-256 was
`594cc8d8f3c1ffc8fc0fb179637ec106b2a198997578178b6fa19fb2d66c3b08`.
All builds used pinned Rust 1.101.0 and Cargo.lock, CI optimized profile.
Three alternating A/B pairs per public fixture (12 pairs, 24 actual
invocations) preserved all four artifact hashes, including the schema-v4
takeoff, diagnostics with provenance/export decisions, IFC and colors:
48 exact comparisons.

These initial measurements were made during other isolated development
builds. They are **stage attribution only**, not a quiet speed comparison.
Times are inclusive wall elapsed milliseconds, with nested scopes
overlapping. Clock reads and the aggregate counters incur overhead; ratios
are approximate. The actual medians from the instrumented CLI:

| Scope (median ms) | Office 2024 | Housing 2024 | Villa 2026 | Rooms 2025 |
|---|---:|---:|---:|---:|
| Whole CLI profile | 2060.7 | 4425.4 | 1680.4 | 656.8 |
| Decode/build | 1574.1 | 3555.9 | 1338.7 | 585.9 |
| Partition recovery | 1262.7 | 2852.5 | 1075.8 | 437.5 |
| Native extract records | 326.4 | 621.1 | 354.2 | 173.3 |
| Native graph decode | 89.1 | 333.0 | 158.7 | 79.6 |
| Cursor class/entity fields (inside graph decode) | 83.0 | 305.1 | 141.2 | 74.5 |
| Native group frame | 27.0 | 90.7 | 26.3 | 13.6 |
| Metadata projection | 13.9 | 15.0 | 10.0 | 3.9 |
| Uncached record-index walk | 40.4 | 34.8 | 16.8 | 25.3 |
| Global candidate scan | 17.3 | 15.7 | 23.3 | 17.3 |
| Standalone native scalar parameter decode | 0 | 0 | 0 | 0 |

The group framing calls were 4,567/15,641/4,571/1,662; native extract
passes 44/54/54/41; graph decodes 5,806/8,173/5,447/2,473; Cursor top
object calls 41,066/117,515/112,928/30,884. The scalar-only decoder was
not called in this sampled scope. The group framing and candidate-scan
shares are too small to make scratch-vector or score-vector elimination
the primary end-to-end optimization. Whole partition recovery is about
61–67% of total elapsed on these instrumented inputs; native record
extraction, graph decode and framing are subparts or overlap, not
separate additive totals. The uncached record-index counter does not
include all indexed selection work.

The second CLI-only instrumentation build
`857899bdcc1f02ccbaeec169024b972fdcb5c7242fc903b378ac1e3e9dcb1a25`
used the public WalkerControl progress callback to observe existing
partition-recovery section boundaries in two further invocations on each
fixture. All 32 additional artifacts matched the fixed original hashes.
A first progress marker may begin after an earlier partition inflation,
so the section durations are not a complete exclusive wall account.
Large medians (two contended observations):

| Existing section | Office | Housing | Villa | Rooms |
|---|---:|---:|---:|---:|
| 4: room records, parameters, outlines, heights | 92.0 | 266.8 | 394.5 | 25.4 |
| 65: raw and native-refined type materials | 65.2 | 465.8 | 75.7 | 62.8 |
| 67: unnamed/all-unset material types | 57.1 | 128.0 | 47.6 | 37.4 |

These are the high-cost *groups* of operations; they do not prove that any
single reader in the group accounts for the whole duration.

## 2. Source-supported candidate: stop repeating an identical raw scan

At section 65 `type_material_names` scans every partition. The separate
native refinement then mutates the material map; it must not be used as the
raw-material exclusion input of section 67. Section 67 calls
`unset_material_types`, which reads the identical raw material map again
before the distinct all-unset-map scan.

The candidate captures only the original nonempty-name owner membership
when the initial raw map is nonempty and every partition has a cached
inflated copy with no unread streams. It captures weak references to the
actual cached allocations, not copied bytes or strong references. A weak
reference preserves allocation identity until destroyed even if bytes are
evicted. Before skipping the duplicate scan, the candidate checks the exact
ordered partition inventory, that each held allocation is still the same
one as the witness, and no unread streams. It falls back to the original
complete scan on any missing, replaced, incomplete or changed witness.
The ordinary all-unset scan logic is unchanged; its exclusion predicate is
exactly the original map's nonempty-name membership. Empty or unsupported
raw maps and any re-inflation take the old route. The initial scan visits
each partition once; if any visited copy was lost in the loop, the
complete-at-end witness is absent. Material names and declared-ID caches
on the file are unchanged, and the partition bytes remain the same
immutable shared allocations. No inference from refined material data
enters this path. The two initial scans are in the same ordinary recovery
call, before saved-graphics release of the inflated partitions.

Five synthetic tests compiled the exact witness methods against the fields
they inspect, exercising exact alias, no retained strong references,
missing/replacement with identical content, changed or reordered stream
inventory, unread state, and original raw predicate equivalence (including
absent owners). These are focused tests, not a new full Rust test-target
build; actual complete CLI parity follows below.

An independent direct probe against the existing feature library verified
that all four actual public inputs had nonempty raw maps and zero unread
streams. All four repeated raw scans returned exactly equal maps, and
every corresponding inflated partition was the **same Arc allocation**.
This validates the underlying immutable-read assumption in isolation, not
an exact runtime branch counter inside the complete converter. The
material-read source, reader, native graph and room-related source files
used by these direct probes were verified byte-identical between M49 and
M52; takeoff schema-4 differences are irrelevant to the standalone probe.

| Public model | partitions | inflated bytes | raw map owners | named owners | warm repeated raw scan median ms |
|---|---:|---:|---:|---:|---:|
| Office 2024 | 19 | 49,666,423 | 5,851 | 15 | 45.4 |
| Housing 2024 | 14 | 103,287,324 | 6,043 | 31 | 51.2 |
| Villa 2026 | 4 | 43,275,520 | 3,615 | 57 | 24.8 |
| Rooms 2025 | 1 | 12,088,927 | 2,306 | 7 | 7.3 |

The direct repeat was exploratory and contended. It bounds the duplicated
operation to tens of milliseconds on these fixtures, not the complete
high-cost material-refinement section.

## 3. Candidate end-to-end parity and performance

The exact uninstrumented candidate normal binary SHA-256:
`fff4f4646e9acdff4c674da9effdd0637fc3784ccf651bb50711b83ab1f60220`.
The normal build completed with two harmless unnecessary-qualification
warnings in the added reader methods. It was not rebuilt or adjusted after
measurement. Candidate benchmark used the same four outputs, fixed
SOURCE_DATE_EPOCH=0, exact public source hashes, ordinary geometry with
quantity recovery, and same pinned CI build. A quiet window was coordinated
with all active agent workloads. The host still exhibited considerable
timing variation; other machine scheduling cannot be controlled.
One A/B warmup per fixture then six preselected alternating A/B and B/A
measured pairs; no results dropped. Linux wait4 supplied per-child CPU
and RSS. All 28 A/B pairs, 56 actual successful CLI invocations, preserved
all 112 artifact comparisons exactly.

| Public model | wall A / B medians (s) | paired median wall Δ | paired median CPU Δ | paired median RSS Δ | paired median decode/build Δ |
|---|---:|---:|---:|---:|---:|
| Office 2024 | 1.8343 / 1.9900 | +2.35% | +1.84% | −0.31% | +6.35% |
| Housing 2024 | 4.8996 / 4.6758 | −9.91% | −10.31% | +0.21% | −6.79% |
| Villa 2026 | 1.7690 / 1.6882 | +4.33% | +4.16% | +0.32% | +0.11% |
| Rooms 2025 | 0.5701 / 0.5414 | −7.47% | −6.74% | +0.73% | −7.72% |

Negative deltas favor candidate; paired medians use each pair's own ratio,
so e.g. Villa's aggregate median ratio differs from its paired median
(which is the metric used here). Individual wall pair changes ranged
approximately −21.4% to +22.8%, with both signs in every fixture. CPU
shows similar variance; apparently large directional gains exceed plausible
measured repeated-raw-scan cost on Housing and Rooms. Office and Villa
paired medians are worse. No robust material speedup is established and
no positive production performance claim follows.

Additional actual parity consisted of 30 A/B pairs (60 invocations): 24
successful pairs across 12 public Revit 2024–26 models, each recovery on
and off, with 96 exact artifact comparisons, plus six low-budget negative
pairs. On each of Office and Housing the one-million-byte stream limit
returned exit 3 and identical diagnostics only. A one-million-byte inflate
limit with or without allow-partial refused before output (exit 1, no
artifacts) for both CLIs. These controls preserve the original fail-closed
behavior; they do not prove every possible huge-file eviction path. Across
the normal candidate benchmark and additional regression, 58 A/B pairs,
116 actual invocations (104 successful, 12 expected refusals) and **210
exact artifact comparisons**. No real private project, production worker,
incumbent VPS timing, general malformed corpus or application viewer test.

## 4. Narrow next direction from actual room-reader probes

A follow-on source-only direct probe measured the warm individual room
readers on the same public inputs; the relevant M49 feature reader sources
were verified identical to M52. The returned room-record cohort may differ
from all emitted IFCSPACE occurrences (which include other space classes).
Three exploratory repeat calls after warming, while other agent work was
still active. Do not add the warm substeps to whole CLI timings.

| Warm median ms | Office | Housing | Villa | Rooms |
|---|---:|---:|---:|---:|
| Full room-record reconstruction | 77.1 | 207.2 | 27.3 | 4.8 |
| Legacy 2024 parameter block scan | 46.9 | 116.4 | 0 (unsupported) | 0 (unsupported) |
| Number/name entry scan | 9.4 | 34.3 | 14.2 | 2.3 |
| Floor-finish parameter scan | 5.4 | 18.6 | 3.5 | 0.6 |
| Room-solid header scan | 0.04 | 0.04 | 0.77 | 0.74 |
| Outline and fallback extraction | 0.09 | 0.04 | 1.48 | 0.01 |
| Uneven/prism check | 0.05 | 0.06 | 1.58 | 0.01 |

First materialized partition data-object index, after all source partitions
already inflated, was 40.7/97.3/55.5/19.5 ms; 25,221/65,250/48,264/12,301
native data objects. Repeat table reads retained exact Arc identity and
were sub-millisecond. Cold table creation is a plausible next parsing
target. The large gap between complete section 4 (especially Villa) and
these warm substeps also warrants **cold per-reader actual CLI scope
instrumentation** before selecting a runtime optimization; e.g. category
and phase routes, the first data-object table construction and the
initial native current-record index pass. Already memoized calls should
not be optimized as though repeated warm cost were a cold one.

A separate proposed room-height graph projection of `m_id` and
`m_height` retained all 36 selected complete current graphs' status,
class sequence/count, spans, pointer edges, face count and height bits
through four repeated A/B passes on all four fixtures. But warm reads
were only 0.4–3.3 ms and the savings approximately sub-millisecond to
1 ms. Not a priority or runtime promotion.

The 2024 legacy room-parameter-block reader still examines every
inflated byte position for a potential owner ID. A standalone candidate
used exact overlapping memmem search for each of at most 16 explicit
positive native IDs; decoder validation and source-offset ordering
unchanged, larger sets fall back. It matched the public Office and
Housing selected-owner scans, but both have **zero accepted legacy
parameter blocks**. 130 synthetic controls included explicit positive
owner/confirmation blocks and truncations (full positive controls
confirmed exactly two); repeated contended scanner-only timings were
inconsistent between Office and Housing and between two observations.
Do not remove the legacy scan, infer absence from these fixtures, or
promote this microcandidate without representative true-positive public
holdouts and a complete actual CLI benchmark.

The next investigation should instrument cold category/phase/data-object
and per-parameter scanning within actual section 4, not re-experiment
with already-measured small global candidate scan, scratch framing or
warm graph projection paths. Leave all production behavior unchanged.
