# BIMCollect Models Manager: test integration acceptance

This is a handoff to the authorized test-host operator/Codex, not an
implementation in the private BIMCollect repository or an approval to deploy.
Read the existing [host contract](../../production/README.md) and
[production goal](../../production/PRODUCTION_GOAL.md) first. The incumbent
remains default and authoritative. The local self-build recipe is shadow-only
and cannot publish an IFC or qualify a source.

## Operator and software boundaries

- Add server/operator-controlled `disabled` (default), `shadow`, and a
  separately authorized future `qualified-canary` mode to Models Manager.
  No client-supplied converter path, mode, policy or flags. Preserve
  existing application authentication, authorization, quota, project/model
  identifiers, storage permissions, retrieval, progress, retention and
  incumbent settings. Only normal .rvt conversion is eligible; RFA, DWG,
  links and other routes remain incumbent.
- A shadow task is bounded, low-priority engineering work under the same
  job correlation; not a second billable user job. It must not block the
  incumbent SLA or change the result. Reserve adequate incumbent time
  before any native-first attempt in a future canary.
- Use one immutable authorized input object version and SHA-256. Snapshot
  into a private trusted per-job/per-attempt directory, fresh output
  pathname absent, no concurrent writers. Do not send models to an external
  validation service. Keep intermediate evidence private under the
  existing access/retention policy. No raw model-derived data in public
  logs, no publication of private model IDs or hashes.
- Verify the entire runtime pin, including binary, policy, gate, imported
  sibling modules, interpreter, ABI/native dependencies and available
  verified dependency manifest. A fresh local build with another digest
  is not the measured binary and has zero qualified sources. Install
  verified upstream dependencies privately; do not distribute a new
  dependency wheel or image before corresponding-source/notice review.
  See [dependency provenance](../m64-schema-validator/DEPENDENCY-PROVENANCE.md).
- The Node process should use an absolute trusted interpreter and script,
  `spawn` with `shell:false`, an explicit argument list and minimal
  environment. Drain bounded machine-readable event output; never use an
  event or a returned filename as proof that a job completed.

## Exit handling and safety

| Wrapper result | Test worker / application handling |
|---|---|
| 1 host/config/pin/publication error | Preserve incumbent; operator alert when configuration-related. If cancelled, do not launch fallback. |
| 2 unsupported/failure/mismatch/timeout/cancellation/refusal | Incumbent remains authoritative if not cancelled; cancellation terminal. |
| 3 admitted in shadow | Keep incumbent; shadow-only metric, no output. Empty policy cannot produce this deliberately. |
| 0 admitted and atomic output created | Only for separately authorized exact-file canary. Require verified fresh regular file, expected approved size/digest and current non-cancelled durable job lease before upload/commit. Never possible in this empty-policy recipe. |
| any nonzero with output, rollback failure, foreign/stale output, malformed state | Quarantine whole attempt, never upload or reuse target for fallback. |
| abnormal exit/signal or no terminal event | Inspect actual exit code/signal/output and quarantine inconsistent state; do not treat event as authoritative. |

Use durable atomic job state/lease and idempotent authoritative storage
commit to prevent duplicate completion or stale retries. A durable wrapper
publication may win a cooperative cancellation race; discard it if the
application's authoritative state is cancelled. On cancellation, stop
descendants and do not retry the incumbent. Treat SIGKILL/host crash as
outer-supervisor cleanup: the wrapper alone cannot guarantee cleanup.

The VPS/container supervisor must independently enforce CPU, memory,
PID, ephemeral disk (including total/inode limits), per-file, wall time
and bounded concurrent attempts. Use non-root, no network, read-only
runtime/policy, capabilities dropped and no privilege escalation. Kill
the whole process cgroup/container on deadline or hard kill. Outer job
deadline must exceed conversion + gate + cleanup and retain incumbent
fallback/retry time. Do not substitute a mutable image tag for an
operator-reviewed image digest.

## Required test-host acceptance matrix

| Test | Required observation |
|---|---|
| Disabled route and normal RVT/RFA/DWG | Byte/behavior parity with existing workflow; one billing/job/result. |
| Shadow valid supported RVT, empty policy | Actual converter 0, gate 2, wrapper 2/source_not_qualified; incumbent result remains authoritative; no output/staging. |
| Malformed/unsupported/overbudget and pin mismatch | Deterministic safe fallback (or configuration error), no native publication. |
| Cancel before/during conversion/gate | Terminal cancelled state, no fallback, no process/cgroup or storage leftovers. |
| Hard kill, worker crash, stale target/retry | Cleanup/quarantine; no foreign output accepted or reused; idempotent authoritative state. |
| Concurrent representative small/large jobs | Enforced budgets; no queue starvation, duplicate quota, cross-job artifacts or ACL drift. |
| Shadow performance | p50/p95 conversion, validation and total latency, peak RSS, bytes and throughput at fixed concurrency; compare prior build and incumbent with the same immutable input. Log refusal and resource categories only. |
| Future qualified exact-file canary | Independent verified qualification, deliberate separate enablement; fresh output, correct upload/commit, postcommit cancellation, fallback, idempotency and rollback tested before any traffic shift. |

These are acceptance requirements, not results of an actual VPS or
Models Manager test. The local wrapper smoke cannot exercise job queue,
billing, storage, cgroup lifecycle, WebGPU or real application behavior.

## Model and viewer acceptance

The wrapper intentionally deletes private intermediate artifacts. Use a
separate authorized isolated engineering run of the canonical converter
and gate to retain selected IFC/diagnostic/takeoff/color outputs for
comparison, without changing the wrapper's publication policy.

Start with the [M59 same-save reference preflight](../m59-reference-preflight/README.md).
Require the identical persisted RVT (same revision GUID, save count, phase,
export options and immutable before/after hash) and a native Revit IFC4
Reference View export with base quantities enabled. The wrapper uses an
implicit phase; an explicitly different reference phase is not a valid
qualification. Preflight eligibility is not proof of quantity or geometry
truth. Keep operator evidence in private release storage.

Use real BIMCollect hardware/WebGPU viewer and the existing estimation
workflow: verify import/loading, element identity/classes/placements/levels,
georeferencing/units, intended solid/shape bodies, openings, material/color
and source scope; compare exact native quantities and incumbent output by
class. Do not accept hidden missing/box/review geometry or invent any
quantity. Aim for at least 99% positive required estimating quantities
overall/by present core class and all promoted quantities within 1% or
documented absolute SI tolerance. Quantify coverage, omissions and
unqualified fields independently; default safety refusal remains until
the real environment and exact qualification pass. Production enablement
is a distinct operator decision.

## What is blocked

The private application checkout, authorized test VPS, hardware viewer and
representative exact private same-save native IFCs are not available in
this local research environment. No private code, configuration, user
model or production traffic was changed by this checklist.
