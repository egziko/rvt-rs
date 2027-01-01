# Borrowed native parameter definitions: measured converter performance

This isolates native saved-parameter extraction performance from the combined
M60 quantity fixes. The exact combined normal baseline binary was
`bcda5e488190a957a97087d6428cef0e96cb82436246196b7c04d0e30325519a`;
the candidate normal binary is
`5a5d3d4f3fcdda9f94586f74e2cddef9cd0ca7323b52ab0569300934ee352ad0`.
Rust 1.101.0, locked GNU x86-64 CI profile, offline, same options and fixed
`SOURCE_DATE_EPOCH=946684800`.

## Finding and candidate

The prior [M59 large-model direct profile](../m59-large-model-profile/README.md)
identified an actual 3.520 s disjoint time spent cloning/replacing per-owner
native parameter definition lists on the public Nordic HVAC model, 9.25% of
whole conversion. The per-owner full metadata projection cloned all native
definitions from the registry, then family binding expansion cloned the final
set again and dropped the old values. The caller that converts these to
element parameters needed references to those definitions and the same
validated values, not full deep clones; it also discarded the large full
extraction summary.

The change is narrow:
- Public native document extraction still builds the **same** saved metadata,
  custom/builtin definitions, validation diagnostics and full summary. It
  performs all original binding/global-driver/owner checks and builds the exact
  final definition list once instead of cloning and replacing it twice.
- Inside the saved-element parameter reader only, the already-validated
  registry remains borrowed during the record callback. The same sorted
  registry keys define exactly the same per-record definition lookup (including
  actual Definition.parameter_id and prior last-wins ordering in a synthetic
  inconsistent registry). All graph content, checks, parameter values,
  source-level provenance, quantity semantics, units, identity and writer
  decisions are unchanged. No partial native metadata is returned through
  the public native extraction API. The internal callback cannot enable
  record extras or projected graph fields; its discarded full summary is
  not cloned.
- No persistent new cache, raised memory/resource limit, parallel decoder,
  field projection, geometry approximation, quantity recovery change, or
  production admission policy change.

## Actual quiet AB/BA conversion performance

The public Nordic HVAC Housing Concrete 2024 RVT (89,026,560 bytes, original
M22/M59 licensed public pin) emits 7,211 building elements with geometry and
110,308,323 IFC bytes. This is a substantial actual engineering model,
not a synthetic or private BIMCollect project.

