# M4 measured missing quantity recovery

Rust 1.101.0 locked default-feature CI profile, Linux x86_64; IfcOpenShell
0.9.0.post1; fixed SOURCE_DATE_EPOCH=946684800. Same eleven public fixtures
as M3. Recovery is explicitly opt-in and requires a takeoff report. Default
off conversions match **all 33 historical M3 IFC, diagnostics and takeoff
SHA-256 hashes**. With recovery on, all 11 pass the semantic
non-Qto geometry/placement/product/material/relationship graph comparison
and every existing dimensional IFC Qto remains unchanged. No production changes.

## Important reference correction

The prior raw missing count included **10,357 invalid Revit-exported
mullion CrossSectionArea values** in the two concrete models. The exact
exporter, IFC4, IfcMember.MULLION and quantity key are matched by the
new oracle (upstream RE-235 §5). We recover true geometric area, not the
erroneous length-dependent value. Reference geometry verification reads
the actual independent swept profile (rigid unit mapping or direct)
or a single closed oriented convex prism's polygonal end caps,
using the independently exported typed Span to identify its unique axis.
The latter requires a closed eight-vertex six-quad mesh with coincident
perpendicular cap projections, consistent orientation and unique Span
agreement (0.1 mm absolute or 1e-5 relative). No candidate area or V/L is
used to select the reference axis or compute area.

## Actual recovered standard IFC quantities

| Family of recovery | New quantities | Independently verified |
|---|---:|---:|
| Native mullion true section area | 10,356 | 10,356 |
| Wall Length (footprint/native agreement and two-length consensus) | 256 | 256 |
| Wall Height (closed native mesh/volume agreement) | 5 | 5 |
| Door/window Width and Height (identified built-in native parameters) | 22 | 22 |
| Door/window Area (same-record nominal rectangle) | 9 | 9 |
| Slab NetVolume (closed source mesh/native analytic landing) | 29 | 29 |
| Revit 2024 compound-floor Width, Depth and GrossVolume | 27 | 27 |
| **Total** | **10,704** | **10,704** |

All new measurements agreed within the stated tolerance. No new mismatch,
no unverified recovered measurements. Section verification: 10,109
independent swept profiles, 247 independent faceted reference prisms.
Concrete office 9,992 of 10,003 defective-reference mullions recovered;
housing 354 of 354, plus 10 independently verified RE1 Architecture
mullions for which the reference contains no explicit dimensional Qto.
Eleven office mullions remain unfilled, and four stringer section areas
remain legitimate missing standard quantities.

After excluding documented defective reference measurements, the conventional
standard-Qto census is 42,535/45,449 = **93.6% present and concordant** (M3
on the same corrected denominator: 42,187/45,449 = 92.8%). All 42,535
comparable conventional measurements agree within 1%, including all 348
new conventional quantities. 2,867 on matched elements and 47 on
unmatched elements remain missing. This is not a claim of complete or
release-ready estimation. The reference scope outside the known defect
also includes exporter-dependent fields and remaining potentially defective
reference values (e.g. some slab perimeters); do not blindly reproduce those.

## Separate review evidence

1,085 additional supplemental measurements, never inserted into the IFC
standard Qto: 101 covering native layer thickness, 246 unvoided room prism
volume and 738 floor/ceiling-area measurements. 266 have independent matching
reference quantities (95, 159, 12 respectively); 819 lack a comparable
reference. No comparable mismatch. Separate review evidence may exist for an
already absent standard quantity, but not counted as canonical completeness.

## Contracts and remaining work

- 6 Python quantity-oracle, 5 Python profile-oracle and 7 polygon-oracle tests
  passed. Eight Rust standalone contracts exercise the actual prism helper
  (ordinary/mitred, reversed/scaled axis, bad axis, open/tapered/disconnected).
- Opt-in without Revit property sets verified on a public fixture;
  missing report, no-base-quantities and input collision rejected before
  writing, source unchanged.
- Remaining priorities: 615 valid wall lengths, 191 wall heights,
  exporter-dependent space gross volume/covering width, native stringer
  section direction/host, actual floor perimeter versus unit-defective
  reference, remaining doors and wall/slab volume/area. These require
  further measured rules, not blanket geometric guesses.
- No private RVT files or client data used or published. Actual quantity
  recovery is opt-in; the previous default remains available unchanged.

Machine-readable per-fixture counts and hashes:
[M4-RECOVERY-RESULTS.json](M4-RECOVERY-RESULTS.json).
