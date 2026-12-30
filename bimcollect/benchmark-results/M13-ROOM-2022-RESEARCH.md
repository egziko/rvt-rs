# M13 — exact unvoided legacy room quantities (Revit 2022)

The opt-in `--recover-quantities` extension uses the existing legacy native
room owner read; it does not change the default exporter, unit system,
representation, geometry, or prior recovery rules.

## Native and independent IFC proof

Only the exact saved version and layout 2022, one unique current bounded
channel-102 RoomElem owner, one native stored solid, no openings or holes,
and the owner's actual stored room height matching its vertical prism depth
qualify. An exact rectangular native outline is required. The new gross
and ceiling path further insists on exactly six planar native faces:
four full-height walls and both explicit floor and ceiling planes, with
each cap's native UV rectangle corroborating the independently assembled
outline area. This prevents admitting a room with an implicit/missing
ceiling, stepped/sloped geometry or unresolved wall segments. Values come
from the native profile polygon and stored height, not the occurrence box
or any reference quantities.

The pinned public Revit 2022 house and office RVT/IFC pairs independently
establish the standard IFC quantities using the same native GlobalId,
occurrence dimensional quantities (typed SI units), and actual single
unvoided horizontal reference extrusion profile/depth. All eight current
native RoomElem graphs were complete and each stored its own 8 ft height;
the same eight previous review quantities per field matched the reference
with maximum relative error 4.5e-16.

One house room (owner 587405) has an additional full-height vertical face
because its wall edge is split into two contiguous collinear segments.
It has two explicit caps and **five** walls, not the required cap-plus-four
face topology. Its previous four review quantities remain valid review
evidence and match the reference, but are not promoted. This exclusion is
frozen from independent source inspection, never the candidate's success
or failure. The public approval manifest selects only the other three
house rooms and all four office rooms; final audit requires exact
admission, no allowed subset.

## Actual combined CLI result

| Native pair | Six-face rooms | New standard IFC quantity values | Review-only retained |
|---|---:|---:|---:|
| 2022 house | 3 | 12 | 4 |
| 2022 office | 4 | 16 | 0 |
| Total | 7 | 28 | 4 |

Each admitted room contributes GrossFloorArea, NetFloorArea,
GrossCeilingArea, and GrossVolume. Prior values and recovery rows are
unchanged; the promoted review rows retain the same measurements as
standard quantities. Both actual converted IFCs retain identical non-Qto
graph signatures. The maximum serialized relative error is 1.82e-8
(six-decimal STEP rounding); native source values remain unrounded in
the provenance and takeoff. The overall combined 2022 quantity gate
requires the exact 52 house and 53 office additions including independent
opening and wall-height lanes. Its only diagnostics difference is the
provable number of newly created opening quantity-set entities.

See `M13-ROOM-2022-RESULTS.json`, `M13-WALL-2022-RESULTS.json`,
`audit_m13_legacy_room_quantities.py`, `audit_m13_wall_2022.py`, and
`run_m13_quantity_regression.py`. The 2024 room gross-volume exporter
presence ambiguity (RE-296), 2024 pipe net-versus-gross cross-section
semantic disagreement, and unproven slab/railing/member quantities remain
withheld.
