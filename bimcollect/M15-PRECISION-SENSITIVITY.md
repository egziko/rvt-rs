# M15: decimal precision sensitivity (research only)

The exact pre-writer witness identifies final converter coordinates that
collapse when serialized with six decimal places in metres. This separate,
read-only simulation asks what happens if the *same binary64 values after
feet-to-metres conversion* are formatted with nine or twelve decimal places
instead. No IFC is edited, no unit setting changed, no triangles deleted.

Use the existing isolated witness patch and matching fixed-clock baseline
and instrumented conversion as described in [M15 exact degeneracy](M15-EXACT-DEGENERACY.md).
Put `model.ifc`, `diagnostics.json`, `takeoff.json`, and `colors.json` in
each conversion directory and captured stderr as `witness.log` in the
instrumented directory.

```sh
python bimcollect/audit_m15_precision.py /path/to/baseline /path/to/witness
python -m unittest discover -s bimcollect -p test_audit_m15_precision.py
```

The script verifies all four artifact hashes match and every supplied sparse
witness has the same point-list identity, exact six-decimal coordinate tokens
and ordered triangle indices as the IFC. Complete witness coverage for all
suspect sets is independently checked by `audit_m15_degenerate.py`. The IFC
and raw geometry witness remain local. Decimal formatting is simulated in
Python, then all cross-products computed on exact integer coordinate grids;
this is not a candidate Rust build using a new STEP writer.

## Public model results

Seven public conversions (four RE1, office, housing, Autodesk 2023) had all
28 baseline/witness artifact pairs byte-identical. The 225 sparse suspect
sets contained 1,026,003 triangles; electrical contained no suspect sets.
**These are not all 2,057,314 emitted triangles or all 3,809 face sets.**

| Simulated decimals in metres | Exact zero area | Original zero recovered | Previously nonzero now zero | Original coordinate groups split | Exact-position boundary edges |
|---:|---:|---:|---:|---:|---:|
| 6 | 117,952 | 0 | 0 | 0 | 55,603 |
| 9 | 105,340 | 12,629 | 17 | 12,439 | 89,621 |
| 12 | 11,488 | 106,464 | 0 | 75,628 | 378,837 |

The 12-decimal simulation removes the exact-zero classification from 90.26%
of the original zero-area triangles in the witnessed sets, but creates 6.81
times as many exact-position boundary edges. Finer grids are not nested:
nine-decimal quantization merged six fine groups across previously distinct
six-decimal positions, and twelve decimals merged one. These are counts per
face set, not cross-element welds.

The position-edge audit uses all triangles, including zero-area ones, ignores
coordinate-identical loops, and classifies undirected edge multiplicity and
orientation; it is not a manifoldness or closed-body proof. A new nonzero
integer cross product may simply describe a tiny rounding artifact rather
than faithful source surface area. Increased precision may uncover genuine
seams or split intentionally coincident boundaries. Counts on sparse witness
sets cannot qualify a change to the whole output.

**Do not raise default writer precision or delete these faces.** A future
candidate needs consistent precision in the pre-mapping repeated-mesh
fingerprint/comparison and the writer; independently verify map identities,
native source material-part provenance, edge support, quantities, diagnostics,
colors, file size, viewer rendering and native reference geometry. Exact zero
counts alone do not prove improved geometry.

Six synthetic tests passed. See the
[public aggregate](benchmark-results/M15-PRECISION-SENSITIVITY-PUBLIC-RESULTS.json)
for per-model counts and artifact pins.
