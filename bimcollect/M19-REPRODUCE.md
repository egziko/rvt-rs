# M19 complete selected sink review export

This is an explicit **public-fixture visual review** workflow. It does not
change ordinary rvt-ifc defaults, export units, or estimated quantities.
The source face generator never reads reference IFC geometry. Reference
files and an independent exact source-scope probe gate the review export.
The output remains an open tessellated surface, not a certified solid.
Only the two pinned public 2024 Nordic Office/Housing source/reference
pairs and 15 measured sanitary occurrences are admitted. For other RVTs
the source evidence and validation must be separately established.

## Setup and native source evidence

In a disposable checkout of this milestone, Rust 1.101.0, Python 3.12,
Ifcopenshell 0.9.0.post1, NumPy, SciPy, Shapely 2.2 and a C++ compiler:

```sh
python tools/ci/fetch-bim4lca.py research/bim4lca-measure.tsv "$FIXTURES" \
  ARK_NordicLCA_Office_Concrete_As-Built.rvt \
  ARK_NordicLCA_Office_Concrete_As-Built_Revit.ifc \
  ARK_NordicLCA_Housing_Concrete_As-Built.rvt \
  ARK_NordicLCA_Housing_Concrete_As-Built_Revit.ifc

# The archived direct probes depend on the temporary M18 source lab only.
# Do not leave this patch applied to ordinary production source.
cp bimcollect/research/probe_m19_trim_raw.rs probes/examples/
cp bimcollect/research/probe_m19_alternative_source.rs probes/examples/
cp bimcollect/research/probe_m19_nurbs_raw.rs probes/examples/
git apply --check bimcollect/research/m18-nurbs-source-probe.patch
git apply bimcollect/research/m18-nurbs-source-probe.patch
cargo build --locked --profile ci --bin rvt-ifc --features unstable-research
cargo build --locked --profile ci -p rvt-probes --example probe_m19_trim_raw \
  --example probe_m19_complete_scope --example probe_m19_alternative_source
c++ -std=c++17 -O3 bimcollect/research/m13_surface_distance_bvh.cpp -o "$WORK/m13-distance-bvh"
```

Use an empty local work directory, no other experimental switches. Set
`OFFICE`, `HOUSING` to the verified source paths; set corresponding
`OFFICE_IFC` and `HOUSING_IFC` to their pinned same-save native references.
Per model, exact ids are fixed:

```sh
office_ids="1448650 1764626 1764999 2318627 2607190 2634594 2634765 3117816"
housing_ids="1496176 1550897 1566651 1715502 1961431 1974894 1975382"
for model in office housing; do
  if [ "$model" = office ]; then rvt="$OFFICE"; ref="$OFFICE_IFC"; ids="$office_ids"; else rvt="$HOUSING"; ref="$HOUSING_IFC"; ids="$housing_ids"; fi
  dir="$WORK/$model"; mkdir -p "$dir/base" "$dir/default"
  RVT_2085_HERMITE_RECOVERY=1 RVT_M18_DIRECT_NURBS_PROBE=1 \
    target/ci/examples/probe_m19_trim_raw "$rvt" $ids > "$dir/raw.jsonl"
  target/ci/examples/probe_m19_complete_scope "$rvt" 3 $ids > "$dir/scope.jsonl"
  RVT_2085_HERMITE_RECOVERY=1 RVT_M18_DIRECT_NURBS_PROBE=1 \
    target/ci/examples/probe_m19_alternative_source "$rvt" > "$dir/old-complete-carriers.jsonl"
  # This is source-only; there is no reference IFC argument here.
  PYTHONPATH=bimcollect python bimcollect/recover_m19_uv.py "$dir/raw.jsonl" "$dir/source-mesh.jsonl" --refine-plane --refine-rev
  for lane in base default; do
    extra=""; [ "$lane" = default ] && extra="--recover-quantities"
    SOURCE_DATE_EPOCH=946684800 target/ci/rvt-ifc "$rvt" -o "$dir/$lane/model.ifc" \
      --mode geometry --revit-property-sets --diagnostics "$dir/$lane/diagnostics.json" \
      --takeoff-report "$dir/$lane/takeoff.json" $extra --color-report "$dir/$lane/colors.json" --element-provenance --export-decisions
  done
  # First compare every source face/owner/matrix and every reference leaf;
  # only then write and re-read the explicit review IFC.
  PYTHONPATH=bimcollect python bimcollect/preview_m19_sink_ifc.py \
    --model "$model" --rvt "$rvt" --reference "$ref" --prior-baseline "$dir/default" \
    --baseline "$dir/base" --scope "$dir/scope.jsonl" --source "$dir/source-mesh.jsonl" \
    --native-control "$dir/old-complete-carriers.jsonl" --bvh "$WORK/m13-distance-bvh" \
    --ruled-chord-proof bimcollect/benchmark-results/M19-RULED-REFERENCE-CHORD-PUBLIC-RESULTS.json \
    --output "$dir/review"
done
git apply -R bimcollect/research/m18-nurbs-source-probe.patch
```

Use only the fresh review directory with a successful `review-validation.json`
and exit status zero. This checks the actual serialized oriented source
triangle bijection, separate kernel weld/retriangulation diagnostics,
exact source scope, identities, property and quantity graphs, other
representations, material/style graphs, review metadata and sidecars.
An output file before final verification is not a certified review export.
Baseline/default and source reference hashes are checked. Do not use
these closedness-unproven meshes for estimated area/volume or change units.

For the separately verified Rust pole/plane direct probe, temporarily apply
`bimcollect/research/m19-source-pole-and-plane-lab.patch` after copying the
raw trim probe and applying M18; use the explicit source-only switches
`RVT_M19_DIRECT_POLE_PROBE=1 RVT_M19_SAVED_PLANE_SOURCE_PROBE=1` on that
probe only. Root actual CI-profile direct-link compilation and both
switch-off raw comparisons and actual ordinary CLI env-only controls
were tested. Revert both patches afterward. None of the raw JSONL,
reference IFC, generated IFC, source fixture, nor local coordinate arrays
should be added to Git.
