# M11 — Selected native faceted carrier research
**Status: verified native surface leaf, research/visual review only. No production IFC or quantity changes.** Two placements of one sanitary fixture family are evidence, not independent family coverage.

## Evidence
Public BIM4LCA NordicLCA office concrete as-built RVT and the project's own Revit IFC4 export (saved/layout release 2024), supplied by VTT via the [BIM4LCA model distribution](https://cris.vtt.fi/en/publications/bim-files-to-download/), CC BY-SA 4.0. The paired files are not committed. Source and reference pins are in `research/bim4lca-measure.tsv`. We read the RVT's own schema and bounded current graphics records, not Autodesk implementation or decompiled code.

- RVT SHA-256: `747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906`
- Revit IFC SHA-256: `b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382`
- Baseline M10 source commit: `e60d9155e798baabcbdcfec0fa0ec2fbb430ab1d`, binary SHA-256 `e3f2338fad95397413910239e3eb795bfb78f0fa9ffcb03ec0be22869407b7a5`; actual baseline office IFC SHA-256 `f9fcd8e7163ab2932af06fb9aa1626550ed6a0dd49a0829fc0e92ac144e73499`.
- Exact public IDs 1414271 (`3jzuKaCoj7duM8YUpx6QEY`) and 2607843 (`2T7gRjEFvBgRaNLZHAfFno`), both `IfcSanitaryTerminal`, IDO 76115-01 WC-2, same native type tag 1414255; no IfcElementQuantity relation. They use a rotation and a mirrored transform respectively.
- Actual probe text SHA-256 `3a8643d9271b259de22d4025113b0e6aa5913dbfdd83057ae01a39319e7fdf1b`, compiled Rust 1.101.0 research probe binary `de70e19195885290dddd46954df7138d83a7e331e78a4e9aa2912a72ea1d42a9`. Independent audit JSON without optional OBJ artifact metadata `296eac23d7fea41f4a0c0e74a3ea58c83e230953f5b35519d0bdcc75fec3be83` (Python 3.12, IfcOpenShell 0.9.0.post1, NumPy 2.6.0). These hashes pin the actual run, not a requirement to reproduce compiler timestamps.

## Native source witness
Both roots have complete bounded current channel-103 `GElement` graphs. Their selected shared owner is native ID 1414247, complete record body SHA-256 `88f52aef1f9859363a30e796828984f016aefeaf6a0d8ba54f729f90ede2f6c6`, `Partitions/425`, record offset 2082. The selected visible/accepted `GPolyMesh` object 63 (start 19876; path [0,1,0,2,16,0,1,2,63]) resolves its explicit topology pointer (offset 19896, class tag 1763, token 4294967295) to object 64, `FacetedTopology8` (start 19922), under normal binding 2. All 255 source points are used; all 390 indexed triangular facets have one stored normal that follows the winding within the existing 0.1-degree guard. One edge-visibility flag per facet: values 3 (93), 5 (10), 6 (83), 7 (204). No malformed or degenerate raw facet and no duplicate raw facet. There are **144 edges that fail oriented two-use closure**, also present in the matching native IFC leaf. The native geometry is a surface, not a watertight solid.

The ordinary reader's two diagnostics are `object 5: nested detail-family filter requires view semantics` (already tolerated by the measured 2023+ IFC pass) and `object 63: unsupported faceted topology`; 12 ordinary decoded primitives, 586 triangles, zero unbounded faces. The audit permits exactly this existing detail-filter diagnostic on the exact pinned witness only; it never changes a diagnostic or runs a relaxed production decoder.

## Independent comparison to Revit IFC
Both IFC bodies have exactly two `IfcPolygonalFaceSet` items in the native reference: 390 triangles for the faceted leaf (STEP IDs 83464 and 372786), 140 for the analytic-surface item (83290 and 372615). IfcOpenShell tessellated each actual IFC product independently in its own site frame. All vertices, centroids, and edge midpoints were measured against the nearest triangle in both directions; this is **sampled surface discrepancy**, not exact continuous Hausdorff distance. No registration, fitting, or arbitrary translation was applied.

| Comparison (worst across both placements) | Baseline box | Proposed whole surface, research only | Native faceted leaf only |
|---|---:|---:|---:|
| Our triangles / reference triangles | 12 / 530 | 976 / 530 | 390 / 390 |
| Largest sampled distance, both ways | 346.382 mm | 7.790 mm | 0.00001298 mm |
| Reference vertices to proposed surface | 182.054 mm | 0.00001094 mm (327 / 327 vertices each) | 0.00001277 mm (255 / 255 each) |
| Proposed vertices to reference surface | 346.382 mm | 1.18789 mm | 0.00001298 mm |
| World-bounds max delta | 99.9999 mm | 0.00000170 mm | 0.00001078 mm |
| Area relative delta | +14.20528% | +0.07817% | −0.000002987% |
| Our bad oriented edges / reference | 0 / 144 | 449 / 144 | 144 / 144 |
| Our degenerate triangles / reference | 0 / 0 | 12 / 0 | 0 / 0 |
| Trustworthy closed whole-mesh volume? | No (approximate box) | No | No |

