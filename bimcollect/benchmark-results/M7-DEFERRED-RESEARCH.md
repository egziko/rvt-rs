# M7 — Deliberately withheld quantity paths

This is a record of measured research leads, not additional authoritative
Qto recovery or a change to default IFC output. Public reference fixtures
only. Upstream remained pinned at
`1778255ea91bceffb3405e862195b1f26b11435e` at the milestone review.
Relevant open upstream issues include #1158 (older release quantities) and
#1798 (mullion join semantics).

## Joined and legacy walls

The two possible length bases are not interchangeable. The read-only
[wall length selection tool](../WALL-LENGTH-SEMANTICS.md) lets the caller
select a source explicitly without modifying an IFC or silently choosing a
default. In the concrete office and housing combined, 549 missing standard
lengths have unique full native location evidence, and 117 have unique
trimmed evidence. Of the 117 where both are available, 115 differ by more
than 1%. Against the corresponding Revit Reference View quantities, 482/549
location and 18/117 trimmed alternatives match. These counts reflect review
candidates, not recovered standard quantities.

An experimental 2019/2020 closed-wall rectangular recovery producer ran
against two public 2019 controls and the 2020 same-save room model but
produced no additional quantities. It was removed before the final build,
rather than retaining an unnecessary native pass. A subsequent read-only
diagnostic recovered complete native saved graphics from all six 2020
reference walls: 108 triangles, zero welded directed-edge defects, six
orthogonal boundary planes, with dimensions 14.2, 10, 14, 9.8, 6, 8.8 m by
0.2 m by 3 m. Investigate the old-release view-component diagnostics and
the native mesh acceptance gate in a future iteration.

## Roofing families and mullions

Fourteen still-missing roofing profile Width fields have independent
reference geometry support (one concrete office, eleven housing, two
timber office); two missing housing GrossArea fields correspond to three
equal separate circular extrusions. The reference geometric radius is
0.1 m with analytic area 0.0314159265 m²; both export the same 0.0314117261
m² profile quantity. The native family extraction prototype produced zero
recoveries on all three public models. Removed before final build; no
guess from the longest dimension or arbitrary output-axis orientation.

After M6, actual reference and native saved-body geometry classify all 82
remaining concrete office mullion surface gaps as 41 full / 41 cap-suppressed.
The 89 timber gaps split 47 full / 42 cap-suppressed at relative tolerance
1e-5. Native host join evidence alone cannot distinguish all these cases
(RE-268/RE-441). Do not promote the full mesh surface to conventional
NetSurfaceArea indiscriminately.

## Doors and layered geometry

All 102 measured missing door Perimeter values (46 concrete office, 14
housing, 42 timber) match the final emitted extrusion's outer profile, not
the overall opening perimeter. Native form iteration order is not yet
proved equivalent to exporter order. Complex lift-door Area can be a sum
of profile areas even when Height/Width describe just the last profile;
hatch Area can instead equal half the entire solid surface. Hold these
standard quantities until native evaluation semantics are demonstrated.

The housing layered slab tag 1457056 has a native sketch with a 0.6 m by
0.6 m full-depth interior opening and three material layers totaling 0.395 m.
The native area after the opening is 89.339656 m²; calculated NetVolume
35.28916412 m³ matches the reference 35.28916406 m³. Actual outer perimeter
47.624 m. That reference's raw combined outer/inner perimeter has the
known feet-to-millimetres defect. A more general multilayer cut proof
would be required before promoting this value.

## Actual complex room topology

Three of eleven remaining concrete-office RoomElem native solids can be
closed with a narrowly observed shifted planar-face record layout, strict
native-edge topology, constrained triangulation and bounded vertex snapping
(max 0.00077 ft). One connected closed oriented manifold was proved for
each in a separate diagnostic; volumes 102.924825, 1401.212101, and
1196.257469 m³ agree with their independently exported references
102.925184, 1401.214162, and 1196.256046 m³. Observed snap determinant
bounds 0.002013, 0.012083 and 0.006057 m³ respectively also encompass
independent reference voided-prism measurements. Eight further
native-room cases still have unread or nonplanar faces. This is research,
not an enabled decoder or a quantity added by M7.

The proper next steps are targeted proof of the old wall acceptance gate
and of the extra native planar face representation; then material family
profile access and door exporter selection. Keep the private matched
RVT/IFC acceptance gate separate.
