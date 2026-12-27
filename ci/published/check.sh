#!/bin/bash
# check.sh PATH_TO_UPSTREAM_ROOT [--jobs=N]: proves and runs the release gate's consumer again, but with both v0.1.0
# archives from GitHub, by the overrides that the two projects' READMEs give. The README.md here says what the path
# needs. This changes nothing there.
set -euo pipefail

fail() { echo "check.sh: $*" >&2; exit 1; }
usage() { echo "usage: check.sh PATH_TO_UPSTREAM_ROOT [--jobs=N]" >&2; exit 2; }

[ $# -ge 1 ] && [ $# -le 2 ] || usage
[ $# = 1 ] || [[ $2 =~ ^--jobs=[1-9][0-9]*$ ]] || usage

here=$(dirname "$(realpath "$0")")
overrides=$here/overrides.MODULE.bazel
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# The gate compares these with the hashes that it passed before. The copies in this repository aren't used.
mkdir "$work/archives"
cp "$here/../consumer/SHA256SUMS" "$work/archives"
mapfile -t urls < <(sed -n 's/^ *urls = \["\(.*\)"\],$/\1/p' "$overrides")
for url in "${urls[@]}"; do
  curl -fsSL --proto =https --retry 3 -o "$work/archives/${url##*/}" "$url" || fail "can't download $url"
done

# With the overrides, Bazel downloads both archives itself. All else is the gate as it is.
cp -R "$here/../release" "$work/release"
cat "$overrides" >> "$work/release/consumer/MODULE.bazel"
bash "$work/release/check.sh" "$1" "$work/archives" "${@:2}" consumer | tee "$work/log"

# The gate's own registry has both modules too, so this needs `mod show_repo` to have printed the READMEs' URLs.
for url in "${urls[@]}"; do
  grep -qF "$url" "$work/log" || fail "Bazel didn't use the override with $url"
done
echo "check.sh: both archives passed, from the READMEs' URLs"
