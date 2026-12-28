# First milestone results, 28 December 2026

Built successfully with Rust 1.101.0 (`cargo build --locked --profile ci --bin rvt-ifc`). All three reference-model regression runs completed. Baseline is original official v0.31.0 output. The opt-out CLI passed; attempts to use the source RVT itself as takeoff output were rejected and the input hash remained unchanged.

| Fixture | Non-opening IFC elements unchanged (GUID + class, dimensional Qto keys and values) | New evidence |
|---|---:|---|
| Revit 2025 walls | 5 | 1 missing wall length: trimmed curve agrees with reference |
| Revit 2025 rooms, doors, windows | 19 | 3 missing wall lengths: all trimmed curves agree |
| Revit 2024 concrete office | 12,667 | 514 missing wall lengths now have native alternatives for review |

Native curve and joined/trimmed length are distinct. In the concrete office among 514 missing lengths: **326** had only the location-curve value agree within 1%; **124** had only trimmed length agree; **14** had both agree; **50** had neither agree. Thus 464/514 have at least one matching candidate, not a safe automatic rule. Two doors recover opening width/height candidates (four fields) all matching the reference; their type sizes do not. The volume-equivalent member cross section is intentionally labelled separately and review required: **0 of 9,995** match the native section area within 1%. It must never be used as an automatic replacement for Qto.CrossSectionArea; this negative result shows why provenance matters. Slab volume remains a gap. Next step: identify the exact wall/door selection conditions and native nominal section profile data, test on a separate fixture, and only then consider promoting a quantity to standard IFC Qto.

The regression compares dimensional Qto records and element identity, not full geometry equivalence or all properties. The new report leaves IFC output and its standard Qto values unchanged by design. No customer data, project writes, or price changes. User-provided RVT/IFC validation still pending.
