# M59 — source-disproved provisional L slab quantities (Revit 2024)

**Suppression only, in explicit `--recover-quantities` conversions.** Three
previous standard slab quantities were incorrectly taken from the rectangular
fallback envelope, though the actual final body comes from complete native
saved graphics. We omit the disproved fields; no alternative is promoted to
standard IFC in this lane. Ordinary conversion is unchanged. Production gate
refuses any report containing the suppression marker, even with an exact
artifact allowance, until independent same-save qualification and a new policy
are available. Geometry and export units are unchanged.

## Public source and semantic scope

The [public author-pinned office model](https://github.com/hemanth1986/rvt-holdout-models/tree/b9499a43a9b7d20bdad6111babedc4affe47b095/2024-office)
is licensed CC BY 4.0 for the authored modelling (not Autodesk library assets);
credit hemanth1986. Its source RVT and related IFC are pinned by
`research/holdout-models.tsv`:
- RVT: 38,592,512 bytes SHA-256
  `6f44f60f3997396f2058571fbabda766c8d71c7603c41710ad91f221a9280c7f`
- IFC: 435,199 bytes SHA-256
  `c022547c8803835c84dd1a033251771b2ddf09332b8ac9d8d598173ea13fe692`

M57 proved this pair is **not an exact persisted saved-revision pair**. The
native IFC numerical agreement is only contextual; it is not used as a
quantity authority. A scoped search for new modern licensed same-save pairs
found no additional qualified pair. In the already licensed R2025 supplementary
property-set archive, 18 corresponding exports were rechecked: only the
already-known roof and wall-join cases matched the native save metadata,
so no new release-convention authority was obtained.

The [IFC4 ADD2 TC1 Qto_SlabBaseQuantities definitions](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2_TC1/HTML/schema/ifcsharedbldgelements/qset/qto_slabbasequantities.htm)
distinguish gross and net values for embedded openings and recesses. Here the
missing rectangle corner is **part of the original authored closed profile**,
not a later opening. A filled rectangle is inconsistent with either
original or final slab geometry. The existing `Depth` value is kept as-is;
Revit's thickness convention is not a new proof of the IFC standard's
rectangular-axis Depth semantics.

## Independent physical proof

The current Floor's native channel-102 graph owns an ordinary uncut
ExtrusionGStep and exactly six straight side-history keys plus two cap keys.
All cut/adjust/tweak lists and snapshots are empty; only a dormant empty slab
shape edit and reference-plane step accompany the extrusion. It owns a
complete single FloorExtrusionHelper closed CurveLoop of six axis-aligned
bounded straight curves, with exact cyclic endpoints. Its own separate
current VarSketch has six typed FloorCurveData boundary curves and one
separate typed span-direction record; only the six exact matching undirected
boundary segments are admitted. The own FloorAttributes CompoundStructure
holds exactly one constant unwrapped one-foot layer. Native owner document
and phase/design/view state and type identity are checked. The source
separately emits a current owned GElement with one Geometry carrier and
exactly eight direct plane faces matching history, all retained without
visibility exclusions, diagnostics, unbounded or empty faces. Opposite
native caps have exactly the six authored boundary vertices/edges; the
closed connected oppositely edge-paired prism proves top/bottom/side area
and volume consistency and exact equality to the full prewriter final model
mesh. There is no bounding-box substitution in the physical proof.

Exact rational native shoelace and SI conversion against the original
straight curve endpoints give the following source measurements (rounded):

| Field | Existing erroneous provisional IFC | Native physical area or volume (not a replacement Qto) |
|---|---:|---:|
| GrossArea | 224 m² | 152 m² |
| GrossVolume | 68.2752 m³ | 46.3296 m³ |
| NetVolume | 68.2752 m³ | 46.3296 m³ |

The 16×14 m envelope minus its original 9×8 m corner is 152 m² with
perimeter 60 m. One-foot thickness is 0.3048 m. Each erroneous provisional
quantity is about 47.37% above source geometry. The native body contains
36 face-local vertices, 12 unique positions and 20 triangles.

## Runtime and safety policy

Only explicit recovery conversions of layout/release 2024 that already
retain an unresolved rectangular profile (`ProfileResolved=false`) and a
direct saved-graphics body with exactly 36 vertices and 20 triangles are
eligible. Before allocating owner/Qto maps, a cheap scan exits when no
potential candidate is present. The consumer additionally requires one
unambiguous owner, no aggregate/void/host/mapping/pieces/other cutter, exact
current typed quantity set, positive matching provisional rectangle and
depth/layer, to corroborate a discrepancy much larger than numerical
roundoff. The original extrusion's dimensions must agree with the native
envelope. Bounded reads retain at most four candidates, current source
records only, and reject incomplete or ambiguous ownership. Source graph,
aggregate and mesh budgets are inherited from the existing M34 exact
planar slab proof. All geometry/quantity decisions are conservative; other
profile shapes, cut floors, empty/edited/unqualified graphs, and source
contradictions are not altered by this lane.

The consumer runs after all existing recovery producers and rejects a
candidate if any of the suppressed fields was recently recovered in the
same conversion. It records the exact held prior values in the optional
`suppressed_quantities` takeoff array (no zero, no replacement). Gate
refusal is unconditional on marker presence, including malformed marker
values, and cannot be overridden by a warning allowance.

No raw model, native object graph, project coordinates or identity rows are
published. The included replay and audit tools operate on explicitly chosen
licensed public model pins only. All persisted results are aggregate counts
or public-file digests. Do not use this narrow proof to assert correct
gross/net conventions in other models, change the incumbent converter, or
claim project-wide production qualification.

## Reproduction

Build the normal converter with the exact locked toolchain/profile. Execute
the previous M58 converter and candidate in new separate directories with
same deterministic timestamp and options:
```sh
SOURCE_DATE_EPOCH=0 ./rvt-ifc input.rvt -o model.ifc --mode geometry \
  --diagnostics diagnostics.json --element-provenance --export-decisions \
  --takeoff-report takeoff.json --color-report color.json --recover-quantities
```
Use the public pinned 2024 office fixture, and separately run the default
(no recovery) control. The replay identifies the selected floor by its unique
public IFC Tag, supplied as a command-line argument; the tool's raw graph
dump stays local. The aggregate audit independently uses exact rational
source profile area and native geometry closure rather than the related IFC.

The standalone actual source mutation replay is built from the exact source
proof functions with `render_replay.py --source CHECKOUT --output replay.rs`,
then linked to the same locked feature-capable (`unstable-research`) rvt
library; the script retains source helper code and substitutes public test
visibility only. It accepts the pinned RVT path and the explicitly selected
native owner Tag. The standalone direct graph extraction tool
`slab_graph.rs` uses the same feature library and outputs explicit channel
102 and 103 locally; do not redistribute its output. The actual writer
audit takes those local graph rows and the two actual output directories.
It checks exact typed removed quantities, other quantity/IFC graph equality,
SI unit consistency, independent IfcOpenShell kernel closure and body volume,
and takeoff provenance. `regress.py` runs the baseline and candidate actual
CLI, preserving fixed options, pins and every intended output hash.

Python gate test suite: `python -m unittest discover -s bimcollect/production -p test_acceptance_gate.py`.

## Verified combined writer result

The actual locked normal combined binary was exercised against exact M58
with the old and new outputs independently audited. On the selected
2024 office the default/off artifact hashes are exact. In recovery/on
the three named quantity leaves are removed; the other 189 Qto values,
all 642 non-Qto graph signatures and every remaining 5,394 STEP entity
fingerprint are unchanged. Geometry remains a closed 12-vertex, 20-triangle
body in IfcOpenShell: top area 152.0 m² and signed volume
46.329600000000006 m³. Diagnostics and colors are byte-identical.
The existing `closed_saved_mesh_net_body_volume` review value becomes
visible (46.32959999999999 m³, `review_required=true`); it is not standard
NetVolume and contributes nothing to standard Qto coverage. Slab profile
coverage intentionally decreases from 3/4 to 0/4 rather than retaining
known wrong quantities.

Exact source replay of the final proof, using the actual non-recovery
prewriter model, passed four positive source graphs and 66 adverse cases:
22 owner/curve/history, 14 sketch, 8 type, 10 graphics, and 12 consumer
mutations (including duplicate owner/quantity set, aggregate, wrong type,
changed geometry, and a recently recovered quantity). The final replay also
invokes the complete suppression selector and observes three and only three
removed fields on the actual M58 prewriter source model. See
`REPLAY-FINAL-RESULTS.json`.

The direct combined acceptance gate reports zero IFC audit errors/warnings
and exact all-artifact binding, but correctly returns fallback 2 with
`suppressed_provisional_quantities_unqualified` and
`source_not_qualified`, plus other applicable coverage/scope warnings.
The selected public office's profile has 144/180 standard positive values
(80%); a source-disproved provisional estimate is not counted as a
successful quantity merely to raise the percentage.
