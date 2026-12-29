# M10 view and selected-plan regression

Final locked Rust 1.101.0 CI binaries, compared with the published M9
reference report (commit `62584722a49ff4c3e6bdd806b227aced90f509e6`).
All inputs in this replay are pinned public RVT files. No private model
data or model artifacts are included. M10's native quantity changes
did not change the catalog or geometric preview behavior.

## Executed results

- All **26** native view inputs match the M9 pin (25 public model pairs
  plus the independent public Revit 2020 API fixture). Both raw and
  schema-v1 CLI output are byte-identical, **52/52 hashes**, including
  return codes and stderr byte counts. All 26 schema checks, both
  owner/crop relationship checks, and per-fixture aggregate censuses pass.
- The aggregate catalog is unchanged: **1,231 views**, **248 sheets**,
  **1,161 viewport records**, **206 placed viewports**, 975 frames,
  184 view crops, 333 native generated-level references, 76 measured
  crop projections (2 turned), 20 annotation-margin sets, 9 legacy
  unsupported centers withheld. The original direct Revit API
  oracle on the 2020 fixture is exactly reproduced (**371 checks**).
- Direct file outputs are byte-identical to versioned stdout on the
  office and direct API fixtures. Existing output, self-input,
  hardlink and symlink collisions are refused without modifying
  the public source. The unsupported synthetic catalog is refused
  without an artifact.
- The generic SVG and all **four** selected native geometric plan
  previews are byte-identical to M9. Actual generated SVG structure,
  native identity, cut elevation, crop bounds, finite in-crop segments,
  and linked IFC GUID checks pass: **146 native element identity
  instances, 146 IFC GUID instances, 1,978 line segments**. The public
  original A1 generator-reference oracle is exactly reproduced.
  Four unsupported view IDs refuse with exit 1 and no artifact;
  source-overwrite protection passes.

| SVG | SHA-256 | Native ID instances | Segments |
|---|---|---:|---:|
| Generic | `c50bc2c5cffb83b658c74c480a6bf2851675249671f25ecc0d5040315fe3563e` | – | – |
| 2020 view 2563 | `80c9ba2d782c902f77aac72b79e01be9ec5d96cf24fcb84270aa61d981111bd4` | 16 | 64 |
| 2020 view 2652 | `66edb85153b2120c655355432012b255350797aadf7105045af7af5dff5b7fec` | 16 | 62 |
| 2020 view 2672 | `f8d4048d574b4945f6b4bedf069a04429b9702b5f189ba427c9f5913c06d7a09` | 11 | 39 |
| Housing view 695 | `536b8875ae13b577e370602b02178682890c31c538d6fd31e9870c6a9b783bac` | 103 | 1813 |

The unchanged selected SVG hashes preserve the precise M9 artifacts
whose cut geometry was independently checked against actual IFC
tessellation (30,877 bidirectional points). This M10 regression
does not rerun that tessellation comparison, infer Revit view
visibility, render annotations, or establish printed-sheet fidelity.

## Reproduce

Fetch the public pins via `bimcollect/fetch_m9_fixtures.sh` as described
in [M9-REPRODUCE.md](M9-REPRODUCE.md). Build both M9 and final M10
with pinned Rust, `--locked --profile ci --bin rvt-views --bin rvt-sheet`.
Keep M9 executables in a separate directory; use system Python with
`jsonschema` available. Use a fresh output path outside the repository.

```sh
# REPO is final M10 checkout; FIXTURES are all pinned public inputs.
# BASELINE and CANDIDATE directories contain their respective built binaries.
# OUT must not already contain catalogs or previews.
args=(--repo "$REPO" --fixtures "$FIXTURES" --baseline "$BASELINE" \
      --candidate "$CANDIDATE" --out "$OUT")
python "$REPO/bimcollect/run_m10_view_regression.py" catalogs "${args[@]}"
python "$REPO/bimcollect/run_m10_view_regression.py" previews "${args[@]}"
```

The runner processes one test at a time and waits when Linux available
RAM falls below 3 GiB. The optional `--housing-gate FILE` permits
scheduling the large selected preview separately from concurrent
IFC conversion tests. It checks the published M9 manifest SHA
`8c9ed3d14d4c7877a02531beb0c0d9aee03ad65042993171b5d83bf9a936d903`
and all source pins instead of generating a new comparison baseline.

| Executable | SHA-256 |
|---|---|
| M9 rvt-views | `523da0ef7ad00297566bd1d4f966d4a1bc76d74918cdc63df1b7a90c981ea570` |
| Final M10 rvt-views | `40493e9eff64360f357bfd473e5ddb36bea036978e6622d9a459858a8fc43843` |
| M9 rvt-sheet | `8f61b6d16e453f0b8cf170bc2b4ee8675ebe7c59c4e651e62c4874c0fd2841c0` |
| Final M10 rvt-sheet | `2756ee195cd1416ca911afe29b124a193b479444dbc56e97ce8d70654bbc594e` |

Full public test-result metadata in [M10-VIEW-REGRESSION.json](M10-VIEW-REGRESSION.json).
