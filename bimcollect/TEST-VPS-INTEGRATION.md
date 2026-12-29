# BIMCollect RVT conversion: isolated test-server integration contract

The fork is a standalone converter; production BIMCollect is not changed
by a fork commit. Integrate through the existing model conversion service
in **test** first, with the responsible Codex workspace or authorized SSH
session. Never reuse private project inputs in the public benchmark
repository.

## Provider interface

Pin a reviewed fork commit and the exact executable/image SHA-256; build
the fork, not a stock upstream image. Rust 1.101.0 locked CI profile is
the measured Linux build:

```sh
cargo build --locked --profile ci --bin rvt-ifc --bin rvt-views --bin rvt-sheet
```

Package binaries into a compatible Linux runtime image, with the commit,
architecture, toolchain and digest recorded. The existing upstream
`docker/Dockerfile` expects staged static musl release binaries; do not mix
a dynamically linked GNU CI binary with that distroless static base.
Use a compatible image or a separately verified musl build. Test image
build and runtime in the actual VPS environment before deployment.

For each conversion job, create a unique job directory with a read-only
RVT input, writable outputs, worker time and memory limits. Never invoke
the CLI through a shell with interpolated client filenames. The worker
should check exit status, artifact existence and diagnostics. For example,
within a fresh job directory:

```sh
rvt-ifc input.rvt -o model.ifc --mode geometry --revit-property-sets \
  --diagnostics diagnostics.json --takeoff-report takeoff.json \
  --recover-quantities --color-report colors.json
rvt-views input.rvt --output views.json
# Optional supported plan preview, for an actual catalog ID:
rvt-sheet input.rvt --view-id 2563 -o selected.svg
```

The view/sheet catalog is schema-versioned and linked by native ElementId;
selected SVG is a **geometric section preview**, not a plotted-sheet
replica. Catalog/preview failure should be a separate unsupported result,
not silently corrupt an existing successful IFC conversion. Keep the IFC,
diagnostics, quantity evidence, optional material/color evidence and view
metadata together with the converter identity.

## Test-only rollout

1. Identify the actual RVT conversion worker and current provider interface
   in the test VPS / its Codex project checkout. Use an isolated test branch.
2. Add RVT-RS as a distinct selectable provider, preserving the existing
   converter and its behavior. Initially default to the current provider.
3. Run both on pinned public pairs and authorized same-save private test
   pairs in the test environment. Compare native IDs/IFC identities,
   geometry/placement, quantities and source provenance, missing/unsupported
   content, conversion success, timings and peak memory.
4. Only after a measured test acceptance decision, switch the test provider
   for a limited cohort; retain current-provider fallback and rollback.
   Production traffic, storage and deployment remain unchanged until the
   user separately approves a production rollout.

The test VPS and its active conversion checkout were not accessible from
the current fork development environment when this contract was written.
No server deployment or test-provider change is represented by this file.
