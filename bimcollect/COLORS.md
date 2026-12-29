# BIMCollect native material and element color evidence (v1)

The opt-in color sidecar reads Revit material records directly from the RVT
and joins them conservatively to decoded element, layer, profile, constituent
and saved-mesh material associations. It does not modify IFC, geometry,
material associations, quantities or the default export path.

```sh
rvt-ifc model.rvt -o model.ifc --mode geometry --color-report model.colors.json
# Optional independent evidence reports may be used together:
rvt-ifc model.rvt -o model.ifc --mode geometry --revit-property-sets \
  --diagnostics diagnostics.json --takeoff-report takeoff.json \
  --color-report colors.json
```

## Format

- `native_materials`: source Revit material ElementId, display name, 8-bit
  **sRGB** triplet, matching `#RRGGBB`, transparency in [0,1], opacity
  (= 1 minus transparency), and shininess, when decoded. Null means unknown.
- `model_materials`: internal IFC model material index and values; an
  associated native material ID is recorded only when exact name/RGB and,
  when present, transparency identify a unique native record. `native_match`
  distinguishes matched, ambiguous, unmatched, and insufficient evidence.
  The match is inferred from evidence, not a directly serialized element-to-
  material ID reference.
- `elements`: one row per emitted non-opening building element, including
  IFC GlobalId, its source (Revit or exporter-generated), model entity index,
  raw IFC Tag (which can be shared by split pieces), IFC class, and material
  assignments. `role` distinguishes element, layer, profile, constituent,
  display-layer shading, and saved-mesh part. All color and alpha sources
  are explicit, with unknown properties left null rather than generated.
  Layer widths are metres. Saved part ranges address **original saved mesh
  triangles**, not IFC/GLB triangle indices and not an exact face-color map.
- `coverage`: counts of materials, elements, valid colors, native matches,
  and mesh-part evidence. It describes the export, not complete document
  coverage. Omitted/folded/opening entities are not represented; partial
  exports can further reduce coverage. A native catalog that recovered
  records still has unknown completeness. An empty catalog may be unavailable.

Example from the public Revit 2025 rooms/doors/windows fixture: door Tag 6644
has a constituent for Aluminum (`#F4F5F6`, opacity 1) and Glass
(`#0000FF`, opacity 0.25). This is material-assignment evidence, not a claim
that every face has been identified.

The file may expose project-specific names and IDs, so `--color-report`
conflicts with `--anonymize`. It also conflicts with placeholder and
diagnostic-proxy exports. Input, IFC and sidecars (and their scratch paths)
must be distinct; choose unused scratch paths. Do not publish a private
model's report without authorization.

The parser does not synthesize category colors for missing data. Revit view
overrides/filter colors, Object Styles display overrides, texture images, and
complete face-by-face material coverage are outside v1. Material shading
color is **sRGB**, not a linear glTF base-color factor.

## Validation

```sh
python bimcollect/verify_colors.py colors.json \
  --reference-ifc native-revit.ifc --candidate-ifc model.ifc
python bimcollect/run_color_regression.py --binary target/ci/rvt-ifc \
  --rvt model.rvt --reference-ifc native-revit.ifc --out-dir test-output \
  --check-collision-guards --repeat-report
```

The optional IFC cross-check uses the repository-pinned IfcOpenShell
0.9.0.post1. It distinguishes explicit material-style relationships,
single-material geometry-linked review candidates, and name-only review
candidates. Compare the same model revision and export settings. See
[COLOR-RESULTS.md](benchmark-results/COLOR-RESULTS.md) for measured evidence.
