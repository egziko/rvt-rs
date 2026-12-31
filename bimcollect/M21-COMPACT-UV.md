# M21 exact interior-cell compaction (native review geometry)

The scoped M20 trimmed surface mesher first triangulated a native UV ring,
then clipped every earcut triangle to the analytic/grid knot cells. Interior
cells could contain numerous artificial pieces of original earcut diagonals.
M21 removes that overhead without decimating authored boundary geometry.

## Rule and fallback

- A compacted cell's **closed** UV rectangle is disjoint from the bounding
  rectangle of every original trim segment (shell and holes), and its
  midpoint is strictly inside the shell and outside all holes. By continuity
  this whole UV cell is inside the native trim; a true boundary cannot pass
  through it. Segment bounding rectangles are conservative: a near or
  potentially intersected cell remains on the M20 clipping path.
- Every partial cell has the exact original M20 clipping triangles.
- A shared edge between two proved full cells is reduced to its exact grid
  corners. A shared edge with a partial cell retains all partial-cell
  vertices. In that case the opposite-oriented, exact partial-cell edges
  must form the complete consecutive side partition, with one witness per
  edge, including both corners. Otherwise M21 refuses the candidate.
- A full cell with no extra side station uses two UV triangles; otherwise
  a center fan preserves every witnessed side station. Neither case
  simplifies a native boundary or skips an analytic knot.
- The candidate must reduce the original UV triangle count at the current
  grid level. Original finite work/cell/triangle budgets remain in force.
- The sum of clipped UV triangle areas must match original trimmed area.
  Original station, nonzero physical triangle, exact tiny-cross, normal
  orientation and all seven sampled source-sag checks run on the candidate.
  Any candidate refusal or failed sampled bound retries the M20 clipping
  algorithm at the **same** resolution before proceeding to finer grids.
- The separate M19 exact pole path is unchanged. M21 does not relax geometric
  tolerances, discard nonzero facets, infer closed solid volume, or widen
  the pinned M20 source admission to arbitrary RVT.

## Independent direct-kernel test

`audit_m21_compact_uv.py` direct-links the actual Rust UV kernel with the
locked CI dependencies, constructs the same exact public M19 raw-trim cases,
compares original versus compact triangles, checks independently computed UV
area/domain and retention of every previously exact native station, then
evaluates the same seven samples per triangle against the independent
source-only M19 analytic surface evaluator. No reference IFC is read.

Example (after building with the locked feature target, with M19 source
fixtures and Python dependencies available):

```sh
python bimcollect/audit_m21_compact_uv.py \
  --repo . --target target/ci --rustc /path/to/matching/rustc \
  --office /path/to/office-trimraw.jsonl /path/to/office-m19-mesh-v8.jsonl \
  --housing /path/to/housing-trimraw.jsonl /path/to/housing-m19-mesh-v8.jsonl
```

If the CI target has more than one serde_json rlib from test/dev features,
supply the exact matching build rlib using `--serde-json-rlib`.

This direct-kernel audit is not the actual native CLI/writer certification;
actual native source→IFC orientation, mapping, sidecar semantic parity,
downstream geometry-kernel and conversion-speed tests remain separate.

## Measured direct-kernel and actual native compact candidate

The frozen public direct-kernel audit covers 595 distinct repaired
non-pole trim faces (415 Office, 180 Housing): 472,817 → 301,183 UV
triangles (-36.3%), retaining all 12,485 previously exact native UV
stations. Maximum independent normalized UV area error 5.552e-16;
maximum sampled distance outside trim 2.003e-16; all seven-point source
sag checks at or below 0.141826 mm (original 0.1524 mm limit).

Actual native compact selected review (rvt-ifc before carrier partition):
15/15 source root gates, 405 exact retained historical native source arrays,
890,938/890,938 oriented serialized source triangles versus 1,261,817
M20 (-29.39%). Office 466,561 versus 657,554, Housing 424,377 versus
604,263; every selected sink is reduced. Whole IFC size decreases
5.71% Office, 9.11% Housing. All 13,921 quantity associations, 15,512
product placements/metadata, 15,497 unrelated representations,
relationships/type/unit/context graph and diagnostics/sidecar gates pass.
The pre-partition candidate still has the known downstream winding
failure, so **these compact-only results are not kernel certification**.
Carrier partition and final actual kernel gates are separate.

## Quiet paired source-stage benchmark (final feature v2)

Two sequential AB/BA pairs per model with the M20 v3 and exact final
M21 v2 feature-linked native source probes; no ambient RVT research flags.
All eight output JSONL hashes match their already independently validated
variant witnesses. Probe includes source open/hash/graph read, local native
mesh and JSONL serialization, not full RVT conversion/IFC writing.

| Model | M20 → M21 wall pairs (s) | Paired median wall reduction | Paired median CPU reduction | Peak RSS range (KiB), M20 → M21 |
|---|---|---:|---:|---|
| Office | 5.259→3.987; 3.552→3.632 | 10.97% | 10.79% | 589660–589724 → 574812–574980 |
| Housing | 3.711→2.752; 4.270→3.129 | 26.27% | 26.00% | 676644–676720 → 661220–661320 |

Office has a noisy pair and no universal speed claim is warranted. Housing
improves across both pairs. Source JSONL size reductions: Office 30.43%,
Housing 31.22%. Every run preserved its exact native source triangle census.
The benchmark does not measure ordinary parsing speed or full IFC conversion
time. Use the source-pinned, repeat-hash-checked benchmark script and report
with independent final geometry gates.
