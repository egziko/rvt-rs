# M17 — selected mixed native sanitary-fixture visual review (research only)

## Scope

The public NordicLCA Office Concrete As-Built source and its own Revit IFC4
export are a measured same-save 2024 pair, distributed through VTT/BIM4LCA
(CC BY-SA 4.0). Pins are in `research/bim4lca-measure.tsv`. The two selected
WC occurrences are native tags 1414271 and 2607843, one family with rotated
and mirrored placements. These are not two independent family holdouts.

M11 verified an authored 255-point/390-triangle FacetedTopology8 leaf
(normal binding 2, 144 native open oriented edges). M12 verified 12 selected
ordinary native primitives (3 planar, 9 cylinders) and explained the prior
7.78955 mm sampled surface discrepancy almost exactly by the native IFC's
coarser analytic cylinder chord sag. The finer source-based tessellation
must not be distorted to match the coarse reference. Source leaves are
visual evidence, not a volume oracle. The existing production route remains
limited to pure authored facets on measured 2026 review files.

## Isolated explicit laboratory path

The archived `research/m17-mixed-wc-review.patch` (relative to the pinned M16
source `f4a106893a2c74675d162d85bc02b34bd9fcd88f`) adds an **unstable-research build only** path gated by
`RVT_M17_MIXED_WC_REVIEW=1`, existing `--review-faceted-id` flags for both
exact public WC element IDs, 2024 saved and layout release, ordinary saved
graphics and no quantity recovery or incompatible modes.

The native reader verifies complete current channel-103 records, an exact
per-occurrence root body SHA-256 and exact shared authored facet owner 1414247 SHA-256 and **distinct**
per-occurrence analytic owner hashes (1414255, 1415139) prior to enabling
the review decoder. The attach path verifies the two exact source owners, one authored
faceted object 63 with exactly 255 points/390 faces and 12 ordinary uniquely
tagged primitives from carrier 114 of the per-occurrence analytic owner;
exact per-face vertex and triangle counts from the M11 probe, 586 ordinary
triangles in total for each occurrence; clean visible selected surface
evidence, finite coordinates, valid indices, no regions, no collapsed ruled
profile or unbounded faces, and exactly the known nested-detail exclusion.
The primitive counts alone do not certify actual emitted geometry; the
independent actual geometry audit must verify complete current source
correspondence and may withhold a stronger claim if counts disagree.
The candidate must be a unique replaceable box of IFC sanitary-terminal
class in the native plumbing-fixture category, not a host, room, ordinary
saved mesh or rendered-asset update.

The output uses existing explicit M12 visual review metadata
`research_review_native_faceted_surface`, `GeometryReviewRequired=true`,
with M17 policy: *not proven closed; no new quantities*. It intentionally
does not feed native solid quantities or ordinary body admission. There is
no change to the default converter or to the existing 2026 pure-facet
lane. The patch is not a supported generic mixed-mesh option.

## Reproduce safely

Use an isolated copy of the exact M16 source and verify the externally
pinned source before running. Do not commit input RVTs, IFCs, raw graph
records or user project derivatives. Build once, then use the same binary
and options for the default and explicit review conversion. An example
with source provenance and fixed clock:

```sh
source_rvt=/path/to/ARK_NordicLCA_Office_Concrete_As-Built.rvt
printf '%s  %s\n' \
  747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906 \
  "$source_rvt" | sha256sum -c -
git apply --check bimcollect/research/m17-mixed-wc-review.patch
git apply bimcollect/research/m17-mixed-wc-review.patch
cargo build --locked --profile ci --bin rvt-ifc --features unstable-research -j4
# All invocations use distinct output directories.
SOURCE_DATE_EPOCH=946684800 RVT_M17_MIXED_WC_REVIEW=0 \
  target/ci/rvt-ifc "$source_rvt" -o /tmp/m17-off/model.ifc --mode geometry \
  --revit-property-sets --diagnostics /tmp/m17-off/diagnostics.json \
  --takeoff-report /tmp/m17-off/takeoff.json --color-report /tmp/m17-off/colors.json \
  --element-provenance --export-decisions
SOURCE_DATE_EPOCH=946684800 RVT_M17_MIXED_WC_REVIEW=1 \
  target/ci/rvt-ifc "$source_rvt" -o /tmp/m17-on/model.ifc --mode geometry \
  --revit-property-sets --diagnostics /tmp/m17-on/diagnostics.json \
  --takeoff-report /tmp/m17-on/takeoff.json --color-report /tmp/m17-on/colors.json \
  --element-provenance --export-decisions \
  --review-faceted-id 1414271 --review-faceted-id 2607843
```

