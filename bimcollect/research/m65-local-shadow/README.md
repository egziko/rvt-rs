# M65 local-only M64 worker staging and shadow qualification

**Not production-ready.** This source-only harness lets an operator prepare
a private, non-distributed test environment from a reviewed converter build
and independently acquired official upstream wheels. It runs the existing
M64 acceptance gate and host wrapper as-is, against an exact empty policy.
It cannot enable admission, publish IFCs, or change the BIMCollect worker.
No model, converter executable, wheel, image, virtual environment, policy
allowlist, private checkout, or credentials are supplied by this directory.

## Prerequisites and narrow scope

- Trusted, isolated, non-root Linux x86-64 host, CPython 3.12, glibc >=2.35
  and compatible dynamically linked GNU converter and Python wheel ABI.
  Actual local sample tested Python 3.12.16 and glibc 2.41. Docker, the
  authorized VPS, and actual BIMCollect Viewer are **not** tested here.
- A trusted operator-owned fresh private parent directory (mode 0700)
  with trusted ancestor paths; all source, wheelhouse, build, and
  manifest inputs must be owned/reviewed by the operator. Do not run with
  untrusted loader/environment configuration, in a shared hostile
  filesystem or on untrusted input without an external sandbox/cgroup.
  The script's file hashes and modes are change detection, not a defense
  against an adversarial user with equivalent operating-system privileges.
- Reserve at least 1 GiB for one fresh stage plus one large test job,
  and separate space for the Rust build/cache. Use an external cgroup or
  restricted test container/VM with no network access during conversion,
  bounded aggregate CPU, memory, disk/inodes, pids, and outer timeout.
  The unchanged host wrapper enforces per-artifact caps, stage cleanup
  and process-child timeouts, not complete sandboxing.
- Exact source commit
  `04e5b1da1400710f7f3e0c6af7b217b51f5f42dd`,
  tree `c14168473cf4dc5ad8b1f1033ecdf7d1dbc6ea39`.
  The **measured binary** SHA-256 is
  `7616a57f16dd2b2f6b777fa48ca9b1420cc60441e5827e248637b73439f67ce9`.
  Gate, wrapper, quality, oracle/color helpers, policy template,
  Cargo.lock and exact Python dependency lock hashes are executable
  constants in [stage_shadow.py](stage_shadow.py).
- Only the public pinned upstream CPython wheel versions below, not a
  newer/repacked/locally modified wheel. The direct upstream
  IfcOpenShell wheel is 0.9.0.post1, native core lineage
  `0.9.0post1+b5e509b`; exact source and unresolved corresponding-source/
  dependency-notice release questions are documented in
  [M64 provenance](../m64-schema-validator/DEPENDENCY-PROVENANCE.md).
  Direct local installation from independently acquired originals is not
  redistribution approval. Do not export the staged environment, a
  wheelhouse, a repacked wheel, or an image containing these dependencies.
  Distribution/release license and notice review remains outstanding.

The two binary lanes have different evidence:

1. **exact_m64** accepts only the tested normal binary hash, checked
   independently of toolchain or source checkout metadata. Required
   runtime source files, lock and template must match their exact digests.
2. **local_build_unqualified** requires an operator-supplied independently
   computed executable SHA-256, a clean reviewed source checkout at the
   exact commit/tree, exact Rust/Cargo version output, and verifies every
   tracked raw Git blob before/after staging. It rejects untracked/ignored
   files and unexpected index flags (including assume-unchanged or
   skip-worktree) and unsupported tree entries; Git replacement objects
   are disabled during verification.
   Build output must be outside the source checkout. This is source and
   toolchain identity checking plus **operator attestation** of the
   offline build command, not proof that those bytes were produced by that
   build. A differing binary cannot borrow the measured M64 evidence.

Both lanes create the same strictly conservative shadow policy except for
the actual converter digest. Neither qualifies any input.

## 1. Acquire source and exact local dependencies

Work outside production and outside the source checkout for generated files.
Review the harness from the fork and keep its path outside the pinned M64
checkout (the harness is new work documented separately from M64).

