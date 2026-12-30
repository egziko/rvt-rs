# M16 — exact mathematical diagonal proposals and native source run join

The standalone `audit_m16_diagonal_source.py` joins the individual pair
proposals from `audit_m16_diagonal_flip.py` (exact planar, oriented interior
diagonal change in feet, binary metric and STEP, with full-set alias/edge
guards) to the exact M16 native source witness. It does not change face indices
or write an IFC.

```sh
python bimcollect/audit_m16_diagonal_source.py /path/to/baseline /path/to/witness
python -m unittest discover -s bimcollect -p test_audit_m16_diagonal_source.py
```

The two folders must contain `model.ifc`, `diagnostics.json`, `takeoff.json`
and `colors.json`; the witness folder also contains the isolated M15/M16
converter trace as `witness.log`. All four artifact hashes must agree. Scan
every direct indexed face set for exact decimal zeros and join the complete
sparse point/face witness to the actual serialized representation. The
M16 native trace must match the complete emitted mesh digest and the full
ordered suspect ordinal/index/local-bits digest. Unknown, changed, duplicate
or failed owner traces are refused.

Pair-specific gates:

- Refuse anything except an unspecified-closure direct Body tessellation
  with exactly one parsed non-feature product owner and supported inverse
  consumers. A map-representative emission is not a unique direct owner.
- Both suspect and nonzero mate triangle ordinals must fall into the same
  independently matched primitive extent with an actual suspect row.
- Require source class `Geometry:Plane`, constant transformed world normals
  across the primitive and no region-split body. Record material-run presence,
  resolved material index, source material/style ID and source intrinsic
  witness presence separately; never infer colors or materials from null or
  negative IDs.
- The nonzero mate's intrinsic/world coordinate bits are **not recorded** in
  the current sparse per-zero trace. A matching primitive extent does not
  independently prove the complete pair at the generator or authored surface.
  Individual pairs may overlap; no simultaneous edit set is certified.

Therefore the tool reports a source-class and primitive-run witness, not an
approved edit. Actual generator-level proof of both triangles, consistent
native UV support/normals/material part mapping and simultaneous topology
regression would be required before considering a narrowly scoped patch.
Geometry, stable quantity values, placements, colors, and production IFC
output remain unchanged.

Nine synthetic tests cover emitter uniqueness, companion-run identity, wrong
surface, varying normals, split regions, unknown source class, ambiguous
source traces and source failure/mismatch gates.

## Seven public model result

All 28 instrumented artifact hashes matched the pinned baseline. The
diagonal census found 43 individual preliminary pairs (Office 17, Housing
7, Autodesk 19; four RE1 zero). Every pair passes the unique direct-owner,
same Geometry:Plane primitive extent, constant world-normal and unsplit
region gates. The class attribution is 31 Space, 11 Slab and one
BuildingElementProxy. All 43 suspect intrinsic/normals are present but the
nonzero mate's intrinsic evidence is absent in all 43. Only 12 have a
nonnegative native render-style ID; no source material ID or part-material
run was captured for these pairs. No pair is admitted for editing.
See [the pinned public aggregate](benchmark-results/M16-DIAGONAL-SOURCE-PUBLIC-RESULTS.json).
