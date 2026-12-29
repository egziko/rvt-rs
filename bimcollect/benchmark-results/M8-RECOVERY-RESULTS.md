# M8 — Native room topology, circular roofing and Revit 2027 proxies

Base fork commit `90b11044aec81a5577951518b238ae73568606c9`.
Rust 1.101.0 locked default-feature `ci` profile, Linux x86_64;
IfcOpenShell 0.9.0.post1; fixed `SOURCE_DATE_EPOCH=946684800`.
Final tested binary SHA-256: `9c543da2a775176f7ed4bee887fd888fd989da7921884517df1f371d6473a69e`

All added measures require `--recover-quantities`. Native room and
roofing measurements are kept distinct from existing default geometry.

## Verified candidate quantities

| Recovery family | Core 11 pairs | Previous holdouts | Extra 2027 office holdout | Total |
|---|---:|---:|---:|---:|
| Closed native RoomElem NetVolume | 3 | 0 | 0 | 3 |
| Equal disjoint native circular roofing profile GrossArea | 2 | 0 | 0 | 2 |
| Revit 2027 single closed planar proxy NetSurfaceArea | 0 | 12 | 10 | 22 |
| Revit 2027 disjoint closed planar proxy NetSurfaceArea | 0 | 24 | 20 | 44 |
| **Total** | **5** | **36** | **30** | **71** |

Extra stair variants and original 2019 regression controls have no new
recoveries. All 71 new quantities have unique explicit reference Qto and
independent actual reference geometry support. The original 11-pair
conventional denominator is kept separate from the version holdouts.

- Three additional actual office RoomElem volumes are independently
  measured by the shifted planar face layout: 102.9250869014207,
  1401.212100564863, 1196.2574691480204 m³. The raw stored face edge loops
  are reconstructed and constrained triangulated, preserving native
  vertex stations and holes. The measured oriented closed manifold has
  consistent edge/vertex links and a conservative determinant snap
  bound. Owner, source stream, profile and record envelope corroborate
  identity; the stored bounding box is not a volume source. Eight more
  native rooms remain refused. Independent original Revit voided-prism
  geometry agrees to at most approximately 1.08e-5 relative error.
- Two actual roofing covering instances in the housing contain three
  equal disjoint circular native saved shells. The profile choice is
  invariant and each analytic radius-based section is 0.0314159265359
  m², corroborated by closed native cap rings and volume. Do not sum
  separate profile areas or choose an arbitrary axis. Both independently
  exported explicit areas of 0.0314117261312 m² agree within 0.0134%;
  exact reference analytic geometry agrees within numerical precision.
  Nine other missing housing roofing gross areas are refused.
- Revit 2027 scope extension reuses the same M7 source-qualified closed
  planar proxy mesh gate, with held native NetVolume, unique identity and
  disjoint component proof. Two independently pinned Revit 2027 controls
  contain 48 and 40 explicit reference proxy surface areas. The actual
  CLI admitted respectively 12+24 and 10+20 single/disjoint surfaces.
  All 22 ambiguous/overlap cases stay withheld, all 88 existing volumes
  and identities unchanged. Maximum relative error against explicit
  reference Qto and independent actual reference geometry is 2.78e-14.

## Deliberately withheld experiments

An attempted legacy wall producer proved eight exact native rectangle
witnesses independently, but both integrated trial builds emitted zero
new rectangle Qto. A compound cut-floor prototype independently proved
exact native body geometry, but the actual integrated reader disclosed
three unbounded surfaces; their native record roles must be understood
before allowing any exception. Both producers are removed from the
release, avoiding extra native passes for no recovery. No unverified
standard quantities are promoted. See [deferred research](M8-DEFERRED-RESEARCH.md).

## Final regression

All 25 final public RVT/IFC model pairs passed the strict actual CLI
audit. All 75 default IFC, diagnostics and takeoff artifacts are byte-
identical to the corresponding M7 outputs: 72 historical pinned
artifacts and three from the fresh additional Revit 2027 office M7
baseline. All previous opt-in recoveries and supplemental review
evidence and non-Qto IFC semantic geometry graphs are preserved.
All 71 new quantities independently verified, all as explicit reference
matches plus specialized reference geometry evidence. All 75 final
opt-in artifacts also equal the first measured candidate; removal of
dormant producers did not change any tested output.

Unchanged core denominator: 45,396 legitimate explicit reference
measurements. M7 43,350/45,396 (95.49%); M8 **43,355/45,396 (95.50%)**.
Remaining omissions 2,041 (1,994 matched missing and 47 unmatched).
The added 66 Revit 2027 holdout fields do not enter core completeness.
Existing defects and known mismatches are unchanged, including three
preexisting differences on the newly introduced office 2027 baseline.

127 Python tests, eight portable topology tests and twelve portable
roofing geometry contracts pass; a separate shifted native parser
contract and actual raw witness probes also pass. No new incorrect or
unverified additions. This is not universal RVT accuracy or a private
production-readiness guarantee.

[Aggregate results](M8-RECOVERY-RESULTS.json) |
[Additional holdouts](M8-HOLDOUTS-RESULTS.json) |
[Reproduce the regression](M8-REPRODUCE.md)
