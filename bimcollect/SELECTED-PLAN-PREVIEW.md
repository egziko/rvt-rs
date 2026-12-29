# Native selected floor-plan geometry cut preview

`rvt-sheet model.rvt` retains its previous generic model plan export.
The opt-in selected-plan entry point is:

```sh
rvt-sheet model.rvt --view-id 2563 -o selected.svg --verbose
```

Use the native view catalog to select the *view's* ElementId, not a sheet
or viewport ID. With no output path the selected preview's filename is
`model.view-2563.svg`; it is distinct from the original generic
`model.svg` output. The width and height options set SVG presentation
pixels, not paper scale; the native crop extent fixes the SVG viewBox.
The generic margin setting is not applied. Selected element names may
be exposed as tooltips, not imported annotations.

The preview is an **independent geometric horizontal cut of the decoded
model** using the native floor plan, not exact Revit printed linework or
view-membership extraction. It requires a non-template DBViewPlan,
non-reflected measured orientation, agreeing native plane/frame axes,
the plan's native associated Level and independently decoded Level
elevation matching the raw native range bottom. On actual nonzero
storeys (BIM4LCA office and the 2027 office holdout), the range values
are already absolute model elevations. The preview takes the raw cut
elevation directly and reports the offset as cut minus Level; it never
adds the Level twice and refuses offset/ambiguous range bottoms. The
view plane origin need not be located at the Level elevation. On the
measured 2020 release, if whole-storey decoding cannot supply the
associated Level, a unique complete current Level record can instead
prove it using its explicitly owned horizontal datum Plane and its
Face's distinct surface Plane; both origins and axes must agree. Its actual four active native XY crop
bounds clip every section segment. Active native Z bounds, if present,
must include the cut elevation. The view's stored raw range is native
record evidence, not an independently measured Revit API range dump.

Supported geometry is the ordinary model export's unique placed native
saved meshes and measured direct vertical polygonal profiles, with actual
plane intersections / profile boundaries. It does not create a bounding
rectangle or convex hull. Coplanar ambiguous meshes, unsupported bodies,
body-piece assemblies, mapped bodies and hosts whose separate voids would require
boolean subtraction are omitted. It does not evaluate view-specific
visibility/graphics, detail, view phase, discipline, design options,
annotation crop, text, tags, dimensions, title blocks, hidden-line
removal or projected linework above/below the cut. A view's own
coordinate frame is used, never its placement/rotation on paper.
Reflected, cropped-off, unknown-level, malformed-frame, template,
non-plan and empty unsupported views fail explicitly before writing.

The SVG carries `data-preview-kind="native-plan-cut-geometry-preview"`,
`data-schema-version=1`, native view and Level IDs, cut offset and model
elevation in feet, crop extents, counts and explicit non-rendered
visibility/annotations/sheet layout statuses. Each element group has a
unique native `data-element-id`, model class/source, and an actual
`data-ifc-guid` only where the model has one. Coordinates are view-frame
model feet, with Y reversed in SVG. A data link is local to this RVT;
do not join native IDs across distinct models without document identity.

The contract harness uses actual pure section/clipping source:

```sh
rustc --edition 2024 --test bimcollect/native_selected_plan_geometry_contract.rs -o /tmp/selected-plan-contract
/tmp/selected-plan-contract
```

## Public reference

The public 2020 synthetic view/viewport API fixture for upstream #1117
provides exact XY crop frames and bounds independently from Revit. For
view 2563 A1, these are X -30 to 100 and Y -25 to 50 feet; the expected SVG
viewBox is `-30 -50 130 75`. The actual stored plan range reports a 4 ft
cut offset above Level 0ft; this range is not an API-measured value in
that fixture's truth JSON. Crop-off view 2622 and non-plan views are
negative controls. Generator-created wall geometries provide an
independent physical XY linework check, not a plotted-sheet comparison.
