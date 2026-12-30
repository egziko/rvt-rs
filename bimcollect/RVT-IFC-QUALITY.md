# IFC output self-consistency audit (M14)

`rvt_ifc_quality.py` is a standalone, read-only diagnostic for an IFC produced by RVT-RS. It needs **no native Revit IFC reference**. It helps decide which output needs engineering attention before a model is used in BIMCollect, and catches mismatched/invalid sidecars. It does not change IFC, repair geometry, infer missing quantities or establish that a measurement matches Revit.

## Run

Install IfcOpenShell 0.9.0.post1 in your existing Python virtual environment. The audit uses the project's existing dimensional SI oracle.

```sh
python bimcollect/rvt_ifc_quality.py model.ifc \
  --takeoff takeoff.json --diagnostics diagnostics.json --validate-schema
```

Both sidecars are optional. Without them, only the IFC's internal checks run. Standard output is JSON; redirect to a new local file if wanted. It contains aggregate counts by default, not product GUIDs, element IDs, coordinates, or raw property values. `--sample-limit 10` optionally includes bounded local STEP/GUID examples per finding. Keep local reports from private models private.

- Exit **0**: pass or pass with warnings. Warnings still require review.
- Exit **2**: one or more structural/provenance consistency errors.
- Exit **1**: unreadable IFC/JSON, unsupported parser input or execution dependency; this is not a pass.
- `--validate-schema` adds IfcOpenShell's attribute/type/inverse-cardinality pass, without EXPRESS WHERE rules. It can be slower on large models.
- Default budgets: scan at most 512 MiB of STEP text and audit at most 2,000,000 directly indexed triangles in whole face sets. A skipped scan or face set is reported as a warning, never silently assumed valid. Change with `--max-step-bytes` or `--max-triangles`.

## Checks

* IFC schema identifier, unique valid 22-character IFC GlobalIds across all `IfcRoot` entities, and an independent local STEP reference scan (quoted strings/comments ignored). Report dangling/duplicate STEP identifiers or definitions lost during parsing.
* One project; resolve exactly one project length, area and volume unit and explicit quantity units to SI. Unsupported/ambiguous dimensional units are errors in the intended RVT-RS output scope. Do not infer units from a quantity's name.
* Direct occurrence Qto only, not type quantities: repeated keys, negative/nonfinite values, unresolved dimensional conversions, and zero-valued quantities (zero is a warning, not positive estimating evidence). Count unsupported composite quantities separately. A reported value's source/provenance is not proof of native Revit semantics.
* Optional takeoff: match exact IFC identity/class/Tag, all profiled Qto units and values (roundoff tolerance 5.1e-7 SI for the six-decimal STEP writer), missing-field/coverage counts, review alternatives and conflicts, native nominal dimension evidence, recovered and supplemental review provenance. An actual IFC Qto must not be silently overwritten by a supplemental review value.
* Optional takeoff source/approximation markers: compare explicit IFC BodySource when present; an approximate body is not itself an audit failure. Diagnostics counts are reported as the exporter's **internal** counts, not as a count of IFC STEP rows; they do not identify every occurrence and cannot prove they came from this exact STEP file.
* Representation inventory: direct bodies, mapped items, explicit IFC BoundingBox items, and explicit record-box source markers. Not all products should have direct bodies; spatial objects, ports, and containers may legitimately have none.
* Direct `IfcTriangulatedFaceSet` topology only, including `PnIndex` indirection: invalid/negative/out-of-range indices or coordinates, repeated-vertex/exact zero-area faces at the stored serialized coordinates, duplicate triangle occurrences, boundary edges, nonmanifold edges, and same-winding paired edges. A `Closed=TRUE` face-set with unmatched index edges is a warning that its index topology does not prove closure. Open or closure-unspecified surfaces may legitimately have boundary edges. No coordinate welding, near-area tolerance, geometric self-intersection, Boolean union, or volume proof is performed. Polygonal sets, B-reps, analytic solids/boolean results and representation maps are not topologically certified by this test.

## Evidence and limitations

The final CLI was tested on seven pinned public RVT inputs converted using the M13 converter: four RE1 disciplines, Nordic office and housing, and Autodesk Revit 2023 basic MEP. All seven pass with zero structural/provenance errors; the four RE1 models also passed optional schema-attribute validation with zero findings. Across the seven, the tool matched 61,763 emitted takeoff values and audited 2,057,314 directly indexed triangles, including 117,952 exact zero-area serialized triangle warnings. The audit does not conclude whether those warnings reflect native source geometry or tessellation/serialization defects. Refer to [public results](benchmark-results/M14-IFC-QUALITY-PUBLIC-RESULTS.json) for the exact measured counts and producer binary pin. Eighteen synthetic tests cover valid open surfaces, closed index inconsistencies, triangle indirection and invalid indices, unit conversion/mismatch, duplicate IDs/Qto, sidecar contradictions and malformed input, budget reporting, and actual CLI exit codes.

This is **self-consistency**, not an independent IFC/reference geometry oracle, full EXPRESS / IDS validation, RVT completeness, or a production deployment gate by itself. Authoritative quantities still require independent native evidence and, where needed, matching same-save Revit IFC validation.
