# M20 native selected visual-review regression gate

This gate distinguishes actual source extraction, actual IFC writer output,
and ordinary compatibility. It is **not** an analytic or closed-solid
certification and it must not promote new quantities. No reference IFC
geometry is passed to the Rust source extraction.

## Public corpus and default controls

`audit_m20_default_controls.py` reads the existing pinned M15 manifest. The
seven exact source inputs cover the RE1 2025 Architecture/Mechanical/Plumbing/
Electrical files, the two Nordic 2024 models, and Autodesk's 2023 mechanical
sample. The script verifies each input byte count and SHA-256, then every
ordinary generated IFC, diagnostics, takeoff and color artifact against the
28 existing historical pins. A changed output is a failure, not an opportunity
to re-pin against the candidate.

```sh
python bimcollect/audit_m20_default_controls.py \
  --manifest bimcollect/benchmark-results/M15-EXACT-DEGENERACY-PUBLIC-RESULTS.json \
  --fixtures "$RE1_AND_AUTODESK_FIXTURES" "$NORDIC_FIXTURES" \
  --candidate "$M20_CLI" --output "$LOCAL_WORK/default-seven" --negatives
```

The five actual negative cases are missing a member of the full selected
Office set, duplicate selected member, Office set against actual Housing
(2024), correct Office set with incompatible quantity recovery, and Office
set against actual RE1 2025. Every one must refuse *before any IFC file is
created*. This is separate from ordinary default artifact checks.

For conversion performance, use the same CI-profile compiler and build flags
for old and new binaries (old research build with experimental env switches
absent is an acceptable **measured previous binary control**, not a claim to
measure an untested default-feature binary). Run sequentially on a quiet
machine, in alternating AB/BA order:

```sh
python bimcollect/audit_m20_default_controls.py \
  --manifest bimcollect/benchmark-results/M15-EXACT-DEGENERACY-PUBLIC-RESULTS.json \
  --fixtures "$RE1_AND_AUTODESK_FIXTURES" "$NORDIC_FIXTURES" \
  --baseline "$PRIOR_CLI" --candidate "$M20_CLI" --repeats 2 \
  --output "$LOCAL_WORK/paired-default"
```

The script records wall time, child CPU time and peak RSS for each actual
conversion, verifies all artifacts before including the timing, and groups
only complete pairs. It produces median/min/max paired ratios; unrelated
concurrent work invalidates a speed interpretation. First-build or one-off
noise is not a performance improvement claim.

## Previous 2026 opt-in compatibility

The local-only FlowBIM 2026 source pair is pinned in
`research/holdout-models.tsv` and the prior M12 report (no redistribution
license stated). No fixture IDs, per-element results, native source or
generated IFC may enter Git. The actual prior M12 review CLI is separately
verified by `audit_m20_flowbim_control.py`: discover candidate/negative scope
from exact native GUID/class/Tag and prior fallback, preserve its eleven
recovered review bodies, one refused actual body and one missing ID. Ordinary
and explicit-review outputs must reproduce the known M12 IFC hashes, then
new and prior CLI must produce all eight artifacts byte-for-byte.

```sh
python bimcollect/audit_m20_flowbim_control.py --rvt "$FLOWBIM_RVT" \
  --reference "$FLOWBIM_IFC" --baseline "$PRIOR_CLI" --candidate "$M20_CLI" \
  --output "$LOCAL_WORK/flowbim-compatibility"
```

## New 2024 native review: no-writer source witness, native IFC readback

The independent existing raw graph scope witness
`probe_m19_complete_scope.rs` must prove all selected current owner hashes,
native carrier/Face census, source pointer resolution, exact native
occurrence matrices, and physically exact empty vectors. Use detail 3
and the full measured source root set per file. The no-writer
`research/probe_m20_native_review.rs` is a feature-build source probe:
compile it in the actual candidate's research-enabled crate context (copy
to `probes/examples/` locally if necessary). It invokes
`native_saved_scene::m20_extract_selected_review` directly, without a
reference file or IFC writer. Its JSONL is local and must not enter Git.

Run the actual M20 review CLI with the full measured source root set and no
quantity-recovery flag, using the ordinary geometry/parameter/diagnostic/
takeoff/color/provenance options. Then independently audit:

```sh
python bimcollect/audit_m20_native_review.py --model office \
  --rvt "$OFFICE_RVT" --reference "$OFFICE_NATIVE_IFC" \
  --prior-baseline "$PINNED_DEFAULT_DIR" --baseline "$PINNED_NO_RECOVER_DIR" \
  --scope "$LOCAL_WORK/office-raw-scope.jsonl" \
  --source "$LOCAL_WORK/office-m20-source.jsonl" \
  --native-control "$LOCAL_WORK/office-m19-old-complete-carriers.jsonl" \
  --ruled-chord-proof bimcollect/benchmark-results/M19-RULED-REFERENCE-CHORD-COMPLETE-PUBLIC-RESULTS.json \
  --bvh "$LOCAL_WORK/m13-distance-bvh" \
  --source-report "$LOCAL_WORK/office-source-only-result.json" \
  --candidate "$ACTUAL_NATIVE_REVIEW_DIR" > "$LOCAL_WORK/office-actual-gate.json"
```

