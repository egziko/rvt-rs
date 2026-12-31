# RVT-RS fail-closed host conversion pilot

**Status: integration candidate, not general production admission.** Existing
conversion stays authoritative. The native converter can run alongside it
without replacing user/project state, creating new IDs or changing units.
The quality gate requires exact-file qualification by a release operator;
the committed shadow example has zero eligible sources.

## Callable contract

The host worker supplies a fresh, trusted per-job directory; one downloaded
regular `.rvt` input and an absent, requested `.ifc` output in that directory.
Use the same process interface as other local converters. The application
retains ownership of authentication/authorization, quota, upload/download,
job records, user progress, result TTL, retry and public/private storage
permissions. This wrapper has no network, database, S3 or application
credentials and does not expose a listening service.

Stage a locked `rvt-ifc` release build without `unstable-research`, with the
gate and its sibling quality modules plus a pinned IfcOpenShell runtime.
Install the converter, Python runtime, gate and operator policy as read-only
code/config inside a pinned compatible Linux image. Do not use an upstream
static-musl container for a GNU-linked converter. Record commit, executable
SHA-256, gate SHA-256, policy SHA-256 and image digest. Qualifying a different
build requires a new policy/reference decision. The full image digest binds
the gate's imported sibling modules and Python native dependencies as well
as the script itself.

Run the host command in a fresh job directory:

```sh
/opt/rvt-rs/venv/bin/python /opt/rvt-rs/bimcollect/production/host_convert.py \
  --input "$input" --output "$output" \
  --converter /opt/rvt-rs/bin/rvt-ifc --converter-sha256 "$converter_sha256" \
  --gate /opt/rvt-rs/bimcollect/production/acceptance_gate.py --gate-sha256 "$gate_sha256" \
  --policy /opt/rvt-rs/policy.json --policy-sha256 "$policy_sha256"
```

The worker must pass actual argument values, not concatenate a client
filename into a shell command. If the existing worker supports safe
operator-configured command templates, use its escaped input/output path
placeholders without adding another quoting layer. Do not pass its legacy
converter-specific arguments to this command. This wrapper supports only
`.rvt` → `.ifc`; Revit family `.rfa`, linked-file packaging, DWG and other
jobs stay on the incumbent path. Conversion selection and policy creation are
operator privileges, never arbitrary client flags.

The wrapper:

1. Verifies executable, gate and policy SHA-256, snapshots the stable input
   bytes as read-only `input.rvt` in a private same-filesystem staging dir,
   and uses only a minimal child environment (no research toggles, loader
   overrides, credentials, or inherited timestamp).
2. Runs normal converter options fixed to geometry, Revit property sets,
   quantity recovery, diagnostics, takeoff and color reports, element
   provenance and export decisions. Outputs have fixed names `model.ifc`,
   `diagnostics.json`, `takeoff.json`, `colors.json`; the fixed
   `SOURCE_DATE_EPOCH=946684800` is for deterministic exact qualification.
   Source metadata and units are unchanged.
3. Bounds input size, per-artifact size, converter and gate durations and
   overall attempt duration. Terminates subprocess groups on timeout or
   cancellation. Full CPU/RAM/disk/concurrency constraints must still be
   enforced by the outer job supervisor/cgroup. Native stdout/stderr is not
   returned or streamed to shared application logs.
4. Runs the gate over all four artifacts and the exact staged input.
   Admission requires both gate exit 0 and a strict decision report whose
   input, artifact, converter and policy digests match. Artifacts are
   re-hashed after the gate. Missing, mutable, malformed or refused artifacts
   cannot become the output.
5. By default runs as **shadow**: no IFC is published even if the gate
   admits. Only with explicit operator flag `--admit-qualified` is an
   accepted exact-file output created atomically, without replacing an
   existing output. The last pre-link checkpoint checks the deadline and
   pending SIGINT/SIGTERM. The host's commit point is the successful no-replace
   link and directory fsync. Once this window has durably committed, later
   cooperative cancellation cannot turn the admitted result into fallback;
   the application may still discard the result if the user cancelled.
   Temporary model files and reports are cleaned at attempt end; a postcommit
   cleanup failure keeps the successful result and emits an optional
   `cleanup_warning` on the admitted event. Outer worker cleanup remains
   mandatory for leftovers, crash or hard kill. The guarantee assumes an
   isolated trusted per-job directory, not a hostile concurrent writer;
   rollback checks the linked inode before unlinking, but no atomic
   compare-and-unlink operation exists.

