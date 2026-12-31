# M22: source-proven recovery of a destructive 2026 door cut

The independent public Villa Savoye 2026 reference pair first exposed a
destructive fallback: one wall's gross geometry matches the native IFC
exactly, but the candidate's opening is 2.99 m wide and 3.296736 m high
and consumes the entire wall at IFC kernel subtraction. The native
opening is 2.89 × 3.1 m, and the reference wall retains 28 triangles.

## Source evidence, not reference inference

For this exact public fixture, the current indexed channel-102 record
for door 315758 is a complete FamilyInstance graph. Its root names host
315659 and master symbol 315626. Its unique exact root-owned
`m_pInstanceInfo` edge resolves the drawing symbol 315767 and a rigid
upright identity rotation, base elevation 0.15 m. The current master is
a FamilySymbol with `m_masterId=-1`; the current drawn symbol is a
FamilySymbol whose `m_masterId=315626` and whose `m_familyId` exactly
matches the master's. Every current record's root owner ID agrees.

The drawn symbol's one closed CurveLoop resolves exactly four unique
GLine objects through source-local offset/token/class-tag edges.
Their starts/ends define four ordered distinct orthogonal rectangle
sides in the symbol XZ plane. The source width is 9.48162729658791 feet,
height 10.170603674540686 feet; its native positioned loop plane is the
host's face. No complex-cut geometry or unsupported contour exists. The
independent M21 MVP also carries those exact native cut dimensions,
centre, base and +X direction, rather than inferring from a box.

The existing general `filler_type_cut` correctly declines the
source-shaped cut because the filler record box starts below the cut
base (0.645459 ft margin, greater than its established 0.5 ft rule). The
ordinary fallback then takes the entire filler record box. The new
scoped rule **does not raise the existing trim tolerance**.

## Narrow new gate

After the existing default opening computations, only a plain
axis-aligned positive rectangular door/host-wall pair in exact save and
layout release 2026 is considered when the unrefined old box spans the
host thickness precisely and contains its entire gross volume. The old
box must exceed the wall on at least one non-thickness axis. A fresh
bounded native read is performed only for these candidate occurrences.
The helper requires complete unique current native root owner IDs,
independent master/drawn symbols in the same family with exact
drawn-master relation, exact pointed InstanceInfo, current host ID
matching the model host, and the independently resolved four-line
rectangle. The source plane must lie on a wall face, its cut must fit
both the door and wall, and it must leave two side strips and at least
one vertical strip. Existing typed handoffs must agree independently
with the cut; conflicting, duplicate, missing or mistyped values refuse.
The replacement takes the exact native cut width, height, centre and
position while preserving the existing host thickness band. There is
no host rebinding, dropping an opening, source extrapolation, native
reference lookup or quantity change.

All other cases (including arbitrary rotations, curved/mapped/compound
host bodies, ambiguous owner graphs and source loops reaching the whole
wall) retain their ordinary conversion behavior. Unknown destructive
cuts are not declared correct; they still need separate qualification.

## Quantity guard (actual first integrated candidate)

Correcting the opening allowed the ordinary saved-wall mesh quantities
rule to recognize the jambs, inadvertently adding five missing standard
fields on the repaired wall. The native reference confirmed Height and
GrossFootprintArea, but the inferred GrossVolume, GrossSideArea and
NetSideArea did not agree with Revit. Source geometry alone has not
established those native Qto definitions. No new field is promoted here.

The final quantity guard keeps an ephemeral map of the **old** cutter
envelopes for only the exactly repaired filler indices; it is never
serialized, never supplied to any IFC or GLB geometry writer, and removed
with omitted elements. Only the historical saved-wall quantity gate
consults this prior envelope, so existing wall quantity eligibility is
unchanged rather than making an arbitrary new semantic assumption.
Actual geometry continues to use the newly proved native rectangle.

## Validation

Three focused Rust source/geometry/handoff tests passed in the exact
helper compiled against the final M21 feature rlib. A separate actual
source/model harness applies precisely the helper to the M21 fixture
with native MVP field-derived handoffs and changes exactly one cut
(315758), retaining the old depth. No other cut changes. The master
linkage-strengthened helper recompiled and passed the positive source
case. No ordinary converter correctness claim follows merely from the
direct harness.

The independent source-witnessed in-memory replay on the pinned actual
M21 IFC modifies the one opening representation only, with a new
exclusive extrusion position and exact source-derived dimensions:
0 → 28 wall triangles (native reference 28), opening bounds max error
5.33e-15 m, gross wall bounds max error 1.78e-15 m, candidate/reference
net volume both 0.13415 m³ (difference < 3e-14), net wall vertex sets
equal rounded to 1 µm. All 39 unrelated wall meshes and 17,441 unrelated
forward IFC graph fingerprints stayed exact. This is replay evidence,
not a native integrated writer run.

See `audit_m22_wall_cut.py` (pinned public input/reference/prior) and
the replay aggregate. Isolated actual converter audit requires exact
unrelated IFC graph and all three diagnostic/takeoff/color sidecar
hashes. The explicit combined M22 mode additionally normalizes only
the independently audited ten ramp/landing product class/predefined
discriminators, their exact target-exclusive type relation subtrees (one mixed original type retains its regular slab member) and
four flights' class-specific standard IFC psets; all other geometry,
parameters, relationships and graph fingerprints remain required exact.
Combined diagnostics type counts and ramp type metadata must be separately
audited. No broad policy admission is established.

## Actual combined v2 acceptance

The final integrated M22 feature-capable binary
`eb87e57a50017230d82673891c7488558f286073dbaf18fa8ceec03211b4393c`
with ordinary flags generated Villa IFC
`20742339b8e4fc452fa460d981f96d2b76a346bddcca226eb93f154701f389a1`.
The exact repaired cut produced the 28 reference net-wall triangles,
0.134149999999975 m³ net wall volume (native reference 0.134149999999950 m³),
cut extents max delta 5.3291e-15 m, and the native net-wall vertex set
within the rounded 1 µm comparison. All 39 other wall kernel meshes
were exact. The retained three wall quantities are Length 2.963 m,
Width 0.2 m and NetVolume 0.13415 m³; all five unqualified fields are
still missing, exactly as before. All independently recovered and
supplemental review-only records and all non-target takeoff rows are
exact. No geometry-derived gross/side quantity was inferred.

The strict combined projection preserved 17,402 full forward IFC
graph fingerprints, after the precisely scoped ten independently
confirmed native ramp/landing discriminators, exclusive type subtrees,
and standard class-specific property-set changes (see separate ramp
audit for all intrinsic occurrence and type metadata, including
native Constraints). The shared old type's unrelated regular slab
binding is preserved. No unrelated root or material/containment graph
change is tolerated. Material tables and non-target color content are
exact, with 8 precisely enumerated internal color `entity_index` offsets
of -4 attributable to class-specific property entities; all 271
indices are unique and all 271/271 color report GUID/class/Tag records
are checked against the actual IFC on both sides. Color values and
associated material identity are unchanged.

The separately compiled native owner probe
`probe_m22_wall_cut_source.rs` matched all three complete current
records and exact instance/drawn/master links, and source rectangle
width 2.89 m, height 3.1 m, base 0.15 m. The aggregate includes
the three raw owner body SHA values, not mesh/vertex arrays. The
actual integrated result SHA is separately bound to that source
witness and public source/reference pins. Neither the sidecar check
nor the combined graph comparison replaces the independent ramp
audit or the full release regression. This is a single reference-proven
2026 scope, not broad production qualification.
