# Native 2026 unjoined wall doorway gross-quantity suppression

Scope: an explicit `--recover-quantities` safety correction that removes only
two existing false **gross** standard quantities from an independently proven
straight, one-layer, unjoined rectangular wall with a single base-touching,
full-thickness rectangular door opening. No quantity is added or replaced,
no geometry is repaired, ordinary recovery-off output is unchanged, and the
existing suppression-aware worker admission gate forbids production admission.

The authoritative IFC4 definitions in
[buildingSMART Qto_WallBaseQuantities](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2/HTML/schema/ifcsharedbldgelements/qset/qto_wallbasequantities.htm)
exclude openings from gross side area, and exclude openings and connection
geometry from gross volume. The native writer's existing outer side-loop
area can incorrectly exclude a door notch that touches the lower boundary,
causing gross volume and gross side area to equal the measured net values.
This is a demonstrated defect rather than an attempt to change all authoring
exporter conventions. A source-owned unjoined, constant-section wall and the
complete pre-/post-cut physical surfaces are independently required here.

## Public source and release scope

The only positive fixture is the previously pinned public Revit 2026
[Villa Savoye](https://github.com/Strategie-Digitali/villa-savoye-bimcraft-vs-revit/tree/19adc62833a8a27da763004dbc3db0db5bb3c624)
source by Strategie-Digitali under CC BY 4.0, commit
`19adc62833a8a27da763004dbc3db0db5bb3c624`. RVT 7,479,296 bytes; SHA256
`a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078`.
The paired native IFC4 DesignTransferView export is a related but NOT
exact persisted revision (M52 reported matching content and five saves but
mismatched VersionGUID; see `bimcollect/benchmark-results/VILLA-SAVOYE-DISCOVERY.json`).
It was not used as a replacement quantity oracle. No new standard quantity
may be inferred from it. No private model files were read.

## Native source proof

- Exact current channel 102 wall owner and regular document/phase/design
  state; straight axis-aligned native location line, four complete owned
  reference planes with matching length/height, two opposite side planes
  bounding constant width and two centre planes. Two independently stored
  positive height parameters agree. Both ends explicitly no-join; no side,
  control or mid joins, attachments, embed or driven datums. Zero join trim.
- Exact owned `BaseWallGStep`, `WallRefPlanesGStep`, unmodified layer extension,
  one true `WallCutoutGStep` with positive cut flag and one exact named door,
  no unowned void/infill/whole removal or post cut. Tweak has no joined IDs,
  affected-edge tags or healing parents, only the bounded observed edge-history
  bookkeeping; split-face step has no face/edge/curve history. Complete form
  and adjustment snapshots have the same six-face topology, final snapshot
  nine faces, raw loop edge incidence paired twice with opposed signs. Base
  and cut history authorizes all direct primary raw edge tags. No inferred
  snapshot geometry is fabricated.
- Current independent basic wall type has exactly one material layer matching
  the source width, one rectangular vertical region, no taper, reveal, sweep,
  variable layer, profile, opening wrapping or automatic embed. Current door
  owner reciprocally names the wall, same phase/level; typed door specification
  and transformed native placement midpoint match the host driver's parameter.
- Exact current channel 103 root own GElement and one direct main Geometry;
  four separately identified reference-plane groups each hold one known
  planar support face. Main 58 edge records: 24 active distinct edges in
  ten closed raw loops across nine visible planar faces, opposite endpoints
  agree on both native planes. Each loop's absolute edge-ID cycle matches
  the signed current snapshot. Thirty-four inactive raw historical edges have
  no next/previous links or interior points, only owned/absent face references;
  a single known cutout ghost has null trim and filling and exact source tag,
  flags and plane. No other unbounded or unsupported carrier is inferred.
- The complete raw loop coordinates, transformed into the independently
  established centreline frame, match all ten analytic boundary polygons:
  two full length/height sides minus one eight-vertex door notch, top, two
  ends, split bottom, jambs and head. Unique expected cyclic polygon edges and
  paired endpoint geometry, not only an area/box/volume equality. Native
  coordinate comparison bound 1e-7 ft, unchanged throughout the proof;
  no adaptive geometry tolerance or fuzzy model weld.
- Actual prewriter wall source is the plain direct rectangular swept solid
  (no mapped/other body, aggregate/piece, extra hosted openings or wall pocket),
  and the actual filled door has the required extrusion and exact world
  cutter corners at the source notch, full depth, base and positive dimensions.
  Unique exact source/default IFC GUIDs, source type/level relationships and
  one actual material layer confirm the wall, not merely a reused element ID.
  The existing typed, unique gross side area and volume must equal the
  existing net side area and volume, which independently equal the native
  closed notch geometry; both gross source rectangle quantities must exceed
  their held values by more than 1%. No existing correct gross is suppressed.

The producer runs after missing-only recovery, never removes a recently
recovered leaf, and records each omitted prior typed amount as explicit
`suppressed_quantities` provenance. The existing gate's
`suppressed_provisional_quantities_unqualified` unconditional refusal remains
intact even if a source digest is present in a policy. Unknown/ambiguous
source evidence leaves the existing export alone (no new qualification).

The first implementation read wall metadata then door/type metadata separately
before reading source graphics. Local measurement showed approximately 10%
wall/cpu median overhead on the exact target in a noisy first sample. The
final optimization binds wall/door/type candidate identifiers from prewriter
model, selects disjoint exact ID groups (unique doors, legitimately shared
wall types) and reads one combined bounded complete channel-102 census. Native
source wall references must still exactly equal the selected type and door
identifiers before lookup; the independent type, reciprocal door and complete
current graphics proof are identical. Any missing/ambiguous owner, cap,
unread stream or incomplete graph fails closed. C103 is a separate bounded
owner read. A cheap prior-equality/rectangle filter avoids any selected scan
on irrelevant files. Max candidates 16, per graph 1,024 objects/40,000
values, aggregate 16 MiB body/32,768 objects/2M charged values; a read can
conservatively refuse even below the candidate count. This is not a wide
wall-opening recovery policy.

## Reproducibility

Use the exact published commit and the existing licensed public source pins;
keep all native graph JSONL, raw records and generated model bytes in a private
isolated workspace, never in the repository. `render_replays.py` stages the
exact source proof and wrapper with the test-only mutation harness appended.
Use the existing `research/m60-borrowed-definitions/link_probe.py` to link each
probe against a verified actual locked `unstable-research` feature rlib (with
explicit compiler-artifact manifest); `wall_graph.rs` takes caller-provided
selected public fixture IDs. Normal `regress.py` compares actual paired
conversions with exact M61 historical prior hashes and fixed epoch, retaining
only the positive pair for `audit_wall.py` and deleting other outputs after
hash verification. The latter independently reads raw source rational side
loop measures, verifies exclusive old gross leaf ownership and full remaining
oriented IFC/kernel and STEP graph equality, all existing net quantities and
all other report sections unchanged. `worker.py` uses fixed wrapper flags and
empty qualification policy, exact artifact binding and actual non-publishing
shadow path. `overhead.py` provides quiet repeated AB/BA on pinned inputs,
excluding warmups, with exact output identities and expected target delta.

Test-only source graphs and model mutation artifacts remain local. The
published JSON results contain counts, hashes and aggregate physical
measurements, not native source coordinates, private paths, or raw IFC.

## Exact candidate evidence

Against M61 normal baseline SHA256
`5a5d3d4f3fcdda9f94586f74e2cddef9cd0ca7323b52ab0569300934ee352ad0`,
the final one-pass normal candidate SHA256 is
`4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59`.
Locked offline Rust normal validation passed all 507 library and 15 CLI
tests; all 66 combined Python production worker tests passed. Actual 28
public models, recovery off/on, yield 56 A/B pairs. Fifty-five unaffected
pairs have all four artifacts byte-identical (220 hash checks), the single
expected positive Villa recovery-on pair has only the intended IFC and
takeoff deltas, and a repeat has all four hashes identical. Four actual
negative CLI controls retained identical refusal/partial-output behavior
(earlier phase, stream cap, inflate cap, truncated source).

Six strictly source-positive walls lose 12 wrong gross fields total. The
independently measured gross bounds are 104.749 m² and 10.4749 m³, versus
the earlier false gross=net totals 90.889 m² and 9.0889 m³ (1.386 m³ cut
volume); largest individual gross understatement is 29.806%. These physical
measurements remain research evidence, not newly promoted IFC quantities.
All 760 other Qto leaves, six actual filled opening relations, 16,472
retained STEP entities in ordinary flags (17,462 with canonical worker
property flags), and color/diagnostic outputs are exact. Independent kernel
pre/post volume checks agree with source for all six. Wall profile quantity
coverage deliberately falls from 247 to 235 of 320 slots. A safe missing
field is preferable to a proven false number; exact native references still
need qualification before new gross fields can be promoted.

The actual canonical worker-flag candidate passed technical audit with the
same eight pre-existing zero-area-triangle warnings and zero schema errors,
then failed qualification as intended with
`suppressed_provisional_quantities_unqualified`. Actual shadow converter
exits 0, gate/wrapper exit 2, no published output or staging survives;
source hash is unchanged and all four artifacts bound by gate. The exact
combined quality-gate source is the previously qualified separate M62
optimization, not a change in this patch.

Quiet 22-conversion repeated normal screen (8 measured A/B pairs plus
three warmup pairs) found final target median wall −2.494%, CPU −1.596%,
RSS +0.116%; direct takeoff stage approximately 4.646→13.905 ms (+9.26ms,
~0.47% of total). Unrelated controls had no systematic slowdown (RSS
change ≤+0.262%, modern control direct takeoff +0.274ms). Initial 3-pass
screen gave a noisy target wall/CPU +10.3%/+9.8%, motivating the final
combined-read optimization; this did not recur in the final one-pass
screen. These small screens do not establish a speedup claim.

Replay the consumer harness with the original M61 recovery-on takeoff
report as its second argument: the final feature prewriter runs recovery
off to avoid suppressing before the explicit wrapper mutation replay,
then uses the actual historical recovered-owner exclusion list. The
ordinary actual end-to-end recovery-on qualification above separately
checks that no other previously recovered quantity was modified.

The final exact locked offline `unstable-research` feature build SHA256
`db569f557aca08a8cfa707ffecac5647fc514dd1774c00c0a2f1faa52c35f9d1`
passed 12 actual normal/feature cases ×4 artifact hashes (48 exact),
including canonical worker property-set flags. Standalone source and
consumer replays linked against this exact completed Cargo feature rlib
proved two source-positive graph examples, rejected one two-door wall,
passed 47 graph and 19 actual consumer adverse mutation controls, and
emitted exactly the expected 12 withheld rows on six owners. See
`RUST-VALIDATION.json` and `FEATURE-PARITY.json` for aggregate replay
results.
