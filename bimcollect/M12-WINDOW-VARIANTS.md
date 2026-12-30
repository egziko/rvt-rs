# M12: exact Revit 2026 evaluated instance / drawn-symbol window dimensions

The normal M11 pre-deduplication parameter census still refuses ambiguous raw
slot flags. This independent opt-in quantity lane is limited to a separate,
fully corroborated 2026 save and 2026 native layout family shape. It does not
reinterpret the ordinary slot flag, promote type defaults, substitute an
opening's bounding box, or modify default IFC, `OverallWidth`/`OverallHeight`,
existing quantities, units, geometry, or previous recovery evidence.

## Measured source contract

- Unique current `FamilyInstance` owner in the exact channel-102 bounded graph;
  direct, unambiguous `m_pInstParams` owner, exact raw/resolved Double slots with
  no duplicates, reporting, wrong storage or raw projections. The own nominal
  Width/Height built-ins (-1001301/-1001300) and the independently saved rough
  built-ins (-1001305/-1001304) are all present, positive and exactly equal in
  each corresponding dimension. On this measured instance, the stored instance
  flag is false and the four expressions are null. The strict M11 census
  deliberately continues to report the nominal slots as ambiguous.
- A distinct current master `FamilySymbol` is exactly the model's IFC type ID;
  a different independently linked drawn `FamilySymbol` names that master and
  belongs to the same positive native family. The same exact raw-owner proof
  on their `m_pParams` verifies both native nominal and rough built-ins, but the
  symbol slots have true instance flags. Each nominal slot's raw inline
  expression resolves via one exact source edge to a `ParameterExpression`
  naming the corresponding rough built-in; the raw saved nominal and rough
  values independently agree. No formula is evaluated. Rough slots are not
  substituted for missing nominal slots.
- The own instance and its actual drawn variant hold exactly the same two
  effective nominal values; the master defaults differ on at least one axis.
  Both existing decoded native dimension witnesses themselves name this
  exact `FamilyInstance` and agree with the independently measured raw feet.
- Independently read cut-solid, instance-local-box and symbol-wire width
  agree with the nominal Width. Cut and box Heights agree with each other,
  either the nominal Height or the separately observed 150 mm sill addition.
  These only corroborate the shape scope; the quantity value comes from the
  exact nominal instance, not the cut or box.
- The unique exported `IfcWindow` occurrence must have the *entire* measured
  triplet Width/Height/Area absent, with no duplicate quantity set. The Area
  is only the measured nominal product from the same independently
  corroborated instance owner. All prior values are immutable. No door,
  other category, other release/layout, partial pair, or arbitrary family
  with conflicting flags/expressions is included.

## Same-file independent oracle

The local-only additional FlowBIM 2026 house pair is already pinned in
`research/holdout-models.tsv` (official native Revit IFC4X3 export from the same
saved model). Its source files have no stated redistribution licence and are
never committed with this fork. The public aggregate may report only counts,
not individual source element IDs or measurements. IFC4 and IFC4X3 both
standardize `Qto_WindowBaseQuantities` Width, Height and Area as length/length/
area quantities referring to the window's lining:
[IFC4](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/FINAL/HTML/schema/ifcsharedbldgelements/qset/qto_windowbasequantities.htm),
[IFC4X3](https://standards.buildingsmart.org/IFC/RELEASE/IFC4_3/HTML/lexical/Qto_WindowBaseQuantities.htm).

The actual M11 exporter and native reference had 128 exactly matching
occurrence GlobalIds. Fourteen windows genuinely omitted all three standard
quantities. The independent strict raw census on the same RVT verified all
14 current instances and 11 distinct current master/drawn symbols (three
families, four master types); all 42 native nominal length/length/area values
agreed with the actual explicit dimensional native IFC4X3 quantity values to
1e-9. Two windows showed the measured taller cut with unchanged nominal
Height; the raw nominal instance and drawn symbol still agreed exactly.
The actual final combined candidate passed the strict same-input delta oracle:
**42 new standardized quantities on 14 windows**, zero relative error in the
source-to-candidate takeoff values, 128 unchanged occurrence identities, and
all prior quantities, recovery evidence and non-Qto IFC graphs preserved.
Fourteen new single-window quantity sets (108 → 122), fourteen new quantity
relationships, and exactly 42 physical quantities (334 → 376) were independently
counted, with no orphan/shared sets or quantities and complete prior quantity
graphs unchanged. The sole diagnostics difference was the intermediate model
entity count (1021 → 1035), exactly the measured 14 new Qto sets. Every other
diagnostic field and color evidence remained unchanged.

Reproduce the pinned local pair with the existing holdout fetch procedure.
Generate actual M11 and candidate opt-in IFC, diagnostics and takeoff with the
same arguments and fixed `SOURCE_DATE_EPOCH=946684800`. Obtain the JSON array of
unique positive target IDs from the prior report (IfcWindow with all three
standard fields missing), and run the separate native source probe:

```sh
cargo build --locked --profile ci -p rvt-probes --example probe_m12_window_variant_dimensions
./target/ci/examples/probe_m12_window_variant_dimensions local.rvt local-ids.json > local-variant-census.json
python3 bimcollect/audit_m12_window_variants.py local.rvt native-reference.ifc \
  actual-m11-on-dir actual-m12-on-dir local-variant-census.json
```

The oracle pins exact input bytes, reconstructs eligibility before inspecting
candidate recovery rows, independently checks source identities and units,
explicit standard native reference Qto, previous report/quantity evidence,
all non-Qto IFC graphs, complete prior and new Qto relationship graphs, STEP
representable values and diagnostics (only the exact +14 model entity delta
is permitted; every other field must match). It
prints aggregate only and refuses unexpected or missing additions. The 25
existing public same-save regression pairs remain separately required. No
private model sources, same-save native reference, IDs, or derived artifacts
are published. Native IFC geometry limitations and unresolved other quantity
classes remain separate work; this evidence cannot be extrapolated to a
2026 save with 2025 native layout.
