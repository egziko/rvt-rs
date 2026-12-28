# P0 performance investigation — first slice

The same pinned RVT inputs, native Linux x86_64 machine, Rust 1.101.0,
locked CI profile and default feature set were used for baseline and
candidate. The baseline is M2 plus timing instrumentation only.
The candidate combines byte-slice DEFLATE input, SIMD gzip-marker search,
dense bounded u16 tag lookup, deferred diagnostic recount, a fast negative
check before quote-aware STEP numeric validation, and avoiding excess
mesh workers/unused progress mutexes. No geometry or properties were disabled.

Run the [benchmark driver](../benchmark_performance.py) with candidate-first
and regular order and at least three repetitions per fixture for a stable
performance comparison. This initial comparison used one paired run per
fixture, plus a reverse-order repeat on housing.

| Public RVT fixture | Baseline wall | Candidate wall | Time change |
|---|---:|---:|---:|
| Walls (0.46 MB) | 0.164 s | 0.161 s | −2.3% |
| Rooms/doors/windows (2.96 MB) | 0.833 s | 0.759 s | −8.8% |
| WallJoins | 0.207 s | 0.180 s | −13.0% |
| Concrete office (64.62 MB) | 48.83 s | 41.83 s | −14.3% |
| Concrete housing (99.50 MB) | 36.15 s | 39.00 s | +7.9% |
| Concrete housing, reverse order | 37.14 s | 40.90 s | +10.1% |

The housing two-pair medians are 36.65 s vs 39.95 s (9.0% slower).
This is a regression, not a general acceleration. Initial office-only
baseline profiling was 45.50 s, so the size of the observed office
improvement is provisional. RSS stayed nearly unchanged on these
models (about 1.0–1.1 GiB on the two big files).

Every paired run, including the housing repeat, produced **byte-identical
IFC, diagnostics JSON and takeoff JSON**, at a fixed source timestamp.
The plain opt-out smoke test on the walls fixture also matched.
Three focused integration tests, linked against the optimized build,
passed (marker equivalence on adversarial inputs, raw DEFLATE consumed
bytes and cap equivalence, IFC non-finite guard and literal names).
No security limits or cancellation checks were removed.

## Where time goes

First-pass baseline profile of the two large public models:

| Stage | Office | Housing |
|---|---:|---:|
| Decode and build | 30.34 s | 24.47 s |
| Saved graphics/meshes | 7.21 s | 10.04 s |
| Revit parameter sets | 5.69 s | 3.71 s |
| STEP serialization | 1.36 s | 0.35 s |
| Total | 45.50 s | 39.14 s |

Decode/build is about two-thirds of wall time; writing IFC is a small
fraction. Total CPU time was only about 1.05–1.11 times wall time in
this first profile, even though saved-mesh conversion already uses
multiple workers. Increasing mesh threads alone is unlikely to solve
the main bottleneck.

The office candidate improved decode/build and saved meshes in the
paired run. Housing decode/build was slower on both runs; no attribution
to a particular optimization is proven. Crucially, aggregate time
must not hide that regression.

## Decision and next engineering work

Keep the stable development branch's timing/benchmark infrastructure.
Keep the combined acceleration patch on the `bimcollect-perf-experiment`
branch until ablation identifies and removes the housing slowdown.
Do not merge the experimental optimizations into the default development
branch just because one model is faster.

1. Use the upstream native pass ledger (`probe_pass_ledger`) to rank
   duplicate native record/definition walks and reinflated partition
   bytes, then isolate decode/build sub-phases. Measure across both big
   models, rather than guessing from the combined export timer.
2. Isolate each optimization (buffered vs slice decompression, marker
   search, tag index, recount/worker management) on both CPU time and
   wall time. Keep only changes that achieve the multi-model gate.
3. Build a shared small record locator/index; combine compatible
   parameter/geometry scans and reuse decoded state across format
   exports. Never retain all heavyweight graphs without a memory cap.
4. Prototype bounded parallel partition inflate/framing: one controlled
   CFB reader, independent owned input buffers for workers, capped
   in-flight bytes, stable ordering, preserved budget and cancellation.
   Benchmark 1/2/4/8 workers on native multi-core machines; avoid
   unbounded threads and preserve the browser's single-threaded path.
5. Test a faster DEFLATE backend and allocator as independent deployment
   experiments, not hidden correctness-changing defaults; the upstream
   Linux release already enables `fast-alloc`. Re-check raw member
   consumption, truncated streams and output limits. Measure memory on
   larger authorized input files before claiming >1 GB support.

All models are public and hash-pinned. The private-client validation
gate stays pending. This is a CPU investigation on one execution
environment, not a production benchmark guarantee. See
`PERF-RESULTS.json` for full machine-readable samples.
