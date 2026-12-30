# Direct RVT to Excel

`rvt_excel.py` is a stand-alone, read-only exporter for Revit project files.
It writes an actual Office Open XML workbook (`.xlsx`), without installing
Revit, requiring Autodesk Platform Services, or opening a model in
BIMCollect. It reuses this fork's native Rust binaries. By default there is
**no IFC conversion**. The input RVT is never modified.

## Install and run

From the repository root, with Python 3.10+:

```sh
cargo build --locked --profile ci --bin rvt-elements --bin rvt-views --bin rvt-ifc --bin rvt-schedule
python -m pip install XlsxWriter==3.3.5

# Native inventory, metadata, saved parameters, materials and view catalog
python bimcollect/rvt_excel.py model.rvt --bin-dir target/ci -o model.xlsx

# Estimator workbook with optional standardized IFC quantities and recovery evidence
python bimcollect/rvt_excel.py model.rvt --bin-dir target/ci \
  --recover-quantities --generated-schedules -o model-estimator.xlsx
```

Use `--takeoff` instead of `--recover-quantities` to include the default
exporter's quantities without opt-in recovery. Both options run a separate
same-file conversion with `--mode geometry --revit-property-sets`; only the
takeoff JSON is read, and the temporary IFC is not a deliverable. An ordinary
native workbook requires only `rvt-elements` and `rvt-views`.
`--skip-views` omits the catalog and its reader. The binaries may also be
available on PATH; `--bin-dir` supports both Linux and Windows executable
names (`.exe`). The only runtime Python package is
[XlsxWriter](https://github.com/jmcnamara/XlsxWriter) (BSD-2-Clause; tested
3.3.5), compatible with this project's Apache-2.0 license.

`--large-model` opts into native large-model limits for `rvt-elements`,
`rvt-views` and optional `rvt-ifc`. `rvt-schedule` itself has no such
option at this pin, so its default limits still apply if
`--generated-schedules` is selected. `--phase NAME|ID` affects optional
IFC takeoff and generated schedules only; the native inventory is not
filtered to an IFC export phase. The default phase and any room-phase
fallback follow the existing native exporter's rules. No units of an IFC
conversion are changed.

The destination must be a new file on a filesystem supporting hard links
(e.g. Linux ext4 or Windows NTFS). The completed workbook is published
exclusively, so an existing file or symlink at the output path is never
overwritten. Intermediate JSON, optional IFC, SQLite identity index and
temporary worksheet files are created in a private temporary directory
next to the destination and removed on ordinary exit. As with any local
process, an abrupt kill may leave temporary files. Ensure enough disk space
for those artifacts when exporting a large model.

## Workbook contents

