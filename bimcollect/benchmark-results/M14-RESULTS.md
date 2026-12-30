# M14 — work without a matching native IFC

Base: `013b02eaccc4efa56bdbefc3ea701ab1bff0f9cc` (M13). No new standard quantities,
production geometry, export options or BIMCollect production behavior are changed.
These standalone utilities and research experiments use source witnesses or
output self-consistency checks. Neither substitutes for independent native IFC
comparison when qualifying geometry/quantities for estimating.

## Native MEP system and connector utility

[Report and reproducible checks](../RVT-MEP-NETWORK.md) extract complete current
native owner/connector records, distinguish reciprocal physical connector
links, native flow-system membership and separate electrical circuit links.
Unproven links and unresolved data are reported, not guessed or merged using
proximity. Five public RVT source models (2023 Autodesk and four Revit 2025 RE1 models)
independently reverified 3,111 reciprocal mechanical/plumbing joins, 5,423
native flow connector memberships and 1,144 reciprocal electrical circuit
memberships across 9,979 connector records and 264 native system records.
The larger 2023 source has 304 one-sided observations and 4,265 unresolved
references, which remain withheld. Electrical
circuit membership is not a physical join or an inferred internal flow path.
[Public measured MEP aggregate](M14-MEP-NATIVE-RESULTS.json).

## IFC output quality utility

[IFC quality audit](../RVT-IFC-QUALITY.md) checked all seven public model
conversions without reference IFC files. Zero structural/provenance errors;
optional schema attribute checks on four RE1 outputs also had zero findings.
The audit independently matched 61,763 dimensional takeoff values against
the generated IFC. It inspected 2,057,314 direct indexed triangles and flagged
117,952 zero-area serialized-coordinate triangles. This is a precise warning
class, not a conclusion that the native RVT bodies are incorrect or closed.
18 synthetic tests passed. The combined Python suite passed 334 tests. The independently measured quantity and topology
results are in [the public aggregate](M14-IFC-QUALITY-PUBLIC-RESULTS.json).

## Native seam-conformance research

[Strict source-only geometry witness](../M14-GENERATOR-CONFORMANCE.md) uses
existing source-backed adjacent strip nodes, requires a complete unique
oppositely oriented collinear generator chain, rejects competing edges,
proves unchanged area/orientation and no introduced bad edge keys, and
never moves existing vertices or treats a partial carrier as a closed body.
14 Rust and eight bridge tests passed. The public negative control declined
to alter any carrier: no verified ordinary neighbor role. Separate authorized
source-only project evidence stays local; no private identities or raw data
are included in this repository. No production geometry gate was widened.

## Performance research

[Scoped native schema class-plan reuse](M14-NATIVE-PLAN-REUSE.md) is an
isolated, default-off laboratory patch. Repeated same-binary off/on trials
use exact fixed-clock IFC, diagnostics, takeoff and color artifact comparison
against the immutable prior M13 binary. The number of schema plan builds is
not the number of native stream reads. Only repeated end-to-end wall/CPU
measurements justify a speed claim. Actual five public input / seven configuration groups passed 37 conversions,
148 exact artifact files. Class-plan construction attempts decreased 64.83%
across five ordinary fixture groups, but Office conversion regressed 5.37%
and Housing timing overlapped, with no reliable general speed improvement.
The patch remains isolated, never applied to the production source.

## Next

The highest-value independent work is source-backed cleanup of exact degenerate
triangles, identifying curved/split surface topology and MEP system gaps,
withholding unsupported quantities. Promote neither a visual-only carrier nor
an inferred volume to authoritative IFC output. Native reference IFCs with
quantity exports enabled are still required for rigorous project acceptance.