Nordic HVAC and both architectural controls are the exact previously published
[BIM4LCA public files](https://www.nordicsustainableconstruction.com/knowledge/2024/august/bim4lca-files),
© 2024 Nordic Innovation, CC BY-SA 4.0. The modern office is the author's pinned
[Hemanth 2027 office example](https://github.com/hemanth1986/rvt-holdout-models/blob/b9499a43a9b7d20bdad6111babedc4affe47b095/README.md),
authored modeling CC BY 4.0, with no redistribution license claimed for Autodesk
library families. Only original authorized public files were read locally, with
exact source pins; no native models/IFC/JSON geometry or family content redistributed.

| Fixture | Measured pairs | Baseline wall (s) | Candidate wall (s) | Wall median change | CPU median change | RSS median change |
|---|---:|---:|---:|---:|---:|---:|
| Nordic HVAC 2024 | 4 | 32.8235 | 26.6622 | **−18.77%** | **−17.24%** | −0.53% |
| Nordic office terrain 2024 | 2 | 2.3355 | 2.0364 | −12.81% | −11.19% | −0.91% |
| Nordic housing terrain 2024 | 4 | 4.8589 | 4.4198 | −9.04% | −10.08% | +0.30% |
| Modern public office 2027 | 6 | 8.4318 | 7.6929 | −8.76% | −9.38% | −0.06% |

All **34 actual CLI conversions, 17 paired comparisons including the excluded
HVAC warmup, 68 corresponding artifact length/hash comparisons** were exact
for IFC, diagnostic JSON, takeoff JSON and colors JSON. The 4 measured HVAC
pairs independently improved whole wall time by 18.50–19.92% and CPU time
by 16.96–17.70%; the warmup was not included in medians. Native Revit property
set stage median 8.658 s → 3.627 s, a **58.11% reduction**. Process CPU median
36.980 s → 30.603 s; peak RSS KiB median 1,525,000 → 1,516,984.
The remaining stage times can fluctuate and are not separate speed guarantees.
The three architectural controls show no reproducible median whole-regression
greater than 5%; the 2027 office and housing individual pair signs are mixed
(including one 2027 pair +6.4% wall/+5.4% CPU and another +5.3% wall/+4.9% CPU),
so we repeated the controls. These are negative-regression screens, not
universal acceleration claims. Only the HVAC result is the robust primary
speed claim on this measured public workload.

All runs used the same normal CLI production-wrapper-style flags including
`--revit-property-sets --recover-quantities --mode geometry
--diagnostics diagnostics.json --element-provenance --export-decisions
--takeoff-report takeoff.json --color-report colors.json --profile-timings`.
The complete fixed source/artifact digests, timing samples and medians are
in `PERFORMANCE-RESULTS.json`. CPU is child-process user+system time via
Linux wait4, RSS KiB is max RSS, wall is monotonic elapsed around the
subprocess. Output hashing occurs after timing; raw outputs deleted.
No production gate/network/queue upload time is included, and no incumbent
BIMCollect converter comparison has yet been made.

## Native parameter output parity

Actual ordinary normal `rvt-elements --no-typed` on all four sources
gave byte-identical complete stdout JSON and stderr, not just IFC-written
values. Eight actual command-line invocations; HVAC
**244,805,745-byte** JSON both SHA-256
`bf05215ac92e990207416734b4e9c9ed21d3e478fcb5a1dc5752faa934ec8f7a`,
with empty stderr. Office, housing, modern office JSON lengths and exact
hashes are in `ELEMENT-JSON-PARITY.json`. Each JSON includes native values
not emitted to IFC; all raw outputs removed.

## Normal correctness and worker regression

All 56 actual ordinary candidate history conversions (28 licensed public RVTs,
recovery off/on) matched the exact previously measured combined M60 four-artifact
hashes: 224/224 comparisons. Another 9 fresh actual baseline/candidate pairs
(18 conversions, 36/36 hash comparisons) explicitly enabled Revit properties and
quantity recovery on architectural, slab, roof, room, wall, and Revit 2026/27
holdout inputs. The performance-only change created no intentional artifact
delta. Four actual baseline/candidate refusal pairs (8 commands) matched
exit and diagnostic/no-output behavior: earlier phase with no validated typed
geometry (exact refusal-diagnostic hash), stream cap, inflate cap, and a
truncated public CFB copy (all nonzero and no output artifacts). Details:
`NORMAL-REGRESSION.json`.

66/66 local production Python tests passed. On the actual pinned roof and
slab worker inputs, both candidate fixed-filename direct conversions matched
all four exact combined baseline artifacts. The real acceptance gate returned
fallback 2 with the same IFC audit, quantity coverage and refusal codes as M60,
including the explicit slab suppressed provisional-quantity reason. The empty
policy admitted no sources. Two additional actual local shadow host conversions
returned converter 0, gate 2, wrapper 2, preserved the exact source input and
published no IFC or staging leftover. Exact binding checks and aggregate
details are in `WORKER-RESULTS.json`. No Docker/VPS deployment was performed.

## Feature and public native API parity

Full locked Rust test runs passed **518/518** (503 library + 15 CLI),
including seven new synthetic groups for ordered definition union, nonfamily
keys, inconsistent registry key/collision preservation, invalid binding backlink
and missing pointer, duplicate owner typed/family slot, duplicate global driver,
and undefined/empty metadata. All previous M60 Rust tests still pass. The
normal build has a minor unused-qualification lint (an imported BTreeSet name
also written with its full namespace), not a runtime warning/error; feature
build retains the existing unrelated lint warnings.

Feature-enabled candidate binary
`22caf535ff64db6bc0ded1c1ba59ce94e88a556ebcd507469865d9ca82e0e291`
passed 11 actual ordinary conversions against exact normal candidate artifact
hashes (9 historical normal/recovery cases and 2 full property-set/recovery
HVAC/modern 2027 office cases): 44/44 exact comparisons.

Independent standalone public `native_document::extract` probes linked
to the exact combined baseline and candidate feature libraries emitted the
complete record JSONL and full Summary under four actual modes on both
licensed 2025 WallJoins and RoomsDoorWindows files: ordinary full, explicit
`record_extras=true`, empty definition filter, and deliberately tiny graph
budgets (bounded refusals). All **8 pairs / 16 actual probe invocations**
matched stdout byte length/digest and stderr digest exactly (empty stderr).
All source-owned checks, public full metadata definitions/ordering,
derived IFC extras, summary and bounded record refusals are therefore
regression-compatible on those actual public inputs. Details:
`FEATURE-PARITY.json`, `PUBLIC-NATIVE-METADATA-PARITY.json`, and
`RUST-VALIDATION.json`.

Exactly three runtime source files change from the M60 combined baseline:
`src/research/native_metadata.rs` (including the seven tests),
`src/research/native_document.rs`, and
`src/research/native_element_parameters.rs`; all other source bytes
(excluding generated Python caches) are unchanged. The acceptance gate
and worker protocol are identical to M60. The measured candidate clears
the actual local speed-and-parity screen and can be promoted as a
performance-only converter improvement within this tested scope.

This document does not certify geometry/quantity accuracy or unrestricted production.
The public corresponding vendor/reference exports are not universally
same-save Autodesk base-quantity truth. Source digests bind performance
parity only; private model/reference exports, actual BIMCollect viewer and
test VPS/incumbent comparisons remain release prerequisites.

## Reproduction

Use exact normal and feature binaries above and the prior
[public source restore/profile](../m59-large-model-profile/README.md).
For a quiet primary screen with one unmeasured warmup pair followed by
four balanced measured A/B and B/A pairs:
```sh
python benchmark.py --baseline /path/to/combined/rvt-ifc --candidate /path/to/borrowed/rvt-ifc  --model Nordic_HVAC_2024=/path/to/pinned/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt  --warmup --orders AB BA AB BA --out /fresh/benchmark
```
Additional pinned control names are Nordic_Office_2024, Nordic_Housing_2024
and Modern_Office_2027. `element_json_parity.py` uses the same model arguments
with the normal `rvt-elements` binaries above.
`regress_candidate.py` takes the exact combined normal regression result,
explicit pinned fixtures and selected fresh Revit-property cases.
`native_metadata_probe.rs` links to explicit feature artifacts (see
`link_probe.py`); `native_metadata_parity.py` compares complete output hashes
on explicit source pins from the combined regression result. Retain only
aggregate evidence, not model artifacts or raw JSON.