Create the two output directories first. The CLI's review route expressly
rejects `--recover-quantities`; the ordinary and candidate A/B run must
therefore both omit that switch. The converter must refuse a wrong release,
wrong requested ID set, or incompatible recovery mode. A pre-existing
bounding-box refusal or an unproven partial source body remains withheld.
The same-save native-reference checks use the pinned IFC SHA
`b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382`.
Require exact placement, identity, non-target representation, all quantity,
relationship, material, color and unit preservation; the two output bodies
are not asserted closed or native-reference equivalent.

## Raw source topology and seam evidence (independent probe)

In addition to the existing M11/M12 carrier probes, the M17 raw native
topology probe independently re-reads the three bounded complete
object graphs and exact SHA (one shared authored facet owner, two distinct
analytic owners), validates schema pointer declaration and raw
field-span/token/class offsets before resolving owning or external
backreference pointers, and traverses the native Geometry's exact Face,
Loop and Edge incidence. It verifies the authored FacetedTopology8 pointer
separately. Native graph closure does not imply geometric or triangulated
closure.

```sh
cargo build --locked --profile ci -p rvt-probes \
  --example probe_m11_faceted_carriers \
  --example probe_m12_analytic_carriers \
  --example probe_m17_wc_native_topology -j4
target/ci/examples/probe_m11_faceted_carriers "$source_rvt" \
  1414271 2607843 > /tmp/m17-faceted.local.jsonl
target/ci/examples/probe_m12_analytic_carriers "$source_rvt" \
  1414271 2607843 > /tmp/m17-analytic.local.jsonl
target/ci/examples/probe_m17_wc_native_topology "$source_rvt" \
  > /tmp/m17-topology.local.jsonl
python bimcollect/audit_m17_wc_native_edges.py "$source_rvt" \
  /tmp/m17-topology.local.jsonl /tmp/m17-analytic.local.jsonl
python -m unittest discover -s bimcollect -p test_audit_m17_wc_native_edges.py
```

The source-edge audit verifies each occurrence's exact analytic owner and
local primitive meshes separately, including the raw native loop successor
sequence; it compares paired original UV edge samples evaluated in their
own source surfaces. The two selected occurrences share an authored facet
owner but their analytic source records, local vertex counts, and placement
transforms differ; they must not be collapsed into one source identity. Nearest vertex checks stay within the same native face;
rounding counts are diagnostic only and not permission to merge points.
Only aggregate measured evidence should be published.

## Actual M17 source and conversion witnesses

The actual M11 probe re-execution reproduced the previously published
probe text SHA-256 exactly:
`3a8643d9271b259de22d4025113b0e6aa5913dbfdd83057ae01a39319e7fdf1b`.
It showed that each root selects four carriers, including two empty
native Geometry carriers which produce no primitive; the single authored
faceted leaf is shared, while the ordinary analytic owner differs by
occurrence. The first conservative M17 prototype refused both actual
requests because it assumed one shared source owner for all primitives;
its refusal was retained as a fail-closed regression. The final measured
gate corrects that assumption rather than weakening source identity.

| Native identity | Root 1414271 | Root 2607843 |
|---|---:|---:|
| Shared GPolyMesh owner / object | 1414247 / 63 | 1414247 / 63 |
| Shared empty Geometry | 1414247 / 3 | 1414247 / 3 |
| Analytic Geometry owner / object | 1414255 / 114 | 1415139 / 114 |
| Empty Geometry in analytic owner | 1414255 / 4 | 1415139 / 4 |
| Selected ordinary primitive triangles | 586 | 586 |
| Authored facet leaf triangles | 390 | 390 |
| Authored leaf transform determinant | +1 | −1 |

The same 12 analytic face tags have exact measured triangle counts for
both occurrences: tag/count 19/115, 29/11, 32/12, 35/30, 38/22, 42/22,
45/56, 48/56, 51/22, 54/22, 58/70, 60/148. The V2 gate additionally
checks per-root vertex counts, which differ on several analytic faces
and are not treated as one shared local source mesh.

