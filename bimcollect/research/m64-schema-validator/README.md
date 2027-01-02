# IFC attribute validator schema metadata experiment (research only)

This is a candidate optimization of the independently validating
IfcOpenShell dependency, not a change to BIMCollect's production gate,
accepted converter or package. The measured M63 worker still uses the
unmodified, pinned upstream dependency. No source model or output is
qualified by this work, and the empty policy refuses all sources.

## Exact scope

- Existing normal converter SHA-256
  `4a38506555aed49e83875c7da987a11982063746232346424f0eb0880ef47a59`.
- Existing gate SHA-256
  `eb822321062e832ae9f91323f784d5feadae1b1b17dfee50ceaf36584d49f604`.
- Existing quality SHA-256
  `a36a14beff0790c1350ceabd5603763268dd92332b5941742ff68f988bd2bc5a`.
- Empty M63 policy SHA-256
  `71ecba6df1d72944e5739a1af6602ed7d50c9dc5e58c51017dd0704986f4f926`.
- Exact IfcOpenShell 0.9.0.post1 wheel and original source pins in
  [NOTICE.md](NOTICE.md). Candidate source hash
  `02fa90d919da7ebd2b39cddb9b86f9aa971a50be1292b3f1f060a3635cfac139`;
  unified diff hash
  `0c6d19feb8336e61114ee66d68e1043ddf258e6ca3200a6744cbba28ad84115f`.
- Public Nordic 2024 HVAC source (89,026,560 bytes, SHA-256
  `7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba`).
  Canonical M63 normal-lane artifact hashes in reproduction script.
  The 110,308,323-byte IFC and three sidecars already existed from the
  previous verified exact M63 normal-lane run. All five input hashes
  were rechecked before and after each gate run.

## What changed in the isolated candidate

Profiling the unmodified real-model attribute pass under cProfile
recorded 124,186,036 function calls (90,200,512 `isinstance` calls).
Do not compare its instrumented timing with ordinary gate timings.

1. The candidate caches fixed class declarations and attribute metadata
   per validation invocation (one IFC schema), instead of repeating
   derived/optional/abstract/type/inverse metadata lookups per instance.
2. For known immutable schema type definitions only, it constructs a
   positive predicate equivalent to the original primitive, enumeration,
   entity-reference or aggregate element/bound checks. A successful
   predicate implies the original check would succeed; unhandled types,
   SELECT values, logical literals and failed predicates invoke
   the unchanged upstream `assert_valid` path (including its errors).
3. Every inverse attribute is still fetched and its original lower/upper
   cardinality condition evaluated. Invalid inverses invoke the unchanged
   upstream check for identical diagnostics.
4. Header, application, GUID, derived/mandatory attribute, failed
   dereference, invalid-value and inverse error handling remain present.
   The production code still calls the original schema validator and
   does not request EXPRESS WHERE rules; the experiment does not add
   WHERE evaluation or assert full EXPRESS conformance.

This is a source-equivalence experiment on the exact pinned dependency,
not an assumption that metadata or wrapper behavior applies to other
versions. Replacing its original validation path in a production process
requires a separate reviewed release strategy.

## Differential controls

Across the three schema definitions available in the pinned wheel
(IFC4, IFC4X3_ADD2 and IFC2X3), a census of distinct attribute type
declarations exercised 102,514 candidate predicate invocations:
6,880 successful candidate checks were independently verified against
the unchanged original `assert_valid`, and the other 95,634
cases would use the original fallback. The separate synthetic complete-model suite exercised 90
actual parsed models: exact full diagnostic statements (including
attributes, instances, messages and levels), original return/exception
and derived-feature state matched in all cases. The models included
missing mandatory attributes, invalid GUID / duplicates, bad cardinality
and aggregate value, SELECT and enum values, derived attribute errors,
abstract instances, incompatible reference types, inverse cardinality
and application issues; there were 80 identical error statements.

