#!/usr/bin/env bash
# Restore 25 previously pinned public model pairs plus one upstream synthetic view fixture.
set -euo pipefail
repo="$(cd "${1:?repository path required}" && pwd)"
mkdir -p "${2:?fixture root required}"; root="$(cd "$2" && pwd)"
bash "$repo/bimcollect/fetch_m8_fixtures.sh" "$repo" "$root" all
mkdir -p "$root/views-2020"
base=https://raw.githubusercontent.com/DrunkOnJava/rvt-rs/1778255ea91bceffb3405e862195b1f26b11435e/research/1117-viewports
while read -r sha name remote; do
    dst="$root/views-2020/$name"
    if [[ -f "$dst" ]] && printf '%s  %s\n' "$sha" "$dst" | sha256sum -c --status; then continue; fi
    curl -fsSL --retry 3 --retry-all-errors --max-time 300 "$base/$remote" -o "$dst.tmp"
    printf '%s  %s\n' "$sha" "$dst.tmp" | sha256sum -c
    mv "$dst.tmp" "$dst"
done <<'PINS'
9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a model.rvt model.rvt
5ba402493eb5c4ebb2461f4380afa1e686c24eb6242dc663582eed54762f9c1f api-truth.json api-truth.json
778881922006f1f8df3c5b82602b5ad4fd44b5b84417fe400b5b6ff8405b753b provenance.json provenance.json
56a6874de6bfc59bf075c031d731c06ce98dc533b1baadf3ef60cb18fadb4912 views.json views.json
277639dbbc35fd387bbb9545c075c83cccf15fc19643f4e7b8b63bebc7cd3fcf App.cs generator/App.cs
695b2081d14e924747438aa1ca7afb59a0f32a5d0948aa52240e37e0fcf4baf1 LICENSE LICENSE
26d31cd14eeed2c4e5fbaaef1d12e2cb4badc47434025218e8b6790c3842f179 README.md README.md
PINS
