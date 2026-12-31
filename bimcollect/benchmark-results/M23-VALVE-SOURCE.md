# M23 public HVAC valve source investigation

**Status: independently validated selected native-source review prototype only.**
No IFC writer/admission/default changes, no emitted model, no vendor identity
claim, and no Qto or solid-volume qualification.

## Source and scope

Use the pinned Nordic HVAC Housing Concrete public Revit 2024 pair documented
in M22. Native RVT SHA-256:
`7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba`.
The candidate baseline diagnostics and colors are the exact M21 production
normal output pinned by the scope builder. We use native converter provenance
(unique current FamilyInstance record and category -2008055) and the actual
decoded channel-103 GElement NativeId/current owner and raw SHA. Vendor
MagiCAD GUIDs do not match the native exporter; numeric Tags are not a
qualified identity bridge and the vendor IFC was never read by this lane.

Scope: all 86 diagnosed IFCVALVE boxes; 16 deterministic evenly spaced
ordinary saved-graphics controls (from the remaining 284 native valves).
120 exact current records read in two bounded owner passes, zero unread
partitions/diagnostics, 1,054 selected Geometry placements, 1,272 distinct
owner/carrier/face records. Each root and source owner body is independently
hashed and current GElement identity reread; carrier/face/loop/edge/pointer
spans are redecoded against the native schema; the source loop witness rereads
all trim samples and face orientation/region/render-style fields. All 86
box roots reproduce the same two refusal classes; no refused source face in
the 16 ordinary saved negative roots. Native probe on retained M20-v1 feature
rlib and actual final M22-v2 feature rlib yields **byte-identical raw witness**.

## Dominant 71 boxes: annular plane/conical half carrier

The 71 planar area-mismatch roots share exactly two current source owners:
5918188 (45 placements) and 5982769 (26). Each owner selects native carrier
93, exactly 6 faces: two annular planes (263 and 264) joined by four
half-cones (265–268). Native face tags 73,76,79,84,87,90; all six
render-style IDs are -1, regions empty. The 12 reciprocal edge witnesses
agree in model coordinates within about 6.12e-16 ft (raw source loop gaps
max about 1.10e-15 ft).

The lower plane's two genuine concentric radii are .0813648293963 and
.0820209973753 ft, but its stored inner ring has 24 stations at 15° and
outer ring only 10 at 36°; the polygonal outer chord runs inside the inner
ring and creates 20 crossings. The other annular end uses 24 vs 8 stations,
with 16 raw polygon crossings. This is not a malformed analytic shell;
converter tessellations of adjacent cone surfaces need a common station
partition, and retrying earcut or widening a join tolerance cannot prove
it. Existing source face decoder reproduces the area mismatch on face264
(tag76), even though the other annular plane's ordinary refined path succeeds.

Independent Python witness and isolated Rust helper:
- Check exact 6 faces, 12 raw reciprocal edges, distinct exact owner/field
  pointers, all raw samples on their reciprocal native surfaces, 2 planar
  concentric rings at each axial level, two distinct semicircles per ring,
  one complete monotonic 2π sweep, and four orthonormal cone half charts.
- Prove each conical half has 2 constant-v semicircular boundaries shared
  with the annular planes and 2 constant-u source seam edges with the same
  radial companion half; analytic cone axis, slope, radius at each plane,
  and radial role agree. No region or extra source face accepted.
- Use the union of all observed angular rays on both planes, merging only
  evaluations of the same analytic ray to 1e-12 rad (machine-level residual,
  not positional/physical tolerance). Every authored sample in every
  reciprocal face is checked again. No nonzero authored edge station is
  dropped.
- Refine 32 distinct native angular rays to 48 common source stations at
  conservative analytic angular sagitta <=.0005 ft. Triangulate 2 matched
  rings per plane and four native half-cone strips. Every triangle is
  nonzero, positive against its exact source face's oriented analytic normal;
  indexed source edges pair in opposite direction twice. The returned
  per-face meshes retain face tags, orientation, native render style -1;
  they do **not** claim an IFC BRep or closed-volume semantic.

Measured per owner: 384 source triangles (96 each plane, 48 each cone
half), 48 common rays, chord bound .0004493196 ft (~.137 mm), all native
samples within 1.14e-15 ft of candidate stations. Internal approximate
shell-volume diagnostic is .3423% below analytic shell volume due to angular
chord approximation; **no volume quantity** is inferred. All other selected
source faces on each of the 71 box roots return successful ordinary
source tessellation in the pinned probe. This qualifies source-review
candidates, not whole-body IFC accuracy.

