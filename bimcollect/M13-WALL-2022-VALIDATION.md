# Revit 2022 layered wall nominal Height recovery

**Scope:** opt-in, missing-only `Qto_WallBaseQuantities.Height`, in metres.
This lane neither alters geometry nor calculates Length, GrossFootprintArea,
NetSideArea, GrossSideArea, NetVolume or GrossVolume. Default exports and
all preexisting quantity fields are unchanged.

## Independent exact native evidence

The public, pinned Revit 2022 house and office have 19 matched Basic Wall
occurrences; each held only the correctly typed Width before this lane.
All 19 native IFC4 references have a unique correctly typed Height. Every
vertical side-profile layer sweep, measured independently in the reference
IFC's transformed local frame, gives that height; summed layer thicknesses
agree with reference Width and the prior converter Width.

Direct native channel 103 selected owners (same-save RVT) gave 10/10 and
9/9 complete bounded current GElement graphs, zero unread/routed/missing/
unsupported/refused records and zero outside-route records. There were
67 unbounded saved-face records, from precisely two observed profiles:

- 38 retired vertical end Planes (two on each wall): exact `0x8204/4`
  graphics/face flags, positive style, exclusive Geometry owner and four
  unique, exclusively-owned retired Edge records with no loop links.
- 29 horizontal auxiliary Planes: same flags/style, exclusive Geometry
  ownership, no incident edges, no face loop/region/filling, orthonormal
  horizontal axes and the exact reversed empty envelope
  `[[1,1],[0,0]]`.

The new classifier is limited to release 2022, in the existing isolated
quantity evidence pass. It positively recognizes every excluded face, not
merely a count of failures. No default native mesh status, diagnostics,
unbounded counts or geometry change. Wrong releases, changed flags and
altered empty/nonpositive envelopes were independently tested and refused
on all 67 native face records.

The actual physical native body must independently prove closed connected
planar triangles, with raw directed one-piece volume agreeing with the
normal-oriented measured shell; all 19 passed. Its finite physical vertical
span must agree with the separately decoded record height and its physical
thickness with the nonstacked native material layers and uniquely held Width.
Source category and record class, unique owner, representable wall, no
folded/mapped/foreign/hidden/partial mesh and no body pieces are required.
All other quantities and release layouts remain untouched.

## Why other 2022 wall quantity fields are not promoted

Every reference wall has authored opening relations and side profiles with
cut notches. The exported native GrossSideArea/GrossVolume nevertheless
equal the corresponding net quantities. That is not independent evidence
for gross quantities which should exclude deductions from openings. Summed
layer swept-solid volumes disagree with explicit NetVolume on 6/10 house
walls (worst 2.99%) and 5/9 office walls (worst 3.42%). Largest actual
layer side-profile areas disagree with the native NetSideArea on 8/10 house
walls (worst 7.35%) and 6/9 office walls (worst 4.75%). The unified wall
body and individually joined layered reference bodies are not physically
interchangeable; do not infer or promote standard gross/net quantities from
them without an independent source/semantic proof. Joined body extent and
original location-curve Length likewise remain separate.

## Actual candidate audit

The first combined M13 native executable
`55cf0495ae3fbb678e65b7f745beca17b7514680fae7d28a11f99e483774ace8`
exported all 19 new Heights. Each matched both explicit native quantity
and independent physical native reference height, worst relative error
`9.992007221626409e-16` (house) and `7.771561172376096e-16` (office).
The wall-specific additions were exactly 10 + 9.

The complete opt-in output retained all previous dimensional quantities
and provenance, identical colors and non-Qto IFC graph. The only diagnostics
count changes were 15 and 14 independently approved new opening Qto sets
from a separate M13 lane. No wall quantity sets added (the Width sets
already existed). The house combined run retained four unresolved room
review values; those are separate from this fully verified wall lane. Any
subsequent candidate executable must rerun the actual same-save checks.

## Reproduction

Run the two exact native pairs locally. The wall audit verifies source/ref
hashes, identities, typed SI quantities, independently transformed
reference layer spans, actual missing-only delta, existing graph and old
report preservation. Other-lane keys are accepted only through the
explicit independent pre-candidate approval manifest. See
`audit_m13_wall_2022.py`, `prepare_m13_2022_approvals.py`, and the M13
canonical quantity regression. The two exact sources stay local; only
public pinned GUID/Tag/field/method approval keys and aggregate results
are published, not source or model derivatives.
