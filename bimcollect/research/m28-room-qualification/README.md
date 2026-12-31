# Private M28 room-volume qualification audit

This is a **standalone experimental audit**, not a converter, a signed certificate, a general IFC validator or an automatic production admission decision. It never invokes Revit or RVT-RS, edits an IFC, publishes a model, or changes a production default. It emits a private, digest-bound JSON report only if the entire supplied candidate passes. The M24 production runtime remains unchanged. The M28 experimental source-only room values must remain review-only unless separately qualified.

## Requirements and actual provenance

Python 3.11+ and IfcOpenShell with working IFC4 geometry support are required. Tested with IfcOpenShell 0.9.0post1. Use an isolated Python environment. The current gate accepts only IFC4 with explicit, unambiguous SI project length and volume units (candidate/baseline metre and cubic metre; independent reference may use supported SI prefixes). Conversion-based and missing/duplicate units are conservatively refused. Target quantities must be finite, positive occurrence-level *IfcQuantityVolume*, exactly named *GrossVolume* in *Qto_SpaceBaseQuantities*.

Use a trusted Revit export made from the identical saved revision, with base quantities enabled, and witness the phase, selected scope, exporter build, named export preset and revision. **Do not assert same saved revision based on room GUID overlap, a single VersionGUID, a file name, or an approximate save-counter comparison.** If uncertain, stop; do not fill a witness after the fact. A cross-save IFC2X3 with no typed quantities is not an oracle. The tool cannot verify a human statement against the Revit transaction, nor independently extract native owner proof from RVT bytes. It checks the exact files and consistency of the declared witness and independently reads the actual typed IFC reference. The trusted operator is responsible for obtaining the native owner/reciprocal shell evidence and accurately recording the runs. A maliciously fabricated witness and run manifest could subvert that trust assumption; report digests are not signatures and cannot establish origin. The tool refuses a reference with bytes identical to either converter output even at a distinct path, but distinct bytes alone do not prove independent native export origin. Work on stable, access-controlled local files, not concurrently editable artifacts.

The ordinary M24 and isolated M28 experimental conversion must use this identical normalized CLI profile, captured with actual executable/RVT/output digests at execution (arguments shown exclude executable and source positional path):

    -o model.ifc --mode geometry --revit-property-sets --diagnostics diagnostics.json --takeoff-report takeoff.json --color-report colors.json --element-provenance --export-decisions --recover-quantities

Both must have successful exit status, no RVT_ environment overrides, the same recorded SOURCE_DATE_EPOCH, and distinct exact baseline/candidate binary digests. Run each in a separate directory. Do not treat old manifests that lack profile/environment evidence as complete unless an independently trustworthy contemporaneous record actually establishes those fields. The tool does not mint or retroactively infer missing run provenance.

## Run record format (one JSON for each run)

Values below are placeholders, not approvals. Each digest is lowercase hexadecimal SHA-256 of the exact file. Replace every placeholder using the actual captured run evidence.

    {
      "schema_version": 1,
      "source_sha256": "<exact consumed RVT digest>",
      "binary_sha256": "<actual executable digest>",
      "exit_code": 0,
      "recover_quantities": true,
      "cli_profile": ["-o","model.ifc","--mode","geometry","--revit-property-sets",
                      "--diagnostics","diagnostics.json","--takeoff-report","takeoff.json",
                      "--color-report","colors.json","--element-provenance","--export-decisions",
                      "--recover-quantities"],
      "rvt_environment": {},
      "source_date_epoch": "<recorded decimal epoch string>",
      "artifact_sha256": {
        "model.ifc": "<digest>", "diagnostics.json": "<digest>",
        "takeoff.json": "<digest>", "colors.json": "<digest>"
      }
    }

## Independent private witness format

Supply the independently validated native-owner evidence file alongside a separate witness JSON binding *every* input and both run records, plus the exact cohort of source-derived proposals. The native-owner evidence must establish the current source room owner, reciprocal closed source shell, profile and units, native/revit-derived GUID, source height and unvoided source volume; the tool hashes this evidence file but does not independently re-run the native decoder or interpret its arbitrary evidence format. A witness with a bare model hash or arbitrary IDs is not adequate real evidence. The reference's IFC GlobalId must agree exactly with the independently mapped native/revit-derived GlobalId; cross-export guessed IDs are not allowed. Use one row per unique native ElementId and IFC GUID, exactly the candidate additions. Do not fill a positive boolean unless it is known to be true independently.

    {
      "schema_version": 1,
      "operator": "<identity of witness>",
      "native_revision": "<verified revision>",
      "reference_revision": "<same verified revision>",
      "phase": "<verified phase>",
      "export_preset": "<native export preset>",
      "exporter_build": "<native Revit/IFC exporter build>",
      "native_owner_proof_description": "<independent evidence method and scope>",
      "same_saved_revision_attested": true,
      "same_phase_and_scope_attested": true,
      "base_quantities_enabled": true,
      "native_ifc4_export_attested": true,
      "both_run_manifests_attested": true,
      "independent_native_owner_proof_attested": true,
      "sha256": {
        "source": "<RVT file digest>",
        "reference": "<native reference IFC digest>",
        "native_owner_evidence": "<independent native witness file digest>",
        "baseline_binary": "<executable digest>",
        "candidate_binary": "<executable digest>",
        "baseline_run": "<run record file digest>",
        "candidate_run": "<run record file digest>",
        "baseline/model.ifc": "<digest>",
        "baseline/diagnostics.json": "<digest>",
        "baseline/takeoff.json": "<digest>",
        "baseline/colors.json": "<digest>",
        "candidate/model.ifc": "<digest>",
        "candidate/diagnostics.json": "<digest>",
        "candidate/takeoff.json": "<digest>",
        "candidate/colors.json": "<digest>"
      },
      "owners": [{
        "element_id": "<exact current native room ID as string>",
        "ifc_global_id": "<exact native/revit-derived room GUID>",
        "reference_ifc_global_id": "<same exact GUID>",
        "strict_source_volume_m3": "<replace with a positive JSON number, not a string>",
        "strict_source_height_m": "<replace with a positive JSON number, not a string>",
        "exact_current_native_room_and_shell_attested": true
      }]
    }

