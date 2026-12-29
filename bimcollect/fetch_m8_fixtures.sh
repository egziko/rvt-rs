#!/usr/bin/env bash
# Restore all 24 historical public RVT/IFC pairs plus optionally a newly
# pinned 2027-office control. No model files are committed.
set -euo pipefail
repo="$(cd "${1:?repository path required}" && pwd)"
mkdir -p "${2:?fixture root required}"
here="$(cd "$2" && pwd)"
case "${3:-all}" in all|historical) ;; *) echo "usage: fetch_m8_fixtures.sh REPO FIXTURE_ROOT [all|historical]" >&2; exit 2;; esac
bash "$repo/bimcollect/fetch_m7_fixtures.sh" "$repo" "$here" all
mkdir -p "$here/legacy2019"
python - "$repo" "$here" <<'PY'
import hashlib,json,pathlib,subprocess,sys
repo,here=map(pathlib.Path,sys.argv[1:])
pins=json.loads((repo/"bimcollect/benchmark-results/M7-2019-CONTROLS.json").read_text())["fixtures"]
for label,row in pins.items():
    for ext,pin in row["source"].items():
        dst=here/"legacy2019"/f"walls-2019-{label}.{ext}"
        def valid(path):
            if not path.is_file() or path.stat().st_size!=pin["bytes"]:return False
            with path.open("rb") as file:return hashlib.file_digest(file,"sha256").hexdigest()==pin["sha256"]
        if not valid(dst):
            tmp=dst.with_suffix(dst.suffix+".tmp")
            subprocess.run(["curl","-fsSL","--retry","3","--retry-all-errors","--max-time","300",pin["url"],"-o",str(tmp)],check=True)
            if not valid(tmp):raise SystemExit(f"Pin mismatch: {dst}")
            tmp.replace(dst)
        print(dst.name,"matches pin")
PY
if [[ "${3:-all}" == "all" ]]; then
    grep '^rvt-holdout-office-2027\.' "$repo/research/holdout-models.tsv" >"$here/office-2027.tsv"
    test "$(wc -l < "$here/office-2027.tsv")" -eq 2
    bash "$repo/tools/ci/fetch-holdout-models.sh" "$here/office-2027.tsv" "$here"
fi
