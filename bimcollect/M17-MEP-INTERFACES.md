# M17 MEP fitting and connector-interface diagnostic

Read-only comparison of two public, pinned RE1 RVT / native IFC reference
pairs (Mechanical and Plumbing), and the actual M16 baseline converter outputs.
This is **not** a same-save IFC4 geometry or standard quantity oracle. The RVTs
are saved/layout Revit 2025, while the native Autodesk IFC headers explicitly
identify Revit 26.2.0.20, IFC2X3 CoordinationView, Shared Coordinates. Both
reference IFCs contain zero IfcElementQuantity.

## Source and identity gates

- The M14 native network report identifies a current physical connector by
  owner ElementId + Connector.m_nIndex, and the exact reciprocal type-1
  references. Its independent native reader and mutation audit are rerun.
  System/circuit connectors are not physical endpoints.
- In either IFC, a strict Port_/InPort_/OutPort_<owner>_<index> name must
  agree with a unique explicit port-owner relationship (IFC2X3
  IfcRelConnectsPortToElement / IFC4 IfcRelNests), a unique owner Tag and
  the GUID derived from the native UniqueId (suffix must be that ElementId).
  Disagreement, duplicate owner or port identity is refused, never repaired
  by geometrical proximity, sorted position or a fitted registration.
  Flow direction is compared independently of the key.
- The native site probe reads the active GeoLocation through the existing
  native site reader and verifies source bytes. Each native site,
  corresponding emitted IfcSite and 3D WCS is identity on these two files.
  The comparator parses length units, composes the complete 3D
  LocalPlacement chain, requires port ancestry below its explicit owner
  and site, and reports raw world and site-local centres separately.
  An independent native declared source frame must agree with both IFC
  frames before geometrical comparison is admitted. No fitted registration,
  guessed offsets, or CRS/map-conversion normalization.
- A separate direct native source pose probe re-reads the M14 exact
  current FamilyInstance graph (record hash + current identity + source
  location), selects a unique reachable InstanceInfo.m_Trf and drawn
  FamilySymbol, then independently reads that symbol's current routed
  root and unique m_arrConnectorData[index].m_trf. It composes the
  connector centre and its outward Z axis directly from the raw source
  graph transforms; it does not use IFC geometry, the converter's
  connector_ports function or the mating segment's inferred port
  placement. Matrix arithmetic follows the measured native row convention.
  Missing/ambiguous owner, symbol, index or rigid transform is withheld.
  This shares the native graph decoder and is not an Autodesk API oracle.
- Compare declared axes and unsigned axis lines separately. Flow-normalized
  axes reverse SINK only, following the pinned converter's measured
  convention. Unknown or contradictory name/flow leaves the physical sign
  withheld. No in-plane roll or circular-profile symmetry is assumed.
- Body control is only for identity-bound reference fitting/terminal
  port owners with a matching candidate product. Require exactly one
  nonempty explicit Body and unique mapped leaves; every Body leaf must
  be represented by IfcOpenShell triangle item IDs and no extra
  representation item IDs. Compare world-metre extents and all unique
  mesh vertices in each direction to the other triangle surface using the
  separate M13 BVH. This is a sampling diagnostic, **not** a continuous
  Hausdorff distance, native shape certificate or quantity measurement.
  Identity site/WCS is required for this measured tessellation route.

## Actual two-model results

| Evidence | Mechanical | Plumbing |
|---|---:|---:|
| Native physical endpoint keys | 150 | 264 |
| Exact owner/index/GUID matched IFC ports with native source | 150 | 260 |
| Maximum candidate vs reference world-centre distance (µm) | 0.9013 | 3.5192 |
| Maximum declared Z-axis vector difference | 0 | 0.000013 |
| Flow direction agrees on matched ports | 150/150 | 260/260 |
| Native exact reciprocal links | 73 | 128 |
| Exact native reciprocal links emitted in both IFCs | 73 | 126 |
| Independent saved-source family connector poses | 88 | 138 |
| Native poses present and measured in both IFCs | 88 | 136 |
| Maximum native family centre vs candidate (µm) | 0.79296 | 1.11013 |
| Maximum native family centre vs reference (µm) | 0.000000291 | 3.03040 |
| Exact source poses within 3 mm / 1e-3 axis-vector diagnostic thresholds | 88/88 | 136/136 |
| Admitted fitting/terminal bodies measured | 42 | 60 |
| Approximate box bodies among admitted RE1 fitting/terminal owners | 0 | 0 |

