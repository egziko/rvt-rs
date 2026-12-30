# M17 Nordic WC body/reference verification (isolated visual review only)

## Scope and independent oracle

Two pinned public Nordic BIM4LCA Office concrete as-built placements,
native tags **1414271** and **2607843**, represent one sanitary fixture
family, with a rotation and a mirrored placement. Source and Revit IFC4
are the same public 2024 save/distribution used by M11/M12 (CC BY-SA
4.0, VTT BIM4LCA distribution, pinned in `research/bim4lca-measure.tsv`).
Only public aggregate results and audit source are committed, not derived
mesh data.

`audit_m17_wc_review.py` independently:
- verifies the actual source and reference hashes, unique GUID/class/Tag,
  one nonassembled Body, and exact visible IFC body-item inventory;
- checks the declared vertical rigid site frame and length units, then
  compares in the normalized internal-foot document frame with no fitted
  rigid registration or arbitrary offsets;
- verifies native raw source graph and carrier evidence through the
  previously tested exact M11 probe, and separately extracts actual IFC
  directly emitted indexed triangles and the independent IfcOpenShell
  tessellation (do not mistake one for the other);
- performs bounded one-to-one facet matching with cyclic orientation
  and explicit corner-error limits, using augmenting paths rather than
  greedy facet reuse. Complete matching is a continuous *corresponding
  triangle-set* bound via barycentric interpolation, not a proof of
  authored analytic shape accuracy, native topology, or closure.
- reports any ambiguous facet alternatives, missing source triangles,
  tessellator omissions and exact-position dyadic edge/zero/duplicate
  diagnostics; equal positions are not native vertex identity;
- requires exact actual review-only source owner/hash/one-carrier
  markers; proves whole-output IFC A/B identity/placement, type,
  context, quantity and relationship semantics remain unchanged outside
  exactly the selected review bodies, plus exact takeoff and color bytes.
  Separate checks also inspect material/style and diagnostics.

The coarse native reference polygonal export is a tessellation, not an
analytic CAD oracle. M12 already independently proved the characteristic
~7.79 mm sampled residual near native face tag 60 is consistent with the
coarser native cylinder chord sag, not a basis to distort source surfaces.
No review body is treated as a closed estimating solid; neither native IFC
target has an IfcElementQuantity relation.

## Actual baseline

The M16 default binary rebuilt exactly; the M17 recovery-enabled Office
baseline IFC matched the previously published SHA-256
`f9fcd8e7163ab2932af06fb9aa1626550ed6a0dd49a0829fc0e92ac144e73499`.
Both baseline products carry `partition_element_record_bbox` and the
explicit `partial: unsupported faceted topology` refusal. The native
reference has exactly two polygonal Body items per placement (390 authored
facets and 140 analytic-surface triangles), 530 tessellated triangles
each, 144 exact-position boundary edges each, no zero or duplicate
reference triangles, and no selected quantity sets.

| Public tag | Baseline triangles | Native reference triangles | Bidirectional sampled max (mm) | Bounds max delta (mm) |
|---|---:|---:|---:|---:|
| 1414271 | 12 | 530 | 346.381712 | 99.999602 |
| 2607843 | 12 | 530 | 346.381452 | 99.999885 |

This large baseline difference is a genuine approximate box, not a
microscopic rounding warning. The actual native IFC uses millimetre
length units and a declared site rotation; the baseline uses metres
and the identity site rotation. Both site origins are zero. No arbitrary
spatial shift is used.

## Exact authored-leaf polygon support rather than same triangulation

The source authored leaf really is 390 triangles with 255 source vertices.
The native reference leaf contains **166 IfcIndexedPolygonalFace polygons**
with the same 255 vertices (77 triangular, 80 quadrilateral, and nine larger
polygons). IfcOpenShell independently triangulates those into 390 faces
but chooses different valid diagonals: only 194/390 and 158/390 native
triangle corner sets are identical to the original raw triangle sets.
An exact-triangle-bijection requirement would therefore incorrectly reject
the leaf despite the M11 sampled ~0.000013 mm agreement.

`audit_m17_polygon_support.py` independently extracts each actual native
polygon and product/mapped/site placement. Every unique raw source and
kernel vertex must map bijectively to one exact native polygon vertex within
the 0.0001 mm corner gate. Each raw/kernel triangle is assigned only when
its three native vertex IDs resolve to one unique polygon. For every
polygon the dominant-axis projection uses the original binary64 coordinate
values, converted to exact dyadic integer coordinates. The proof requires
a simple boundary, n−2 nonzero triangles with exact signed boundary and
area, opposite paired interior diagonals, all original boundary stations,
no intersecting/overlapping edges, and internal diagonals only. Both
triangulations must cover that common planar support, not merely share
vertices.

Both actual public placements pass **all 166/166 polygons** and
390/390 source and reference triangles. No opposite polygon winding, no
unmatched or failed polygon. The measured lift onto a near-planar common
surrogate preserves the two exact in-plane reference coordinates; the
maximum source-to-lift and reference-kernel-to-lift corner offsets bound
all corresponding triangle points through barycentric interpolation.
The worst **numerical continuous bidirectional support upper bound is
0.00005543 mm** (including floating rounding margin), beyond mere sparse
sample agreement. It says nothing about closed solids or analytic
fidelity of the other native body item. Geometry is not modified.

The additional polygon controls exercise alternate diagonals, concave
and collinear boundary stations, wrong winding disclosure, duplicate,
crossing and missing stations, ambiguous vertex assignments, nonfitted
translations and invalid near-planarity. They prove the local algorithm
gates rather than assuming the same triangulation.

