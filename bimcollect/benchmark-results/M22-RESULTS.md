# M22: native opening, classification and reliability checkpoint

M22 fixes two independently observed source problems uncovered in the
new public Revit 2026 Villa Savoye holdout, adds narrowly qualified
standard quantities and metadata, hardens compound-file parsing, and
expands the realistic MEP validation corpus. It does not establish general
production readiness or admit any previously unqualified exact file.

Integrated final feature-capable CLI SHA256:
`eb87e57a50017230d82673891c7488558f286073dbaf18fa8ceec03211b4393c`.
Every actual ordinary qualification below uses the standard conversion
flags and no experimental selected-geometry option. The first candidate
had two caught side effects (host quantity eligibility and lost native
flight constraint); neither was published. Final v2 passes the exact
combined gate without ignoring those losses.

## Destructive opening cut (Revit 2026)

The same-save native reference proves a 2.89 × 3.10 m opening in a
2.963 × 0.20 × 3.25 m gross wall. The old exporter incorrectly used the
2.99 × 3.296736 m family record bounding box instead, erasing the entire
host during geometry-kernel subtraction. The source witness identifies
the exact instance-owned host, master and drawn same-family alias,
rigid source placement and unique closed four-line native cut loop.
The correction does not widen old trim thresholds: it is allowed only
for an independently source-proven, axis-aligned simple native host
covered by an unrefined destructive old cutter, with new cut exactly
within that host.

Actual v2 IFC: 0→28 wall triangles (reference 28), opening bounds
max 5.33e-15 m reference deviation, net wall volume
0.134149999999975 m³ versus 0.134149999999950 m³ in the native reference.
All 39 other wall meshes exact. The prior three standardized wall
quantities (Length, Width, NetVolume) remain exactly unchanged.
Five potentially newly eligible wall quantities stay withheld because
three were demonstrated to disagree with reference semantics after the
geometry repair. A nonserialized map of the old cutter evidence is used
only for prior saved-wall quantity eligibility; actual opening geometry
always uses the corrected native cutter. No arbitrary new Area or Volume
claim follows from correcting the mesh.

See [actual combined wall audit](M22-WALL-CUT-ACTUAL-PUBLIC-RESULTS.json),
[source witness](M22-WALL-CUT-SOURCE-PUBLIC-RESULTS.json) and
[reproduction](../M22-WALL-CUT.md).

## Native IFC class overrides

The exact 2026 current Floor/StructuralFoundation own source built-in
`-1019014` values authorize **four IfcRampFlight** changes and **six
IfcSlab.LANDING** predefined changes. Four ordinary foundation negatives
stay unchanged. Three corrected type groups match native reference GUIDs
and memberships. The type split retains the unaffected regular slab
group, and four ramp instances retain their independently verified native
Height Offset From Level (0, 1.65, 0, 1.65 m); class-specific standard IFC
property sets correctly use the new class, not invalid slab sets.

The integrated audit verifies all 301 occurrence GUIDs, exact intrinsic
occurrence/type properties, 290 unaffected or class-only readable oriented
world-space mesh triangle multisets and eight unreadable on both sides.
Unrelated occurrence quantities exact. With only independently proved
class/type and opening-cut deltas normalized, **17,402** unrelated full
forward IFC graph fingerprints match. Wall and other nontarget takeoff
rows, recovered and supplemental rows, and material table content exact;
eight color report internal entity-index shifts (-4) are explicitly
accounted, all 271 GUID/class/Tag joins pass. Do not promote ramp NetVolume
on a matched numeric integral alone: raw scene source closure remains
partially unqualified, and full closed source topology is not proved.

See [actual class audit](M22-VILLA-RAMP-PUBLIC-RESULTS.json),
[raw own overrides](M22-RAMP-NATIVE-OWNER-PUBLIC-RESULTS.json),
[native intrinsic properties](M22-RAMP-NATIVE-PROPERTY-PUBLIC-RESULTS.json),
and [prewriter quantity research](M22-RAMP-PREWRITER-VOLUME-REVIEW-PUBLIC-RESULTS.json).

## 2027 opening quantity recovery

Two pinned native same-save Revit 2027 pairs prove **22 new standard
Window Perimeters** (12 house, 10 office), max absolute source/reference
error 2.665e-15 m. Current drawn-symbol native four-line rectangular cutter,
nominal owners, occurrence identity and same-release gate required.
All 12,458 existing IFC forward graph fingerprints, 181 prior quantity
sets and 76 recovery rows exact; seven doors and 22 Areas remain
withheld. Diagnostics/colors exact and both recovery-off outputs all eight
artifact hashes exact; all 16 v1/v2 positive/off hashes exact. Perimeter
is non-core-profile, so this is not a rise in core percentage.
The independent half-body surface Area hypothesis does not hold for
2027 doors or all 28 2026 Villa openings and is not promoted.

