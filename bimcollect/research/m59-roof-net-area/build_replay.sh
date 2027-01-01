#!/usr/bin/env bash
# Standalone research replay compilation from a pinned feature target.
# Run with RUSTC from the same locked Rust 1.101.0 toolchain used by
# cargo build --locked --offline --profile ci --features unstable-research.
set -euo pipefail
base=$(realpath "$1/ci/build")
libs=(); for name in rvt anyhow serde_json memchr; do
  mapfile -t hits < <(find "$base/$name" -name "lib${name}-*.rlib")
  [ "${#hits[@]}" = 1 ] || { echo "ambiguous/missing library: $name" >&2; exit 1; }
  libs+=(--extern "$name=${hits[0]}")
done
links=(); while IFS= read -r d; do links+=(-L "dependency=$d"); done < <(find "$base" -type d -name out)
mode=(); if [ "${4:-}" = "--test" ]; then mode=(--test); elif [ -n "${4:-}" ]; then exit 1; fi
"${RUSTC:-rustc}" --edition=2024 -C opt-level=1 "${mode[@]}" "${libs[@]}" "${links[@]}" "$2" -o "$3"
