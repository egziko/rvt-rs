# M62: bounded compact numeric triple STEP preflight acceleration

Only the IFC quality module changes; the converter, gate admission rules,
policy, geometry, quantities, hashes, units, topology validation and schema
validation remain unchanged. This is **local admission-gate performance and
report parity**, not proof of native Revit correctness or authorization to
publish production IFC. The already documented M61 binary and package remain
separate versions; a new worker package must bind the changed quality module in
its manifest and rerun package tests before deployment.

## Why this change is safe

The existing lexical payload stack consumes each coordinate/index numeric
triple using several Python iterations. RVT-RS writes compact lists such as
`(1,2,3)`. A bounded regex recognizes only a complete nested list of three
already-valid decimal numeric STEP tokens: optional sign, digits, optional
fraction and exponent only following the decimal point. It is anchored at the
current parser position and requires all commas and the closing parenthesis.
The number-length limits are fast-path constraints, never new validity rules.
All other structures and failed matches are processed by the original general
parser, including long numbers, spacing, comments, references, strings, typed
constructors and malformed input. No reference/definition identity is skipped.

The enclosing parser has already marked its parent as complete before entering
a nested list. The fast path consumes one complete list while preserving this
state. `len(stack) < 256` is equivalent to the original one-layer push budget;
when it would exceed the bound, the original parser takes the branch and emits
its same error code. No cap, allowed grammar, UTF-8 handling, header check,
reference accounting, native validation, malformed-file refusal or error
report was removed or loosened. The fast match is bounded by fixed maximum
number lengths, so it does not introduce an unbounded regex search or stack.
An independent source-only reviewer found no concrete semantic issue.

## Actual public large gate

The licensed public Nordic BIM4LCA 2024 HVAC file (89,026,560 bytes), exact
source SHA-256 `7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba`,
was converted with the published M61 normal binary
`5a5d3d4f3fcdda9f94586f74e2cddef9cd0ca7323b52ab0569300934ee352ad0`
and canonical worker flags / fixed `SOURCE_DATE_EPOCH=946684800`. The
110,308,323-byte IFC and all three sidecars matched the existing M61 public
artifact hashes. The source is the same pinned public model as
[the M61 benchmark](../m60-borrowed-definitions/README.md); no private
model data was in scope. Each direct gate checked the same immutable source,
artifacts and exact M61 empty qualification policy. No qualification was added.

An initial stage-instrumented baseline returned fallback2 in 84.80 s, with
21.91 s STEP preflight, 3.57 s native open, 8.22 s topology, 44.58 s attribute
schema validation, and 637,352 KiB peak RSS. These nested stage times are not
additive across encompassing calls and the profile is **not** included in the
quiet A/B performance medians.

| Quiet actual direct gate order | M61 original wall (s) | candidate wall (s) | original CPU (s) | candidate CPU (s) |
|---|---:|---:|---:|---:|
| A/B | 93.886 | 72.901 | 94.442 | 73.581 |
| B/A | 73.552 | 65.897 | 74.206 | 66.603 |
| Median | 83.719 | 69.399 | 84.324 | 70.092 |

Both pairs reduced wall/CPU time; run scatter is visible and this is not a
universal speed claim. Median actual gate wall time fell **17.10%**, CPU time
**16.88%**, median RSS was essentially unchanged (638,930→638,916 KiB). All
four uninstrumented runs and the separate profile produced **byte-identical
gate reports**, SHA-256
`b354313f4f48718513d91a0b2d5e4dd5b65aeeb710945f1c4949cde4c861fd26`,
including all 12 fallback reasons, exact input/artifact/converter/policy
bindings, full quantity coverage and validation findings. Every exit was 2
with `admitted=false`. All input/artifact digests were rechecked. These timings
are direct gate performance, not a measured full converter/worker or test-VPS
throughput comparison. Attribute schema validation remained mandatory and was
not optimized.

## Independent controls

- 32,280 exact differential parser outcomes across deterministic numeric-token
  and nested/typed combinations, separator, byte and token mutations, exact
  depth 256/257, numeric-length and local identity budget cases. 10,801 accepts
  and 21,479 refusals matched the original complete census or error code.
- Four actual pinned public M61 canonical worker output controls (wall joins,
  rooms/doors/windows, curved roof, rejected L-shaped slab): two quiet A/B/B/A
  pairs per control, 16/16 previous full gate report bytes exact; no repeated
  slowdown of median wall or CPU; small-run timing scatter not a broad speed
  claim. All remained fallback2, including slab suppression-specific refusal.
- All 66 existing production worker/admission/STEP tests passed, and 29
  standalone IFC quality/color tests (real fixture and malformed controls).
- Two actual candidate quality worker shadows on the exact public roof/slab:
  converter0, gate2, wrapper2; all event fields except duration exactly prior
  M61, unchanged source and zero IFC/staging outputs. No admission or deployment.

## Reproduce

Scripts are the actual data-free measurement scripts, with directory layout
relative to a fresh local measurement workspace (no private paths). To replay,
copy the scripts into an `m62-gate` folder and place the exact M61 source in
`m60-perf/source`, the already verified M61 package in `m61-worker` and its
Python 3.12 environment in `m61-worker-validation/venv`, using the pinned wheels
and read-only original policy. Put the licensed pinned HVAC file in
`m59-perf/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt`, and the prior
four exact M61 direct artifacts and gate reports at the documented
`m61-worker-validation/direct-*` paths. Place the sole changed quality module
in `m62-gate/candidate/bimcollect` alongside unchanged `quantity_oracle.py`
and `verify_colors.py`, plus exact M61 `production/acceptance_gate.py`.
The run harness checks source, policy, converter and gate hashes, uses a
fresh job directory, 600 s converter and 180 s gate limits, isolated
subprocess group, minimal environment, `-I` Python, and exact artifact hash
checks around every gate run. The actual large lane reused the previously
verified canonical M61 files (no second conversion), matching the published
artifact hashes in `LARGE-GATE-RESULTS.json`.

```
python3 m62-gate/run_direct.py prepare --out m62-gate/hvac
python3 m62-gate/run_direct.py profile --out m62-gate/hvac
python3 m62-gate/run_direct.py base --out m62-gate/hvac --label run1-a
python3 m62-gate/run_direct.py candidate --out m62-gate/hvac --label run1-b
python3 m62-gate/run_direct.py candidate --out m62-gate/hvac --label run2-b
python3 m62-gate/run_direct.py base --out m62-gate/hvac --label run2-a
# Compare all five report bytes and exact expected artifact hashes before promotion.
python3 m62-gate/test_triple_differential.py
python3 m62-gate/control_gates.py
python3 m62-gate/shadow_controls.py
```

Only aggregate measurement and data-free source/tests are published. Reproduce
quietly with no other conversion/build noise; leave incumbent routing and the
empty admission policy unchanged. An exact-file source/reference and viewer
acceptance decision is still required before any production canary.
