# P0: bounded native cache experiments — first build

**Status:** experimental, not promoted. These results describe the **first** cache build based on `826c909c862b6cc030440375f13d2848cd0660f3`. Subsequent review identified a cleanup timing problem when Revit property sets and Revit set placement are requested together. Corrected/expanded-build results are reported separately below.

## Method and integrity

One Rust 1.101.0 Linux x86_64 binary (locked CI profile, `unstable-research`), fixed `SOURCE_DATE_EPOCH=946684800`; identical input/CLI options within each fixture, sequential isolated runs. Mask 0 is the reference; 32 retains definitions within the export; 64 retains bounded shared graphs across adjacent batches; 96 enables both. Wall time measures conversion, not output hashing; CPU and peak RSS are from Linux `wait4`. The five pinned public RVT SHA256 hashes equal both previous benchmark records. All **26** runs produced exact IFC, diagnostics and takeoff SHA256 matches to the corresponding same-option mask 0. The 22 standard-option runs also match both earlier research and stable-build digests; the four opt-out/provenance runs match their own option-specific baseline, not the differently configured historical outputs.

## Conversion results

Each cell is **wall seconds / CPU seconds / peak RSS MiB** (MiB = KiB / 1024). The baseline repeat is shown separately; candidate timing is a single sample per model.

| Public fixture | 0 initial | 32 definitions | 64 symbols | 96 combined | 0 repeat |
|---|---:|---:|---:|---:|---:|
| Walls | 0.262 / 0.261 / 30.1 | 0.225 / 0.228 / 30.3 | 0.335 / 0.336 / 30.0 | 0.260 / 0.262 / 30.3 | — |
| Rooms/doors/windows | 0.924 / 0.921 / 64.2 | 0.884 / 0.899 / 64.6 | 1.010 / 1.014 / 64.4 | 0.922 / 0.936 / 64.6 | — |
| Wall joins | 0.368 / 0.369 / 30.7 | 0.315 / 0.307 / 31.2 | 0.320 / 0.328 / 30.9 | 0.283 / 0.282 / 31.3 | — |
| Concrete housing (99.5 MB) | 54.521 / 60.631 / 996.7 | 50.008 / 55.016 / 984.2 | 50.393 / 55.556 / 991.7 | 53.376 / 58.299 / 993.5 | 50.397 / 55.377 / 972.4 |
| Concrete office (64.6 MB) | 63.774 / 78.540 / 1058.9 | 59.633 / 75.501 / 1063.6 | 62.011 / 77.139 / 1060.7 | 58.074 / 70.778 / 1063.5 | 58.347 / 71.410 / 1059.8 |

### Large-model interpretation

Negative percentages mean lower elapsed time, CPU time or peak RSS versus the median of the two mask 0 measurements (not a repeatable speedup claim).

| Model | Mask | Wall change | CPU change | RSS change |
|---|---:|---:|---:|---:|
| Concrete housing (99.5 MB) | 32 | -4.7% | -5.2% | -0.0% |
| Concrete housing (99.5 MB) | 64 | -3.9% | -4.2% | +0.7% |
| Concrete housing (99.5 MB) | 96 | +1.7% | +0.5% | +0.9% |
| Concrete office (64.6 MB) | 32 | -2.3% | +0.7% | +0.4% |
| Concrete office (64.6 MB) | 64 | +1.6% | +2.9% | +0.1% |
| Concrete office (64.6 MB) | 96 | -4.9% | -5.6% | +0.4% |

The two baseline runs differ by 4.124 s on housing and 5.427 s on office (7.9% and 8.9% of respective bracket medians). Housing mask 64 has zero symbol-cache hits yet is nearly as fast as mask 32; office mask 96 is only 0.273 s below the faster baseline. Those effects demonstrate substantial system timing variation independent of the new mechanisms. The single candidate samples cannot establish a general wall-clock or CPU speedup. RSS changed modestly on both models; this does not prove a memory bound on larger or MEP-heavy projects.

## Mechanism evidence

| Model | Native walks 0 / 32 / 64 / 96 | Late definition rebuild, initial / repeat baseline | Symbol-cache events (64 and 96) |
|---|---:|---:|---|
| Walls | 20 / 19 / 20 / 19 | See JSON ledger | None |
| Rooms/doors/windows | 48 / 47 / 48 / 47 | See JSON ledger | None |
| Wall joins | 20 / 19 / 20 / 19 | See JSON ledger | None |
| Concrete housing | 139 / 138 / 139 / 138 | 3.598 / 4.754 s | None |
| Concrete office | 125 / 124 / 121 / 120 | 3.622 / 2.927 s | 4 full walks avoided, 1 partial reuse per run |

