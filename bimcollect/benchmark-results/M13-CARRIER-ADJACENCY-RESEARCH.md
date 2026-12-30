# M13: saved carrier source adjacency and native reference component correspondence

Research-only, based on M12 commit `88283642f84e68c247a30468a5ef4a329e5af6f4`. No default decoder, quantity, CLI output or geometry was changed by this lane. The public Nordic Office terrain concrete and timber Revit 2024 same-save pairs and fixture licenses are as pinned in [M12 NURBS carrier research](M12-NURBS-CARRIER-RESEARCH.md). The raw fixture and derived face-coordinate reports remain local.

## Exact source resolution, not coordinate-derived topology

The previous topology probe required a `GraphEdge` for every pointer, and refused on `EdgeLoop` / edge incidence external links. Native schema parsing in `native_parameters::Cursor::pointer` distinguishes owning pointer fields (base 14, modifier 1/2, token plus class tag) from external/back-reference fields (modifier 3, four-byte token with no class tag or owning graph edge). The new probe independently re-decodes each exact object field by its registry declaration, checks object end, field value and raw field spans against the SHA-256-verified complete bounded current source record; validates all array-member byte offsets and lengths; and distinguishes these two encodings. An external token is accepted **only** with one named current object in the same verified owner, expected target class, and the complete reciprocal loop/face/edge chain. The probe makes no inferred offset search or geometric adjacency guess.

Both public inputs independently produced the same bounded owner 1360349 (channel 103, 135,574 bytes, 1,686 objects), source digest `7a2717a9a60a0a2c391a265b5f7bf57dc966833d08b1e7f44054914db496d312`, registry digest `0bfb947b3c9a0cec2ea9692873e3b0325f1c9387caaffddbce4cc2509e77cf21`. Each run proved:

- 24 exact schema owning pointer GraphEdge links, 168 exact schema external same-owner token links, and 12 exact null pointers.
- Carrier 73's 12 unique native Face objects, one closed 4-edge loop per face, 24 native Edge identities each with precisely two opposite-side incidences (48 incidences), reciprocal face ownership, and exact successor closure.
- Two source-topologically disconnected components of six whole faces each. Native face tag sets are `[250,255,260,263,265,267]` and `[268,273,278,281,283,285]`. No coordinate welding or geometric partition is used to establish membership.

## Explicitly empty selected carrier 11

The M12 review also left a selected carrier 11 with no emitted primitive and no proven empty source semantics. The [extended empty-carrier proof](../research/probe_m13_empty_carrier_exact.rs) independently re-decodes its exact current bounded source object and validates its inherited `GBRep.m_pFaces`, `Geometry.m_pEdges` and `Geometry.m_sharedSurfInfo` vector fields. Each registry descriptor is base 14, modifier 0x51; the complete field spans [928,932), [948,952), [952,956) are exactly the four raw zero bytes for the respective vector counts. The object is class `Geometry`, native GInfo tag and geometry tag each -1. Both exact owner digest inputs independently showed the same fields. All six current root instances in each fixture select this exact unhidden/unfiltered carrier at the same source path [0,1,0,11]. Thus those 12 selected carrier occurrences truly hold no saved faces, edges or shared surface pointers; absence of emitted data is not a meshing refusal. This does not prove a whole product or other carrier empty or complete.

## Actual same-save native reference result

The ordinary unmodified M13 planar `native_saved_mesh::face` decoded every one of the 12 exact selected source faces into four vertices and two triangles; all six waste-terminal occurrences per input selected the same exact current symbol carrier with finite positive-determinant transforms through the existing graphics traversal. The reference body contains seven explicitly Closed IfcPolygonalFaceSet items per root. The audit required unique Tag/class, same baseline/native GUID, complete IFC body meshing with no lost items, distinct unambiguous item bounds association, source component membership, positive winding and separate single-connected-edge-closure. All **24 component occurrences** (two components × six instances × two fixtures) met the established 0.3048 mm strict bidirectional rich sample gate. Worst measured source/reference surface sample distance: **2.5988811103161427e-11 mm**, numerical roundoff. The samples are vertices, triangle centroids and edge midpoints in the common Revit internal frame. This is evidence for these separate cuboids only, not a continuous analytic Hausdorff bound or new whole-body export capability.

This resolves the M12 exact native subdivision blocker for carrier 73. It does not recover the other B-spline carriers. M12 reference analysis established strict observed source component interpenetrations. Neither separate source component closure nor exact item correspondence grants a merged solid or summed quantity. No bounding-box substitution, partial whole-body representation, volume, area, Qto, false closure or production admission is warranted.

## Reproduction

The source-ready [topology probe](../research/probe_m13_carrier_source_topology.rs), [cuboid/reference probe](../research/probe_m13_carrier_cuboid_reference.rs) and [audit](../audit_m13_cuboid_reference.py) are archived here. Copy the Rust probes, including the extended empty-carrier proof, into `probes/examples/` in a checkout of the exact M12 source. Build with `cargo build --locked --profile ci -p rvt-probes --example probe_m13_carrier_source_topology --example probe_m13_carrier_cuboid_reference --example probe_m13_empty_carrier_exact` and run the respective probe on each pinned input. The measured execution used direct rustc linked against the fresh M13 unmodified `unstable-research` library (no B-spline lab/tolerance patch). For the cuboid probe's local JSONL output, run:

```sh
python bimcollect/audit_m13_cuboid_reference.py concrete "$RVT" "$SAME_SAVE_NATIVE_IFC" "$PROBE_JSONL" "$M13_BASELINE_IFC"
```

Repeat with `timber` and the correct fixture inputs. Python used IfcOpenShell 0.9.0.post1 and NumPy. The exact topology and cuboid proof programs are pinned to these measured source ids/classes/release; they are review-only, not generalized production pointer semantics or an implementation to split arbitrary carriers.