```sh
# Fresh private local workspace. Choose a reviewed absolute script path.
WORK="$(mktemp -d)"
chmod 700 "$WORK"
RECIPE=/absolute/reviewed/path/stage_shadow.py
SRC="$WORK/source"
WHEELS="$WORK/upstream-wheels"
mkdir -m 700 "$WHEELS"

# Source only; keep any LFS pointers in their committed form for raw-tree
# verification. No private BIMCollect source needed.
GIT_LFS_SKIP_SMUDGE=1 git clone --no-checkout https://github.com/egziko/rvt-rs.git "$SRC"
GIT_LFS_SKIP_SMUDGE=1 git -C "$SRC" checkout --detach 04e5b1da1400710f7f3e0c6af7b217b51f5f42dd

# This only prints pinned metadata, not executable code/wheels.
python3.12 -I -B "$RECIPE" print-lock > "$WORK/exact.requirements.txt"
# Separate operator action: acquire original official upstream wheels into
# your own private local wheelhouse. If you already have the originals,
# verify/use them instead. This acquisition may require network access.
PIP_CONFIG_FILE=/dev/null python3.12 -I -B -m pip --isolated --disable-pip-version-check \
  download --index-url https://pypi.org/simple --no-deps --only-binary=:all: \
  --require-hashes --dest "$WHEELS" -r "$WORK/exact.requirements.txt"
```

The exact fourteen wheel filenames and their expected SHA-256 values are
embedded in the harness. The wheelhouse must contain **only** those exact
fourteen regular files. If PyPI selects a different platform wheel or
dependency file, stop and acquire the exact named original from its official
release page; never loosen the hash list. Pinning the downloaded bytes is
not a claim about licensing, full native corresponding source or dependency
provenance. Preparing the stage below neither downloads nor copies wheels
into an exported worker archive.

## 2. Build the normal converter locally (operator)

If you have the independently verified measured M64 normal build, skip this
step and keep its digest; that exact executable is not supplied here.
Otherwise use a trusted pinned Rust 1.101.0 toolchain and a separately
prepared reviewed Cargo registry/cache. The documented command is an
offline, locked **normal** build (no `unstable-research`, no alternate
allocator). Environment-specific build differences can legitimately change
binary bytes; do not falsify the expected SHA.

```sh
RUSTBIN=/absolute/reviewed/rust-1.101.0/bin
CACHE=/absolute/reviewed/cargo-cache
TARGET="$WORK/build-target"
"$RUSTBIN/rustc" --version  # rustc 1.101.0 (4fe83d837 2026-12-22)
"$RUSTBIN/cargo" --version  # cargo 1.101.0 (6b5fa4792 2026-12-16)

# Avoid inherited Rust flags/loader config; review the trusted Cargo cache,
# compiler/linker/runtime and any Cargo/system build config independently.
(
  cd "$SRC"
  env -i PATH="$RUSTBIN:/usr/bin:/bin" HOME="$WORK" LANG=C.UTF-8 \
    CARGO_HOME="$CACHE" CARGO_TARGET_DIR="$TARGET" CARGO_NET_OFFLINE=true \
    RUSTC="$RUSTBIN/rustc" "$RUSTBIN/cargo" \
    build --locked --offline --profile ci --bin rvt-ifc -j4
)
BIN="$TARGET/ci/rvt-ifc"
BIN_SHA="$(sha256sum "$BIN" | cut -d' ' -f1)"
printf 'Actual locally built executable SHA-256: %s\n' "$BIN_SHA"
```

Do not write the build result, logs, source overlays or ignored Cargo
config into the checkout. A raw Git blob mismatch (including LFS smudge,
CRLF or hidden modifications), any untracked/ignored path, or a different
commit/tree/toolchain is a refusal, not a reason to skip checking.
The trusted build owner records compiler/cache/linker inputs and actual
command separately. The harness does not build or attest a binary itself.

## 3. Prepare a fresh private stage (empty policy only)

For your operator-built executable:

```sh
python3.12 -I -B "$RECIPE" prepare \
  --repo "$SRC" --converter "$BIN" --converter-sha256 "$BIN_SHA" \
  --local-build --toolchain "$RUSTBIN" \
  --wheelhouse "$WHEELS" --output "$WORK/upstream-stage"
```

