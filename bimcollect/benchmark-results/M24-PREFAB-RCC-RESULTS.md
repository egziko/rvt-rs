# M24 public 2027 RCC holdout, actual M23 feature exports

**Scope:** local public holdout evaluation, not release/certification, no
default code edits or quantity promotion. Publisher links, licence and
initial discovery are in `M24-PUBLIC-MEP-CORPUS.md`.

## Provenance and exact bytes

Both previously identified public IFC and RVT files are now fetched
and independently checked against their immutable Git blob SHA1, byte
count and SHA-256. Use `M24-PREFAB-RCC-PUBLIC-PINS.json` for exact digests.
The CFB reader olefile 0.47 reads raw BasicFileInfo and Global/History;
a bounded first complete gzip member verifies its CRC and native content
GUID at offset 22. Independent IfcOpenShell 0.9.0.post1 reads the native
Autodesk Revit 27.3 IFC4 ReferenceView headers.

- MEP: BasicFileInfo release 2027, build 20260907_1515(x64), one save.
  The native History content GUID, BasicFileInfo document GUID and save
  increments all match the reference's ContentGUID, VersionGUID and
  NumberOfSaves. Version GUID also occurs in native History. The pinned
  publisher log documents immediate export after saving.
- Structure: release/build same, three saves, matching ContentGUID and
  save counts, but BasicFileInfo/History version GUID differs from
  IFC header. **Same-content document, not independently proven same-save**.
  Do not use it as a strict same-save quantity/geometry oracle.
- Both references contain **zero `IfcElementQuantity`**. Named reference
  Revit Dimensions properties provide diagnostic length/size evidence
  only. No standard Qto values can be qualified from either reference.

## Actual exports and independent identity

M23 feature binary SHA-256
`5ffd2176e1497ab125cb0e44edf52235ef3ca65fa1267b4dce086a2b329441d8`.
Both ordinary conversions use geometry mode, native property sets and
all four artifacts with fixed epoch; no recovery, no review IDs, no ambient
RVT switches. MEP 4.94 seconds, structure 3.43 seconds, cumulative maximum
RSS <381 MiB in shared environment; **not a performance benchmark**.

Independently compiled native current-owner probe checked 65 MEP and 681
structural reference physical products via current bounded channel-102
graph extraction. Native derived default IFC GUID agrees with every exact
reference GUID. All selected records complete; no missing/unsupported
graph or unread partitions. Candidate GUID and numeric tag also match
all 746 reference physical products exactly. No match based only on
nearest placement. The second raw owner probe rerun produced exact same
JSONL hashes; raw rows remain local.

MEP: all 65 IFC classes match. Structure: 611 classes match; 70 native
DirectShape piles exported as `IfcFooting` instead of publisher reference
`IfcSlab`. The publisher acknowledges slabs are a classification issue,
but native structural IFC semantics still require specific verification.
No mapping change here. Both candidates have geometry for every physical
product and report zero bounding-box substitutions.

## Critical MEP port defect uncovered

Explicit source/reference site and model-context transforms are both
identity, with SI conversion for the reference's millimetres. No fitted
registration or forced matches.

| Class | Body endpoint/length/cross-section size within 0.01 mm | Two nested port endpoints within 0.01 mm |
|---|---:|---:|
| PipeSegment | 33/33 | 33/33 |
| DuctSegment | 11/11 | 11/11 |
| CableCarrierSegment | 21/21 | **0/21** |

All 65 bodies use analytic sweeps or independently tessellated orthogonal
rectangular tray bodies. Candidate pipe circle diameter matches the
reference's own typed Outside Diameter, duct/tray section dimensions match
typed Width/Height, and candidate body lengths match typed Length. Maximum
body centerline endpoint discrepancy is approximately 4.1e-12 mm. For the
65 independent world meshes all bounds agree within 0.5 mm; worst pipe
mesh discrepancy 0.3704 mm due to different circular tessellation.
Diagnostic peak pipe kernel-volume difference 0.1345%; duct/tray differences
negligible. These are not standardized quantity checks.

