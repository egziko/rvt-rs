# Native RVT MEP network report (M14, opt-in research utility)

Export a read-only JSON evidence report straight from an RVT. No reference IFC,
Revit process, generated IFC or geometry/proximity matching is needed. The
utility is isolated in `rvt-probes`; the standard converter, exporter, quantity
semantics and existing IFC output are untouched.

## Use

With the locked workspace and a fresh output filename:

```sh
cargo build --locked --profile ci -p rvt-probes --example rvt_mep_network
RVT_MEP=target/ci/examples/rvt_mep_network
"$RVT_MEP" input.rvt --output network.json
"$RVT_MEP" --crosscheck input.rvt network.json
python bimcollect/audit_m14_mep_network.py input.rvt network.json --negative-controls
"$RVT_MEP" --self-test
```

The executable accepts matching saved/layout Revit 2023–2027 under the native
record reader; this report's actual measured fixtures are four Revit 2025
models and an independently checked Revit 2023 sample. Other release coverage
is not independently established for this tool.
No existing output is overwritten. The source is hashed before and after the
read; the report includes that SHA-256. Report raw records may be confidential;
keep actual project report JSON local. This repository contains the generic
reader, tests and public aggregate results only, not private reports or IDs.

## Evidence and output

- Each admitted owner is its own complete bounded channel-102 graph with a
  checked serialized root ID matching the current native index. The indexed
  revision must route to the actual record partition. Contrary or duplicate
  current owners are quarantined, not substituted by the latest available copy.
  The owner provenance includes native element ID and UniqueId, creation and
  stored revision, source stream/group/offset and body SHA-256. IDs are decimal
  strings to preserve wide integer values in JavaScript consumers.
- A connector key is `(native element ID, Connector.m_nIndex)`, never its list
  position. Its decoded owning pointer must come from a measured connector
  manager reachable in that same exact native owner graph, with matching object
  token and class tag. Duplicate connector indices and unproven manager pointers
  are refused. The raw `m_arrRefs` array preserves ordinal, raw target ElementId,
  connector index and native connection type. A malformed or unread reference
  does not create a connection. Connector, pointer and calculation lookups are
  indexed once per owner rather than scanning its graph for every connector.
- `reciprocal_connections`: a unique native type-1 reference in both directions
  between two distinct accepted physical owner connectors. System and system-type
  records can never be physical endpoints. Both reference
  ordinals are retained. A one-sided observation with exact endpoints is
  reported separately, not certified. Self-owner, dangling, duplicate and other
  unresolved observations are not promoted to physical edges.
- `exact_flow_memberships`: a unique same-owner connector-calculation pointer
  token refers to the current connector. The calculation's stored `m_idSystem`
  must name an exact current HVAC or piping system. Contradictory type-4 evidence
  or domain/system disagreement is refused. Native system and system-type
  records retain their explicitly stored name, type ID and classification;
  unknowns are null. Raw direction/flow values are stored observations, not
  API-evaluated engineering data or converted units.
- `exact_circuit_memberships`: a current electrical system connector's unique
  native type-1 or type-4 reference names the exact component connector, and that
  component reciprocates with exactly one type-4 reference to the same system
  connector. They are circuit membership evidence, **not physical joins**. Raw
  circuit references and unresolved membership observations remain separate.
- Components are an **element adjacency projection** of accepted reciprocal
  physical links, not a hydraulic/airflow/electrical path through equipment.
  No internal fluid continuity or engineering routing is inferred.
- Coverage reports unread streams/partitions, outside-route records, missing
  or refused graphs and references, and omitted complete nonconnector family
  instances. Bounded record/connector/reference budgets fail rather than silently
  truncate. `complete_selected_read` applies only to the selected classes and
  conditions, never claims a complete whole-building network.

## Measured native validation (without any IFC file)