With bit 32, the exact registry that the storey path previously dropped is logged as retained; the later callsite (`native_element_parameters.rs:423`) reports `definitions held` instead of the extra `definitions made`, followed by registry cleanup in `export_pipeline.rs:1226`. This removes one real native walk on all five fixtures, under both 32 and 96. Housing and office baseline definition-rebuild times are measured event times, not additive to the end-to-end savings or proof of a total speedup. With bit 64, office avoids four shared graph extractions and partially reuses another; housing and small fixtures emit no reuse events in this first implementation.

## Opt-outs and cancellation

| Rooms/doors/windows configuration | 0 wall / CPU / RSS | 96 wall / CPU / RSS | Exact three outputs? |
|---|---:|---:|---|
| no-properties | 0.844 / 0.863 / 56.4 | 1.055 / 1.063 / 56.4 | Yes |
| provenance | 0.840 / 0.858 / 57.1 | 0.824 / 0.838 / 57.1 | Yes |

No-properties and provenance paths have identical event counts between 0 and 96, and no retention or reuse events. Because the fixture also has no shared-symbol reuse under normal options, this does not independently demonstrate the symbol-cache exclusion on a reuse-positive fixture. Twelve focused performance contract checks passed (three each at 0, 32, 64 and 96), plus one real-file cancellation check at mask 32: cancel after SavedGraphics reporting starts, assert the retained registry is dropped (13 test passes total).

## Promotion gate

Do not merge the first build. The corrected implementation must preserve the registry through property-set and placement consumers, verify combined property/placement output and cleanup, and demonstrate symbol-cache behavior and provenance exclusion on reuse-positive models. Test repeated baseline/candidate brackets on both large models (plus all small fixtures), retain exact historical artifact digests where options match, record resource usage and cancellation, and assess measured CPU/wall improvements against within-run variance; do not claim general acceleration from mechanism counts alone.

## Corrected/expanded build

The second build fixes the registry cleanup order so property sets and set placement can share the retained registry. Bit 128 skips parameter-definition deep clones that would be overwritten for family owners, and skips materializing definition summary fields only for internal callers that discard the Summary. Public Summary and parameter APIs remain populated. Bit 64 remains a bounded, adjacent shared-graph cache. The separate research-only `RVT_PERF_OVERWEIGHT_BATCHES=1` switch groups adjacent oversized singleton owners only if their full reference vectors match, up to 32 owners; each owner is still meshed/delivered individually. Both research controls are opt-in; default-feature builds do not consult these environment settings.

**Integrity:** 30 corrected-build CLI runs are exact for all three artifacts. 22 standard-option runs match prior stable and research digests, including direct comparison of grouped and ungrouped runs in different directories; 4 no-properties/provenance runs match first-build option-specific digests; 4 combined property-set/placement runs match their corrected-build same-option mask 0. The five public source RVT hashes are pinned. Alongside first-build runs, this is 56 exact CLI runs. No private model data used.

### Corrected performance measurements

Cells remain wall seconds / CPU seconds / peak RSS MiB. Mask 128 removes redundant copies; 160 includes corrected definition retention; 224 includes both caches and 128. No timing gain is asserted for a stage lacking repeated measurements.

| Fixture | 0 | 128 | 160 | 224 |
|---|---:|---:|---:|---:|
| Walls | 0.374 / 0.372 / 29.9 | 0.286 / 0.287 / 29.9 | 0.334 / 0.362 / 30.1 | 0.241 / 0.244 / 30.3 |
| Rooms/doors/windows | 1.159 / 1.166 / 64.2 | 1.169 / 1.184 / 64.4 | 1.022 / 1.029 / 64.4 | 1.106 / 1.113 / 64.2 |
| Wall joins | 0.339 / 0.339 / 31.1 | 0.286 / 0.280 / 31.0 | 0.378 / 0.375 / 31.4 | 0.317 / 0.316 / 31.3 |
| Concrete housing | 53.982 / 60.386 / 957.2 | 52.582 / 58.054 / 985.6 | 48.630 / 53.568 / 997.8 | — |
| Concrete office | 61.067 / 73.831 / 1056.0 | 61.344 / 74.721 / 1068.3 | 62.574 / 75.890 / 1061.9 | — |

Definition retention removes one native walk again, in all five fixtures; bit 128 alone leaves native walk count unchanged. The housing 160 result is promising (lower wall and CPU than 0 on this run), but the office 160 result is slower; no blanket acceleration claim. Corrected 224 was checked on the three small fixtures and opt-out/provenance paths only, not timed on the two large models.

### Oversized shared-closure experiment (independent switch, mask 0)