For the independently measured exact M64 executable use the same command
**without** `--local-build --toolchain`, and supply the exact measured SHA
above (never force a digest mismatch). In both cases preparation creates
its destination exclusively and refuses to overwrite it. A partial failed
stage has no final manifest; quarantine/remove only that specific failed
local stage, never reuse it.

The stage runs a fresh Python 3.12 venv from local exact wheels via
`pip --no-index --only-binary=:all: --require-hashes` with no remote fetch or
dependency substitution; checks `pip check`, independently compares every
original wheel installable member to the resulting regular file except
pip-regenerated RECORD, then binds the rest of the stage (metadata, pip
bootstrap, generated files, copied source and binary) into its private file
inventory. Exact IfcOpenShell source hash, native-core version, metadata
version and import origin are verified. Wheel/source/binary pins are
rechecked after preparation. The stage files/directories are read-only for
the operator and the empty policy is byte-for-byte the pinned template
with only the actual converter SHA replaced.

A JSON receipt reports `local_shadow_staged`, the actual binary lane,
upstream validator lane, number of verified installed wheel members, and
`admission_enabled:false`. Record the output **manifest_sha256** separately
in trusted operator storage. Never derive a new "accepted" manifest digest
from a mutable/tampered stage. This self-built local manifest is not the
prior M63 package manifest. Treat it as private to the actual local stage;
prepare a new stage on the intended operator host rather than copying it.
The host runtime version check is not host attestation.

## 4. Run the unchanged host wrapper (no IFC publication)

