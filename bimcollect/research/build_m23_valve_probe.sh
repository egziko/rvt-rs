#!/usr/bin/env bash
# Compile an isolated direct probe using an already-built matching feature rlib.
# Args: SOURCE_DIR CI_TARGET EXACT_FEATURE_RLIB RUSTC SOURCE_NAME OUTPUT [SERDE_JSON_RLIB]
# Capture rlib / toolchain / dependency hashes with the selected results.
set -euo pipefail
src=$1; target=$2; lib=$3; rustc=$4; probe=$5; out=$6
case "$probe" in probe_m23_valve_source.rs|probe_m23_valve_shell.rs|probe_m23_valve_root.rs) ;; *) exit 2;; esac
[[ -f "$lib" && -f "$src/$probe" ]] || exit 2
mapfile -t anyhow < <(find "$target/build/anyhow" -name 'libanyhow-*.rlib' | sort)
mapfile -t sha2 < <(find "$target/build/sha2" -name 'libsha2-*.rlib' | sort)
mapfile -t serde < <(find "$target/build/serde_json" -name 'libserde_json-*.rlib' | sort)
if [[ $# -eq 7 ]]; then serde=("$7"); fi
[[ ${#anyhow[@]} -eq 1 && ${#sha2[@]} -eq 1 && ${#serde[@]} -eq 1 ]] || { echo "choose explicit matching dependencies"; exit 2; }
args=(--edition=2024 -C opt-level=1 --extern "rvt=$lib" --extern "anyhow=${anyhow[0]}" --extern "sha2=${sha2[0]}" --extern "serde_json=${serde[0]}")
while IFS= read -r d; do args+=(-L "dependency=$d"); done < <(find "$target/build" -mindepth 3 -maxdepth 3 -type d -name out | sort)
"$rustc" "${args[@]}" "$src/$probe" -o "$out"
sha256sum "$lib" "$out"