These synthetic tests are not proof for every possible malicious input
or all future dependency versions. Production's existing STEP lexical
preflight and native/schema, sidecar, topology and admission checks are
not replaced.

## Reproduction

Copy the scripts (not the already published patch) into a fresh isolated
directory. Generate the candidate there using the exact locally verified
dependency and retain its original license header:

```sh
mkdir -p /tmp/ifc-m64-replay
cp create_candidate.py differential.py gate_entry.py reproduce_gate.py /tmp/ifc-m64-replay/
cd /tmp/ifc-m64-replay
python -I create_candidate.py validate_candidate.py
python -I differential.py
```

The generator refuses a mismatched upstream version/source hash,
ambiguous edits, candidate/diff hash mismatch, and an existing or
installed-package destination even under Python optimization. No files
are edited in the original installed package. The benchmark launcher
selects the research module only in a dedicated child process; it must
never be used as a production launcher. The portable replay is
`reproduce_gate.py` (same pinned model, current verified converter,
gate, quality, and empty policy; no model bytes in this directory).
The exact measured runner used existing M62/M63 local fixture locations;
the portable replay is provided to avoid depending on those paths.
The measured-run and worker-control scripts are also retained to document
their actual command sequences; those scripts expect the M62/M63 fixture
directories beside an `m64-schema` research directory in the original
layout. They are not production installation scripts.

## Actual complete gate timing (AB/BA)

The exact unmodified M63 acceptance gate ran with a pinned empty policy,
same interpreter and normal-converter artifacts for both lanes. Lane A
selected the unmodified validator; lane B selected the generated source
in the isolated research child only. Timings include the full STEP,
native attribute/schema, geometry, sidecar and admission gate, not just
the optimized method.

| Order | A wall s | B wall s | A CPU s | B CPU s | A RSS KiB | B RSS KiB |
|---|---:|---:|---:|---:|---:|---:|
| AB | 80.700 | 55.908 | 81.489 | 56.675 | 637280 | 638092 |
| BA | 76.553 | 53.366 | 77.263 | 54.096 | 637528 | 637908 |
| Median | 78.627 | 54.637 | 79.376 | 55.385 | 637404 | 638000 |

**30.51% less whole-gate wall time, 30.22% less process CPU, +0.094%
median peak RSS** on this exact large public fixture. All four complete
reports were byte-identical, SHA-256
`7614066a56efd56253a3411a015696c512c423941fb12a69d6f5618abadebe34`.
The gate checked all 7,211 occurrences and reported the same 14,505
zero-area triangle warnings and no audit errors. All four invocations
returned fallback exit 2 with identical twelve refusal reasons and all
source/converter/policy/four-artifact bindings. No actual model was
admitted; no generic worker-throughput or unseen-file performance
claim is made.

The reproducible launcher was hardened after the timed runs only to
make source/version/diff checks explicit under optimized Python. The
generated validator candidate and unified patch hashes remained byte
identical, and the generator's optimized-Python run reproduced both
hashes exactly; an existing destination was refused.

## Proposed deterministic release build (not executed, not approved)

If a later independent release review accepts the optimization, avoid
runtime import shims and in-place modifications of an installed package.
Use an explicitly identifiable, versioned dependency build instead.

1. Obtain the exact authorized upstream IfcOpenShell source corresponding
   to 0.9.0.post1 (record immutable source revision/archive hash) and the
   exact upstream Linux Python 3.12 wheel pinned in NOTICE.md. Verify
   the upstream source file matches this source hash, its corresponding
   sources for compiled components, upstream license/copyright notices,
   and architecture/ABI before repacking or rebuilding.
2. In a fresh offline, pinned builder with hash-locked tooling, verify
   the original wheel and every relevant original file. Apply only the
   reviewed unified diff (or reproduce the pinned candidate using the
   generator); verify the candidate source SHA-256. If preserving the
   unchanged native binaries by repacking, verify every other package
   member bit-for-bit against the original. Otherwise rebuild from the
   verified upstream source revision with locked compiler/native inputs
   and independently qualify that separate native build.
