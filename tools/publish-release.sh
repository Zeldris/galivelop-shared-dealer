#!/usr/bin/env bash
# Publishes the packages of a tag to a GitHub Release (release.yml, job publish), with docs/releases/<tag>.md as
# notes and a SHA256SUMS of the packages. Run from the repo root: tools/publish-release.sh <tag> <packages dir>
set -euo pipefail
tag=$1
packages=$2

notes="docs/releases/$tag.md"
if [ ! -f "$notes" ]; then
  echo "publish-release: missing $notes" >&2
  exit 1
fi

# Bare file names: `sha256sum -c SHA256SUMS` works in whatever folder they were downloaded to.
rm -f "$packages/SHA256SUMS"
(cd "$packages" && sha256sum -- * > SHA256SUMS)

flags=()
prerelease=$(python3 tools/version.py --tag "$tag" --prerelease)
if [ "$prerelease" = true ]; then
  flags+=(--prerelease)
fi
gh release create "$tag" "$packages"/* --title "$tag" --notes-file "$notes" "${flags[@]}"
