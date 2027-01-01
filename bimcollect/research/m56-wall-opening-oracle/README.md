# M56 – independent synthetic wall-opening gross/net oracle

**Research only; not a Revit conversion or production-admission test.** This
standalone fixture guards against a known failure mode of using a native IFC
export alone as a quantity oracle. It does not edit IFC values, create a new
RVT-derived quantity, change BIMCollect's gate, or qualify a native exporter.

## Why separate exporter agreement from measurement correctness

The [IFC4 WallBaseQuantities specification](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2/HTML/schema/ifcsharedbldgelements/qset/qto_wallbasequantities.htm)
defines gross side area and gross volume without deducting openings; net
quantities account for them. Gross and net volume definitions also treat
connection geometry differently, so a simple rectangle formula is not a
general wall oracle.

[Autodesk's June 2026 support note](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/GrossSideArea-and-GrossVolume-have-incorrect-values-when-exporting-walls-with-openings-to-IFC-from-Revit.html)
documents a Revit IFC-export failure mode in which an opening at a wall edge
is incorrectly deducted from gross quantities. [Autodesk incident 211157](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/GrossVolume-and-GrossSideArea-values-smaller-than-NetVolume-and-NetSideArea-exporting-IFC4-QTO-for-walls-from-Revit.html)
separately documents gross values below net values in Revit 2023/2024 and
marks that issue resolved in Revit 2025. Neither source establishes that
every edge-opening quantity is correct in a specific modern exporter
build. The synthetic case is not a reproduction using Autodesk software.

## Geometry and independent analytical check

Three 5 m long × 3 m high × 0.20 m thick, isolated, upright, unjoined walls:
one uncut, one with a 1 m × 2 m rectangular fully internal through opening,
one with the same cut touching the base. The opening sits between x=2 and
x=3 m. Interior opening bottom is z=0.5 m; base opening bottom is z=0.
No end-joins, inserts, recesses, partial depth, slants, mapped geometry or
curved profiles are permitted in this fixture. Walls and opening solids
are direct rectangular vertical swept solids and have explicit
IfcRelVoidsElement relationships. Their authored Qto leaves have exact
occurrence set names and dimension types, not inherited type quantities.

| Case | Gross side m² | Net side m² | Gross volume m³ | Net volume m³ |
|---|---:|---:|---:|---:|
| Control | 15 | 15 | 3 | 3 |
| Interior through cut | 15 | 13 | 3 | 2.6 |
| Base through cut | 15 | 13 | 3 | 2.6 |

The independent audit requires the exact synthetic project identity, wall
and opening identities, expected profile dimensions, axis-aligned placements,
full-depth relation and unique occurrence Qto and units. Each exact synthetic
Qto relationship and definition has the expected GUID, exclusively relates
the owning wall and has no shared definition or quantity leaf. It derives expected
measurements from the **geometry**, not authored Qto values, and refuses any
unsupported fixture variant. Separately, actual IfcOpenShell geometry
tessellation with and without opening subtraction must have closed
oppositely paired directed edges and nonzero-area triangles, and match both
volume and the area of each flat lateral side face to the analytical result.
Tolerances are 1e-8 absolute or relative in SI for this exact test, not a
general production tolerance. Millimetre and metre SI models are independently
generated and normalized with dimensioned project units. No amount of
matching quantity coverage substitutes for the scope checks. The fixture is
limited to 1 MiB and is not an adversarial-file sandbox.

The poisoned version leaves the cut geometry and correctly authored net
quantities intact but sets the base wall's GrossSideArea=13 m² and
GrossVolume=2.6 m³, and changes the schema-v4 takeoff to agree exactly with
those incorrect authored values. The existing published M55
`bimcollect/rvt_ifc_quality.py` self-consistency check with attribute/schema
validation passes all 24 quantity fields (3 walls × 8), zero errors and
warnings. This is expected: that validator does not claim geometry-derived
native quantity accuracy. The separate analytic oracle reports exactly two
discrepancies (2 m² and 0.4 m³) and changes nothing. The test checks both
input file SHA-256s before/after. This is **not** a claim the production
exact-file gate would admit the fixture.

## Reproduce

Run from the repository root with the existing pinned IfcOpenShell test
environment (results generated using IfcOpenShell 0.9.0.post1):

```sh
export PYTHONPATH="$PWD/bimcollect"
python bimcollect/research/m56-wall-opening-oracle/run_verification.py --bimcollect bimcollect
python bimcollect/research/m56-wall-opening-oracle/test_edge_oracle.py
```

Or use the actual generate/audit CLI in a fresh local scratch folder:

```sh
python bimcollect/research/m56-wall-opening-oracle/edge_oracle.py generate fixture.ifc takeoff.json --variant poisoned
python bimcollect/rvt_ifc_quality.py fixture.ifc --takeoff takeoff.json --validate-schema
python bimcollect/research/m56-wall-opening-oracle/edge_oracle.py audit fixture.ifc
```

The narrow audit exits 0 for a checked clean fixture, 2 for analytical Qto
disagreement, 3 for unsupported input; it reports, never repairs. The
reproduction script exercises the actual CLI entry points for clean and
poisoned models in both metre and millimetre units, and a recess refusal;
also executes three unit test groups (four clean/poison variants, 22 adverse
mutations including partial-depth, moving/rotating cut, joined wall,
wrong/duplicate/missing quantity, missing/misowned cut, duplicate root,
wrong context/schema scope, shared Qto relationships, reused definitions and
leaves, wrong deterministic Qto/relationship GUIDs, and one oversized-file control). All tests
pass. The aggregate `RESULTS.json` stores exact synthetic file digests and
observed analytical/kernel results; no native model files or project
identifiers are included.

## What is still needed

At the next authorized licensed Revit host opportunity, create the same
three isolated walls with exact dimensions, save, reopen, export IFC4 with
base quantities, preserve the genuine document-version identity, build and
export preset. Verify actual cut profile and phase and compare exporter
Qto separately from analytical correctness. A real door or wall join is a
separate scope that needs additional source ownership and geometry proof.
Until then, no native new opening-related quantity promotion follows from
this fixture. M55's two uncut mitred footprints remain a separate validated
scope. No production provider, runtime, units or test allowlist changed.
