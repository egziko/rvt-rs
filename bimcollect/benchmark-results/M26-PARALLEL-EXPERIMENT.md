# M26: experimental parallel native graph decoding — exact selected outputs, no qualified speed gain

**Do not promote.** This was an isolated research-only feature build, not a
change to the validated M24 runtime or a production worker configuration.

The independently reviewed bounded patch starts with up to four queued pure
graph decodes, at most 512 KiB aggregate body bytes (128 KiB per record) and
400,000 summed graph value/object allowances. Larger or special records stay
serial. Worker-local plan caches and original caller record emission retain
the old native graph semantics. A final source adjustment delays each
projection selector until any required previous queue flush has occurred.
Unmeasured arbitrary public callback side effects/panic-hook timing remain
outside this experiment; the queue bound is not a hard allocator or
wall-clock cancellation limit. Use only explicitly opted-in internal CLI
experiments. The ordinary/normal deployment is unchanged.

Actual isolated feature build succeeded using the locked Rust 1.101.0 CI
toolchain. Exactly one of 286 pinned source files changed. Candidate feature
SHA-256 `e716b44c1b7d1b4eb81393d94509d81f4369ddb97486d31e322b9c5a110d02e2`;
candidate native source SHA-256
`461f5dfc08986a98b70b813476e81e9f5fdff07da63b757cc5a83eba15d420c0`.
The M24 baseline feature SHA-256 is
`8e75d77d49ed0734b1266f8931607fa9459d9437194b40d5f1837ed01b2cefaa`.

## Native ordered probe results

For 14 configurations (42 fresh worker-1/2/4 subprocesses) on three pinned
public models, the emitted record count, full ordered serialized Record
digest, complete Summary digest or cancellation/refusal status digest all
matched. Real native parallel batch events were observed under both
experimental worker options:

| public model / graph pass | emitted record count | worker 2 / 4 batches |
|---|---:|---:|
| 2027 MEP, native 102 projected/full | 10,007 | 50 / 50 |
| 2027 MEP, native 102 normal metadata extract | 10,007 | 50 / 50 |
| 2027 MEP, native 103 full | 10,007 | 8 / 8 |
| 2024 office, native 102 projected | 72,798 | 485 / 485 |
| 2024 office, native 103 projected | 72,798 | 460 / 460 |
| 2024 housing, native 102 projected | 20,485 | 155 / 155 |
| 2024 housing, native 103 projected | 20,485 | 166 / 166 |

The low graph budget, group budget refusal, exact early cancellation
prefixes, and extra/raw body serial controls also agreed. The explicit
first-emitted-record cancellation of an active batch matched worker 1/2/4
record prefixes exactly: native 102 canceled at 389 emitted records,
native 103 at 561, actual batch events 0/1/1. This tests cancellation prefix
and error determinism, not a hard cancellation latency or arbitrary API
side effect equivalence.

## Actual CLI qualification

Sixteen M24 known-output CLI controls (2027 MEP property sets on/off and
structure recovery on/off, each unset/1/2/4) matched all 64 artifact hashes.
Six office/housing combined property and placement controls (worker 1/2/4)
matched all 24 fresh M26 baseline-profile artifact hashes. The pinned
M23 71-valve selected review with no ambient worker switch matched four
artifacts. Nine malformed CFB controls (three existing public-derived test
fixtures by three settings) and three ambient worker switch review requests
refused before any output. Total actual qualification: 23 positive
conversions and **92/92 artifact hashes**, twelve refusals. No complete
new normal release parity or full historical 26-case feature regression is
claimed, because this experimental code is not a release candidate.

The single combined-option qualification times were observational only:

| public configuration | worker 1 wall / CPU s | worker 2 wall / CPU s | worker 4 wall / CPU s |
|---|---:|---:|---:|
| housing | 28.92 / 30.78 | 29.54 / 31.30 | 31.64 / 33.58 |
| office | 45.80 / 50.15 | 47.00 / 51.45 | 46.23 / 50.85 |

## Quiet two-pair same-binary screen

One parent-approved housing combined-option ABBA screen used worker 1 vs 2,
with frozen binary, source, options and epoch. Six conversions (two warmups
plus four paired measured runs) matched all 24 artifact hashes. One job at a
time, same affinity nine CPUs; initial host load 0.67/0.95/1.14, final
1.10/1.03/1.13. No user model or production server benchmark involved.

| metric | worker 1 median | worker 2 median | median paired delta | individual paired deltas |
|---|---:|---:|---:|---:|
| Wall seconds | 29.1520 | 29.3510 | +0.68% | -0.31%, +1.68% |
| CPU seconds | 30.8232 | 31.1081 | +0.93% | -0.05%, +1.90% |
| Peak RSS KiB | 1,055,222 | 1,036,876 | -1.74% | -1.67%, -1.81% |

The two measured pairs show mixed wall/CPU directions and no joint ≥5%
benefit. Worker 2 RSS was slightly lower on this screen; no general memory
or throughput guarantee follows. Stop rather than spend a broader benchmark
matrix on an unqualified optimization. The full actual artifact total is
**116/116** across qualification and screening. The bounded tiny batches
make real parallel progress in isolated native passes, but the full
conversion did not show a qualified advantage. A future independent design
should examine thread creation and per-batch cold plan construction, or
more selective partition/record work, not generalize this timing result.

The sanitized JSON includes exact source/binary digests, native probe
counts/digests, actual CLI hashes, controls and detailed paired metrics.
The experiment patch and scratch probes are reproduction material only;
do not apply the rejected optimization to the validated runtime branch.