3. Assign a distinct PEP 440 local version, for example
   `0.9.0.post1+bimcollect.m64` (proposal only). Ensure the wheel name,
   metadata version, distribution-info directory and RECORD are
   consistent; recompute RECORD digests/sizes. Normalize archive entry
   order, timestamps via a fixed SOURCE_DATE_EPOCH, modes and compression
   settings. Independently rebuild twice in fresh directories and
   require identical wheel bytes/SHA-256. Retain the patch, exact original
   and modified corresponding source/build instructions, license texts,
   copyright and change notices, and complete provenance as required
   for the chosen distribution. Obtain project release/license review;
   this research does not establish distribution compliance.
4. Write a **separate** worker dependency lock that pins the exact new
   local version and its validated wheel SHA-256. Keep all unrelated
   dependency hashes unchanged. Install only from an offline reviewed
   wheelhouse using `pip --no-index --require-hashes`; reject either an
   original-wheel substitution or an unpinned dependency. Verify wheel
   RECORD, Python import paths/version/source hash, dependency integrity
   and original upstream/candidate/patch hashes in the release manifest.
   Build/test a non-production worker image with the pinned converter,
   policy, gate and new dependency, not the latest upstream package.
5. Repeat the exact diagnostic, malformed-input, resource, real worker,
   actual viewer and release regression checks on that *actual* image
   and the intended Revit corpus. Obtain representative p95/concurrency
   and no repeated regression evidence, then independent release and
   license approval before distribution. Keep all current empty-policy
   and incumbent fallback behavior. No policy, production traffic or
   package change follows from this proposal.

The local copied research venv below intentionally retains the original
wheel metadata and is not a distributable wheel or a reproducible
release package. It exists solely to exercise the actual host/gate
process mechanics without modifying the original dependency.

## Additional actual local control execution

A full independent copy of the existing verified M63 Python environment
was made for local research. It had no hardlinked regular package files
or inherited Python bytecode caches. Only its local `validate.py` was
atomically replaced by the pinned generated candidate. The original
environment was not altered; the exact source and wheel digests were
verified before and after. Candidate import path, version and source
digest were pinned. This is a non-distributable local test environment,
not a new installed production package.

The unchanged real gate CLI completed 26 additional executions on the
original and candidate environments (13 A/B pairs). Five actual public
controls (roof, rooms, slab, Villa, wall joins) matched the full archived
M63 reports byte-for-byte, all fallback exit 2. Four malformed STEP
envelope/grammar controls returned the identical input_error exit 1 and
specific lexical-preflight error (trailing content, truncated envelope,
duplicate definition, invalid argument). Four valid-envelope schema
mutants returned fallback exit 2 with identical attribute/type/inverse
schema diagnostic counts, respectively 1, 1, 3 and 1, and exact full
reports. No original artifact was edited. These small untimed parity
controls are not proof of no repeated performance regression across
small models; their single-run wall values varied.

The full existing 66 production worker tests and 29 quality/color tests
passed through the local copied candidate interpreter. The research
results are retained as counts and hashes only, not model bytes or
parser messages.

Six actual local host-wrapper shadow runs then invoked the unmodified
M63 wrapper, converter and gate entrypoints with the copied research
interpreter (roof, rooms, slab, Villa, wall joins and Nordic office).
All six reported converter exit 0, gate exit 2 and wrapper exit 2, with
the identical refusal reasons from the verified baseline package, exact
source hashes before/after, and no published IFC or staging directory.
That includes existing suppression and terrain-related refusals. No
Docker/VPS integration, production provider or viewer qualification was
performed. The local worker exercise confirms the process mechanics and
fail-closed behavior of this limited experimental dependency, not a
distributable worker or production acceptance.

The source and wheel hashes were verified again after all tests and
shadows. Current release files and dependency lock were unchanged.