| Fixture/run | Grouping | Wall / CPU / RSS | Native walks | Closures grouped | Singleton batches avoided |
|---|---|---:|---:|---:|---:|
| Concrete housing | Off | 53.982 / 60.386 / 957.2 | 139 | 0 | 0 |
| Housing grouped | On | 45.207 / 50.354 / 982.7 | 131 | 3 | 8 |
| Housing grouped repeat | On | 49.922 / 55.518 / 958.1 | 131 | 3 | 8 |
| Housing reference repeat | Off | 49.694 / 54.690 / 965.0 | 139 | 0 | 0 |
| Concrete office | Off | 61.067 / 73.831 / 1056.0 | 125 | 0 | 0 |
| Office grouped | On | 59.508 / 74.127 / 1058.4 | 125 | 0 | 0 |

Housing: 53.982 → 45.207 s wall (-16.3%), 60.386 → 50.354 s CPU (-16.6%), with peak RSS 957.2 → 982.7 MiB (+2.7%). This mechanism avoids 8 extraction walks (139 → 131) in 3 groups, independent of the adjacent-cache mask, while preserving byte-identical outputs. Office groups nothing and stays at 125 walks; its timing differences are not attributable to grouping.

Two-run housing medians, ungrouped → grouped: 51.838 → 47.565 s wall (-8.2%), 57.538 → 52.936 s CPU (-8.0%). The grouped rows share the exact mechanism counts. The slower grouped repeat (49.922 s) is nevertheless slightly slower than the faster ungrouped repeat (49.694 s); timing still overlaps. This is promising evidence for this fixture, not a proven universal speedup.

### Additional correctness checks

| Configuration (rooms/doors/windows) | 0 | 32 | 128 | 160 | 224 |
|---|---:|---:|---:|---:|---:|
| Rooms, no properties | 0.744 / 0.764 / 56.4 | — | — | — | 0.944 / 0.939 / 56.0 |
| Rooms, provenance | 0.856 / 0.860 / 57.0 | — | — | — | 1.068 / 1.076 / 57.0 |
| Rooms, properties + placement | 1.134 / 1.147 / 64.6 | 0.842 / 0.856 / 64.3 | 0.943 / 0.956 / 64.4 | 0.980 / 1.027 / 64.3 | — |

All four combined property/placement rows are exact; bits 32 and 160 retain then hold the registry through both consumers, remove one native walk (49 → 48), and release it after placement. No-properties and provenance (the latter with the independent grouping switch enabled) remain exact across builds and do not retain or reuse caches in this fixture. The provenance test still cannot demonstrate reuse-positive symbol/grouping exclusion, because the rooms fixture has no such opportunity.

Public research Summary/parameter contract: mask 0 versus 128 on `12_Rooms_Door_Windows.rvt`; byte comparison passed (1,441,548 bytes, SHA256 `6fd5a1b8863585c9ec5ad3172fa84502c9cbff44f7926de8f7d4a245011bf432`). Corrected-build focused tests: 18 passes; the real-file cancellation check also passed (19 total).

### Decision

Keep these changes on the research branch. Oversized same-closure grouping is the strongest measured performance mechanism in housing, with a small observed RSS increase in the first pair. Verify on more large/MEP-heavy inputs, compare public artifact and parameter semantics, exercise provenance on a reuse-positive fixture, and establish memory/cancellation bounds before any default change. Parameter-copy elimination and definition retention are correctness-validated here but must still pass a repeatable multi-model performance gate. Do not promote mask 96/224 based only on combined results. Continue measuring separate components and prioritize genuinely duplicated partition/framing work.

The saved-mesh stage specifically improved on both housing pairs: 14.847 → 10.482 s and 14.791 → 11.895 s. The overall repeat overlapped because other stages vary. This demonstrates avoided work rather than a universal conversion-time guarantee.

## Next isolated workstreams

- Integrate and benchmark the prepared adaptation of upstream [#2540](https://github.com/DrunkOnJava/rvt-rs/commit/1af60de5638cdf421889e9746a3e73ae084534a4) (parallel native records, 127/127 byte-identical exports reported upstream). Test fixed worker counts, caller/callback ordering, resource budgets, and cancellation on the fork. It is separate from the cache patch and has not yet been compiled on the fork.
- Review the independent partition-byte-search changes only after the native core passes; bound temporary hit-index memory. Test writer-only property/direction interning inspired by [#2609](https://github.com/DrunkOnJava/rvt-rs/commit/23ff35e348728e96d39f19aa044a51f5fb6f4c8c), using semantic graph equivalence rather than byte-identical IFC (rewritten entity references). Neither is yet enabled.
- Add a source-tagged element/material/mesh-part color sidecar as a separate product feature, using existing native material RGB and transparency; do not present generated category palettes or view-specific color overrides as native values without evidence.
