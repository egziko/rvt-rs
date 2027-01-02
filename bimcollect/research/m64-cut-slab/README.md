# M64 cut slab: exact artifact discrepancy screen

This initially was an evidence-only screen; the measured source-bound opt-in
quarantine now withholds exactly one false NetVolume, without reference
promotion or production admission. The public 2026 house from the previously qualified-for-testing Hemanth corpus
is pinned to the source SHA-256
`401eb1c3445f1bbbded0fc305a5751058f688df8d6407507808ff47461fcbfae`.
The existing four recovery-on actual M55 artifacts are byte-identical to
their recorded M63 actual counterparts. The pinned IFC SHA-256 is
`d1721d3041aefd490479bab0c09534f927a0d2b1597f510255aa3c0d835e858c`.

The same saved revision is **not** independently corroborated by the authored
reference IFC, so this screen never reads it. Independent direct serialized
triangle analysis and IfcOpenShell 0.9.0.post1 kernel analysis of the exact
candidate IFC agree on both slabs. Units are metres, square metres and cubic
metres. Both have one direct triangulated Body and no opening relation. Every
triangle is nondegenerate and every exact coordinate edge is paired once in
opposite orientation; there are exactly two planar levels and equal opposing
cap areas. Signed physical volume agrees with cap area × depth.

| Slab | Unique vertices / triangles | Cap area m² | Depth m | Physical volume m³ | Stored NetVolume m³ |
|---|---:|---:|---:|---:|---:|
| Uncut control | 8 / 12 | 96 | 0.3048 | 29.2608 | 29.2608 |
| Cut candidate | 16 / 32 | 89.42 | 0.3048 | 27.255216 | 29.2608 |

The discrepancy is 2.005584 m³, about 7.36% relative to the represented
physical volume. Both old gross area and volume equal their outer envelope
(96 m², 29.2608 m³). This is **not** a reason to suppress gross quantities;
the void is an interior cut and gross semantics differ from net. Only a
narrow NetVolume suppression might be justified after complete current
native owner, authoring/layer, and exact graphics closure proof. No replacement
value or coverage promotion is justified by this artifact screen alone.

Reproduction: run `audit_serialized.py` on the pinned existing generated IFC;
`prior-serialized.json` is the aggregate result. The same-save reference
requirement is unmodified.

## Native source proof (actual selected public input)

The current native graph reader emitted 14/14 complete records for the two
slabs and five linked owners; no unsupported, missing, historical, outside-
route or unread partitions. The cut slab's only adjustment step is one
explicit true project Boolean cut with a valid original six-face snapshot.
The linked current opening reciprocally identifies the host and its own
sketch, with the same phase. Independently authored four-line floor outline
and four-line cut outline, exact curve/element maps, single 1-foot layer,
and the opening's own 12-line C103 graphics establish a 6.58 m² interior
void through the entire 0.3048 m layer. The raw cut slab graphics contain
10 active faces, 24 active edges, 12 closed loops, two explicitly dormant
empty cap faces and eight dormant edges. Every active edge has two matching
plane endpoint evaluations, maximum discrepancy 8.882e-16 feet; all side
and cap loops agree with the separate authored profiles. All 16 measured
source vertices have a unique serialized and actual kernel coordinate
counterpart within 3.078e-14 metres (world placement included). The uncut
sister is a source-positive exact negative control.

`audit_native.py` checks this proof without the cross-revision reference.
`test_native.py` refuses 41/41 independently mutated actual graph cases.
The independent `raw_body_pins.py` uses olefile 0.47 and exact input and
schema digests. It walks the pinned physical partition without name/ID
search, validating 2,815 gzip members with exact CRC/ISIZE, 2,763
continuation groups, 634 content sections, declared object/body counts,
checkbacks and repeated record lengths, then hashes ten unique unkeyed
current raw record bodies. `digest_pins.py` hashes the byte-exact serde_json
canonical graph tuples; do not parse/reformat floating point JSON before
hashing. The runtime binds both sets of pins plus the exact schema and
current complete selected-record census, not a full-RVT runtime SHA.
All evidence scripts are offline research checks, use ordinary Python
assertions, and must not be run with `-O`. They are not production validators.
No graph values, source geometry bytes, document revision identifiers or
private fixtures are distributed. The public owner/record pins and script
are reproducible from the published corpus and pinned input.

The implemented runtime lane is deliberately pinned to this exact measured
owner, current record body and canonical graph hashes, not a general
Revit 2026 cut-slab rule. It compares actual decoded source geometry with
the existing exact model mesh, checks the unique provisional rectangle
quantity set, direct placement, one-layer type, unique owner GUID, and
absence of other host/assembly/body carriers or newly recovered fields.
Only one false `NetVolume` can be withheld under `--recover-quantities`;
the existing standard gross quantities remain, and no new standard net
value or geometry is asserted. Explicitly selected model phase, missing
base quantities, nonstandard review path or changed source/shape refuse.
The existing production gate unconditionally refuses the marker. Default
conversion remains unchanged and there is no production change.

## Explicit dormant-face accounting

The first exact compiled candidate safely refused (all four artifacts
identical to M63). The existing drawing decoder reports the two pinned
null-boundary ghost caps as `unbounded_faces=2`, `empty_trim_faces=0`, not as
recognized empty trims. Independent actual source history and reciprocal edge
proof already accounted both dormant caps; all ten physical active primitive
tags and complete 48 ordered mesh vertices / 32 triangles exactly match the
prewriter model. This does not establish a missing physical surface.

