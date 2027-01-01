# M59 large model direct recovery profile

**Research-only instrumentation; no converter change or speed claim.** This profiles the
M58 normal locked CI binary at commit `b413cebbabcbd2d12ea176acd1c303ee177f3a9e`
on a larger real public mechanical model and a public architectural terrain model.
Measurements are conversion performance only, not reference geometry/quantity
accuracy or general production acceptance.

## Sources and exact artifact parity

M58 normal GNU x86-64 binary SHA-256
`80df2244065d43fd0df6ec22f929cffca3b8fa32d3e0a420348ba0a439f8e489`.
The direct section probe is a separate locked normal build, SHA-256
`f56b54ad401b4eee1c3c8effdc2c8a306b8fc9f6706981e5a2c09cf3d3ffa837`.
Rust 1.101.0, `cargo build --locked --offline --profile ci --bin rvt-ifc`.
The exact public M22 Nordic HVAC Housing Concrete RVT (Revit 2024)
was restored from the pinned official member of [HVAC.zip](https://www.nordicsustainableconstruction.com/Media/638596535832776143/HVAC.zip)
with the original member SHA-256 `7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba`.
Member size 89,026,560 bytes; only the 85,414,098 compressed bytes and a
512-byte local-header observation were fetched via bounded range requests, ETag
`"1dd634f3a04ef90"`, exact Content-Range, ZIP member path, size, CRC and SHA.
No whole archive. Public BIM4LCA files © 2024 Nordic Innovation, CC BY-SA 4.0,
[official publication](https://www.nordicsustainableconstruction.com/knowledge/2024/august/bim4lca-files).
The companion vendor export is not a same-save Autodesk Qto oracle, and
was not needed/fetched for this parity-only performance work.

The housing architectural terrain RVT is the already-pinned CC BY-SA 4.0
BIM4LCA source `23675d6cb61dc917798ad346841fe897f7c66a8154c0397625aef86e8d48fe05`
(17,612,800 bytes).
Both use M58's actual full wrapper-style flags including Revit property sets,
quantity recovery, diagnostic/export decisions, provenance, takeoff and colors;
fixed `SOURCE_DATE_EPOCH=946684800`. Both positive A/B processes yielded **4/4
identical IFC, diagnostics, takeoff and color artifact lengths and SHA-256**:
4 actual CLI conversions, 8/8 aggregate artifact comparisons. Outputs were
deleted after their hashes were checked; no model artifacts or raw native records
are published.

## Screen result

| Fixture | M58 wall (s) | M58 CPU (s) | Peak RSS KiB | Probe wall (s) | Probe CPU (s) |
|---|---:|---:|---:|---:|---:|
| HVAC 2024 | 34.550 | 38.549 | 1,525,020 | 36.148 | 40.336 |
| Housing terrain 2024 | 4.990 | 5.334 | 255,748 | 4.380 | 4.626 |

One A/B pair per model is a bottleneck screen, not an AB/BA speed qualification.
The HVAC CLI emitted 7,211 elements with geometry, 110,308,323 IFC bytes,
136,965 native Revit properties and 3,217,604 saved-graphics triangles. These
are exported counts, **not** geometry/Qto accuracy certification.

The M58 HVAC wall stages were 21.089 s decode+build (61.04%), 8.633 s
native Revit property sets (24.99%), 2.661 s saved meshes (7.70%), 1.522 s
STEP writer (4.40%). Unlike smaller architectural fixtures, the native
property stage is a substantial independent bottleneck on this actual MEP model.

The probe measures 86 non-overlapping recovery sections from the native function
itself, **not** elapsed times between externally reported progress callbacks.
It reads Linux process/thread user+system ticks from procfs (frequency
100 Hz; coarse 10 ms CPU resolution) and monotonic wall time at the boundaries.
Trace generation and timing add overhead, and direct section timings do not
include conversion stages outside native recovery. Of 40.336 s total process
CPU on HVAC, directly observed section CPU was 17.460 s:

| Section | MEP direct CPU (s) | % whole CPU | Housing CPU (s) |
|---|---:|---:|---:|
| 0: level/material recovery, initial inflates | 3.910 | 9.69 | 0.520 |
| 65: native type/material map and refinement | 1.680 | 4.17 | 0.190 |
| 19: pipe axes/end keys | 1.400 | 3.47 | 0.000 |
| 27: original family symbols | 1.200 | 2.98 | 0.000 |
| 85: load-bearing/room placement | 1.090 | 2.70 | 0.110 |
| 68: solid materials and joined columns | 0.890 | 2.21 | 0.100 |
| 2: walls/columns/openings | 0.760 | 1.88 | 0.090 |
| 64: level parameters | 0.690 | 1.71 | 0.070 |
| 31: ducts | 0.600 | 1.49 | 0.000 |

Section 65 is only 4.17% of HVAC process CPU and 4.11% on housing; the
previous contended 466 ms housing progress timing was not reproduced as a
large exclusive bottleneck. The direct stage evidence prioritizes larger
native property reading and first inflates over more speculative tiny warm
cache optimizations. No default conversion changes or speed claim.

Reproduce with a clean exact M58 checkout in `source/`, run `instrument.py`,
build the locked normal probe, then use the same pinned models and arguments
reported in `SCREEN-RESULTS.json`. Preserve all four expected artifacts,
fixed timestamp, actual CPU/wall/RSS, and run repeated quiet AB/BA comparisons
before promoting a runtime candidate.

## Detailed nested probe: one material, measured opportunity

A second isolated locked normal probe, SHA-256
`adbae5fef0e8a930cc38401b4fc4196f06bf018e43f7ac2e6f6d53147ee5ed46`,
adds nested spans to the same section instrumentation. The previous exact M58
four-artifact digests were retained; two actual fresh probe conversions
(HVAC and housing) matched all eight expected digests and lengths.
The quiet window was exclusive for these conversions; compilation of unrelated
candidates had completed or failed and none was left running. The probe's
elapsed and CPU times are not a before/after speed claim.

| Nested span | HVAC wall (s) | Housing wall (s) |
|---|---:|---:|
| Whole CLI | 38.039 | 5.105 |
| Native parameter read | 8.926 | 0.311 |
| Native graph decode (all recorded passes in this stage) | 1.900 | 0.146 |
| Definition pass | 0.449 | 0.117 |
| Metadata projection | 3.965 | 0.032 |
| Initial per-owner definition-list materialization | **1.110** | 0.004 |
| Family binding union's second definition-list materialization / replacement | **2.410** | 0.018 |
| Full discarded extract Summary enrichment | 0.101 | 0.003 |
| Parameter record consumer | 0.363 | 0.003 |
| Parameter result assembly | 0.799 | 0.002 |
| IFC property application | 0.226 | 0.003 |

These are **nested** spans and must not be added across parent/child rows.
The two disjoint definition-list materialization spans together account for
3.520 s of HVAC wall, **9.25% of the complete measured conversion**, and
88.8% of measured metadata projection. The stage builds, clones, and replaces
full native definition values even when its only consumer needs stable named
parameter definitions. The housing clone spans total only 21.8 ms, showing
why this bottleneck was not visible on small architectural cases.
The correct next candidate is an internal borrowed-definition reader that
preserves the original registry key ordering and every owner/graph, metadata,
binding, and parameter validation, avoids both unused deep clones and the
unused whole Summary enrichment, and does not change public native extraction
metadata. No actual speedup is established until the candidate is built and
compared with a fresh exact baseline (including Revit parameter exports) in
quiet repeated AB/BA runs, with all four artifacts exact and actual native
parameter export parity.

Other measured nested findings:
- Section 0 HVAC initial inflate calls took 3.638 s; read 0.326 s, the
  partition string read including inflate 4.497 s, name classification 0.443 s,
  material records 0.787 s. These observations identify first inflates, rather
  than warm room-index optimizations, as the largest cold read.
- Section 65 HVAC family forms 1.283 s, nested document passes 0.741 s including
  6,997 graph decodes 0.485 s, prepared stream reads 0.518 s, geometry-map
  extraction 0.075 s, raw map scan 0.221 s. The native refinement cost
  is real, but not independently a 5% whole-conversion opportunity.
- No tolerance change, quantity/geometry rule change, cache-cap increase or
  production admission is implied.

To reproduce the detail probe, apply `instrument.py` then `detail.py` to a
separate clean exact M58 `source/` checkout and build the locked normal binary.
The same `profile.py` CLI will capture the detail rows when present:
```sh
python profile.py --baseline /path/to/M58/rvt-ifc --probe /path/to/probe/rvt-ifc \
 --model Nordic_HVAC_2024=/path/to/pinned/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt \
 --model Nordic_Housing_2024=/path/to/pinned/ARK_NordicLCA_Housing_Terrain-Concrete_BuildingPermit.rvt \
 --orders AB BA --out /fresh/scratch/measurements
```
The actual independent detailed run reused the M58 exact previous digests,
so its two actual new probe conversions are not a second timed A/B pair.
The 10 ms procfs CPU ticks and direct wall spans measure exclusive stage
boundaries, with small instrumentation overhead; the result identifies an
opportunity, not a tested candidate improvement.