The witness and evidence contain private model identities. Keep them, both IFCs, raw logs and audit output local. Never publish them as an example.

## CLI

    python rvt_room_gross_qualify.py \
      --source /private/model.rvt --reference /private/native.ifc \
      --evidence /private/native-owner-proof.json --witness /private/attested-witness.json \
      --baseline-binary /private/m24-rvt-ifc --candidate-binary /private/m28-rvt-ifc \
      --baseline-run /private/baseline-run.json --candidate-run /private/candidate-run.json \
      --baseline-dir /private/baseline --candidate-dir /private/candidate \
      --out /private/exact-artifact-review.json

Exit 0 creates a new JSON report by atomic no-replace operation in the specified directory. Exit 2 refuses with no successful report. The tool requires at least 1.25 GiB plus 16 MiB free disk at the report location; no potentially large conversion is attempted. Parser/memory/process failures are not successful qualifications. A caller must require both successful exit and an intact report with qualification_pass true; never rely only on presence of a file.

## Gates

- Exact SHA-256s of input RVT, reference IFC, both binaries, run manifests, evidence and outputs must match witness. Inputs rehashed after audit; a changed input is refused. Not protection against an active attacker who swaps/restores files mid-read.
- Refuse converter-output copies as reference, duplicate STEP declarations or any parser diagnostics after each open or during graph traversal. Kernel errors are refused; harmless cosmetic kernel warnings are distinct from parser warnings. The geometry consistency checks remain mandatory.
- Independent typed reference GrossVolume must exist exactly once in canonical occurrence Qto; strictly unique reference/candidate root, owner, Qto and quantity-leaf association. Baseline/candidate/reference Qto must each have exactly one incoming IfcRelDefinesByProperties relationship attached solely to the intended room, not to any type or shared occurrence. Candidate leaf must use canonical stock-writer Name, volume type, positive value, project unit, unset Description and Formula. Only the witnessed exact room cohort can gain this one field.
- Existing held Height (IfcQuantityLength) and NetVolume (IfcQuantityVolume) must be positive, correctly typed, explicit SI-normalizable and match exact baseline takeoff exported-IFC evidence (m/m³) within STEP rounding tolerance. The held takeoff's raw values must corroborate independently witnessed native height and unvoided source volume with the existing Rust predicate abs(a-b) <= 1e-6 * min(a,b). No widened tolerance.
- Explicit SI-to-m³ conversion; independent source vs reference raw tolerance 2e-10 m³; emitted six-decimal STEP vs reference tolerance 5.01e-7 m³; exact takeoff provenance/value agreement.
- All other IFC forward value-structural entity fingerprints and root GUID/classes must be identical, ignoring only the approved exclusive new quantity leaves. Existing quantities, placement, geometry, material and property metadata and IFC headers must remain value-identical. Structurally equal duplicated STEP nodes are compared by value, not a stronger claim about alias identity of indistinguishable nodes.
- Changed rooms' kernel world-directed triangles and kernel volumes must be unchanged. Independent reference and candidate kernel volume must agree with typed/source values within the existing absolute-or-relative mesh tolerance. No claim of reference/candidate complete model geometric equivalence.
- Colors and diagnostics are byte-identical. Exact takeoff owner, existing rows, metadata and coverage counts; new method-specific provenance and one retired prior review alternative per qualifying owner only.

The complete candidate fails if a new field lacks a trusted reference or source witness. Success qualifies **only these exact supplied files for private operator review**, not future revisions, unrelated buildings, arbitrary 2024 rooms, or the production rollout. It does not automatically certify the same saved transaction, which is human-attested. Do not wire the report to production without an independently authorized and validated wrapper.

## Tests and evidence limitations

    PYTHONDONTWRITEBYTECODE=1 python test_room_gross_qualify.py

41 tiny synthetic CLI cases passed (3 synthetic positives, 38 negative controls), including independently reviewed regressions for duplicate reference bytes, noncanonical leaf metadata, shared type Qto inverses, duplicate STEP declarations, and incorrect held Height/NetVolume. Legitimate explicit cubic millimetre reference quantities are accepted and independently converted to m³. Synthetic fixture bytes stand in for native evidence; these are tests of validation logic, not genuine Revit proof. A retained actual cross-save Autodesk architecture IFC2X3 reference was separately refused by the IFC4 schema gate without fabricating an operator witness. No real positive case qualified with this generalized tool: retained historical manifests lack required complete execution provenance, and the two Nordic files' one-save-count offset cannot honestly be asserted as identical saved transactions. New trusted operator-supplied same-save IFC4 base-quantity exports and contemporaneous run records are required. No production code or model files changed.

