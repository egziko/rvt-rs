# M12 public waste-terminal native carrier research

**Research-only; no production IFC/Qto or preview promotion.** The isolated
B-spline laboratory decoder can greatly reduce the measured surface discrepancy,
but the complete component identity proof remains withheld.

## Reproducible inputs and scope

- Fork base: `0ba4078087ef6cdbcbbca612640c76f24eee45d5`.
- Isolated adaptation of upstream [rational B-spline profile support](https://github.com/DrunkOnJava/rvt-rs/commit/5e4d8021c411c0d5856c9cff373ce387e09c1450), retaining M11's existing stricter combined closure refusal and quantity-only exclusions. Lab patch SHA-256 `82966e1a133c4d390a7046db15f8da58776afe1ebd4aa9d5ef0c4bd29791a2e1`. No production converter relaxation.
- All twelve occurrences are six repeated roots in each of two Nordic public BIM4LCA terrain BuildingPermit models: `1360562,1360832,1360862,1360892,1360922,1360950`. The native source family symbol is the same `1360349`; this is **one family, not twelve independent families**. The exact native IFC class/Tag/GlobalId match the baseline on every root.
- Source pins, available through the repo's pinned Nordic fixture manifest:

| Fixture | RVT SHA-256 | Native Revit IFC SHA-256 | Exact M11 baseline IFC SHA-256 |
|---|---|---|---|
| Office Terrain Concrete BuildingPermit | `12477111d81ffca78d87a22a64d5e1f69ff1f8d027148c749e7c2d570087ecad` | `efe164b29316e5b8959152bb883cfbb70555ee9a787114b4a22d7c43ea72ea63` | `64e529e9197108f02eee2c4bb17085b35c9e660d614b5019eaeb971653c84d33` |
| Office Terrain Timber BuildingPermit | `838118fd85da2451e47448dd4dae1b1dac9b3a74dbaedfbae4afce9ca915c57c` | `4defb5d158fcbd6dc3098c423c153e6fc2778796bda1cf5c4fe33c86199ff39b` | `d725c418fe1c22bd768d7c03aa2d4818b1c1609e6a2ae38342b2fecaba49f9cf` |

Actual Rust 1.101.0 lab feature example `probe_m12_carrier_shells` executable SHA-256 `3b533d07221718c3b0f66c06db44b9d9036fdae0c3acc294ccfceefa80a4f3cb`; source SHA-256 `b2fa081cb469a969d37cdd882f3820595051a1c80d5885b4877ec4ab48228173`. It independently checks current source owner identity, selected path/rigid transform, exact face pointer offset/token/class/target GraphEdge, and emits the actual already transformed primitive triangles. Successful complete probe JSONL SHA-256 concrete `e86978c89fe05b662e82e8dc75a082a1e7ae2297e26ef984159c4ce1999a84ca`, timber `2683032afd0af40b076368f219c718e22be4ffa2af24ea5ca15addb8e4a36b82`. These pins describe actual run bytes; no source mesh files are published.

## Actual native carrier finding

All 12 roots: seven selected Geometry objects from the same current owner,
six nonempty groups 63,70,71,72,73,77 with 66 whole Face source records each.
Their exact source GraphEdge records resolve and match the actual emitted
face tag order; **792/792 source Face pointers independently verified**.
Selected carrier11 emits no primitive or face-source record in the complete
first probe. The later explicit-count topology probe was aborted before that
carrier; therefore its empty-array semantics are not admitted as proven.

Every one of the **72 nonempty carrier groups** is independently edge-closed
(two opposite edge incidences under 1e-6 ft weld), positively oriented, zero
internal duplicate or degenerate facets. Five groups each have one connected
component; group73 has two disconnected edge-connected components, not yet
independently corroborated by exact native Face/Loop/Edge adjacency.

| Native carrier object index | Source whole faces | Triangles | Connected components | Internal bad edges / duplicates / degenerates | Whole source carrier reference association |
|---:|---:|---:|---:|---|---|
| 63 | 18 | 876 | 1 | 0 / 0 / 0 | one native IFC item |
| 70 | 11 | 240 | 1 | 0 / 0 / 0 | one native IFC item |
| 71 | 6 | 12 | 1 | 0 / 0 / 0 | one native IFC item |
| 72 | 6 | 12 | 1 | 0 / 0 / 0 | one native IFC item |
| 73 | 12 | 24 | 2 | 0 / 0 / 0 | two native IFC items jointly; **not split** |
| 77 | 13 | 260 | 1 | 0 / 0 / 0 | one native IFC item |

Flattening all six gives 1,424 triangles, 10 bad oriented edge incidences and
4 cross-carrier coincident facets per occurrence; do not treat it as one closed
solid. The five singly connected carriers map uniquely by tight world bounds
to five explicit native reference items; the other two native reference items
are scored jointly against the entire unsplit carrier73. No source face is
split or guessed.

A second exact native topology probe was written and built; first literal loop
class assumption was corrected using the existing `validate_face_loop`
decoder contract (only closed `EdgeLoop` or `EdgeLoopWithChainEnvelopes`
with exact current owner). The actual concrete probe still aborted at
`missing/ambiguous exact face topology edge` when walking carrier73's first
measured Face tag250. The exact source Face pointer and 12-face array count
were observed, but its complete native loop/edge identity was not. No
unique-token fallback, approximate welding-based split, or semantic guess
was accepted. Next diagnostic is an exact pointer source object/class,
offset, token, candidate edge count, and bounded raw native record/registry
witness. Only after that proves a complete source Face adjacency partition
may the disconnected group be represented as two explicit source components.

## Actual sampled surface comparison

Compare all distinct triangle vertices, centroids and edge midpoints both
ways in each file's own normalized site frame / internal feet, with no
centering or registration fit. Each triangle mesh is compared to its exact
matched native reference; the sample maximum is not a continuous
Hausdorff-distance guarantee, especially for coarsely tessellated IFC.

Across all twelve occurrences:

- Previous box vs native: **297.840326899 mm** maximum rich sampled discrepancy.
- Decoded complete primitive surfaces vs native: **4.378883367 mm** maximum
  bidirectional rich sampled discrepancy (about 98.5% reduction).
- Native reference vertices to candidate: **0.271908438 mm** maximum,
  within the upstream measured asymmetric 0.3048 mm reference-vertex bar.
- Candidate vertices to reference: about **4.205859028 mm** maximum.
- This is not a pass of the strict symmetric 0.3048 mm sampled criterion.

Per-carrier residuals repeat across the two public saves and placements:

| Source object index | Max rich sampled discrepancy (mm, approximately) |
|---:|---:|
| 63 | 4.378883367 |
| 70 | 0.303568836 |
| 71 | <0.000000001 |
| 72 | <0.000000001 |
| 73 (unsplit against both reference items) | <0.000000001 |
| 77 | 0.184779965 |

The exact source geometry visually approximates the native family far better
than its box; however, the strict source-component identity, symmetric
precision, and independent-family gates remain incomplete. No geometry
or quantity is admitted automatically.

## Why separate native components are not a trustworthy aggregate volume

The native reference itself has seven explicit Closed=True polygonal face
sets per occurrence. All **84/84** reference items independently edge-close
as one positive-orientation component. Aggregate reference mesh has 2,072
triangles and 16 bad combined oriented edges per body. Across 252 unordered
reference component pairs, 144 have a supporting-plane separation certificate;
108 remain unresolved by that conservative certificate.

An independent solid-angle winding diagnostic samples each unresolved pair's
boundary vertices, centroids and edge midpoints for strict interior points,
requiring a near-integer nonzero winding and distance >0.003048 mm from the
other shell. **36 component-pair occurrences** (three in each body) have
observed strict interior penetration, maximum sampled distance 12.534372394 mm,
zero ambiguous nonzero winding samples. The other 72 unresolved observations
do not establish disjointness. This is sampled evidence of overlapping
tessellated components, not a Boolean analytic-solid proof. A union or sum
volume is not warranted. Neither the native reference nor generated
baseline has any IfcElementQuantity set for these target waste terminals.
No Qto is created; no overlap or clash accuracy claimed.

## Reproduce the diagnostic

Build the lab feature probe on a separate source checkout (the adapted
B-spline lab patch is required, not production source). Use six roots above;
run the same-save fixture inputs only. Keep raw source/derived mesh reports
local. The source audit refuses any unexpected model pin, source scope,
pointer identity, missing core geometry, or ambiguous single carrier match.
The six-carrier diagnostic **never** grants preview/production admission.
The stricter seven-component candidate audit is available for future native
loop/edge source proof; its topology gate refused in this run.

The archived [lab patch](../research/m12-nurbs-lab.patch),
[complete carrier probe source](../research/probe_m12_carrier_shells.rs)
and [refused topology probe source](../research/probe_m12_carrier_topology.rs)
are research inputs only. Apply the patch to the exact M11 base in a
separate checkout, copy the complete carrier probe into `probes/examples`,
then build with `cargo build --locked --profile ci -p rvt-probes --example
probe_m12_carrier_shells`. Do not apply the patch to the production branch.

Example after building and writing the complete exact pointer probe JSONL and
reproducing M11 baseline IFC with fixed source date:

```sh
python bimcollect/audit_m12_carrier_shells.py --kind concrete --repo . \
 --rvt "$CONCRETE_RVT" --reference "$CONCRETE_NATIVE_IFC" \
 --baseline "$CONCRETE_M11_IFC" --probe "$CONCRETE_SOURCE_JSONL" \
 --output "$NEW_RESEARCH_REPORT.json"
```

Repeat with timber; do not overwrite an existing audit result. Use
IfcOpenShell 0.9.0.post1 and NumPy, the pinned public source and native export,
and the verified probe source. Thirteen Python unit controls passed for
closure, disconnected components, duplicate/invalid index refusal,
support-plane contact/separation and unique correspondence. Additional
synthetic source-edge adjacency and winding tests passed; these are
algorithm controls, not proof of the refused real native adjacency.

**Final status:** 0 automatic geometry or Qto recoveries from this lane;
valuable measured source and surface evidence, with no relaxed production
closedness rule, no preview OBJ and no private model-data publication.
