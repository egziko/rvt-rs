# Existing fast-alloc feature — GNU worker screen (held)

No runtime source/default feature change, no allocator binary promoted,
no deployment. This is an isolated engineering experiment following the
cold-partition screen and the original P0 recommendation to test
the upstream allocator feature as a separate build.

## Exact build and scope

The exact verified final wall-quantity source was used for both builds;
normal baseline SHA-256
`4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59`.
Only the existing `--features fast-alloc` option was enabled in a separate
build target. Candidate executable SHA-256
`1c39bd7dc3a6d71f6a50cf9df009f58f604b173b283692cec42736874a300416`.
Locked Rust 1.101.0 (4fe83d837), GNU Linux x86-64 dynamic glibc build,
C compiler Debian GCC 14.2.0-19, build completed in 3m17s with one
previously existing unused-qualification lint. No `unstable-research`
feature or source change.

```sh
cargo build --locked --offline --profile ci --features fast-alloc --bin rvt-ifc -j4
```

Exact Cargo.lock SHA-256
`6d0f4ea431c8e30ab57fbf079783f6ddd5434516dc33b23b189294203ca981c1`.
Already locked and offline-verified package archives:
- `mimalloc` 0.1.52,
  SHA-256 `2d4139bb28d14ad1facf21d5eb8825051b326e172d216b39f6d31df53cc97862`
- `libmimalloc-sys` 0.1.49,
  SHA-256 `6a45a52f43e1c16f667ccfe4dd8c85b7f7c204fd5e3bf46c5b0db9a5c3c0b8e9`

The source's release workflow enables `fast-alloc` for musl Linux builds;
those speed observations do not establish an improvement on the GNU
BIMCollect test-worker lane. The worker's existing environment allowlist
does not inherit allocator overrides. This benchmark likewise removes
`MIMALLOC_*` from the child environment. Distribution of a future candidate
would require the exact MIT notices from both wrapper/sys and the bundled
C mimalloc code v3; no candidate binary is distributed here.

## Actual conversion screen

One excluded warm-up A/B, then two independent measured A/B and B/A pairs,
no concurrent compilation/timing. All 6 actual CLI invocations succeeded
with identical four-artifact SHA-256 and lengths, using fixed epoch
946684800, full geometry, property sets, recovery, diagnostic/provenance,
takeoff and color-report flags.

Pinned public licensed Nordic 2024 HVAC model, 89,026,560 bytes, SHA-256
`7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba`.
Only aggregate metrics and artifact hashes; no project bytes.

| pair | baseline wall s | allocator wall s | baseline CPU s | allocator CPU s |
|---|---:|---:|---:|---:|
| warm-up (excluded) | 26.303 | 23.424 | 29.791 | 27.012 |
| AB | 24.212 | 27.196 | 27.790 | 30.998 |
| BA | 25.167 | 25.618 | 28.736 | 30.554 |

Measured median candidate changes against the same-source default allocator:
**wall +6.96% slower**, **CPU +8.89%**, **peak RSS +2.38%**.
The warmup's apparent advantage does not reproduce and is not a performance
qualification. The candidate is held; no broader parity, malformed-input
or release admission claim follows. Preserve the verified normal default
allocator and matching worker binary/package. Source, output geometry,
quantities and admission policy remain unchanged.

See [RESULTS.json](RESULTS.json). To reproduce with exact built binaries and
the pinned public source, run [benchmark.py](benchmark.py). Do not use this
screen as authorization to change worker production behavior.
