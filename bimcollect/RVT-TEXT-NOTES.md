# Optional RVT native TextNote source metadata

This standalone reader extracts **stored** text note content and source anchors
from current native TextNote records. It does not modify the RVT, IFC output,
sheet manifest, plan renderer, or default converter. It does not render
annotations, leaders, fonts, line wrapping, dimensions, display style, or
exact plotted sheets.

```sh
cargo build --locked --profile ci -p rvt --bin rvt-views --bin rvt-sheet --bin rvt-elements
cargo build --locked --profile ci -p rvt-probes --example probe_m12_text_notes
python bimcollect/rvt_sheets.py model.rvt --bin-dir target/ci --sheet-id 2705 \
  --owner-inventory --no-plan-geometry -o layout
python bimcollect/rvt_text_notes.py model.rvt layout/manifest.json \
  --probe-dir target/ci/examples -o textnotes.json
```

Requires Python 3.11+ standard library and the dedicated optional research
probe built from this fork. The probe takes a list of exact native
ElementIds, UniqueIds and owner-view IDs from a same-file inventory; it emits
only whitelisted fields for requested native TextNote records, not full
graphs or unrelated data. By default only TextNotes owned by the selected
native sheet(s) or their placed views are requested. `--owner-id N`
(repeatable) narrows that selection. `--max-notes` limits the selected
read (default 10,000; maximum 100,000); `--large-model` raises native read
limits. Omit `-o` to print JSON to stdout; existing files are never
overwritten. Source identity (SHA-256 and byte count) must match the exact
same-save sheet inventory; source mutation is refused. Output can contain
private project annotations, so keep it local. No RTF is executed or
rendered by this utility.

## Native source contract

The current graph must be complete, root class exactly `TextNote`, channel
102, and native root `m_id` and `m_ownerDBViewId` must exactly match the
current indexed ElementId/UniqueId and independently inventoried owner-view
ID. Duplicated or ambiguous records are refused. Per-note source includes a
body SHA-256, partition stream and group offset.

- `TextNote.m_arrTextFragments` is retained in native order, preserving each
  stored `m_text`, rich-edit declared length, effects, mask and numbering
  style. A `single_simple_fragment_text` is exposed only when there is one
  native fragment, its declared length exactly equals UTF-16 code units and
  all three style flags are zero. No guessed concatenation of richer fragments.
- `TextNote.m_oSavedRtfData` is independently matched to exactly one local
  graph edge by root pointer offset, token and class tag, and to the exact
  target object class `RtfData`. Its `m_arrRtfStream` original bytes, when
  bounded and carrying the RTF signature, are retained as hex along with
  exact pointer provenance. No raw bytes are guessed from nearby objects.
  Some modern models store an empty plain-fragment array and only RTF.
- `simple_ascii_rtf_text_projection` accepts only the independently tested
  simple ASCII RichEdit grammar: exact permitted header/control groups and
  single font/color/body headings, printable ASCII text and explicit paragraph
  breaks, with the native terminal paragraph terminator. Escaped characters,
  Unicode/codepage controls, font/style changes, unknown groups or complex
  RTF all remain raw and produce null plain projection. This is a deliberately
  narrow **source** text projection, not a general rich-text parser and not
  the exact displayed glyph sequence. Where both native simple fragment and
  RTF projection are available, equality is independently reported.
- `native_origin_as_stored`, base/up vectors and native attribute ID are
  retained as stored, finite values only. Coordinate frame and paper/model
  unit interpretation across unknown versions are not inferred. In the tested
  2020 fixture sheet-owned anchors agree in paper feet, and plan-owned anchors
  agree with the model-foot inputs. No printed bounding rectangle is fabricated.
- Native read diagnostics and explicit per-note refusals distinguish missing
  or unsupported current records. Empty inventory is not proof there are no
  visible annotations. Exit 1 indicates a partial read with explicit refused
  records; exit 2 is fatal. Source/raw RTF and fragments remain only in
  the requested local report. Native dimensions and titleblock content remain
  separate research; exact owner-linked record inventory is available via
  [RVT-SHEETS.md](RVT-SHEETS.md).

## Actual independent validation

The pinned public #1117 Revit 2020 generator creates 11 actual TextNotes:
three on annotation-cropped plans; eight directly owned by its synthetic
sheet. All eleven actual current native graphs and exact indexed owner
identities were accepted. All eleven stored native simple fragments match
independent generator literals (including one dynamic version/width string
computed from API truth); their simple RTF projections also match, and all
eleven native anchors exactly match independent generator coordinates
(max residual 0 ft). The audit verifies model, API truth and generator
SHA-256 pins; it does not infer printed layout or visibility.
See [M12 public results](benchmark-results/M12-TEXT-NOTES-PUBLIC-RESULTS.json).

Actual public Nordic LCA Office Concrete As-Built Revit 2024 (pin
`747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906`):
all 130 selected sheet/placed-view owner TextNotes had complete, exact
owner-linked current graphs, native anchors and unique root-linked RTF
representation. All 130 had empty native plain-fragment arrays. The narrow
simple ASCII RTF projection accepted 78/130; the remaining 52 stay raw,
with no invented plain text. The Office source contains no independent
native API text truth, so these are observed native source fields and
limited grammar projections, not independently verified printed text.
No project-derived strings, raw RTF, source files, or annotation geometry
are committed.

## Reproduce

Restore public #1117 inputs as described in [RVT-SHEETS.md](RVT-SHEETS.md).
The audit expects model.rvt, api-truth.json and generator App.cs (stored as
App.cs in the fixture directory). After building the binaries and probe:

```sh
python -m unittest discover -s bimcollect -p test_rvt_text_notes.py -v
cargo test --locked --profile ci -p rvt-probes --example probe_m12_text_notes
python bimcollect/rvt_sheets.py "$FIXTURE/model.rvt" --bin-dir "$BIN" \
  --sheet-id 2705 --owner-inventory --no-plan-geometry -o "$OUT/sheet"
python bimcollect/rvt_text_notes.py "$FIXTURE/model.rvt" "$OUT/sheet/manifest.json" \
  --probe-dir "$PROBE_BIN" -o "$OUT/textnotes.json"
python bimcollect/audit_m12_text_notes.py "$FIXTURE" "$OUT/textnotes.json"
```

Five Rust contract tests exercise exact source identity, single simple Unicode
fragment length, rich/incorrect length withholding, exact RTF bytes and wrong
or duplicate root-pointer/target refusal. Six Python tests exercise exact
owner joins, duplicate identity, conservative simple ASCII grammar,
malformed/unknown RTF controls, fragment/RTF distinction, strict source
provenance and no content claimed on refusals.