| Worksheet | Data and limits |
| --- | --- |
| Read me / Reader messages | Native reader exit status, reader warnings/messages, report schema, counts, phase and limitations. An absent value is not zero. |
| Elements | Every native saved element actually returned by `rvt-elements --all`, including internal records, types and views. ElementId, UniqueId, native class, associated level/family/owner/view/phase/design-option IDs; uniquely matched decoded category, family/type names and IDs, decoded level-reference ID/source, known material names and confidence. This is **not** a list of physical instances only. |
| Decoded observations / Unlinked decoded IDs | Production-decoded records, typed projection and provenance; duplicates, missing IDs and ambiguous joins remain visible and are not silently merged. A saved element may not have a production-decoded record. |
| Parameters | Long-form native saved parameters among production-decoded elements. Parameter ID, name, storage type, instance/type scope, source record ID/class, raw value, spec/group, decoder-provided SI value/unit and referenced name/family. The native reader can inherit from a saved type; unknown or unbound value-carrier observations are not falsely attached to a host. |
| Saved measurements | Only parameter rows where the native reader provides both SI value and unit. Raw native measurements are in Revit internal units; the workbook does not guess a unit from a name. Measurements are not necessarily IFC base quantities. |
| Material observations | Native decoded material records and available type-material name observations. Not a reconstruction of layer areas/volumes or a complete list of every element's materials. |
| Views / Sheets / Viewports | Native catalog metadata. Optional crop-projected viewport center and offset in sheet feet; not exact printed extents. |
| Authored schedule catalog | Native schedule view ID, name, description and template flags. **Authored schedule fields, filters, grouping and calculated/displayed table rows are unavailable.** |
| Generated element schedule / Generated room schedule | Optional `--generated-schedules`. Uses the existing `rvt-schedule --metric -o -` element/room CSV interfaces. Generated exporter-selected rows with known level and material names, placements, supported dimensions or room area and body source. These are not the Revit-authored schedule rows. Numeric CSV measurements retain the existing four-decimal rounding; text retains the upstream CSV formula-neutralisation. This option performs two export-model reads, so omit it when not needed. |
| IFC quantities | Optional `--takeoff` or `--recover-quantities`. Exported dimensional values, IFC class/GUID, standard Qto set/name, unit, geometry source, bounding-box approximation flag. Missing profile fields have a separate row with blank value and status `missing`; an empty value is never zero-filled. |
| Quantity review only / Quantity recovery evidence / Quantity diagnostics | Optional takeoff evidence, conflict flag, recovered-method evidence or supplemental review-only observations and diagnostics. Not additional quantities to sum. Reported IFC values remain in the IFC quantities sheet; review-only evidence does not imply an authoritative IFC Qto. |
| Long text | Only when needed: lossless chunks of cell text larger than the safe Excel cell size, linked by sheet, row, column and part. |

Native catalog IDs are preserved as text to avoid Excel's 15-digit rounding
of large ElementIds. Element association relies on an exact, unique ID join;
a class label, family or nearby geometric record is never used as an
identity substitute. The built-in category labels use the reader's measured
English lookup; unknown IDs remain unlabeled. A native associated level ID
and the production-decoder level reference are kept separately. A level
name is populated in the inventory only if a matching Level record actually
has a unique decoded name. Optional generated schedules can expose more
named storeys, explicitly under the exporter's own model placement rules.

The workbook writes rows in a memory-bounded mode, streams the large JSON
arrays one observation at a time, uses SQLite for native-ID indexing, and
splits a worksheet into suffixed sheets before the 1,048,576-row Excel
limit (including the repeated header). The Rust native readers still have
their own parsing allocations and runtime limits. Strings are written as
strings, not formulas or hyperlinks (including hostile `=...` input),
and numeric zero and Boolean false are retained. Numeric measurement cells
use standard Excel precision, so preserve the source RVT and original
parameter evidence when a bit-exact floating-point comparison is needed.

## Testing

```sh
python -m pip install XlsxWriter==3.3.5 openpyxl==3.1.5
python -m unittest discover -s bimcollect -p test_rvt_excel.py -v
```

The tests independently open the workbook with openpyxl (MIT, test-only),
exercise 64-bit IDs, zero/false, instance/type provenance, ambiguity,
long Unicode text, sheet partitioning, formula injection, streaming JSON
boundaries, malformed data, optional generated schedules and exclusive
destination creation. The source-map parity check runs when the Rust
source checkout is available. POSIX fake-executable tests are skipped on
Windows; the native Windows CLI itself has not yet been exercised here.

For model acceptance, use a checked public RVT from the pinned fixture
manifests and compare native inventory counts/IDs, parameter values and
metadata with `rvt-elements`, the catalog with `rvt-views --versioned` and
optional Qto with the same-source takeoff report. A matched Revit-native
IFC export is still necessary to assess standard quantity accuracy; an
Excel export of the converter's evidence is not independent verification
of Revit's values. Keep user/project workbooks and model artifacts private.

For a future service endpoint, run the same CLI in an isolated worker with
a unique temporary workspace, bounded concurrency and authenticated
download using the existing conversion job lifecycle. Do not change the
RVT or IFC production routes simply to expose this utility.