## Reproduction

Download the pinned public RVT/IFC pair, then produce the **same binary
and flags** off/on research conversions without quantity recovery. The
separately pinned M15 recovery baseline must not be compared to an
on-run with different flags. Build the exact M11 faceted probe and run it
on the two public source root IDs. See the M17 lab reproduction notes
for the guarded review option and negative controls.

```sh
python bimcollect/audit_m17_wc_review.py \
  --rvt /path/to/ARK_NordicLCA_Office_Concrete_As-Built.rvt \
  --reference /path/to/ARK_NordicLCA_Office_Concrete_As-Built_Revit.ifc \
  --baseline /path/to/off \
  --candidate /path/to/on \
  --probe /path/to/local/faceted.jsonl \
  --output /path/to/local/actual.json
python -m unittest discover -s bimcollect -p test_audit_m17_wc_review.py
python -m unittest discover -s bimcollect -p test_audit_m17_polygon_support.py
```

The test suite covers affine site and marker requirements through the
actual inputs and tests geometric matching, orientation reversal,
one-to-one matching including duplicate and ambiguous facets, a
nonfitted translation negative, bound checks, exact positional edge
and dyadic zero classification, wrong/duplicate native source-owner
marker and review policy rejection, missing baseline refusal, and
native quantity relation refusal. Source raw coordinates and per-face
witnesses stay local.

## Actual explicit V2 laboratory output

The first isolated attempt safely refused both selected IDs: one shared
owner hash was not sufficient because the analytic carrier is separately
owned per placement. The corrected signature-gated review validates the
actual exact root, shared `GPolyMesh` owner and distinct analytic
`Geometry` owner per placement, with all 12 ordinary native face tags,
586 ordinary triangles, and 390 authored triangles. The existing pure
2026 review scope is not globally broadened.

On the exact same feature-enabled binary and identical no-recovery flags:

| Public WC tag | Actual direct IFC source triangles | All source facets matched, oriented (of 976) | Numeric whole direct source correspondence upper (mm) | Authored leaf direct→reference polygon support upper (mm) |
|---|---:|---:|---:|---:|
| 1414271 | 976 | 976 | 0.000867314 | 0.000880108 |
| 2607843 | 976 | 976 | 0.000894610 | 0.000864732 |

All 1,952 directly serialized source triangles are accounted for by an
oriented bijection. Four near-coincident candidate alternatives per body
mean the geometric bound is valid, but not a unique per-face ordinal
provenance certificate. The actual directly written review source owners
and carrier markers independently match the pinned root/analytic/faceted
hashes. The baseline to actual independent kernel comparison improves the
worst bidirectional sampled mismatch from **346.381712 mm to 7.789525 mm**
(97.75% reduction), and reference vertices to candidate are within
0.000807 mm. The coarser native cylinder chord explains the ordinary
interior residual as measured in M12; this is not a certified
whole-body continuous bound to the native analytic surface.

### Independent kernel does not preserve every directly written facet

IfcOpenShell 0.9.0.post1 tessellates 940 triangles per candidate body while
the direct IFC explicitly retains 976. In the strict writer threshold
0.003048 mm, 899/940 kernel triangles each have oriented corresponding
direct triangles. At a separate kernel-only 0.01 mm diagnostic bound,
all 940/940 match oriented direct triangles (max corner movement
0.007281 mm; nearest-surface sampled mismatch ≤0.000677 mm). This separate
tessellator tolerance does not weaken the strict direct-source bound
above, and an incomplete kernel subset is not reported as a complete
facet-set correspondence. Exact six-decimal STEP coordinate checks
classify the 36 absent direct triangles each as 13 exact zero-area
and 23 nonzero nonduplicate small facets. Their summed pre-kernel
geometric facet area is approximately 3.596 and 3.525 mm² respectively.
These are not recovered quantity or physical surface measurements. Do
not delete them or infer native edge identity from positional aliases.

The independent candidate kernel surfaces still have 408 quantized bad
oriented edges each (native reference 144), no duplicate/degenerate
kernel triangles, and are not proven closed. No native volume is emitted
or estimated. The actual exact IFC review flag remains a fixture-specific
research patch, disabled by default.

### Whole-output A/B gate

- 13,742/13,742 IFC product GUID/class/Tag/meta and placements exact;
  all 13,740 other product representations unchanged.
- All 12,664 explicit quantity associations, total standard quantity
  roots, relationship graph, type objects, units and representation
  contexts unchanged. Both selected WC products remain without
  IfcElementQuantity relations.
- Takeoff and colors byte-identical. The explicit review-source
  property markers are the only allowed changed target property sets.
- Diagnostics are not byte-identical when the requested visual review
  bodies replace boxes. The independent position-sensitive JSON path
  comparison counts 6,024 path differences (6,017 under the ordered
  export-decision list, three decoded, four exported), **not a semantic
  count of modified element decisions**. The separate keyed diagnostic
  and material/style audit is the scope gate for those changes.

The [compact public aggregate](benchmark-results/M17-WC-REFERENCE-PUBLIC-RESULTS.json)
contains source/reference/probe/binary/code and A/B artifact SHA-256 pins,
numeric scoring maxima, body-item counts, complete polygon-support
results, and whole-output semantic comparison results. It contains no raw
coordinate arrays, reconstructed triangles, private data, or native model
files. The full actual JSON audit stays local; its diagnostic path list
is reduced to top-level counts via `Counter(path.split("/")[1])`, and
per-mesh raw coordinate bounds and volumes are excluded. Twenty-two
reference and fourteen polygon-support unit controls pass (36 total).