The authored faceted leaf is independently validated on both placements. The ordinary analytic-surface part alone has 586 vs 140 native triangles, 305 bad oriented edges, and 12 degenerate ordinary triangles. All 72 native analytic item vertices lie within 9.2e-12 mm of the ordinary proposed surface, but sampled interiors differ up to 7.78955 mm, with the largest residual near native face tags 58 and 60. The complete research proposal passes the upstream reference-vertices-only 0.001-foot (0.3048 mm) criterion (RE-329), **not** an all-surface interior-error or watertightness criterion. Coarse reference tessellation is consistent with this residual; it is not a proof of exact whole shape. No standard IFC quantities are synthesized from these measurements, and no IFC product body or diagnostic changes.

The public office-building-permit file is another save/variant of the same building; not an independent family holdout. Existing upstream RE-342 and RE-557 show the ordinary `FacetedTopology8` route must remain outside default meshing; the rendered-asset route is separately guarded and not broadened. The private fixture's Hermite and collapsed-ruled failures are distinct. No production promotion until a distinct same-save family witness and trustworthy whole-body policy are demonstrated.

## Reproduce
From the M11 repository root with Rust 1.101.0, Python 3.12 and the pinned source available:
```bash
repo="$PWD"
work=$(mktemp -d)
mkdir -p "$work/nordic" "$work/baseline" "$work/preview"
python tools/ci/fetch-bim4lca.py research/bim4lca-measure.tsv "$work/nordic" \
  ARK_NordicLCA_Office_Concrete_As-Built.rvt \
  ARK_NordicLCA_Office_Concrete_As-Built_Revit.ifc

# Build the unmodified default M10 converter before the research-feature probe.
cargo build --locked --profile ci --bin rvt-ifc -j4
cp target/ci/rvt-ifc "$work/rvt-ifc-m10"
(
  cd "$work/baseline"
  SOURCE_DATE_EPOCH=946684800 "$work/rvt-ifc-m10" \
    "$work/nordic/ARK_NordicLCA_Office_Concrete_As-Built.rvt" -o model.ifc \
    --mode geometry --revit-property-sets --diagnostics diagnostics.json \
    --takeoff-report takeoff.json --recover-quantities --color-report colors.json \
    --element-provenance --export-decisions
)
cargo build --locked --profile ci -p rvt-probes \
  --example probe_m11_faceted_carriers -j4
target/ci/examples/probe_m11_faceted_carriers \
  "$work/nordic/ARK_NordicLCA_Office_Concrete_As-Built.rvt" \
  1414271 2607843 > "$work/probe.jsonl"

python -m venv "$work/venv"
"$work/venv/bin/pip" install ifcopenshell==0.9.0.post1 numpy==2.6.0
"$work/venv/bin/python" bimcollect/audit_m11_faceted_surfaces.py \
  --repo "$repo" --probe "$work/probe.jsonl" \
  --rvt "$work/nordic/ARK_NordicLCA_Office_Concrete_As-Built.rvt" \
  --reference "$work/nordic/ARK_NordicLCA_Office_Concrete_As-Built_Revit.ifc" \
  --baseline "$work/baseline/model.ifc" --output "$work/audit.json"

"$work/venv/bin/python" -m unittest discover -s bimcollect -p test_m11_faceted_surfaces.py
```

The baseline SHA check deliberately refuses any different IFC. If reproducing later from a different M11 converter build, build M10 at the pinned source commit in a separate checkout and use its exact default baseline. The probe and audit can still run from that later source where their explicitly checked graph contract is unchanged. Run the same audit a second time with a **new** JSON output path and `--preview-dir "$work/preview"` to create two local OBJ artifacts of the exact faceted native **leaf only**, retaining the native document frame in internal feet, source identifiers, mirrored winding, and the review-only / nonclosed notice. The audit JSON retains original diagnostics, detailed source evidence, and per-artifact hashes. No input RVT/IFC or quantity file is modified. These derived public review artifacts are not checked into the repository.

14 synthetic tests cover closed, open, duplicate and degenerate surfaces, mirror/winding, exact and translated surface distances, malformed/noninteger-index/nonfinite/perspective/singular transform refusal, checked exclusive review-OBJ output, unverified preview rejection, and wrong probe root rejection.

## Separate experiments that remained refused

On the same pinned office pair, `probe_m11_detail_alternatives` selected
the existing saved representations at native detail levels 1, 2 and 3.
Six exact matched sanitary terminals remained incomplete at every level:
unsupported Hermite surfaces or invalid trim boundaries. One already-decoded
control changed from 70 to 62 primitives at detail 1, confirming that the
detail selection was actually applied. The strict positive frame control
also refused at 0.009614 mm (threshold 0.003048 mm); no candidate fidelity
claim is made. Lower detail is not an automatic replacement for the saved
full-detail body.

An isolated **laboratory-only** port of upstream rational B-spline profile
support ([#2565](https://github.com/DrunkOnJava/rvt-rs/commit/5e4d8021c411c0d5856c9cff373ce387e09c1450))
retained this fork's stricter closure gate on the two pinned Nordic office
terrain concrete/timber BuildingPermit pairs. Twelve repeated waste-terminal
occurrences of one family decoded further but still failed combined mesh
closure. There were zero geometry replacements; all 304 product identities,
representations and placements, 36 quantity associations and the complete
takeoff reports were unchanged. Each of the 84 individual native IFC body
items passed oriented edge closure, while each aggregate body had 16 contact
edges violating the strict combined closure criterion. Next, establish native
carrier identity and closure independently, and prove contact rather than
overlap; do not globally relax solid admission. Neither experiment was
enabled in the production converter.