All four public MIT-licensed RE1 RVTs were pinned against
[`research/re1-models.tsv`](../research/re1-models.tsv). Root compiled the
research-feature library, then the final formatted example was linked against
that actual library with Rust 1.101.0. The independent native reader re-read
`family_instance_joins` and `connector_ports`; the Python auditor separately
reconstructed exact edges, memberships and adjacency from raw output witnesses.

| Public RVT | Current connectors | Native systems | Reciprocal physical links | Exact flow memberships | Exact circuit memberships |
|---|---:|---:|---:|---:|---:|
| Mechanical | 166 | 5 | 73 | 149 | 0 |
| Plumbing | 291 | 8 | 128 | 263 | 0 |
| Electrical | 131 | 13 | 0 | 0 | 55 |
| Architecture (negative) | 0 | 0 | 0 | 0 | 0 |
| **Total** | **588** | **26** | **201** | **412** | **55** |

The native reader independently reproduced all 532 directed type-1 observations
on Mechanical and Plumbing, including 130 self-owner references deliberately
not converted into physical connections. All 201 accepted physical links and
412 flow memberships matched the independent native reader. For electrical,
55 pairs (43 circuit-side type-1 and 12 type-4) had exactly reciprocal member
connector type-4 evidence; every corresponding member element was confirmed
by the independent existing system reader. There were no electrical physical
joins. One Electrical current record was outside the indexed route and was
quarantined; 17 unresolved system-reference observations were left withheld.
No source-only evidence proves unobserved connectors/routing or their IFC
export equivalence. No coordinates are used to guess joins.

The final CLI synthetic controls rejected duplicate/self/dangling/nonphysical
references, missing reciprocal witnesses and invalid native ID shapes. A
separate 23 actual-report mutation controls rejected inconsistent source hash,
route, manager token, duplicate identity, fabricated reciprocal physical link,
flow system and circuit return. The reports are regenerated locally rather
than committed. See [aggregate machine-readable results](benchmark-results/M14-MEP-NATIVE-RESULTS.json).

## Cross-version native 2023 source control

The separately pinned Autodesk MEP basic sample (Revit 2023,
[`research/autodesk-sample-projects.tsv`](../research/autodesk-sample-projects.tsv),
SHA-256 `5b2331579140cc621d23b5642d24b2b7bbb6727e26610156962909d725e44e6a`)
passed the final actual CLI, report reconstruction and independent source
re-read. The model's redistribution terms were not checked; only public
aggregate counts and its pin are included, never the source file or raw IDs.

| Native evidence | Verified 2023 count |
|---|---:|
| Exact current connectors | 9,391 |
| Systems | 238 |
| Reciprocal physical links | 2,910 |
| Exact calculation-based flow memberships | 5,011 |
| Exact reciprocal circuit memberships | 1,089 |
| One-sided observations withheld from certified links | 304 |

All 10,389 reported directed type-1 observations matched the independently
re-read native source. There were 2,262 self-owner and 2,003 unresolved target
connector observations, none promoted. All 7,241 selected record graphs were
complete, with no unread partition, outside-route record or refused connector.
Nevertheless, the missing target witnesses and one-sided references preclude
a complete-network claim. All 2,910 physical links, 5,011 flow memberships and
1,089 circuit member-element observations passed independent native checks.
This tests the older 32-bit ElementId representation without an IFC reference.

Across the five native RVTs (RE1 and this 2023 control), the report admits
**9,979 exact connectors, 264 systems, 3,111 reciprocal physical links, 5,423
flow memberships and 1,144 reciprocal circuit memberships**, with all 10,921
directed type-1 observations independently reproduced. These counts refer to
source observations on the measured models, not a universal IFC equivalence
claim.

The final system/type nonphysical-owner guard was compiled and its synthetic
negative passed. All five actual public source reports, independent graph audit
results, and independent native reread results were rerun; all 15 artifacts
matched the preceding validated candidate byte-for-byte. No private source
identities, hashes, or reports are part of the public benchmark.