See [window audit](M22-WINDOW-PERIMETER-PUBLIC-RESULTS.json) and
[Area hypothesis and negatives](M22-OPENING-AREA-HYPOTHESIS-PUBLIC-RESULTS.json).

## Parser and old metadata reliability

19/19 actual upstream-derived controls passed both integrated binaries.
Two older model saves (2019/2022) emit 25+25 explicit false Area
IsExternal properties in bounded legacy exporter-convention scope.
116/116 cross-save native internal identities each, exact prior graphs
and diagnostic/takeoff/color permitted deltas; 2024 remains unchanged.
The evidence is not a same-save authoring truth proof of arbitrary
legacy area classification. Two structural beams fixtures 2023 and 2024
each get 14 exact saved-mesh refusal diagnostics, preserving geometry
and quantities; these **are not 28 newly boxed bodies**.

Strong DIFAT compound-file repair accepts only a complete current
FAT/DIFAT ownership census with correct self-markers and an exactly
recoverable terminal tail. Actual padded source with all 14 native
source streams identical to clean source: clean and recoverable files
reproduce all four baseline artifacts exactly; all 12 unsafe corrupted
variants refuse before outputs. Source bytes unchanged. All 28 emitted
positive artifact hashes and all 19 exit codes match v1/v2.

See [final parser/property audit](M22-UPSTREAM-V2-PUBLIC-RESULTS.json),
[upstream verification](../M22-UPSTREAM-VERIFY.md), and
[prior candidate](M22-UPSTREAM-PUBLIC-RESULTS.json).

## Broad regressions and realistic MEP

Actual final feature v2 ordinary conversion accepted 12/12 pinned
2019–2027 models: 46/48 artifacts byte-identical to M21, only 12 verified
perimeters in the 2027 house IFC and takeoff changed. Both explicit
2022/2027 recovery-off controls 8/8 exact. All five invalid review
invocations refuse before output. V1→v2 ordinary 48/48 and recovery-off
8/8 artifact hashes exact, no unrelated effects.

The new Nordic public HVAC model successfully converted with the M21
normal binary: 7,211 native exported elements with geometry,
128/128 candidate-only sampled kernel bodies readable, 91 box
approximations (86 valves, four coverings, one terminal). Profile fields
reported 7,172/8,733 (82.13% observation); all 7,245 reported typed
values agree with the actual emitted IFC, **not** reference accuracy.
11,925 ports and 5,925 links internally valid; MagiCAD reference has
no typed Qto or port truth. Zero exact candidate/vendor GlobalId
intersection despite complete numeric Tag overlap; Tag alone is
not an identity proof. Further source-owner and independently derived
native GUID corroboration is an active M23 research task.

See [broad regression](M22-DEFAULT-REGRESSION-PUBLIC-RESULTS.json),
[v1/v2 parity](M22-V1-V2-DEFAULT-PARITY-PUBLIC-RESULTS.json),
and [MEP baseline](M22-NORDIC-HVAC-BASELINE-PUBLIC-RESULTS.json).

## Status

436 Rust library tests, 810 Python tests (808 passed, 2 skipped)
completed with no failures. All feature integration test targets also
compile successfully (a test-only SHA-256 formatting compatibility fix
was required; no converter behavior change). Normal Linux non-feature binary SHA256 `a27d79f07d6d8d321d69f162ed0ba9916ed0a82ab206e5ca27c7ebb7537a8834` passed **24/24 actual positive cases, 96/96 exact artifact hashes**, including all 12 core models, Villa, 2027 office, recovery-off controls, Area/beam and clean/repairable DIFAT. All 12 unsafe DIFAT corruption variants and valid research-only 2024 review requests refused before artifact output. [Normal binary parity](M22-PRODUCTION-PARITY-PUBLIC-RESULTS.json).
The wrapper's exact-source admission rule still refuses the Villa
candidate (no self-consistency error, eight exact-zero triangle warnings,
remaining unsupported geometry and quantities, source not qualified).
M21 private test-workflow handoff stays applicable, incumbent remains
default. M23 ongoing native valve source repair and safe optional identity
alias research. General production readiness requires representative
same-save private source/reference validation, real BIMCollect viewer,
test worker container/launcher and target infrastructure acceptance.