Rust root validator rechecks the current root's SHA, native schema SHA,
strict current owner raw bytes and identity, and exact ordered selected
placement digest (owner, raw body SHA, carrier index, binary64 transform
digest). All rigid matrices and Geometry paths, hidden and filtered
exclusions, and the single target occurrence must match the embedded compact
review pins. Actual M22-v2 root probe: 71 eligible roots pass, 15 held and
16 saved negatives refuse, two cached local carrier meshes (27,264 placed
replacement-carrier triangles). The exact native carrier decoder ran two
positives, 12 disconnected source carrier negatives, 16 saved root
negatives, and 10 source pin/wrong source/wrong carrier/raw byte/damaged
record mutations, all as expected. Independent Python mutation suite: 12
positive/negative tests passed.

## Remaining 15 boxes: source gaps, withhold

Six current source owners and 12 carriers carry two refused plane faces
each: 24 true disconnected UV boundaries. One end of every affected plane's
three-edge semicircular loop has a true .200000003 mm model-coordinate gap,
not a parameter seam; reciprocal source sample disagreement is itself
~.2 mm. Exhaustive native edge endpoint search across each exact six-face
carrier found **zero source bridge edges**. Do not widen global tolerances,
insert a missing segment, or infer solid closure: these 15 stay refused.

## Next integration (explicit research only)

This code is standalone; `m23_valve_shell.rs` is not wired into the normal
exporter. The isolated root and carrier proof functions are ready for a
future exact-source review lane, subject to independent actual IFC writer
and kernel validation. Use the exact full public RVT hash, require all
approved root IDs or an auditable explicit subset, current native records,
and the complete ordered selection SHA. Only replace the one proved
six-face carrier per eligible root (source owner/carrier93), evaluate
the original rigid native placement and source style/material ownership
through the actual existing writer, and preserve the other eight carrier
meshes for each root **byte/semantic-exact**. Use the existing saved-graphics
style inheritance (style -1 is not a standalone material assignment).
A scoped geometry override is safer than a global earcut/trim tolerance
change. The source curve/chord proof does not authorize a production
fallback route. Verify output per-face orientation, direct or mapped
identity, untouched entities/quantities/sidecars, and actual downstream
IFC kernel topology. No production promotion until independent matched
source/reference and real viewer acceptance. Vendor Tag correspondence
unqualified; do not compare cross-export geometry by Tag alone.

## Reproduction

All scripts in this package accept exact public data and keep local raw
native geometry arrays out of GitHub. The standalone Rust candidates link
against an already-built matching unstable-research rlib (no cargo build
required). We used Rust 1.101.0, M22-v2 feature CLI SHA
`eb87e57a50017230d82673891c7488558f286073dbaf18fa8ceec03211b4393c`,
feature rlib SHA
`a34f0469b4fe522d41b49b52354d547872dcc906d5edc8fc6e6f8778c997055f`.
The matching serde_json dependency was libserde_json-aa44fad0044512e7.rlib.
The source probe's raw JSONL was identical to that from retained M20-v1
feature rlib SHA
`c1d8e78115972f2f64a00dc5ff564a210917345957a1a2d699992a6295d299e2`.

Example from the research file directory; substitute the actual source
and matched compiled library paths:

```sh
python build_m23_valve_scope.py /path/to/exact-M21-HVAC-output /tmp/scope.json
./build_m23_valve_probe.sh RESEARCH_DIR CI_TARGET FEATURE_RLIB RUSTC   probe_m23_valve_source.rs /tmp/valve-source SERDE_JSON_RLIB
/tmp/valve-source /path/to/pinned-HVAC.rvt /tmp/scope.json > /tmp/native.jsonl
python audit_m23_valve_source.py /tmp/native.jsonl /tmp/scope.json /tmp/source-results.json
M23_VALVE_WITNESS=/tmp/native.jsonl python -m unittest -q test_audit_m23_valve_source.py
python build_m23_valve_owner_pins.py /tmp/native.jsonl /tmp/scope.json /tmp/pins.json
cmp /tmp/pins.json RESEARCH_DIR/M23-VALVE-OWNER-PINS-COMPACT.json
./build_m23_valve_probe.sh RESEARCH_DIR CI_TARGET FEATURE_RLIB RUSTC   probe_m23_valve_shell.rs /tmp/valve-shell SERDE_JSON_RLIB
/tmp/valve-shell /path/to/pinned-HVAC.rvt > /tmp/shell-results.jsonl
./build_m23_valve_probe.sh RESEARCH_DIR CI_TARGET FEATURE_RLIB RUSTC   probe_m23_valve_root.rs /tmp/valve-root SERDE_JSON_RLIB
/tmp/valve-root /path/to/pinned-HVAC.rvt > /tmp/root-results.jsonl
```

Only publish the source scripts, exact compact hashes/IDs, documentation,
and sanitized aggregate. Never publish raw native JSONL, raw RVT/IFC,
sidecars, mesh coordinate arrays, generated binaries, or local logs.