Exit codes:

| Code | Meaning | Application action |
| --- | --- | --- |
| 0 | Exact qualified native result admitted and output created | Verify existence/size, upload, commit job as usual |
| 1 | Host/config/pin/atomic publication error | Incumbent fallback; alert operator for configuration issues |
| 2 | Unsupported, conversion/gate failure, mismatch, timeout, cancellation, missing quality evidence | Preserve incumbent route; distinguish actual user cancellation from retry |
| 3 | Gate admitted shadow conversion; no output published | Keep incumbent result, collect shadow acceptance metric |

A generic nonzero result never means successful conversion. A preexisting
or foreign output is never accepted as this attempt's result. If the host
reports `publish_rollback_failed` (for example if the filesystem refuses to
remove a linked output after directory fsync fails), quarantine the entire
job directory; do not upload the file or reuse that target for fallback.
Likewise quarantine any unexpected output accompanying a nonzero exit. Exit
0 and a verified output in the fresh job directory, not a delivered log
message, are the admission result. A closed event pipe after commit must not
turn that result into nonzero; the worker may observe no terminal event and
must verify output existence/size and any available qualification digest
before use. Do not treat the fallback or shadow lane as an additional billable
user request.
Conversion failures and gate refusals produce a bounded machine-readable
event stream (stage timings, exit code, reason category and optional gate
refusal codes), not source content, filenames or digest values. Gate
failures deliberately do not leak developer stack traces. If collecting
private engineering artifacts in a separately authorized shadow worker,
retain diagnostic/takeoff/color/quality outputs under the original job's
security and retention policy, not this public repository. The host wrapper
publishes **only** an accepted IFC to the legacy output location.

## Deployment and acceptance

1. **Local/test host**: install a non-root, read-only pinned image; mount
   only the isolated per-job input/output volume. Disable networking,
   capabilities and privilege escalation; bound CPU, memory, ephemeral
   disk/inodes, pids, file size and concurrent conversions. Make the
   wrapper's total attempt deadline shorter than the existing worker's
   outer command timeout, leaving cleanup/fallback time. The worker must
   stop all descendants using its cgroup/container lifecycle, even if
   the wrapper is killed before its signal handler runs.
2. **Shadow**: incumbent is authoritative. Select an authorized cohort,
   pass a private versioned policy (the example contains no admitted
   sources), convert source copies independently, compare same-save native
   RVT + trusted reference IFC and viewer screenshots, record geometric
   and quantitative error, stable IDs/relationships, materials, units,
   missing/untrusted results and performance. Do not overwrite an
   authoritative model or replace the incumbent's output. Limit duplicate
   shadow work by resource/cost budget and do not charge it to the user.
3. **Qualified canary only**: independent acceptance of the exact source
   file, fixed converter/image and outputs is required. Operator records
   source hash, evidence digest and approved four artifact hashes in
   private signed/reviewed policy; restart/pin the exact release. Route
   only explicitly approved exact source hashes to this branch. Select
   `--admit-qualified` for that cohort; each gate independently confirms
   policy. Unknown input remains on incumbent. The audit itself verifies
   consistency, not truth of the operator's reference evidence.
4. **Fallback/rollback**: preferred implementation inserts an optional
   native-first attempt before the full existing sequence, not replacing
   the incumbent's primary command. Native nonzero/missing/invalid result
   must not upload anything or mark job complete. Preserve one job,
   identifiers, quota and exactly one authoritative result; distinguish
   provider in internal warnings/metrics. If user cancelled, cancel
   rather than launch fallback. Preserve the incumbent's timeout and
   total SLA/billing budget, leaving room for its existing retries.
   Turning off the new selection flag restores existing behavior
   without a data migration. Repeated errors/timeouts automatically
   disable the native lane until operator requalification.
5. **Production promotion** requires separate operational authorization
   and representative held-out same-save reference models across supported
   releases, architectural/structural/MEP types, large models and corrupt
   inputs; no silent unsupported/bounding box/review geometry for
   model-dependent estimate workflows, acceptable authoritative quantity
   coverage by class, independent IFC kernel/viewer checks, repeatable
   performance and fallback/rollback/load tests in the real environment.
   Exact-file qualification does not certify unseen models. A blanket
   default switch is not authorized by this pilot.

## Verification performed for this host contract

