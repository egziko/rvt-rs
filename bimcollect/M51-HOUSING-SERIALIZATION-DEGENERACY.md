# M51 — housing serialization-degeneracy diagnosis (research, no recovery)

The exact published M49 normal converter was rebuilt byte-for-byte and tested on the licensed BIM4LCA Revit 2024 concrete housing terrain model (© Nordic Innovation, CC BY-SA 4.0). The ordinary IFC quality audit reported **3,238 exact-zero-area indexed triangles** and zero audit errors; this is not a same-save accuracy or production pass. The reference IFC is not documented as an exact same-save export. Raw model records, identifiers and coordinates are not included in this report.

## Source attribution

All 3,238 warnings are counted once per STEP face-set definition, confined to five saved-graphics face sets. When shared mapped sets are counted per occurrence use, there are 7,618 affected triangles. Three mapped family definitions exported as USERDEFINED geographic elements contribute 2,484 definition warnings (3, 2 and 4 occurrence uses); one direct waste-terminal set contributes 753 and one direct space set contributes 1. These geographic family definitions are not withheld Toposolid terrain. 3,229 warning triangles have distinct indexes but two identical serialized positions; nine have three distinct collinear serialized positions.

A separately compiled read-only probe used the exact current native channel 102/103 source records and the ordinary `run_export` model. The ordinary writer reproduced the complete IFC byte-for-byte. All eleven corresponding occurrence-use meshes match decoded native saved-scene vertex bits and ordered triangles. The direct room and waste-terminal scenes were complete in this selected reader; each of the nine mapped family scenes had an independent partial-scene diagnostic, not complete body proof. All 3,238 definition-exemplar warnings and all 7,618 occurrence uses are exact nonzero dyadic triangles before the writer in decoded world feet, localized feet, and converted binary metres. They first become exact zero area at the six-decimal-metre serialization step. The aggregate prewriter area estimate of affected definition triangles is 1.56149 mm², with exact L1 upper bound 2.02037 mm²; neither area is a standardized native quantity. All repeated-position warning triangles have surviving positive serialized edge support, but no support group cancels its raw signed indexed boundary. The mapped groups also have distinct prewriter variants despite identical serialized grids. Deleting a degenerate serialized triangle or changing a shared map in isolation would not establish source equivalence or topology preservation.

## Local precision simulation (no writer change)

Only the two directly represented complete-reader scenes were simulated at alternate decimal precision using the original prewriter coordinates and unchanged ordered index triangles. Exact-position incidence is a measurement, not a repair or a promise that vertices with coincident coordinates should be welded. Counts below are warnings / positional boundary edges / positional vertex components / shared-edge face components for the waste-terminal scene.

| Decimal places in metres | Zero-area triangles | Boundary edges | Vertex components | Shared-edge face components |
| ---: | ---: | ---: | ---: | ---: |
| 6 (ordinary) | 753 | 2,528 | 12 | 14 |
| 7 | 682 | 2,553 | 13 | 15 |
| 8 | 158 | 2,645 | 13 | 15 |
| 9 | 46 | 2,673 | 13 | 15 |
| 12 | 37 | 2,708 | 13 | 20 |

Every tested finer precision for this direct waste-terminal scene reduces exact-zero warnings but increases positional boundary count and splits components compared with the six-decimal baseline. The prewriter scene itself is not a proven closed solid. For the direct room scene, its one warning remains at every tested precision; the positional boundary count is 8 at six through nine decimals and 12 at twelve. An apparent planar diagonal alternative at serialization is refused because the old exact-position edge has multiplicity four, outside the independently established two-incidence repair scope.

No investigated finer grid meets the no-worse topology requirement for both direct scenes. **No deletion, weld, precision increase, map change, source repair or standardized quantity promotion is justified.** Ordinary output and the strict production gate stay unchanged. A future narrowly scoped repair must prove native authority, all affected closed or open boundary relationships, source-versus-rounded geometry, explicit instance transforms and map sharing, independent IFC kernel/visual parity, and exact unrelated quantities. Reducing a warning count alone is not sufficient.
