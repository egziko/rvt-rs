#!/usr/bin/env bash
set -euo pipefail
# Usage: fetch_m7_fixtures.sh REPO FIXTURE_ROOT [r2025|re1|nordic|hemanth|frigento|bimcollab|legacy2020|all]
# Public source files remain local for testing; do not commit model files.
repo="$(cd "${1:?repository path required}" && pwd)"
mkdir -p "${2:?fixture root required}"
here="$(cd "$2" && pwd)"
job="${3:-all}"
script="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
if [[ "$job" == "all" ]]; then
  for category in r2025 re1 nordic hemanth frigento bimcollab legacy2020; do
    bash "$script" "$repo" "$here" "$category"
  done
  exit 0
fi
cd "$repo"
mkdir -p "$here/re1" "$here/nordic" "$here/legacy2020"
case "$job" in
r2025)
  bash tools/ci/fetch-r2025-models.sh research/r2025-models.tsv "$here"
  ;;
re1)
  url=https://raw.githubusercontent.com/Drshelden/IFC-ECS/9e8b37175a0fba1397f7011aeee917fe52de7623/data/RE1
  while IFS=$'\t' read -r kind name sha count; do
     curl -fsSL --retry 3 --retry-all-errors --max-time 300 "$url/$name" -o "$here/re1/$name.tmp"
     echo "$sha  $here/re1/$name.tmp" | sha256sum -c -
     test "$(wc -c < "$here/re1/$name.tmp")" = "$count"
     mv "$here/re1/$name.tmp" "$here/re1/$name"
  done < <(grep '^file' research/re1-models.tsv)
  ;;
nordic)
  python tools/ci/fetch-bim4lca.py research/bim4lca-measure.tsv "$here/nordic" \
    ARK_NordicLCA_Office_Concrete_As-Built.rvt ARK_NordicLCA_Office_Concrete_As-Built_Revit.ifc \
    ARK_NordicLCA_Housing_Concrete_As-Built.rvt ARK_NordicLCA_Housing_Concrete_As-Built_Revit.ifc \
    ARK_NordicLCA_Office_Timber_As-Built.rvt ARK_NordicLCA_Office_Timber_As-Built_Revit.ifc
  ;;
hemanth)
  grep -E '^rvt-holdout-(2022|2027|office-2024)\.' research/holdout-models.tsv >"$here/hemanth.tsv"
  bash tools/ci/fetch-holdout-models.sh "$here/hemanth.tsv" "$here"
  ;;
frigento)
  grep -E '^(archive[[:space:]]+frigento|member[[:space:]]+bimspeed-frigento-2020)' research/holdout-archive-models.tsv >"$here/frigento.tsv"
  bash tools/ci/fetch-holdout-archives.sh "$here/frigento.tsv" "$here"
  ;;
bimcollab)
  bash tools/ci/fetch-bimcollab.sh research/bimcollab-models.tsv "$here"
  ;;
legacy2020)
  url=https://raw.githubusercontent.com/DrunkOnJava/rvt-rs/1778255ea91bceffb3405e862195b1f26b11435e/corpus/original-rooms-2020
  for ext in rvt ifc; do curl -fsSL --retry 3 --retry-all-errors --max-time 300 "$url/rooms-lshape-2020.$ext" -o "$here/legacy2020/rooms-lshape-2020.$ext"; done
  (cd "$here/legacy2020"; sha256sum -c <<'EOF'
5273fe08428e3ff6836768bae71ead06679181658c4521cfed03ee2b706635fd  rooms-lshape-2020.rvt
47cc9ac69f265ef7a4f169950c0f103197fc8df79eadadddb8510f5f939148d9  rooms-lshape-2020.ifc
EOF
  )
  ;;
  *) echo "Unknown fixture category: $job" >&2; exit 2 ;;
esac
