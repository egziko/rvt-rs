# M25 B: same-source cached table reuse — exact outputs, no demonstrated speed benefit

**Decision: do not promote the isolated candidate as a performance improvement.**
The candidate changes only two local acquisitions in the native 2027 shaft
guard: retain the existing per-file immutable `Arc<Vec<ElemRecord>>` and
`Arc<BTreeSet<u32>>` accessors instead of cloning the records and rebuilding
the ID set. The ordinary slab scan already primes both caches; the declared
ID cache is derived from the same record cache. The cache setter call sites
are the corresponding initializers. No changed owner, geometry, quantity,
classification, routing, or guard criteria; no new cache storage retained.

The actual source probe established 9,069 distinct current 40-byte records,
10 floor IDs and one shaft on the 2027 structure, and 17,833 records, one
floor ID and zero shafts on the 2027 office holdout, with zero unread
source streams. For an eligible guard call, the former owned deep copy and
fresh set imply the following payload lower bounds (not heap or RSS
measurement, and not proof that a guard is reached in every model):

| Public source | Record vector struct bytes | Nested raw payload bytes | Set key payload bytes | Copied/allocated payload lower bound |
|---|---:|---:|---:|---:|
| structure 2027 | 580,416 | 362,760 | 36,276 | 979,452 |
| office 2027 | 1,141,312 | 713,320 | 71,332 | 1,925,964 |

An isolated M24-v2 source checkout verified all 286 frozen source pins; only
`src/research/partition_schema_mvp/slabs.rs` differs. Rust 1.101.0 locked
CI feature build succeeded. The candidate exact binary SHA-256 is
`dbbff6866aff0b1e640162dd0869e2f1e2586fbd95797de872afb62c078aaa1f`.
The baseline exact M24 feature SHA-256 is
`8e75d77d49ed0734b1266f8931607fa9459d9437194b40d5f1837ed01b2cefaa`.

Untimed same-option CLI on the 2027 structure both recovery modes and the
2027 office no-shaft control passed all 12 artifact hashes. Then the
quiet-by-team-confirmation screen ran A/B warmups and A–B/B–A timed pairs
for each configuration: six warmups and 12 timed conversions, every run
four artifact hashes matched the same M24-v2 exact expected hashes.
Measured and warmup artifacts total 72/72; plus untimed controls, 84/84.
No raw model/IFC output is published.

Two-pair screen (median **paired percentage change**, candidate vs baseline):

| 2027 configuration | Wall | CPU | Peak RSS | Interpretation |
|---|---:|---:|---:|---|
| structure recovery ON | -0.34% | +3.26% | +0.24% | mixed pair directions |
| structure recovery OFF | -3.72% | -1.37% | -0.16% | mixed directions; baseline wall range 16.7% of median |
| office holdout, no shaft | +5.57% | +5.53% | +0.16% | both pairs slower; screens above 5% wall/CPU |

The fixed target improvement gate is at least 5% repeated simultaneous
wall and CPU gain, with no >5% median regression on controls and
nonincreasing excessive RSS. Neither target passes, RSS reduction is
not established, and the no-shaft control screens in the wrong direction.
The office result is only a two-pair screen, not a conclusive regression
causal attribution or magnitude. Timing variability and code generation
layout effects may be greater than a small allocation change. Load
before/after was approximately 1.19/1.13 over nine allowed CPUs, no other
team heavy work, and 1.65GB free disk after the run. The screen did not
measure server cold/p95 or actual workload concurrency. Do not extrapolate.

All exact source pins, payload probe aggregate, untimed control hashes,
paired timings/stages/RSS, fixed feature/normal historical gate references,
and benchmark methodology are in the sanitized aggregate. Candidate A is
not included. No change to the normal production branch or qualification.
