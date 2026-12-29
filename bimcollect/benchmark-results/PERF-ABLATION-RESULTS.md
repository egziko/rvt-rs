# P0: native pass ledger and controlled algorithm ablation

Five public RVT fixtures were tested in a single research binary (Rust 1.101.0,
locked CI profile, unstable-research). Every run fixed the STEP timestamp and
verified **byte-identical IFC, diagnostics and takeoff files** against mask 0
and the prior stable-build digests. The small fixtures and both large models
use the same upstream-pinned public data as the first performance investigation.
Do not compare absolute wall times across different computers/builds.
All three focused correctness tests passed under masks 0, 16 and 31 (nine passes).

## Algorithm isolation

| Mask | Change | Housing 99.5 MB | Office 64.6 MB |
|---:|---|---:|---:|
| 0 | Reference algorithms | 49.70 s (two-run median) | 58.87 s |
| 2 | Zero-copy slice DEFLATE alone | 54.87 s | not run |
| 13 | Prior package without slice DEFLATE | 52.07 s | 56.83 s |
| 15 | Prior full package | 56.01 s | 51.54 s |
| 16 | New native selection index + route cache only | 48.22 s | 56.57 s |

Housing reference repeats were 51.78 s and 47.61 s.
The slice adapter alone was slower than both reference runs, and removing it
from the prior package improved the observed housing time. This makes the slice
adapter a likely contributor. It is not a statistically isolated causal result:
variants are single runs, and the machine's CPU/wall times varied. Do not
promote the previous full package merely because it helped the office on an
earlier build.

The new index uses direct selected-ID intersection, a lazy ID-sorted index of
at most one million record positions for small ID-only requests, and a
per-walk successful revision-route memo capped at 65,536 entries. Historical
copies, original current-copy selection, class-based selection, framing,
resource limits and deterministic output remain unchanged. It observed
3.0% lower housing wall time than the two-run reference median
and 3.9% lower office wall time than its single reference run.
Housing's faster reference repeat was still faster than mask 16, and office CPU
time was nearly unchanged (68.63 s vs 68.78 s).
Consequently mask 16 is worth further tests, **not a proven general speedup**.

## Native pass evidence

| Metric (reference run) | Housing | Office |
|---|---:|---:|
| Native walks (includes made definitions) | 139 | 125 |
| Recorded native pass time | 22.01 s | 25.89 s |
| Saved-graphics walks | 52 | 30 |
| Saved-graphics walk time | 9.93 s | 6.14 s |
| Logical group bytes traversed | 33.91 GB | 36.03 GB |
| Explicit uncached group bytes | 240.3 MB | 122.3 MB |

The native pass time covers parts of the in-memory export stages; it is not
additive with overall decode-and-build and mesh timers. The tens of GB are
logical traversals, **not** a disk-read or reinflation measurement. The
explicitly uncached group bytes are separately recorded.

### Next highest-value implementation

1. **Retain parameter definitions when the later export requests them.**
   The trace shows the storey binding path at `src/ifc/mod.rs:4067` drops the
   earlier registry; `revit_property_sets` subsequently rebuilds it for
   3.29 s in housing and
   3.20 s in office.
   Verify the complete DefinitionKey (not just the selection hash), retain
   only when the later phase needs the same exact key and fits a bounded
   memory budget, and release on success/error/abort. Compare two paths
   explicitly; no unconditional retention of large MEP registries.
2. **Avoid re-reading identical shared symbols across saved-mesh batches.**
   Housing repeats a symbol selection five times (about 1.53 s combined),
   and several other selections three or more times. The code cuts batches
   using a 2 MB body budget and drops shared graphs after each batch.
   Consider a strictly capped cache of successfully decoded shared records,
   weighted by graph/object and body memory cost. Reuse only on an identical
   decode key, scope and file; preserve full historical identity and closure.
   Benchmark several caps and compare output digests; do not simply retain
   all graphs, since upstream has documented substantial peak-memory cost.
3. **Only then parallelize independent partition inflation/framing.**
   Separate immutable inputs and one controlled CFB reader from bounded
   workers, preserve order, group/cancellation limits and original current
   record rules. Measure 1/2/4/8 workers separately and cap in-flight bytes.
4. **Review upstream IFC compaction rather than duplicating it.**
   Upstream [23ff35e / #2609](https://github.com/DrunkOnJava/rvt-rs/commit/23ff35e348728e96d39f19aa044a51f5fb6f4c8c)
   reports 21–63% smaller IFC outputs through shared vertices, directions,
   properties and fewer redundant curved-face subdivisions. It changes
   STEP entity topology, so evaluate it as a separate semantic+geometry
   regression (not byte equality). Our parser benchmark remains pinned
   and does not include that upstream commit.

No experimental acceleration is merged into `bimcollect-dev`.
Keep the research switches and new index implementation isolated on
`bimcollect-perf-experiment` until a repeated controlled gate demonstrates
a multi-model benefit. All source artifacts are public; no private model
data is included.