Run `python -m unittest discover -s bimcollect/production -p 'test_host_convert.py'`.
Twenty test groups exercise the actual subprocess CLI with synthetic protocol
doubles: atomic success and default no-output shadow, native crashes,
missing/empty/symlink output, input mutation, gate refusal/missing report/
invalid report/admission mismatch/artifact or policy mutation, timeout,
pin mismatch, input size, input symlink, unsupported extension, no overwrite
of an existing output, cancellation before link and after the durable commit
window, cancellation during stage cleanup, postcommit cleanup error, closed
event reader after commit and before a failed conversion, directory fsync
rollback, fatal rollback failure and preservation of another writer's
output. Deterministic test-only hooks inject signals and IO errors at real
syscall boundaries in the child wrapper process. They test the wrapper, not
IFC accuracy or real host integration; SIGKILL, crashes and arbitrary
filesystem failure cannot be made transactional by this process alone.

An actual entry-point smoke used public RE1 Mechanical (3,379,200 bytes)
and the M20 v3 research-capable binary **with ordinary flags only**,
SHA-256 `647a7a342a547f8e3be57e7d3ae73c73515bd5df53d55d8ce78ebd14e87330bd`.
The native process exited 0; the real acceptance gate with empty source
qualification exited 2, and the wrapper exited 2 with no published IFC
and no staging directory. Refusal included `source_not_qualified`, strict
diagnostic and audit warning limits and unsupported features. This
demonstrates conservative fallback rather than a qualified release.
The test host and actual application/production deployment have not been
changed or verified. The current release remains nonproduction.

## Minimal image context (no RVT/model data)

Use the inspected source commit and a normal GNU-linked build; do not build
a container from `COPY . .` because a development checkout may include
confidential project test files. The explicit staging tool includes only the
worker executable, gate/adapter and their three helper modules, license
files, hashed dependency lock, and predownloaded verified wheels. It hashes
each file into a release manifest. It does not assert production qualification.

For example on a clean reviewed Linux x86-64 checkout with Python 3.12:

```sh
cargo build --locked --profile ci --bin rvt-ifc
python3.12 -m pip download --require-hashes --only-binary=:all: \
  --dest /tmp/rvt-rs-wheels -r tools/ci/requirements-ifc.txt
python3.12 bimcollect/production/stage_worker.py \
  --converter target/ci/rvt-ifc \
  --converter-sha256 "$(sha256sum target/ci/rvt-ifc | cut -d ' ' -f1)" \
  --commit "$(git rev-parse HEAD)" \
  --wheelhouse /tmp/rvt-rs-wheels --output /tmp/rvt-rs-worker-context
# Pre-pull an operator-reviewed digest-pinned Python 3.12 Debian image first.
# The image must match the tested GNU/glibc ABI and wheel architecture.
docker build --network=none \
  --build-arg PYTHON_IMAGE="$REVIEWED_PYTHON_IMAGE_WITH_SHA256" \
  -t rvt-rs-worker:qualified-candidate /tmp/rvt-rs-worker-context
```

Verify the resulting image digest and manifest in the actual test environment.
Run it with a read-only root filesystem, no network, dropped capabilities,
non-root identity and a private writable per-job volume. Pass `--input`,
`--output`, converter/gate digests, policy path and policy digest to the
entrypoint. Mount the reviewed policy read-only and outside the model volume.
Apply CPU/RAM/pid/storage limits and reserve incumbent fallback time. The
staging context must not be committed or uploaded with private models or
operator policy. Supply the actual pinned image digest from the test host;
a mutable tag does not qualify as a release pin.

The stage tool's tests cover exact file whitelist and manifest, rejection of
unknown wheel hashes, symlinks, non-wheel content, incorrect executable
digest and existing destination. The hash-locked wheel dependencies can be
installed offline (without needing a Docker daemon). Full container image
build, application worker integration, VPS execution, and viewer/load
acceptance remain to be performed in the actual target environment.

### Qualified-route preflight

The canary/admission route also checks the exact staged source hash against
the pinned policy **before** invoking the native converter. An unknown file
returns fallback immediately, sparing the native conversion and quality-gate
budget; the incumbent remains authoritative. The preflight is never an
admission decision: a known source must still pass all post-conversion
artifact, policy, native diagnostic, IFC and sidecar checks. The default
shadow route intentionally runs unknown inputs for engineering comparison;
it never publishes even if its gate accepts. The operator must explicitly
budget shadow work and keep it separate from authoritative result storage.
