# M23: current-owner identity bridge (research; opt-in only)

## Result
Pinned Nordic HVAC Housing Concrete public RVT (2024) and third-party MagiCAD IFC: all 7,211 ordinary emitted numeric-tag products independently bound via a current native owner witness. Every candidate GUID is reproduced by the current writer's document-seeded SHA-256 UUID-v8 fallback; every vendor GUID is the independently derived native default IFC GUID (episode XOR original-ID suffix of current Revit UniqueId). All 398 unique current stored-own IFC GUIDs are corroborated by both independent direct DataObject scan and current root string parameter -1019000; on this model they equal the default/vendor GUID. No matching by numeric Tag alone, geometry proximity, or fitted registration. Exact source file SHA, output SHA and probe SHA are in the aggregate results. This is an identity bridge, **not** proof of identical save, quantity validity, or export readiness.

## Root cause and safe compatibility
The legacy Global/History reader's fixed offsets do not parse the 2024 Nordic history; it returns an empty default map (reported successfully empty, not proof of a parsed history). The existing writer exits early from model-global-ID resolution when that map is empty: thus even 398 scanner-found stored-own keys are ignored. The current owner census instead uses strict channel-102 current schema and exact selected owner root ElementBase; it is independent of the legacy history parsing. Existing output GUIDs remain untouched. Do **not** introduce a blanket GlobalId namespace migration, or mutate production BIMCollect data. A future explicitly versioned opt-in converter identity mode requires regression evidence against older already-matching ordinary models, duplicate and reserved/split exporter rules, plus a separately authorized migration policy. This report provides a safe interim read-only cross-check.

## Opt-in proof tool
Build the companion Rust probe as an RVT probe example, using the source schema feature; the research binary was built against the preserved feature-enabled parser. Run the standalone Python helper with IfcOpenShell installed:
```
python rvt_identity_alias.py INPUT.rvt CANDIDATE.ifc COLORS.json /trusted/probe_m23_identity_alias PRIVATE.json \
  --probe-sha256 TRUSTED_EXECUTABLE_SHA256 --aggregate AGGREGATE.json
```
The source, actual candidate IFC, color provenance sidecar and trusted probe are hash-checked before and after use. Only canonical unique numeric product Tags with exact current owner witnesses and independently regenerated candidate GUIDs are linked. Maximum 20,000 requested owners; 180s source probe budget; strict 2024 scope. Stored own GUID is preferred only when independently validated and unique within the witnessed domain; otherwise explicitly unresolved. Report contains actual emitted GUID, independently derived native default alias and independently verified stored-own alias, if present. Private report is created exclusively, mode 0600, never overwrites; no conversion or source mutation. Keep it inside the authorized model access boundary. BIMCollect can attach it to the conversion job for explicit cross-checks (input/output hash verification), not replace current IDs, merge entities silently, assume equality with every foreign exporter, or accept authority from an arbitrary uploaded alias report.

Unit tests: 7 pass; pinned real corpus 7,211/7,211 links, 398 stored-own; zero withheld. Scope and raw evidence limitations must remain visible.

## Primary vendor documentation and evidence level
- [MagiCAD 2023 release notes, page 19](https://portal.magicad.com/Downloader.ashx?id=10409&type=product#page=19) discusses duplicate IFC GUID regeneration for Revit split pipes and saving the replacement during export.
- [MagiCAD IFC export tool](https://www.magicad.com/tools/ifc-export/?platform=revit) describes configurable data export.
- [MagiCAD IFC4 MEP certification](https://www.magicad.com/magicad-for-revit-ifc4-certification/) establishes exporter context.
These sources do **not** independently establish a universal Tag convention. The exact GUID derivation against pinned current RVT data establishes this model-specific bridge. Vendor IFC carries FI_Geometria properties, not typed Qto or verified connectivity truth. Geometry comparison uses explicit IFC site frames, not fitting, and class/AABB evidence is diagnostic only.

## Publish whitelist
Only source probes, Python helper, tests, audit source, this document and sanitized aggregate JSONs. Never publish raw source census, private alias report, actual native IDs, raw IFC/RVT, binaries, or model geometry dumps.
