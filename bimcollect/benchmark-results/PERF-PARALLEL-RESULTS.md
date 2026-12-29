# Bounded native parallel decode: exploratory performance pass

Adaptation of upstream #2540, on the separate performance experiment branch. One locked Rust 1.101.0 CI-profile research build (7m38s). Native workers explicitly requested; default 1, bounded by available parallelism (9 CPU affinity). Mask 0, overweight batching off, fixed SOURCE_DATE_EPOCH=946684800. Only public fixtures; no production changes.

| Fixture | 1 worker s | 2 workers s | 4 workers s | 8 workers s | 1 → 4 RSS MiB |
|---|---:|---:|---:|---:|---:|
| 01_Walls | 0.254 | 0.478 | 0.341 | 0.299 | 30.5 → 31.1 |
| 12_Rooms_Door_Windows | 1.161 | 0.887 | 0.812 | 1.144 | 64.9 → 69.3 |
| 18_WallJoins | 0.329 | 0.410 | 0.308 | 0.474 | 31.7 → 32.2 |
| RE1-Architecture | 3.463 | — | 2.903 | 2.874 | 116.5 → 119.5 |
| RE1-Electrical | 4.724 | — | 5.190 | 5.416 | 193.9 → 204.0 |
| RE1-Mechanical | 1.692 | — | 2.391 | 1.999 | 92.5 → 111.4 |
| RE1-Plumbing | 1.903 | — | 1.890 | 1.756 | 90.1 → 95.5 |
| housing | 63.179 | 61.491 | 56.373 | 58.373 | 979.1 → 1018.8 |
| office | 68.806 | 74.386 | 74.715 | 67.179 | 1056.0 → 1060.2 |

All 32 conversions produced identical IFC, diagnostic and takeoff SHA256 to the one-worker run on the same fixture. The five historical source fixtures (20 conversions) also exactly match prior stable hashes, including all quantities. RE1 fixtures (12 conversions) have no historical stable hashes or explicit Revit IFC dimensional Qto; this validates cross-worker output identity, not quantity correctness.

Housing was 10.8% quicker with 4 workers in this single pass; office was 2.4% quicker only at 8 and slower at 2/4. Mechanical and electrical cases regressed at higher counts. CPU and RSS results are in JSON. Prior large-model variability was 8–9%, and the class-plan refactor also runs in the one-worker mode, so no general speedup is established. Retain in experiment branch; do not promote to stable or enable by default.

The core batches have byte/count/work caps; oversized records are processed on the coordinator; callbacks and resource-budget notes preserve input order. No optional native scanning, allocation or IFC sharing changes were evaluated here.

Use: python bimcollect/benchmark_ablation.py --binary target/ci/rvt-ifc --out-dir results --masks 0 --workers 1 2 4 8 -- model.rvt. For historical fixtures additionally pass --historical-baseline bimcollect/benchmark-results/PERF-ABLATION-RESULTS.json. Repeat reversed-order trials before attempting promotion.

## Ordered callback and recovery contract

21/21 real-model checks passed: Rooms/Doors/Windows at 1/2/4/8 workers and RE1 Architecture at 1/4/8. Full record payload including metadata, diagnostics, and raw body matched across worker settings (38 and 127 selected records). Callback errors at 1, 3, 63, 64 and 65 (where the selection is large enough) were delivered exactly once; fresh and reused handle recovery reproduced the applicable cold/warm results. A cold-vs-warm RE1 Summary difference was traced to the pre-existing record index pruning two irrelevant partitions (83/84); cold and warm record payloads and every non-traversal field were identical, and the retained partition statistics matched exactly.