Start with the pinned public wall-join sample (not bundled). It is the
483,328-byte Revit 2025 `18_WallJoins.rvt` in the Apache-2.0
[upstream test archive](https://github.com/DrunkOnJava/rvt-rs/issues/356).
The [exact R2025_Models.zip](https://github.com/user-attachments/files/33065191/R2025_Models.zip)
is 25,563,111 bytes, SHA-256
`8673d803fb0b9b6aa20d08448eeed16eb34222566bfaf7a2dc761c064dc30d6a`.
Verify archive and extracted input. Other pinned public controls are
documented in [M64 cut-slab evidence](../m64-cut-slab/README.md) and
[M64 validator evidence](../m64-schema-validator/README.md). Authorized
private fixture testing, if applicable, remains local; do not share raw
model bytes, hashes, private manifests or logs to external validators.

```sh
MANIFEST_SHA=replace-with-recorded-prepare-manifest-sha256
FIXTURE=/absolute/local/18_WallJoins.rvt
FIXTURE_SHA=e1a415e779f3f7bad21ba6ac7be9e1716ea6d2df1d130bfbea2247f031fba686

# Run in the already authorized isolated test-host/cgroup boundary.
python3.12 -I -B "$RECIPE" smoke \
  --stage "$WORK/upstream-stage" --manifest-sha256 "$MANIFEST_SHA" \
  --source "$FIXTURE" --source-sha256 "$FIXTURE_SHA" \
  --job "$WORK/walljoins-shadow-01"
```

The smoke helper checks the independently recorded immutable manifest,
every stage inventory entry and exact acceptance policy before and after
calling the existing host wrapper with fixed normal conversion options.
The input SHA is checked before copying and again after the wrapper; the
job is fresh and private. No arbitrary flags are passed through and
`--admit-qualified` is unsupported. The exact gate still validates every
required artifact, STEP/schema/inverse/identity/quantity/geometry check and
its digest bindings. A **harness exit 0** means a verified **shadow
refusal** only (converter 0, gate 2, wrapper 2, `source_not_qualified`,
unchanged input, **no IFC output or staging residue**). It does not mean
admitted conversion or correctness against a native reference.
Unexpected process result, diagnostics, output, or residue is a harness
failure; keep/quarantine the specific job for local review and never upload
it. The job retains only the private input snapshot on success.

All tests here intentionally refuse. The exact-file source allowlist is
empty, so no production IFC can be published. Keep the incumbent converter
authoritative, and don't use the harness as a production API.

## 5. Optional, explicitly local **research-only** schema candidate

For an independently measured exact M64 converter, the M64 source-patch
experiment can be exercised in **a separate fresh stage**. It is not a
dependency release, not a wheel rebuild, not a production-mode toggle.
Use the exact reviewed generator from the M64 research directory:

```sh
GENERATOR=/absolute/reviewed/path/create_candidate.py
# Exact generator SHA-256:
# a420e813479532c3e9e85d3caa54a7c291698d6572cc964dfd2864d42e2de3d2
python3.12 -I -B "$RECIPE" prepare \
  --repo "$SRC" --converter "$BIN" \
  --converter-sha256 7616a57f16dd2b2f6b777fa48ca9b1420cc60441e5827e248637b73439f67ce9 \
  --wheelhouse "$WHEELS" --schema-generator "$GENERATOR" \
  --output "$WORK/research-stage"
```

The harness installs the **original** exact dependency into this new
private venv, checks all original members, verifies the generator, original
module, generated candidate and unified-patch digests, then changes only
that stage's local validator source. The upstream wheel and other stages
remain unchanged. No dependency version/metadata is rewritten, so this is
deliberately a modified local research installation and not an installable
wheel or transferable package. It is incompatible with the arbitrary
operator-built lane. Record a **separate** manifest SHA and test a fresh
job via the same smoke command with this stage. Both modes retain the
unchanged original gate implementation and identical empty-policy rules.
Never copy a modified validator into an existing upstream stage or
distribute the modified dependency. Refer to the M64 license notices,
corresponding-source limitations and separate release-build proposal.

## Evidence and remaining work

See [actual-results.json](actual-results.json) for the actual fresh-local
worker runs, [test_stage_shadow.py](test_stage_shadow.py) for data-free
guard tests, and [test_cli_refusals.py](test_cli_refusals.py) for adversarial
CLI refusal controls on an explicitly disposable local test stage. The
latter temporarily modifies disposable source/policy/manifest files to
test refusals, restores them, and is not for real deployments. It must
never be run on a shared or live worker. From the reviewed harness
directory, the data-free guard cases can be rerun without a model or wheel:

```sh
python3.12 -B -m unittest -v test_stage_shadow.py
python3.12 -O -B -m unittest -v test_stage_shadow.py
```

To replay the actual adversarial CLI checks on an explicitly disposable
fresh exact-M64 stage you own (not on the operator's working stage):

```sh
python3.12 -I -B /absolute/reviewed/path/test_cli_refusals.py \
  --stage "$WORK/disposable-stage" --manifest-sha256 "$DISPOSABLE_MANIFEST_SHA" \
  --fixture "$FIXTURE" --fixture-sha256 "$FIXTURE_SHA" --repo "$SRC" \
  --converter "$BIN" --wheelhouse "$WHEELS" --work "$WORK/cli-negatives" \
  --disposable-local-test-stage
```

An interruption during adversarial checks may leave the disposable stage
tampered, so preserve its original receipt and quarantine it rather than
recompute a manifest or reuse the stage.

The measured-executable lane was exercised against the verified M64 runtime
source overlay, not a new Git checkout/compiler build. The local-build lane
was tested with data-free synthetic Git source/hidden-index/ignored-file
controls, not an actual clean M64 checkout or a new compiler build on this
cloud host.

Stage verification does not independently prove the converter's geometry
or quantity correctness. The local wrapper deletes temporary artifacts,
so the returned refusal reasons confirm safe process mechanics, not a
new artifact/geometry oracle. No speed claim comes from single smoke
event durations, and no patched dependency is promoted.

For production qualification we still need representative exact same-save
private RVT/native IFC4 Reference View quantity/geometry comparisons,
authorized actual VPS/container resource/isolation and representative
incumbent/shadow throughput tests, hardware BIMCollect Viewer checks,
dependency source/notice and release approval, test-only Models Manager
integration and explicit limited canary/rollback authorization. Do not
modify the empty policy or production traffic on the strength of this
harness. If needed, remove only verified inactive local disposable test
stages after preserving the private manifest/receipts; restore owner-write
permissions only to that owned stage to allow cleanup. Do not copy or
export its installed dependencies or private fixture snapshots.
