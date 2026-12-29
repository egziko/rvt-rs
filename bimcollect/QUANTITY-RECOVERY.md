# Opt-in missing quantity recovery

The default conversion and existing takeoff v3 sidecar are unchanged.
To produce additional, measured quantities, with provenance:

```sh
rvt-ifc model.rvt -o model.ifc --mode geometry --revit-property-sets \
  --takeoff-report quantities.json --recover-quantities
```

The option requires a distinct takeoff sidecar path. It cannot be combined
with diagnostic proxies, placeholders, anonymization or no base quantities.
It also works without Revit property-set export; the sidecar uses the reader's
native parameter evidence. It never replaces a present IFC quantity, even one
whose value is invalid, and rejects ambiguous tags, duplicate quantity sets,
competing proposals, unsupported units, folded pieces and synthetic openings.

The `recovered_quantities` list identifies the exact written IFC GUID,
native ElementId, class, quantity set and field, SI value/unit and method.
The `supplemental_review_quantities` list is separate, does **not** add an IFC
Qto, and offers native physical measurements where Revit exporter semantics
vary (e.g. covering thickness and unvoided room prism volume/area).
Neither list appears in the default report.

Methods enabled in this opt-in recovery path:

- True member cross-section from strict closed connected saved-mesh prism end
  planes projected normal to the native mullion axis; two end areas and closed
  volume must agree. The volume is a corroborating check, never divided by
  length to fabricate the section. Curved/ambiguous or unsupported bodies can
  remain unavailable. This is measured mesh geometry, not a promise of an
  exact analytic curved profile. If the oriented box fails, a directly
  decoded native transform axis may be used only with independently held
  NetVolume corroborating the closed saved mesh.
- Missing wall length from agreeing native location/cutback curves, or
  measured rectangular gross footprint divided by native type width,
  corroborated by one of those curves within 0.5%; closed native saved-wall
  height with full held wall area/volume agreement; one-layer native
  rectangular plan dimensions independently checked against held footprint
  and type width. No arbitrary choice
  between location and join trimmed length.
- Native stair support-to-host-run direction and closed saved right-prism
  section, exterior/full surface and volume; explicit host direction, not
  an arbitrarily chosen mesh axis.
- Corroborated Revit 2024/25 native nominal door/window dimensions; same-record
  rectangular area with source-identity/held quantity consistency. For rebated
  frames, measure the actual smaller insertion face with opposing planar cap
  and three-sided trim-band evidence, not a fitted frame-size subtraction.
  A source-category-confirmed solid curtain panel is handled separately.
- Closed saved/native landing meshes or analytic landing extrusion volumes.
  Revit 2024 stacked native compound floors also have version-scoped
  compatibility Width (layer thickness), and Depth/GrossVolume only where
  the full native level extrusion and last-layer semantics agree.
  Level unvoided native rectilinear outer perimeters are measured in real
  SI, not copied from the documented unscaled reference. A square plan
  has an orientation-independent side length. Exact native rectangular
  landing profiles and closed prisms can yield perimeter, depth, gross area
  and gross volume without assuming arbitrary plan axis orientation.
- Revit 2024 covering Width from placed native material layers or exact
  native wall compound-type thickness; Revit 2025 room floor/ceiling areas
  from corroborated unvoided prisms; independently closed native room
  solid net volume when available. Gross room volume remains review-only.
- Single straight native level railing sketch corroborated by a full-length
  closed horizontal saved body prism, not a sloping stair path or a box.
- Review-only exact placed layer thickness and unvoided native room-prism
  volume and areas, validated against the already measured NetVolume.
  Exporter-specific quantities remain review targets unless an explicit,
  independently validated release-scoped rule promotes the same measurement.

## Reference quantity defects

The pinned upstream [RE-235 §5](https://github.com/DrunkOnJava/rvt-rs/blob/be6af8fad605eea4e04e30733472478fb6a93eed/reports/element-framing/RE-235-revit-set-placement.md) documents Revit's length-dependent mullion `CrossSectionArea` defect:
a 50 × 50 mm, 3.6 m member receives 0.3625 m², whereas its section is 0.0025 m².
The matching public BIM4LCA office and housing IFCs are Revit exporter
24.0.5.432; their 10,357 `IfcMember.MULLION` values are not a legitimate
section-area oracle. The recovery audit counts only that documented exporter,
class, subtype and field separately. It measures the reference profile geometry
instead where independently supported; unsupported geometry is not counted
as verified. Do not copy a known wrong export value to raise completeness.

RE-235 additionally documents some floor Perimeter values being stored
as raw feet even though the IFC project length unit is millimetres. We
identify a defect only on the exact exporter and subtype when the independent
reference body outline perimeter equals the normalized value multiplied by
304.8. A normal SI perimeter is not excluded.

## Regression

```sh
python bimcollect/verify_takeoff.py prior.ifc model.ifc revit-reference.ifc quantities.json --allow-recovered
python bimcollect/verify_recovery_geometry.py prior.ifc model.ifc
python bimcollect/verify_recovery_extension.py previous-opt-in.ifc model.ifc previous.json quantities.json
python bimcollect/rebated_frame_oracle.py revit-reference.ifc quantities.json
```

The first checks all existing quantities exactly, declares every new quantity
with its evidence, measures independent reference agreement, identifies the
specific mullion exporter defect and reports unsupported reference geometry
separately. Independent geometry uses both direct/mapped profiles and closed reference polygonal prisms with a uniquely corroborated axis,
plus exact unvoided slab and room outlines. The second checks semantic geometry, placement and non-Qto
relationship graphs, independent of STEP entity numbering. The third guards
all previous opt-in values and evidence (including promotion of the same
review-only measurement). The optional fourth audit independently measures
rebated insertion faces in the original reference IFC. See the measured
[recovery results](benchmark-results/M5-RECOVERY-RESULTS.md).
