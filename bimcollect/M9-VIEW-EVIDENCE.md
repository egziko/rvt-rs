# Native views / sheet evidence for M9

This is an evidence catalog for native, stored Revit records, not a
claim of Revit-equivalent printing. The fork's M8 source has the pre-fix
research-only reader documented in docs/views.md.

## A new independent API oracle was published upstream

- [#1117](https://github.com/DrunkOnJava/rvt-rs/issues/1117) records one
  Revit 2024 API viewport measurement plus a later original synthetic
  Revit 2020 project with 14 API-measured placed viewports.
- [#2502](https://github.com/DrunkOnJava/rvt-rs/pull/2502) contributes the
  Apache-2.0 fixture under research/1117-viewports at upstream commit
  1778255ea91bceffb3405e862195b1f26b11435e. It is deliberately made
  from a fresh blank API-created document, without a vendor template or
  title block. Public source generator/App.cs and live API capture
  api-truth.json are independent of RVT-RS decoder output.
- [#2503](https://github.com/DrunkOnJava/rvt-rs/pull/2503) corrected sheet
  membership to include viewports that name a sheet as owner, understood
  clockwise/counterclockwise sheet rotations, and extracted annotation
  crop margins. Use these measured semantics; do not copy guesses from
  unrelated view categories.
- [#2289](https://github.com/DrunkOnJava/rvt-rs/issues/2289) was closed by
  [#2323](https://github.com/DrunkOnJava/rvt-rs/pull/2323): an independent
  Python reader compared native fields on 20 models. The comparison
  established native metadata, not printed-sheet parity. #2331 remains
  open upstream on which fields can become stable API.
- [#1973](https://github.com/DrunkOnJava/rvt-rs/issues/1973) explains why
  IFC is not a visibility/graphics-override oracle. Native overrides,
  view filters, annotation extents and title block linework are separate
  research and validation targets.

Pinned source data (download, do not include fixture binary in this fork):

| Field | Bytes | SHA-256 |
|---|---:|---|
| model.rvt | 413696 | 9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a |
| api-truth.json | 22932 | 5ba402493eb5c4ebb2461f4380afa1e686c24eb6242dc663582eed54762f9c1f |
| views.json (historical pre-fix reader) | 51428 | 56a6874de6bfc59bf075c031d731c06ce98dc533b1baadf3ef60cb18fadb4912 |
| generator/App.cs | 51656 | 277639dbbc35fd387bbb9545c075c83cccf15fc19643f4e7b8b63bebc7cd3fcf |

Reproduction:

    pin=1778255ea91bceffb3405e862195b1f26b11435e
    mkdir -p /tmp/rvt-viewports-api
    for f in model.rvt api-truth.json views.json provenance.json README.md LICENSE; do
      curl -fsSL "https://raw.githubusercontent.com/DrunkOnJava/rvt-rs/$pin/research/1117-viewports/$f" \
        -o "/tmp/rvt-viewports-api/$f"
    done
    python3 bimcollect/audit_viewports_api.py /tmp/rvt-viewports-api /path/to/versioned-catalog.json

The oracle hashes the RVT and API JSON and refuses unpinned input.
Historical views.json is a deliberate negative control: the sheet's
native vector lists only its own viewport, the two rotated placements
have no crop center, and three annotation crops are not exposed. Independent
native plane directions, names, kinds, scale reciprocals, crop extents,
view frame, title visibility and API Outline midpoint transformation all
already agree with the witness. The independent audit distinguishes 6
crop centers equal to API box center, 5 differences due to annotation and
3 uncropped extents unavailable.

## Coordinate semantics

For a model point P and native view frame origin O, basis right R, up U,
look L:

    x = dot(P-O,R), y = dot(P-O,U), z = dot(P-O,L)

API CropBox's basis Z is the **negative** of the native frame look. The
14 API witnesses establish matching origins/right/up, reversed Z, and
matching crop-local x/y and reverse-signed z bounds for 11 active
crop regions. An inactive bound remains unbounded; its stored numeric
extent is not enforced. View plane look follows API ViewDirection,
not the native frame's viewing-direction sign. Do not interchange them.

A viewport stores model-to-paper scale S (e.g. .01 for 1:100) and offset
T in sheet feet. Rotation code 0: identity; 1: clockwise (x,y)->(y,-x);
2: counterclockwise (x,y)->(-y,x). The sheet point is
T.xy + rotate(S*[x,y]). Unknown orientations cannot produce a crop
rectangle. The midpoint of the independently measured API Outline in
**paper feet** maps through rotation and translation to the API box
center on all 14 witnesses, including crop-off. This checks both offsets
and turns without treating API Outline as a native decoded field. A
native crop rectangle is only the crop rectangle; not Revit's actual
box when annotations reach outside. Annotation crop margins are paper
feet, not model feet; multiply by denominator (1/S) only when projecting
to model extents and never assume the margin equals actual rendered
annotation extent.

## Selected-view geometry boundary

The generator creates two levels (0 and 12 ft) and original geometry:
17 walls of width 2/3 ft, four exterior rectangle loops plus one interior
wall. Rectangle loops x/y and heights in feet:

- (0,0) to (40,24), h12;
- (40,8) to (52,16), h8;
- (52,-4) to (68,20), h16;
- (-20,4) to (-8,18), h9.

Interior wall (14,12) to (26,12), h4. Four slabs follow exterior
rectangles, one direct shape plinth x/y (2,-13) to (12,-7), h1.5.
All walls on first level; plan generator creates each floor plan from
first level. This provides independent approximate geometry extents,
not a printed plan-image oracle. The generator does not set ViewRange
nor capture GetViewRange(); raw native cut fields are not independently
API-validated by this fixture. Plan A1 crop x [-30,100], y [-25,50] safely
encloses all original geometry; this is useful for SVG crop and identity
checks. Do not interpret a generic geometry reconstruction as the full
Revit view unless visibility, detail level, phase, discipline, cut
symbolism and annotations are measured.

## Consumer contract

Use stable model/file identity plus native ElementId as the linking key
instead of view names or coordinates. Preserve 64-bit IDs until the host
application explicitly converts them (JavaScript Number can lose integer
precision beyond 2^53-1). Keep model coordinates, view-local coordinates
and paper units explicit; a reciprocal scale is dimensionless. Preserve
nulls for unsupported/unread extents and distinguish native stored
properties from derived geometric estimates. This permits reliable
catalog browsing and model-linked overlays while keeping exact printed
view/sheet reconstruction out of scope.
