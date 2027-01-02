# M62 cold partition inflate screen (research only)

The exact M61 locked normal GNU build, commit
`74b078d36c7df5f583f70a416c1aec9969cd14fa`, executable SHA-256
`5a5d3d4f3fcdda9f94586f74e2cddef9cd0ca7323b52ab0569300934ee352ad0`,
was tested on the pinned licensed public Nordic HVAC 2024 source
(89,026,560 bytes, SHA-256
`7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba`).
The exact four actual CLI artifacts were preserved; the current full wrapper
conversion measured 26.903 s wall, 30.634 s CPU; decode/build 19.014 s and
native property extraction 3.953 s. See [SCREEN-RESULTS.json](SCREEN-RESULTS.json).
The source is the existing public M59 licensed corpus pin and range restore;
no native values or model content are published.

## Where the cold inflate actually goes

A linked exact M61 production reader census found two partition streams, the
large member stream holding 81,909,757 stored and 522,527,543 inflated bytes,
5,997 header candidates and 5,996 successfully inflated members. The maximum
member is 131,088 bytes. The single production from-stored inflate observation
was 3.2044 s, including its preparation and offset scan. Separate nested
measurements are not additive. The same backend (flate2 1.1.11 using
miniz_oxide 0.9.1, default locked feature) was kept for all screens.

Possible approaches: exact decoder reset, a borrowed slice adapter preserving
the legacy 32 KiB intermediate input boundaries, pre-reservation, and two or
four decode workers per bounded batch. The parallel proof-of-concept uses
256 KiB per candidate speculative cap, 128 candidates per batch and stable
input order, redecoding an over-speculation result with the original cap and
keeping the original aggregate order. It is **not** a shipping candidate:
thread recovery, adversarial and large-resource review would be mandatory.

All nine in-process full stream comparisons checked exact bytes, member
offsets, consumed lengths, chunk ends and shortfalls. Fresh first 2.448 s vs
fresh last 1.292 s; the single-process order clearly confounds comparison.

## Independently isolated process screen

Eight fresh child processes, fixed pinned RVT, in-place preparation matching
the actual reader, no concurrent benchmark. Each returns the full inflated
SHA-256 and ordered (offset, consumed, end) SHA-256, plus byte/count/shortfall
checks. All eight were identical. The public baseline constructor receives
the already prepared bytes, so its aggregate size is computed from prepared
instead of stored size; both limits are far above this positive 523 MB
fixture and the original stored-size cap is checked. No malformed- or
limit-equivalence production claim is made from this positive screen.

| variant | wall s | user + system seconds | RSS KiB |
|---|---:|---:|---:|
| baseline first | 3.139 | 1.22 + 1.91 | 680092 |
| parallel4 with reserve | 1.024 | 1.10 + 0.50 | 692176 |
| reserve512 | 1.597 | 1.00 + 0.58 | 679248 |
| parallel4 | 0.869 | 1.01 + 0.34 | 693216 |
| baseline repeat | 1.306 | 1.00 + 0.31 | 680240 |
| reset | 1.476 | 0.99 + 0.47 | 679964 |
| zero-copy chunked | 1.166 | 0.94 + 0.23 | 680220 |
| baseline repeat | 1.370 | 1.13 + 0.23 | 680132 |

Full evidence: [COLD-SCREEN.json](COLD-SCREEN.json). The first baseline
allocation/page-fault outlier was not reproducible. Relative to the later
baseline, the apparent ~0.5 s best wall improvement (single independent
parallel4 observation) is below 5% of the actual ~27 s conversion, CPU time
is similar, and RSS increases. This is **not** a performance qualification
or a general speed claim. No runtime source change, cap change, backend
switch or speculative parallelism is promoted. Broad earlier slice-DEFLATE
ablation regressed housing: see the existing P0 performance ablation.
Further work should target a larger measured end-to-end bottleneck.

## Reproduction

Link each probe to the exact verified M61 normal Cargo artifacts, e.g.
```sh
python link_probe.py --target /path/to/M61/target-normal \
  --rustc /path/to/locked/rustc --source cold_screen.rs --out /tmp/cold-screen
python run_cold_screen.py --probe /tmp/cold-screen --model /path/to/publicHVAC.rvt \
  --out /tmp/cold-screen.json --order baseline parallel4reserve512 reserve512 \
  parallel4 baseline reset zero baseline
```
Use one benchmark process at a time. CPU ticks are converted from the measured
system clock tick rate. No model/source payload is included in the reports.
