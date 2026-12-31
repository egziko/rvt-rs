# M22 upstream review and isolated backport candidates

Reviewed 2026-12-31 UTC through GitHub connector. Upstream main's latest
returned commit is [1778255e](https://github.com/DrunkOnJava/rvt-rs/commit/1778255ea91bceffb3405e862195b1f26b11435e)
(2026-12-28 17:01 UTC), the exact upstream pin already compared in fork M6.
This is not a recommendation to merge upstream as a whole. M6 found 188
new differing wall lengths (trimmed Axis compared with Revit's exported
location Length), three previously valid lengths lost with that upstream,
and other geometry/representation changes. M13 separately measured
upstream #2622: seven doors and four waste-terminal occurrences got much
better visual approximations, but failed the strict surface and closure
gates; one unrelated existing space NetVolume disappeared. Never lift the
0.12 mm bound globally or admit disconnected/self-intersecting shapes from
that isolated lab.

## Three proposed narrow patches

These files were created separately from M21's local candidate, which
has **not** been modified. All pass a zero-fuzz patch dry run against that
checkout. Check the source hashes in
`M22-UPSTREAM-PATCH-MANIFEST.json` before applying. Individual patches
are for independent builds and A/B qualification. The combined patch
merges the two shared test registry edits so it can apply to the unchanged
M21 base; do not apply both combined and individual patches.

| Patch | Upstream reference | Intended change, not current-fork proven output |
|---|---|---|
| `difat-m22.patch` | [#2582, 6d898bc3](https://github.com/DrunkOnJava/rvt-rs/commit/6d898bc33974d270dd5eec5da152c0d3371b6721) | Accept a complete CFB whose final DIFAT pointer points after EOF rather than having an end mark, **only** with a plausible exact allocation-sector census. |
| `area-m22.patch` | [#2598, e5f6b720](https://github.com/DrunkOnJava/rvt-rs/commit/e5f6b7207eea124111789120dbab0a89464fc584) | Include older Area records in existing named-parameter and calculated IsExternal attachment chains. No geometry/Qto logic changes. |
| `beam-m22.patch` | [#2600, c10a631b](https://github.com/DrunkOnJava/rvt-rs/commit/c10a631b26e9335817609e005e808a51d4e6bc66) | Expose the reason that an existing along-axis beam was not drawn from saved graphics; no new geometry admission. |

**DIFAT safety.** The new helper preserves the upstream header arithmetic
and tail-only repair and adds exact CFB signature / sector alignment
conditions; bounds FAT/DIFAT declared counts; checks every actual used FAT
reference and every traversed DIFAT sector is in range, unique and
disjoint. It never repairs a genuine live next-sector pointer, complete
end mark, truncated or malformed count, or duplicate/overlapping sector.
Only the final unused sector slots and next marker may be rewritten.
The entry point modifies the owned memory buffer, not the user's source
file; normal open-size limits are still checked first. Neither this
helper nor the tests certify arbitrary malformed CFB recovery. Original
upstream integration tests generate a real CFB with a 16 MiB padding
stream and compare every stream before/after in the actual RVT reader.
A separated lightweight local rustc helper test ran four tests successfully:
raw synthetic 512/4096 sector exact tail/negative tests; and a real generated
16 MiB CFB with two streams, direct cfb open refused the malformed bytes,
strict repair produced byte-identical clean CFB and both streams exactly.
No final fork build or actual CLI conversion was run for this candidate.
The direct standalone harness is local `difat-real-cfb.rs`; its CFB
synthetic unit test can be retained if wanted, although the candidate
already contains the real RVT integration tests. Test the actual CLI
on clean vs intentionally corrupted copy with all four output artifacts
exact; retain exit-3 truncated-stream behavior and never use
`--allow-partial` for this result. Include valid/invalid header variants
and malicious cycle/sector-alias cases in fuzz corpus.

**Area semantics and evidence boundary.** Upstream adds 25 values to
the 2019 and 2022 saves of Autodesk's rac_advanced; the 2024 same-project
save has all 116 spaces (91 rooms + 25 areas) equal, all false. The
separate IFC2X3 exported by Revit 2021 confirms the same 116 internal
space GUIDs. It is not a same-save oracle for 2019 or 2022. The source
patch follows the existing exporter-convention fallback in
`calculated_is_external` (named native parameter and type Function take
precedence, then established exporter convention for classes without one),
**not** a new independently authored default or positive proof of
arbitrary old area semantics. Source readers may project other named
standard parameters; promotion therefore requires the independent complete
graph gate allowing only the measured added property. Pinned public RVTs
already listed in `research/autodesk-sample-projects.tsv`: 2019
`3f6ec9f4650766b84c99c8d36db54b79d35ee3e570016a64461b2859cceff7f8`
(15,622,144 bytes); 2022
`430176be888c85e1af36e4477cde23b73dc83f70ea48315a52e3ab93083fefe6`
(16,330,752 bytes); 2024
`ff791052979d8f0acd51c35da1f9976f3357c10495b96fa322dca7555dfe5afc`
(17,039,360 bytes). Reference IFC2X3 is already pinned by
`research/rac-advanced-export.tsv`, SHA
`9440a72eb2d27e3ba9edeafdcdfb71945e6baec56d5b09211bcde743de7fe0a5`
(42,831,859 bytes), attribution / publisher caveat recorded there:
fetch for validation, **never publish/cache reference IFC**. The local
Rust test uses exact input SHA/year and refuses missing file once explicit
fixture directory is selected. No default old Area geometry or quantities
are changed; do not widen room quantity gates to meet a reported coverage KPI.

**Beam semantics.** Upstream #2600's diagnostics distinguish an already
drawn body with equivalent extents from an unqualified mesh, and reports
partial, absent, duplicate and comparison refusals. This fork's
`mesh_beam_ends::read` predates upstream's extra
`NO_MORE_THAN_WHOLE` condition, so the candidate intentionally does
**not** introduce that condition. The original body and Qto decision
branches remain exact (former None now yields Same, Kept or None; all
still take the same existing `beam_mesh_quantities` branch, and only
Other/Ends change shape as before). No new early no-location skip is taken,
so even a model with no location preserves the original body/Qto path.
Source partial collection and reason-only pset addition are scoped to
existing axis beam/members. Upstream reported 14 open refusals on
`rst_basic` 2023/2024, zero body or quantities across 129 exports,
and 14 braces' mesh runs past the native cut. The result is not a proof a
beam's kept axis body is physically exact, especially where the mesh fills
the width/length box but has curved sides, or where the existing cut box
is not compared. These must remain visible for production gate.
Use existing public `rstbasicsampleproject.rvt` 2023 SHA
`091ba54f47a2a84b45f925715ef4f4e3f910a16345b7d370150388cdd23c5391`
(6,344,704 bytes), 2024 SHA
`aab838f861e0473be1cbb00e3ec57a20bc53fc16e1cec4c5d049bb401fcc616e`
(6,602,752 bytes). The measured upstream count is a candidate expected
count, not lower/higher target to force on this fork. Verify clean matched
comparison lacks refusal and duplicate/no graphics gets an explicit
refusal; if count differs inspect exact source graph and never change
geometry to improve refusal count. Existing M21 review selected sinks and
previous quantities must preserve all four artifacts except permitted new
beam refusal pset/diagnostic changes on affected inputs.

## Independent property-only A/B acceptance

Copy `audit_m22_property_recovery.py` and its test into bimcollect/.
The independent IfcOpenShell gate has 9 passing synthetic tests. It
requires exact pinned RVT, IFC4 schema, unchanged property owners and
sets, only expected new property leaf types and values, exclusive inverse
ownership, **entire forward graph multiset equality** after stripping
only the new allowable leaves, exact takeoff/colors SHA-256. Area test
uses 2019/2022 expected +25 and 2024 expected zero, 116 correct false
Boolean values and complete cross-save Revit IFC reference GUID match.
Beam test takes explicit expected count (start from upstream's reported
14; independently investigate any delta). It refuses area true/wrong type,
shared property leaf, wrong beam BodySource, wrong refusal reason, or
unrelated product graph mutation. Diagnostics should separately match the
allowed parameter count, refusal-category count and source time
changes; do not merely accept a differing file because the IFC digest
changed.

    SOURCE_DATE_EPOCH=946684800 rvt-ifc "$RVT" -o "$OUT/model.ifc" \
      --mode geometry --revit-property-sets --diagnostics "$OUT/diagnostics.json" \
      --takeoff-report "$OUT/takeoff.json" --recover-quantities \
      --color-report "$OUT/colors.json" --element-provenance --export-decisions

Run the same exact CLI against M21 and the candidate with all other
arguments held constant. Then:

    python bimcollect/audit_m22_property_recovery.py area19 "$RVT" "$BASE_OUT" "$CAND_OUT" \
      --cross-save-reference "$REFERENCE"
    python bimcollect/audit_m22_property_recovery.py area22 "$RVT" "$BASE_OUT" "$CAND_OUT" \
      --cross-save-reference "$REFERENCE"
    python bimcollect/audit_m22_property_recovery.py area24 "$RVT" "$BASE_OUT" "$CAND_OUT" \
      --cross-save-reference "$REFERENCE"
    python bimcollect/audit_m22_property_recovery.py beam23 "$RVT" "$BASE_OUT" "$CAND_OUT" \
      --expected-count 14

Exact outputs and native reports should also preserve all 12 M21 base
tests and existing 2022 opt-in perimeter lane; separately rerun the 15
selected native review bodies and strict kernel gates if the beam attach
path changes. Do not emit raw model contents in public aggregate. All
candidate edits are local only, no GitHub push and no production changes.

## Next risks to investigate after these small patches

- [#2573, a0521c63](https://github.com/DrunkOnJava/rvt-rs/commit/a0521c63aac9cec94ad5b4eebe57f95b52c05979):
  local `recount_exported` updates exported and parameter counts but not
  source_coverage fractions, and total_entities counts LeftOut.
  Evaluate as an isolated diagnostics-only correction with exact IFC
  graph and unchanged body/source coverage census; the M21 production
  gate now independently checks occurrence/body counts.
- [#2599, b5177ff9](https://github.com/DrunkOnJava/rvt-rs/commit/b5177ff96f2182753c7f7d2319ab329660bc3ef3):
  old hosted door/window axes. Actual old branch lacks the call.
  31 axes verified across 16 Revit 2019/20/23 exports; old 2015–2022
  curtain-host placement rule differs from 2023, two roof skylights
  refused. 2022 held out from same-year oracle. Add exact release and
  source-owned current transform/hand/facing flip/host-wall tests and
  verify all existing quantities/placements and native review scope.
  No broad geometry change under unchanged default yet.
- [#2574, 6fa0e34e](https://github.com/DrunkOnJava/rvt-rs/commit/6fa0e34ead65d763a7ace8a79a0e10ff1ca3b0cc):
  older room Height/NetVolume. Broader 2015–2023 scopes not landed in
  this fork; previous strict M6/M13 independent volume tests found
  explicit reference GrossVolume scale defects and multi-shell geometry
  without strict source proof. Keep narrow raw Height/prism/volume
  evidence; not upstream's blanket release widening.
- [#2610, 2f6009ed9](https://github.com/DrunkOnJava/rvt-rs/commit/2f6009ed99988933f10e3229d7ba27456047a756):
  source native wall/column/beam levels and offsets (parameter-only
  first; typed feet conversion to m). Be careful not to confuse
  stored references with actual placement; use geometry and model context.
- [#2581](https://github.com/DrunkOnJava/rvt-rs/issues/2581):
  open true production placement risk, user-reported 2020 MEP/furniture
  ~1 km high/low or plan origin, some unresolvable levels. Need
  paired approved project-elevation/georeference models and placement
  sanity/relative-body evidence, not heuristic origin relocation.
- [#1839](https://github.com/DrunkOnJava/rvt-rs/issues/1839):
  open beam/column joins, 419/694 beams reported longer, false clashes.
  #2600 is diagnostics, not a cutback repair; test true native stored
  ends or closed mesh vs IFC and prevent incorrect clash geometry.
- [#2602](https://github.com/DrunkOnJava/rvt-rs/issues/2602):
  scheduled upstream audit/fuzz job failed `cargo deny check advisories`;
  not evidence of a specific unverified vulnerability. Run the exact
  fork lockfile advisory audit/fuzz checks and triage, rather than
  blindly changing dependency versions.
- [#2611, 8a591801](https://github.com/DrunkOnJava/rvt-rs/commit/8a591801df75bca6e9147576d158820cbbee3086):
  terrain/site export adds placement InSite + new entity type and changes
  counted output semantics. Significant integration impact: not a
  low-risk patch. Validate localized site models and update worker gate
  counters/LODs before considering admission.

The newest upstream issue list also has open #2110 (2027 stair/flight
UserDefined type differs), #421 (older marker envelopes), #2618 (2015–2017
native graph null modifier-4 pointer), #2559 (legacy multistory sketched
stair topology) and #1798 (remaining mullion surface omissions). #2597
already adapted and independently proved by M6; don't duplicate or lower
general oriented-box determinant. #2609 writer compaction and #2494
per-face styles already identified in roadmap; test separately because
STEP entity IDs, material groups and geometry have deliberate changes.
