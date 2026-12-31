# M21 ordinary conversion regression

This lane checks the actual M21 research-capable binary using ordinary CLI
flags only, not any `--review-faceted-id` or geometry experiment. It also
checks the explicit no-recovery behavior on Revit 2022. It does not certify
the converter for all RVT models or prove independent native geometry
accuracy. The five bad review invocation controls must each fail before
creating an IFC.

The seven historical public models and five additional-version models
(2019, 2020, 2022, 2026, 2027) use the pinned source and artifact hashes
already recorded for M20. All four ordinary artifacts must match M20 on
eleven models. Only `model.ifc` and `takeoff.json` may change on the
2022 house with `--recover-quantities`: exactly fifteen missing Door/Window
Perimeter values, no other prior element, property, material, geometric,
unit, quantity or relationship change.

The 2022 check recursively fingerprints every IFC entity's complete forward
attribute graph and compares the multiset against the M20 file, after
stripping only the fifteen individually owned quantity leaves from their
existing sets. It refuses duplicate/shared/missing leaves. The corresponding
perimeters must match the separately pinned same-save Revit IFC in metre
units, within serialization tolerance. Prior takeoff element rows and
recovery records and the diagnostics/colors byte hashes are also checked.
A separate actual M20/M21 pair without the opt-in recovery flag must have
all four artifacts byte-identical.

From the project checkout, with pinned public inputs and complete M20
baseline directories materialized:

```sh
python bimcollect/audit_m21_default_regression.py \
  --candidate /path/to/m21-final \
  --baseline /path/to/m20-feature-v3 \
  --historical bimcollect/benchmark-results/M15-EXACT-DEGENERACY-PUBLIC-RESULTS.json \
  --extra-manifest bimcollect/benchmark-results/M20-ADDITIONAL-VERSIONS-PUBLIC-RESULTS.json \
  --core-fixtures /path/to/core-fixtures /path/to/nordic-fixtures \
  --core-baselines /path/to/m20-candidate-v3-default-7 \
  --version-fixtures /path/to/versions \
  --version-baselines /path/to/m20-version-v3 \
  --output /fresh/output/directory
```

Only `results.json` is safe to publish: it contains aggregate counts,
public fixture hashes, artifact hashes and runtime measurements. Runtime
measurements from a shared development workspace are **not** a speed
benchmark or performance qualification. The local artifacts and logs
remain private.
