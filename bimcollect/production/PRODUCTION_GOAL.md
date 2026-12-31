# Goal: reliable RVT conversion for production use

**Keep working until the converter is independently qualified for its intended
scope and can be integrated without silently damaging estimates or models.**
This is a product release goal, not permission to switch production traffic.
The existing converter remains the default and fallback until qualification
and authorized staged rollout.

## Definition of done

| Gate | Required evidence |
|---|---|
| Native extraction | No unaccounted source element lost within the supported export scope; unique stable native/IFC identity, expected classes, placements, levels, openings and material links. Legitimate nonphysical records and assemblies carried by parts must be accounted separately. |
| Geometry | No unresolved required-body box substitutions, missing bodies, opening cuts or contradictory closure claims in the promoted scope. Actual independently sampled bidirectional reference surfaces must meet a declared per-class tolerance; never treat a coarse reference tessellation or source-only mesh as a proof of authored geometry. Nonzero source triangles, native trim stations, material associations and topology preserved. Kernel and actual application viewer regression required. |
| Quantities | Expected estimating-profile coverage >= 99% overall and for present core classes; count only positive exported IFC quantities toward coverage. Exact set/name/unit associations, correct source provenance, no review-only values promoted. Against matching reference quantities, all promoted values within 1% or measured absolute SI tolerance, with any definition mismatch explicitly documented and withheld rather than invented. |
| Correctness | Parseable IFC4, unique valid root GUIDs, no missing STEP definitions/references, dimensional SI units, independent IFC schema attribute validation, sidecar identity/value agreement and exact architecture/MEP/structural regression outside intentional changes. Full schema WHERE rules and topology/closed-solid accuracy are additional checks, not implied by the attribute pass. |
| Reliability & security | Pinned binary/toolchain/dependencies, immutable job input, unique local staging, no shell interpolation, bounded timeout/memory/disk/concurrency, no untrusted environment flags, atomic result publication, no stale output reuse. Fallback on all refusals, failures, timeouts or unsupported inputs. No user data sent to external validators or public benchmark artifacts. |
| Performance | Compare end-to-end parsing/conversion and gate time, peak RSS, IFC bytes, and job throughput with both the prior fork build and incumbent workflow. Repeat AB/BA with fixed arguments, quiet machine, and exact intended output comparison. No >5% repeated median regression for supported baseline cases without a documented accepted tradeoff. Peak budgets from the actual worker configuration; p95 and concurrency on representative project sizes before traffic shift. |
| Workflow | Test worker integration, shadow conversions and compare results with incumbent; existing queue/job state/storage/auth/quota untouched. Explicit limited canary enablement, failure observability and rollback; no production traffic change before live test-VPS verification and release authorization. |

These are release targets, not claims about the current implementation.

## Safe admission contract

The local `acceptance_gate.py` independently checks artifact consistency and
only admits an **exact RVT source digest + exact converter digest + exact four
artifact digests** that an authorized release operator has entered into a
trusted policy after matching-reference and viewer qualification. The gate's
positive digest match is not proof that the release operator's evidence is
true. Qualification evidence is a SHA-256 pointer to the offline paired
reference/visual/acceptance report and must be retained in private release
storage. Do not generate allowlists from unvalidated outputs.

Example policy starts fail-closed with an empty qualification allowlist and
zero placeholder converter digest. Replace that digest with the verified
binary for shadow runs; no actual source is admitted. Preserve the exact
canonical file name, epoch, arguments, pinned dependencies, and binary when
producing any candidate qualification artifact. Policy review and approval
are separate from producing outputs. Explicit per-policy thresholds and
allowed warnings may only be adjusted with documented evidence; unknown
diagnostics, research review geometry, malformed inputs, resource-budget
exhaustion, inconsistencies and digest changes fall back.

An exact-source gate is intentionally the **first** safe canary, not general
production qualification of arbitrary RVTs. To eventually admit unseen
projects, extend native source coverage, establish representative per-version
and per-discipline validation, test the actual viewer, define and prove a
bounded general capability policy, and separately review its safe promotion.
Do not remove source binding merely because test runs succeeded.

Time and resource budget exhaustion should retain the incumbent provider;
the worker's overall timeout must leave enough time for fallback. Artifact
identities and status are job-private, and no per-model geometry or source
data should be logged in public telemetry.

## Milestone tracking

1. Native mesh compaction and renderer winding correction on the exact M20
   public review scopes. Preserve all independent source and IFC regressions.
2. Remaining mixed-trim fixture source repair; distinguish source-complete
   from actual reference-qualified and actual IFC exported.
3. Missing standardized quantities, with same-save reference positives,
   raw parameter ownership and negative holdouts before promotion.
4. Stable default converter + shadow adapter + local fail-closed quality
   policy. Keep research code behind the review feature.
5. Broader real model corpus and actual incumbent comparisons; test VPS
   execution; matching private RVT/IFC pairs and viewer validation.
6. Only then limited test canary; monitor acceptance and fallback, improve
   until all required gates pass. Production rollout remains a separate release decision.

## Current known blockers inherited from M20

- 15 source-complete sink surfaces exported through the native opt-in path;
  no general default qualification. One exact downstream kernel winding
  failure and excessive triangle density remain under repair.
- 46 of 66 additional complex fixtures source-complete, none of the sampled
  reference comparisons independently passed the strict 1 mm gate. 20 mixed
  fixtures require source trim repair.
- Public and private estimating-profile coverage is not 99% across the
  required classes. Missing and review-only quantities must stay visible.
- Current cloud browser cannot load the WebGPU viewer. Actual hardware
  viewer and test VPS verification are outstanding.
- Native release support is partial. The source and IFC test corpus has
  matched public pairs; representative paired private Revit reference exports
  and actual incumbent performance are still required for production claims.

## M21 progress

The exact selected public native surface review now passes all 15 external
kernel and semantic gates, with 29.39% fewer source triangles and zero
meaningful reversed exact position triples under the existing policy.
29 validated missing standard opening perimeters, 12 default cross-version
regressions and 15 non-feature release-parity cases passed. The optional
guarded pilot has 37 local protocol/staging/quality tests and the exact-file
preflight. The [M21 results](../benchmark-results/M21-RESULTS.md) distinguish
these achievements from the still-unqualified general production goal.
A new corpus exposed ramp classes and a swept-solid body failure, and
includes independent native reference defects; no broad quantity rule is
promoted. The next work follows the existing release gates; no live
production provider has been changed.

## M22 progress

Actual scoped 2026 native opening repair restores the previously erased
reference wall without changing its three existing standardized quantities.
Four true ramp flights and six landings match explicit source-owned native
IFC overrides, with native intrinsic parameter preservation and exact
other geometry. 22 additional verified 2027 window Perimeters, 50 older
Area metadata values with explicit reference-convention scope, 28 beam
refusal diagnostics and strict DIFAT repair controls passed. 12 ordinary
feature-capable regressions remain qualified; 436 Rust library tests and
all feature test targets compile, and 810 Python tests ran with two skips.
Normal non-feature parity also passed 24 positive cases (96 artifact hashes exact) and 13 actual refusal controls. The new realistic MEP source remains not qualified for
accuracy: 86 valve approximations and the candidate/vendor identity
namespace need source-proven resolution. See [M22 results](../benchmark-results/M22-RESULTS.md).