Repeat with Housing. The exact M19 baseline and same-save native reference
hashes are checked. Each emitted actual source primitive must map to a
unique selected current native carrier/face tag in independent scope; no
foreign, duplicate, hidden, filtered, region-split or missing face is allowed.
The unchanged carrier 148/149 arrays must compare exactly to actual prior
source decoder arrays. **The audit never substitutes a control mesh for the
native candidate.** World positions are those of the actual no-writer source
extraction; matrix labels used for independent carrier census are from the
raw scope witness and native same-save reference placement is independently
scored. No registration is fitted.

All recovered carrier/leaf groups are scored bidirectionally using the
existing independently checked M13 filled-triangle BVH:
- 384 is a <=1 mm finite sample gate.
- 417 is the explicitly measured coarse-reference 2.6 mm finite sample bar
  with <=0.3 mm native-vertex distance, tied to the independent M19 source
  chord witnesses, not an altered decoder tolerance.
- 148/149 must retain exact source arrays and prior measured coarse-reference
  calibration.

The actual serialized IFC must then have a complete oriented source
triangle bijection within the existing writer rounding bound. A mapped
representation is admitted only when each declared exact rigid transform is
resolved recursively and every inverse map user is a selected current sink
from the same independently witnessed native symbol owner; neither a
type-owned nor unrelated shared map is accepted. Leaf Closed=True is
always refused.

The IFC kernel independently checks visible surface/vertex consistency and
exact unordered three-position triples versus the serialized geometry, with
orientation matched separately. A tolerance-only extra unoriented match
does not establish an actual reversed triangle when the kernel has changed
the triangulation. Different triples are reported explicitly, not granted
winding equivalence. The kernel may omit or retriangulate microfacets but
must not add foreign geometry; meaningful exact opposite-position-triple
matches (minimum altitude above the writer coordinate bound) fail the
strict kernel orientation gate. All unrelated geometry, product identities, placements,
material/style/type/context/units, property sets and typed quantity
associations must match baseline exactly. Diagnostics must reproduce only
the expected selected review scope; takeoff/color sidecars must match
exact bytes. A native source-only audit or generated-but-unvalidated IFC is
not a successful actual review result.

No reference mesh-copying, invented surface, closed-solid or native entire
analytic-accuracy claim. A body that fails any criterion stays in explicit
research only. Publish aggregate counts/hashes only; keep source probes/raw
arrays and actual IFC files local/authorized Library.


## Actual M20 v3 results (native Rust selected review, not default)

Candidate CI-profile research binary SHA-256
`647a7a342a547f8e3be57e7d3ae73c73515bd5df53d55d8ce78ebd14e87330bd`.
Actual native CLI recovery of all fifteen measured 2024 sinks, not a Python
IFC postprocessor. The independent no-writer source probe emitted all
current native Face primitives, with 405 exact pre-existing source carrier
148/149 arrays preserved. Both source-only selections pass all reference
leaf groups without registration. Both actual IFCs re-read with complete
1,261,817/1,261,817 orientation-preserving triangles within the actual writer
corner rounding bound (657,554 Office and 604,263 Housing), ten mapped and
five direct occurrences. Exact current symbol ownership, no Closed=True,
all 15,512 product identities/placements/metadata, 13,921 typed quantity
associations, unrelated geometry, material/style/context/type/relationship
graphs, diagnostics scope and takeoff/color sidecar bytes are preserved.

The independently reread IFC kernel has all native vertex positions in the
serialized source set and worst finite sampled difference **0.031492 mm**
across all fifteen. Housing passes all kernel checks. Office has **two
meaningful exact reversed position triples in one reviewed occurrence**
(max altitude 0.01499693 mm, area 0.00055250 mm², edge 0.07368175 mm); the
actual serialized source orientation of those IFC triangles is still
correct. Separate kernel re-triangulation means the full strict kernel
winding criterion is not certified. This result therefore stays explicit
visual review only, not default promotion. The full audit emits the actual
combined report before returning nonzero for a failed strict kernel check.

The source-only, direct IFC/writer, kernel and exact semantic phases were
executed independently on the same pinned files and candidate. The
aggregate verifies actual output/sidecar hashes and source/writer counts,
and reports direct/semantic success separately from kernel acceptance:
`benchmark-results/M20-NATIVE-REVIEW-PUBLIC-RESULTS.json`.
All seven ordinary public models (2023/2024/2025) reproduced 28 historical
artifact hashes, five invalid explicit selection requests were refused
before IFC creation, and the prior Revit 2026 pure-faceted explicit-review
route reproduced all eight old/new artifacts including both historical
IFC hashes and all eleven prior reviewed occurrences.
`benchmark-results/M20-DEFAULT-REGRESSION-PUBLIC-RESULTS.json` records
actual frozen binary provenance. No new closed solids or quantity values.

Two quiet actual paired default timing runs per representative, in AB/BA
order, old feature binary versus final v3 feature binary, all research
environment switches absent. Every timing run matched the same historical
four artifacts (8 conversions, 32 artifacts). Housing 2024 prior wall
29.903/27.415 s, candidate 30.693/29.258 s; median paired ratio **1.0468**
(+4.68%, two samples), peak RSS maximum 1,054,764 → 1,058,072 KiB
(+0.31%). RE1 Mechanical 2025 prior 0.951/1.079 s, candidate 1.518/0.867 s;
subsecond pair ratios 1.5965/0.8028 show substantial timing noise. This
does not establish an ordinary parsing/conversion speedup. The explicit
new native review removes the Python geometry postprocess, but its
additional mesh work is a distinct workload from ordinary export.
