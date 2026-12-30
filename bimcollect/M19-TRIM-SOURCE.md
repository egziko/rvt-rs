# M19 source-backed trim and reciprocal interface review

Source-only experiments on the pinned Nordic concrete sink current owners. Do not apply a global tolerance, and do not interpret a successful direct face or a mesh boundary plan as an IFC conversion certification. The normal converter remains unchanged. No standard quantity generation is permitted by these experiments.

## Independent raw witness and strict discrete control

`probe_m19_trim_raw.rs` extends the M18 exact schema-span source proof to every selected Geometry carrier. Each current owner is bounded/hashed and the exact source RVT is pinned. The raw witness resolves every carrier/face/loop/edge ownership and successor from exact pointer fields, reads both native edge sides' saved UVs, face orientation and raw profile fields, and numerically evaluates the stored samples under the existing M18 direct-only NURBS scope. Source rows are local only.

`audit_m19_trim_corners.py` orders a loop by its exact native edge successor, requiring exactly one set of bounded endpoint links. A two-edge loop's opposite directions represent the same link set and are not counted as topological ambiguity; winding must be established separately. The strict control cap is 1e-4 ft (0.03048 mm). It unions native edge endpoints only through verified reciprocal edge identity and exact native loop adjacency, then requires the full pairwise corner diameter below that cap. Interior comparisons use the same saved sample index on both exact raw sides. A qualified corner chooses an **existing source sample** that minimizes worst displacement, not an average. Disjoint, conflicting, nonfinite, missing, or ambiguously joined edges remain unqualified.

For all six distinct current owner/carrier 417 records (four Office, two Housing), three previously refused plane faces have fully qualified discrete boundaries: tags 6, 66 and 70. Their source corner group diameter is at most 0.007375338 mm. Ruled tag 61 is not qualified by the strict cap. Its only model-space loop gap is edge 929 stored last to edge 917 stored last (edge 917 reversed), from UV (1, 0.03743211706823453) to (1, 2.751257127973575e-14), length 0.051961524 mm. Both endpoints lie in the saved ruled surface envelope. Since u is exactly fixed, the connector is the exact linear v interpolation of the source ruled surface, not an inferred curved segment. The four other joins are at most about 8.57e-13 mm. This supports only that measured source-specific visual bridge; it is not a global join tolerance.

## Actual isolated Rust source review: 18 planar faces

The archived temporary `m19-saved-plane-source.patch` activates only in the unstable-research direct source probe wrapper, with explicit environment `RVT_M19_SAVED_PLANE_SOURCE_PROBE=1`, six current owner digests, exact carrier 417 with 35 faces, and exact face indices 845 (tag 6), 863 (tag 66), 867 (tag 70). The runtime verifies the expected carrier/face/edge identities, exact reciprocal loop membership/side and every original stored sample pair under 0.03048 mm. It retains the **plane's own saved UV values** instead of projecting the genuinely noncoincident curved neighbour; the ordinary loop join and planar triangulation remain unchanged. No default entry can enter the direct wrapper, and no general tolerance was widened.

Actual combined M19 feature runs with switch absent exactly reproduce both original raw probe files. The explicit trial adds 18 distinct planar faces: 12 Office and 6 Housing, each owner 10 + 42 + 17 triangles (69 per owner), 414 triangles total. The concurrently isolated seven pole faces add 5,033 triangles. Independent `audit_m19_saved_plane_trial.py` proves all 791 raw face records compared: exactly 25 refused-to-decoded target face changes, no lost prior faces, no out-of-scope change, only selected refusal/mesh census fields differ. Both switch-off hashes exact; the seven extra pole mesh records are exact scoped and independently audited by the pole lane. These are actual direct Rust source faces, not a complete source carrier/IFC shape or standard Qto.

## Exact ruled endpoint cubic continuation