Both IFC files report 130 nested ports, 65 parent nests and zero connected
port pairs. Counts alone hide a real defect: **all 42 cable tray ports
sit at world origin**. Both ends at origin on every tray, max displacement
35.196 m, max lost centerline length 31 m. Port locations on all 44 pipes and
ducts match their reference within 4.1e-12 mm. Native cable tray source
endpoint decoding/placement must be repaired and verified independently.
This disconnected model's zero connections is a useful negative control;
do not fabricate connectivity from coincident endpoints.

The takeoff profile reports 110/110 expected fields on pipe/duct segments,
but omits all 21 cable carriers; candidate contains 44 quantity sets.
`--revit-property-sets` additionally reports 0 native property sets on
elements/types in the MEP run although reference includes named native
dimension properties. This is an extraction coverage issue, not a Qto
reference mismatch.

## Structural cross-version geometry diagnostics

Candidate output contains no `IfcRelVoidsElement` while reference has ten.
The saved mesh already encodes all ten shaft cuts: independent
IfcOpenShell kernel volume for every exact-ID host matches the reference
at about 44.55 m³, max abs discrepancy 1.23e-12 m³; AABB discrepancy
3.6e-12 mm. 90 projected rays inside the opening footprints encounter
no material in either mesh; 40 control rays outside openings encounter
both. Missing IFC opening relation remains a semantic gap; do not insert
another opening cut or treat the diagnostic "shaft_opening_not_cut" as
proof the geometry is filled.

A deterministic first/middle/last-by-native-tag diagnostic checks 3
products per candidate structural class (15 checks; one overlaps shaft
hosts). AABB discrepancies below 7.2e-12 mm; sampled beams, columns, walls,
slabs have kernel volumes effectively identical. Three sampled DirectShape
footings have 15,996 candidate triangles vs 220 reference triangles; kernel
volumes differ by at most 0.1063% (different tessellation, no solid-volume
claim). This is not full 681-body coverage; the all-body loop was stopped
when expensive repeated pile tessellation exceeded the test budget.
Further exact source assembly/class coverage and efficient unique-mapped
mesh checks are next.

Structural profile reports 1934/2604 expected takeoff fields on beams,
columns, walls and slabs; 70 footings omitted from profile. Candidate 591
Qto sets not independently qualified. 4 warnings (experimental 2027,
walker cap and low-confidence candidate exclusions included).

## Reproduction and publication

Install ifcopenshell 0.9.0.post1, numpy (IfcOpenShell dependency)
and olefile 0.47 in a dedicated local environment. All paths below are
new private scratch directories. Exact feature binary and pre-existing
native probe binaries are not distributed here.

```
python fetch_prefab_rcc_2027.py NEW_FIXTURES --scope all
python verify_prefab_rcc_2027.py NEW_FIXTURES NEW_PINS.json
python run_prefab_rcc_2027.py NEW_FIXTURES EXACT_M23_FEATURE NEW_ACTUAL
python run_prefab_reference_owner.py NEW_FIXTURES EXACT_NATIVE_PROBE NEW_PRIVATE_OWNER
python audit_prefab_rcc_2027.py NEW_FIXTURES NEW_ACTUAL NEW_PRIVATE_OWNER NEW_RESULTS.json
```

The actual native probe was copied from the earlier independent
`probe_guid.rs` (now `probe_prefab_reference_owner.rs`), compiled via
Rust 1.101.0 directly against the preserved M20-v1 research rlib SHA-256
`c1d8e78115972f2f64a00dc5ff564a210917345957a1a2d699992a6295d299e2`
with matching anyhow, sha2, serde_json dependency externs and dependency
search paths. Binary SHA-256
`42a795b2668abdd15c6606cc908cb7afab7010cb0979d2f54fb9b0ee69935141`.
A changed probe is not this evidence; pin and revalidate before reuse.
No private source IDs, raw byte arrays or per-element geometry are
included in the sanitized results.

Publish only the two M24 Markdown reports, two M24 public JSON aggregates,
four Python scripts (fetch/verify/conversion/audit), the owner-runner and
Rust probe source. Do not publish RVTs, IFCs, native owner input/output
JSONL, diagnostics/takeoff/colors, binary, dependency directory, logs or
raw proprietary family content. Local public source files available for
independent reproduction under publisher licence; retain them off GitHub.