The actual V2 feature binary SHA-256 is
`6e68916190b8d597d519ffdc6bc8f7361bdf52f2b7addb42e3cad4a6efd9ad8c`.
Its default/off no-recovery IFC SHA-256 is
`2344baffc1d0df1e9f11b8466f622859176cd0db0a41eb003f2ff5393b3ddf0c`;
its explicit candidate is
`66398f4774b4d048391178ddda027796c6e49a488e3ca2a81663d4e3b009f4cd`.
Both before/after takeoff JSON bytes
(`cb438fb91afea1d651174366cbada8bd94cefb83849510d26661bba3fe23d549`)
and color JSON bytes
(`271546429cabc916973070c0a6760fb98320dd64417223d688803f0832f88f61`)
are identical. Diagnostics record the two permitted geometry review
replacements rather than remaining byte-identical.

Actual V2 output: both fixture requests recovered, 54→52 Office bounded
approximation candidates plus 2 explicit review-only visual bodies; each
candidate direct indexed IFC contains all 976 selected oriented source
triangles independently matched. This is an actual source-shape visual
replacement, not a closed/native-exact body claim. The V2 feature-off default
and the feature-on/no-ID outputs matched the corresponding no-recovery
baseline artifacts exactly. The explicit disabled-switch/selected-ID,
one-ID, bad-ID, recovery-mixed and wrong-release requests failed as intended.

## Native analytic topology and concrete remaining seam defect

The separately compiled raw native topology probe succeeded for both
analytic source owners. Across 505 exact pointer-span witnesses, 408 were
schema external unique current same-owner backreferences, 73 owning graph
edges, and 24 null relations. Each analytic carrier has 12 faces/loops
(3 Plane, 9 CylSurf), 30/30 reciprocal native two-face edges, one connected
12-face component, no native boundary edge, outside-carrier edge or
incidence mismatch. This is native graph incidence evidence only,
not orientable geometric-solid closure.

The [native edge aggregate](benchmark-results/M17-WC-NATIVE-EDGE-PUBLIC-RESULTS.json)
reports 108/108 paired saved original source UV samples per occurrence:
side-to-side binary64 surface evaluation difference at most
2.3051e-11 mm, and each saved sample is retained as a vertex in each
adjacent source mesh (worst nearest vertex distance 4.013e-11 mm).
Nonetheless each decoded analytic mesh has 305 bad oriented edge uses
at the prior 1e-6-foot position diagnostic (298 one-use and 6 over-two-use,
12 repeated-position triangles; one additional bad oriented edge has two
noncancelling uses). This is separate from the open authored leaf.

The follow-up [boundary-chain audit](audit_m17_wc_native_chains.py) uses
the exact reciprocal native edge identity and pairs consecutive saved
UV samples. It builds a diagnostic quantized boundary graph for each
source face (ignoring zero-area triangles *only in this census*); it
refuses paths through another original trim sample, ambiguous routes or
branching boundary vertices. It measures sampled vertex-to-polyline
distance; no snapping, welding, source triangulation or IFC is changed.

```sh
python bimcollect/audit_m17_wc_native_chains.py "$source_rvt" \
  /tmp/m17-topology.local.jsonl /tmp/m17-analytic.local.jsonl
python -m unittest discover -s bimcollect -p test_audit_m17_wc_native_chain*
```

Both occurrences exhibit the same substantive pattern: all 78 source
UV sample intervals have two uniquely traced adjacent mesh boundary
chains; 36 match exactly at the 1e-6-foot coordinate diagnostic and 42
differ, 36 of those by station count. Worst measured sampled
chain discrepancy 0.0912703 mm; the two highest-residual source edges
join native face tags 45/60 and 48/60. This is directly actionable
native-source tessellation boundary subdivision work, not absent
analytic geometry or incorrect saved trim-point positions. The
[aggregate](benchmark-results/M17-WC-NATIVE-CHAIN-PUBLIC-RESULTS.json)
records both measured occurrences and scoped outcomes without raw
geometry arrays. Seven native-edge audit and five chain-audit synthetic
tests passed. A later repair would need common source-supported
analytically evaluated edge stations on both adjacent faces and
independent full nonzero face/normal/material/quantity checks. No
tolerance relaxation or sliver deletion is admitted by these findings.