Carrier 384's distinct RuledSurf tag 64 (face 660, surface 1232) has two exact GHermiteSpline profiles (indices 1381 and 1382), six native nodes each, nonperiodic, with active ranges exactly their source node ranges. Its native u envelope extends below 0 and above 1 (approximately -0.01291 to 1.01291). The original Rust curve clamps the profile parameter to [0,1] after the normalized ruled u mapping. Eight saved interior samples per current owner, on exact reciprocal edges 749 and 753, are outside normalized [0,1] but inside the explicitly saved surface envelope. This causes artificial flattened side edges.

The independent `audit_m19_ruled_continuation.py` evaluates the actual GHermite cubic formula with the nearest endpoint segment, continuing its polynomial without clamping t, solely for this measured pinned owner/profile/face/envelope. Across five Office and two Housing current owners, exact owner digests and reciprocal sample counts are validated. 84 paired samples, 56 outside normalized u, and 294 raw face sample evaluations; independent clamped evaluator matches the original native decoder within 1.53e-13 mm. Worst reciprocal discrepancy changes from 1.278648966 mm to 0.009402109 mm. No inferred spline, guessed curve or blanket extrapolation. This is actual independent numerical source evidence, not a continuous bound. Optional temporary Rust continuation patch is research proposal until compiled/verified; the independent source mesh can use this exact measured continuation directly.

## Separate reviewed discrete medoid cap: both complete boundary plans

The review-only option `--review-medoid-012mm` is explicitly a looser visual sample-displacement cap of 0.12 mm, not the ordinary converter's join bound. Each same-index paired original edge sample still requires residual below 0.12 mm; each corner cluster must have an actual held source point within 0.12 mm of **every** member (not a transitive chain or fitted mean). A two-corner example for carrier 417 has pairwise diameter 0.130663/0.140378 mm, but the radius to its existing medoid 0.0655163/0.0832319 mm. Thus strict pairwise control refuses those joins while explicitly reviewed representative displacement can be bounded. Native null opposite-face edges are retained exactly as open edges, not manufactured partner faces or claims of solid closure.

After the independently tested Ruled64 continuation, the reviewed source planner admits all exact discrete loop/edge boundaries for every distinct problematic carrier:
- Carrier 384: seven current owners, each 56 faces, 57 loops, 112 edges (108 paired+4 explicitly null-sided, retained OPEN), 71 corner groups. All 56/56 faces have qualified boundaries; max representative displacement 0.057534006 mm.
- Carrier 417: six current owners, each 35 faces, 37 loops, 87 reciprocal edges, 58 corner groups. All 35/35 faces have qualified boundaries; max representative displacement 0.083231939 mm.
- The remaining selected nonempty carrier 148/149 boundaries are also checked. Carrier 7 has an exact zero-face native census; it is not fabricated as geometry.

The discrete plan is not a whole-body mesh or continuous trimmed surface certificate. Actual full native IFC visual comparison, source transforms, material and IFC/Qto invariants are independent acceptance gates. Preserve all native UV sample evidence and explicitly disclose the source's nonclosed boundaries. No standard quantities should use these meshes merely because the discrete plan qualifies.

## Reproduce

Run the pinned raw probe on both models in M18 direct NURBS scope. Save raw output locally, never publish it. For each input model:

```sh
python bimcollect/audit_m19_trim_corners.py raw.jsonl --aggregate strict.json
python bimcollect/audit_m19_ruled_continuation.py raw.jsonl --aggregate continuation.json --local-corrected local-corrected.jsonl
python bimcollect/audit_m19_trim_corners.py --review-medoid-012mm local-corrected.jsonl --aggregate reviewed.json --local-plan local-plan.json
```

Only the aggregate JSON, scripts, tests, docs and archived research patch (if included) are suitable for publication. The plane-trial scorer requires raw original/control/trial files for both models and refuses source identity drift or changes to any unrelated face. Eight synthetic topology/endpoint/continuation checks passed, covering missing reciprocal side, wrong successor, two-edge equivalent directions, ambiguous endpoint links, strict vs reviewed medoid radius including transitive drift refusal, explicit native null boundary, and endpoint Hermite continuation. Run `python -m unittest discover -s bimcollect -p test_audit_m19_trim_corners.py` with the finalized scripts.

