# M24: cable tray connector endpoint placement (Revit 2027)

## Evidence and scope

The pinned public prefabricated RCC MEP model's native Revit 2027 current
document/version witness matches its Autodesk 27.3 IFC4 reference. Both are
documented in the corpus pins. All 21 candidate CableTray occurrences are
linked by exact native owner ID, same source-derived IFC GlobalId, IFC class
and numeric tag, not proximity. Each occurrence has two nested
IfcDistributionPort entities. In the M23 ordinary candidate, every one of
these 42 ports has `ObjectPlacement=$` (a consuming application can show
it at zero, but no zero location was asserted). Native pipe and duct port
placement was already available.

An independent full graph probe on the RVT read all 21 exact channel-102
current owner records with complete bounded graphs, exact owner IDs, zero
unknown partitions and no current-route fallback. Each CableTray root
owns an RbsCurveDriver through its resolved field edge; that driver's
m_pCrv resolves to a GLine with finite unit direction and two distinct end
parameters. Its root owns exactly two connectors through
m_pConnectorManager and m_connPtrArray; each connector's
SegmentConnectorPosition references that exact indexed connector and a
distinct end parameter 0 or 1. All 21 measured lines are centred/middle
and unflipped. All 42 saved connector references name the partner end of
the *same* element; no interelement connections are recovered or introduced.

The new reader was compiled in isolation against the actual M23 feature
library and invoked on the real recovered product list. The projected
reader field handoff recovered all 21 trays, bit-exact to the independent
full native graphs. Against the same-save reference's explicit placements
in its native SI coordinate basis, all 42 native point locations matched
within 4.456e-12 mm; all outward port-Z vectors exactly matched. These
are endpoint/axis facts, not general geometry, connectivity or Qto proof.
The reference has no typed base quantities, and no Qto is added.

## Change and gates

The patch is confined to three source paths, no changes to the IFC writer
itself. A new reader runs only with saved and layout release both 2027,
on selected CableTray product owners. It refuses unread partitions,
current-route fallback, duplicate owners, incomplete or wrong-class
records, moribund objects, uncentered or flipped line semantics, ambiguous
field edges, unsupported curves, nonfinite/degenerate line, missing,
duplicate or non-end connector positions and malformed field handoffs.
It orders the points by native connector index 0/1, not geometry proximity.
The IFC content builder passes that indexed endpoint pair and own connector
keys into the existing port placement path, only with geometry enabled.
No changes to Conduit, pipe, duct, saved body, material, port count, port GUID,
quantity, export class or inferred relationships. Existing equipment-port
suppression and ordinary connectivity handling are unchanged.

Five focused Rust tests pass against the exact new module and M23 feature
library (synthetic graph/field mutations and valid reversed index mapping).
The isolated source probe passed 21/21 and the independent Python source
audit passed. A second projected probe linked directly to the actual
integrated M24 feature library emitted byte-identical source witness rows
to the independent isolated probe. The output tolerances for the emitted
IFC use 0.002 mm point and 2e-6 Z-vector tolerance to account for the existing
writer's six-decimal SI serialization.

## Actual IFC gate (M24 feature binary)

Binary SHA-256 `599f6d2e634657267bea53e19da61239e936bb9ad5f80428feba343efaec3b12`.
Both the explicit native-Pset-enabled combined conversion and the native-Pset-
disabled isolated control pass. All 42 previously unplaced tray ports now
have proper own-element-relative IFC placements. Maximum same-save
reference point error 4.168e-12 mm, outward world Z axes exact; the other
88 pipe/duct ports retain exactly the same world positions and axes.
All 130 port GUIDs, 65 nesting relations and zero interelement
IfcRelConnectsPorts are preserved. All 364 scoped normalized product,
body, placement, typed quantity, quantity-association, type-assignment and
port-nesting root graph entries match except the 42 selected port placements.
No body, class, Qto or color changes.

With native property sets disabled, all 1,137 normalized IFC root graphs
match exactly except those port placements; the sole entity delta is
42 points, 84 directions, 42 axis placements and 42 local placements.
Diagnostics, takeoff and color sidecars are byte-identical. With native
properties enabled, the same port delta is accompanied by the separate M24
native parameter recovery: 358 single values, 130 property sets and 130
property associations (independently audited in that workstream). Takeoff
and color sidecars remain byte-identical; diagnostics changed for the
parameter extraction only. The sanitized aggregate pins both actual
artifact sets and both binary digests. No same-save typed quantity oracle
exists for this model: this gate is a point/axis and preservation proof,
not generalized production qualification.

## Reproduction

- Use the exact library built from the source under test with the existing
  research feature, not a mismatched stale rlib.
- Generate the selected tray owner ID list locally from the pinned reference
  via IfcCableCarrierSegment.Tag; assert 21 unique numeric tags. Build
  `probe_native_trays.rs` and invoke with pinned RVT and local ID list to
  produce a local JSONL full-witness file.
- Before full integration, the local-only wrapper
  `test_m24_tray_ports.rs` compiled the exact patch's module against M23 and
  exercised the actual recovered product list. After applying the patch,
  build `probe_m24_tray_fields.rs` against the new feature library and invoke
  with the RVT to produce the current adapter handoff witness.
- Run the exact M23 and isolated candidate CLI under the pinned corpus flags,
  same source and deterministic timestamp, in separate local staging folders.
  This source-side evaluation used the unchanged M23 feature artifact set.
- Run `audit_m24_tray_ports.py RVT REFERENCE_IFC BASELINE_DIR SOURCE_WITNESS_JSONL PROJECTED_WITNESS_JSONL OUTPUT_JSON --candidate CANDIDATE_DIR`.
  The source-only run omits `--candidate`. Actual isolated A/B must preserve
  all 1,137 normalized IFC root graph entries except the 42 exact port
  placements, all 88 existing nontray port placements, 130 ports, 65 nesting
  relations, zero IfcRelConnectsPorts, exact current product/port GUIDs, and
  all three diagnostics/takeoff/color sidecars byte-for-byte. Only the
  42 expected point/axis/local placements and 84 directions may be added.
  A combined native-property-set candidate is accepted only with
  `--combined-native-psets --baseline-off BASELINE_OFF --candidate-off CANDIDATE_OFF`.
  On that on/off pair the off case remains strictly exact outside the 42
  placements; the on case independently checks every product forward graph
  (including representation/placement), typed Qto and quantity association,
  type assignment and nesting graph, plus exact color sidecar. Native
  Pset additions require a separate independent metadata audit.

Only the source code, focused test source, this document, source/actual
aggregate reports and audit source are eligible for publication, not raw
models, individual owner/port proof rows, private witness JSONL or binaries.