Both IFC representations preserve all 199 jointly exported native-reciprocal
connections. The remaining two native reciprocal links involve the same
public Plumbing tank, source owner 442378. Both IFCs omit its connector
endpoints; the candidate explicitly reports
element_skipped:element_record_family_type_draws_nothing. The candidate
also retains two source pipe endpoints not exported by the reference. Native
graph pose witnesses exist for the tank's two absent endpoints, but no IFC
pose can be measured there. Earlier RE-169 already documented that this
native tank was absent from Revit's IFC and did not establish a reason.
A skipped owner is **not** proof of lost drawable geometry. No port or
body is fabricated to recover the two connections.

All 102 admitted candidate fitting/terminal bodies use
saved_graphics_mesh, with no bounding-box fallback. RE1 therefore serves
as a positive geometry/port control rather than a current unsupported-solid
recovery target. The full matched body extent endpoint error is at most
2.518 mm; all-vertex-to-opposite-triangle sampled distances reach 10.526 mm
candidate→reference and 6.113 mm reference→candidate across these bodies.
The public Mechanical rectangular duct transition (434968) has 36 triangles
on both sides, matched two ports, and submicrometre sampled surface distance.
The public Mechanical reducing closet bend (442037) has 1,188 generated
triangles vs 172 in Revit's IFC and 6.386/6.113 mm directional sampled
surface discrepancies despite matching connector pose. RE-311 documents
the native IFC export's coarse curved fitting tessellation and other
junction discrepancies on these models. The present audit neither assumes
that all differences are tessellation nor promotes any fitting to accurate
native geometry based on the cross-release reference.

The raw pose, connector and per-owner local details are not committed.
[Public aggregate and source/binary pins](benchmark-results/M17-MEP-INTERFACE-PUBLIC-RESULTS.json).

## Reproduce

Use the pinned RE1 inputs listed in research/re1-models.tsv (verify byte
counts/hash) and the M16 default converter under identical conversion
options with fixed clock. Rust 1.101.0, locked CI profile; the probes require
the research-feature workspace. The actual direct-linked probe/compiler
binaries and public outputs are pinned in the aggregate.

~~~sh
cargo build --locked --profile ci --bin rvt-ifc
cargo build --locked --profile ci -p rvt-probes --example rvt_mep_network \
    --example probe_m17_mep_site --example probe_m17_mep_frames
c++ -std=c++17 -O2 bimcollect/research/m13_surface_distance_bvh.cpp -o surface_bvh
# MODEL is Mechanical or Plumbing; use a fresh local output directory.
RVT="fixtures/RE1-$MODEL.rvt"
REF="fixtures/RE1-$MODEL.ifc"
SOURCE_DATE_EPOCH=946684800 target/ci/rvt-ifc "$RVT" -o local/model.ifc \
    --mode geometry --revit-property-sets --diagnostics local/diagnostics.json \
    --takeoff-report local/takeoff.json --recover-quantities \
    --color-report local/colors.json --element-provenance --export-decisions
target/ci/examples/rvt_mep_network "$RVT" --output local/network.json
target/ci/examples/rvt_mep_network --crosscheck "$RVT" local/network.json
python bimcollect/audit_m14_mep_network.py "$RVT" local/network.json --negative-controls
target/ci/examples/probe_m17_mep_site "$RVT" > local/site.json
target/ci/examples/probe_m17_mep_frames "$RVT" local/network.json > local/native-frames.json
python bimcollect/audit_m17_mep_interfaces.py "$RVT" local/network.json local/site.json \
    local/model.ifc "$REF" research/re1-models.tsv --bvh ./surface_bvh \
    --native-frames local/native-frames.json --diagnostics local/diagnostics.json
~~~

--details exposes exact matched public/local owner IDs and local per-owner
readouts; keep real project details local. All 18 Python controls and 4 Rust
source-frame controls passed; independent M14 raw network re-read and seven
mutation controls per fixture passed. No default converter, geometry,
quantity, colors, units, or IFC write behavior is changed by this lane.