The follow-up adds a separate measured-source-only ghost census after the
exact ten current raw+semantic pins: exactly the two historic ghost tags,
required flags/null loops/null fills, eight dormant edge tags with null
prev/next and one active/one ghost face, and exactly 24 live edges with only
active faces. The generic empty-face classifier and geometry decoder are
unchanged. The actual selected source passes this separately re-linked Rust
helper, and 21/21 direct graph mutations refuse. This narrowly accounts the
otherwise unrecognized two decoder counters; any other diagnostic or mesh
mismatch refuses. The first safe-refusal build is retained for audit.

## Actual CLI verification

The revised normal candidate SHA-256 `7616a57f16dd2b2f6b777fa48ca9b1420cc60441e5827e248637b73439f67ce9` removes exactly one stored typed `NetVolume` (29.2608 m³) under recovery-on, with the existing suppression marker. Existing takeoff report logic exposes a source-consistent **review-required** closed-mesh 27.255216 m³ alternative; this is explicitly not standard Qto and does not count toward positive coverage. The whole remaining STEP graph is exact (5,686 entities, 199 unchanged quantity leaves), both slab geometry/kernel audits and colors/diagnostics exact. The pinned fixed production-command path independently preserves 6,646 remaining IFC entities and the same other 199 quantity leaves; its local gate reports zero errors/warnings (90 occurrences) and explicit suppression refusal. Actual shadow converter/gate/wrapper exits 0/2/2 respectively; source intact, no output/staging.

56 candidate actual cases, 55 unaffected with 220 exact artifact hashes, four target deterministic repeat hashes and one rerun exact M63 target baseline. Four historical invalid/phase/stream refusal controls and explicit same-phase/no-base conflict controls preserve prior behavior. No general production claim.

### Performance screen

Quiet fixed-worker-flags AB/BA on the exact public cut slab (one warmup pair
excluded, four measured pairs): wall median 6.622→6.939 s (+4.78%), CPU
+5.03%, RSS +0.03%; actual final takeoff stage 13.04→25.72 ms (+12.68 ms).
This is narrow, proof-bearing extra work, not a speed improvement. The
individual wall pairs visibly scatter; no general regression/speed claim.
The first two measured Villa 2026 non-target pairs showed borderline +5.02%
wall/+5.67% CPU, with no target native graph read. An independent repeat
with four measured pairs after warmup gave wall −2.09%, CPU −0.19%, RSS
−0.12%, takeoff 13.38→11.39 ms. There was no repeated >5% median unrelated
regression; the Nordic office control also passed exact artifact parity.
No speed claim is made from the noisy control results. All timing artifacts
were exact outside the intentional source-bound target suppression.

### Reproduction inputs and commands

- Public source: `rvt-holdout-2026.rvt`, exact SHA above, from the
  [immutable public Hemanth validation corpus](https://github.com/hemanth1986/rvt-holdout-models/blob/b9499a43a9b7d20bdad6111babedc4affe47b095/README.md)
  (authored modelling CC BY 4.0; no redistribution of loaded vendor library
  families or the original model). The 28 public historical source pins and
  expected artifact hashes are in `NORMAL-REGRESSION.json`; no source model
  bytes are stored here. Use the existing M63 normal baseline and
  `bimcollect/research/m63-wall-opening-suppression/NORMAL-REGRESSION.json`.
- Build via locked offline CI profile (`cargo build --locked --offline
  --profile ci --bin rvt-ifc -j4`) and separate `--features unstable-research`
  build for native graph probe linkage. Unit suite command `cargo test --locked
  --offline --profile ci --lib --bin rvt-ifc -j4`. Rust 1.101.0; pinned
  Cargo.lock SHA in `RUST-VALIDATION.json`.
- Use `selected_graph_probe.rs` with the feature-capable library and exact
  public RVT: owner IDs `1240485 1240492` → `floors.local.jsonl` and stderr
  `floors.local.summary.json`; linked IDs `441449 1240484 1240491 1240518
  1240523` → `linked.local.jsonl` and stderr `linked.local.summary.json`.
  Keep actual graph JSON local. `audit_native.py --source SOURCE --ifc IFC
  --graphs GRAPH_DIR`, `test_native.py` same flags; `digest_pins.py GRAPH_DIR`;
  `raw_body_pins.py SOURCE` with olefile 0.47. `ghost_replay.rs` links the
  exact source helper against the feature-capable rvt library and takes the
  pinned source file as argument. `diagnose_native.rs` is the first safe
  refusal diagnostic replay on the exact M63 feature library.
- The real fixed worker and direct gate runs use the pre-existing M63 gate/
  quality implementation and IfcOpenShell 0.9.0.post1. No patched dependency
  or new worker package. `worker.py` takes repo, baseline/candidate binaries,
  pinned model, output directory. `audit_delta.py OLD NEW` for independent
  actual target or worker graph delta. `regress.py` verifies exact pinned
  prior outputs and reruns target old + candidate all 56 cases;
  `feature_parity.py`, `overhead.py`, `repeat_timing.py` take pinned fixtures
  and binary paths explicitly. Output only aggregate evidence; retain raw
  files and intermediate logs locally. Do not run these assertion-based
  research scripts under Python `-O`.

Normal Rust unit suite passed 510 library +15 CLI tests (525 total), including three new pin/Qto controls. The exact `unstable-research` feature binary SHA-256 `32155e63b99eec0725585f1c51657697562d7cdc0d79e409dec53550bd0b2fa5` passed 13 actual ordinary/recovery and fixed-worker-flag cases (52 exact normal/feature artifact checks).
