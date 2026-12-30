# Explicit faceted-surface review (visual IFC only)

The normal RVT-to-IFC converter remains the estimating/standard-quantity route.
A separate visual review option can recover a pure source-authored triangular
surface that the normal converter currently leaves as a box. It is not an
automatic geometry-repair switch or a certified solid.

## Run

Build the ordinary CLI from this fork (no research feature or environment switch
is required for this explicit opt-in):

```sh
cargo build --locked --profile ci --bin rvt-ifc
target/ci/rvt-ifc model.rvt -o model.review.ifc --mode geometry \
  --review-faceted-id 123456 --review-faceted-id 234567 \
  --diagnostics review.diagnostics.json
```

Replace the example numbers with the actual positive native Revit ElementIds
from the same saved file (the Elements inventory in the existing RVT-to-Excel
tool or native element reader exposes them). Repeat `--review-faceted-id` for
up to 64 distinct IDs. No ID means the established converter output.
Do not use IDs from another revision or another model.
The current measured lane accepts only saved Revit 2026 with native 2026 record
layout. Other releases, zero or duplicate IDs, an excessive list or
incompatible switches are rejected, rather than silently enabling a broader
read. Only ordinary saved graphics in document conversion; conflicts with
quantity recovery, family extrusions, site-line/nested-part export, disabled
saved meshes, placeholders, diagnostic proxies and anonymization.

The final conversion note gives **recovered IDs and refused IDs** separately.
An unqualified target retains its ordinary exporter result. A selected body
must already be a unique replaceable box, have the measured native Plumbing
Fixtures/Furniture category and sanitary/furniture IFC class, and be pure
authored visible `FacetedTopology8` binding-2 carriers from exact complete
current owner/symbol records. All source normal/winding, vertex-use,
unique-triangle, finite-coordinate, transform and bounded-graph checks must
pass. No unsupported additional primitive is substituted; any ordinary
analytic geometry mixed in is outside this lane. The existing collapsed ruled
guard remains, as does the refusal for an unread/incomplete or ambiguous
owner. The single measured nested-detail filter is the only tolerated
diagnostic, not a general visibility or view-fidelity override.

Each recovered IFC record-geometry Pset explicitly carries
`BodySource=research_review_native_faceted_surface`,
`GeometryReviewRequired=true`, `GeometryReviewPolicy`,
`GeometryReviewNativeSourceOwners` and `GeometryReviewNativeCarrierCount`.
The indexed triangle surface is written without asserting that it is closed.
These are visual-review provenance labels, not standard IFC quantities.
The code returns from this path before ordinary saved-mesh quantity,
host, room or structural admission logic. Standard quantities that the
ordinary export already reports are preserved. The surface does not supply
new Qto, verified area or volume. In particular, a surface that matches
the native Revit IFC cannot be treated as a solid unless independent
closed-solid proof also exists.

For BIMCollect estimating, keep the ordinary conversion (including the
separately validated `--recover-quantities --takeoff-report ...` workflow)
as your estimating model. Open the separately named review IFC for visual
comparison. Do not replace a cost-bearing quantity/closed-solid IFC with
an unverified review surface simply because it looks more detailed.

## Verification

- The default pinned M10/M11/M12 regression suite must remain unchanged
  except for independently validated quantity-only additions elsewhere.
- Test the explicit lane separately with the same final binary on the
  same saved file and flags, except for the selected review IDs. Confirm
  exact product identity, class, placement, all non-target representations,
  relationships, type objects, project units/context and every standard
  quantity and association. The candidate's record-geometry review fields
  may change solely on recovered selected IDs.
- The pinned local FlowBIM source probe, original same-save native IFC and
  exact actual IFC A/B oracle in [M12 faceted review results](benchmark-results/M12-FACETED-REVIEW-RESULTS.md)
  exercise the independently validated positive multi-family pure facet
  witness, an explicitly selected unsupported furniture negative, and the
  open-surface limit. A mixed-analytic 2024 witness remains outside this
  option. The produced file may be larger because an authored mesh is more
  detailed than a 12-triangle bounding box.

The implementation contains three targeted Rust source-contract tests
(`m12_pure_faceted_review_tests`) for a pure authored review mesh,
a mixed ordinary/hidden/unbounded/collapsed mesh refusal, and a strict
measured nested-detail diagnostic bound; run them as part of ordinary
test verification. Also exercise duplicate/zero and recovery-mixed CLI
negative cases, an unknown selected ID (the note must list it refused),
and the measured negative fixture on the actual entry point.
