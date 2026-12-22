#!/bin/bash
# check.sh PATH_TO_UPSTREAM_ROOT [--jobs=N]: proves the native crates, and then runs their tests.
#
# The path is a checkout of https://github.com/anthropics/rattle at the commit below, or its rattle/
# folder, in which bootstrap.sh has built the compiler. This changes nothing there.
set -euo pipefail

commit=3237c1496bb7566637d2bacf51c67d8c984d4e56

fail() { echo "check.sh: $*" >&2; exit 1; }
usage() { echo "usage: check.sh PATH_TO_UPSTREAM_ROOT [--jobs=N]" >&2; exit 2; }

[ $# -ge 1 ] && [ $# -le 2 ] || usage
# Nothing else is passed on, since some of Bazel's options would skip or replace the proofs.
[ $# = 1 ] || [[ $2 =~ ^--jobs=[1-9][0-9]*$ ]] || usage

rattle=$(realpath -e -- "$1") || fail "$1 doesn't exist"
[ ! -f "$rattle/rattle/MODULE.bazel" ] || rattle=$rattle/rattle
grep -qs '^module(name = "rattle"' "$rattle/MODULE.bazel" || fail "$1 has no Rattle module"

found=$(git -C "$rattle" rev-parse HEAD) || fail "$rattle isn't a git checkout"
[ "$found" = "$commit" ] || fail "$rattle is at $found, but this needs $commit"
changed=$(git -C "$rattle" status --porcelain --untracked-files=no)
[ -z "$changed" ] || fail "$rattle has edited files:"$'\n'"$changed"

[ -x "$rattle/build/rattle" ] || fail "$rattle/build/rattle is missing, so run ./bootstrap.sh there first"
grep -qw avx2 /proc/cpuinfo || fail "the compiler needs a processor with AVX2"

cd "$(dirname "$(realpath "$0")")"
cmp -s .bazelversion "$rattle/.bazelversion" || fail "native/.bazelversion isn't Rattle's"
bazel=${BAZEL:-bazel}
version=$("$bazel" --version) || fail "can't run $bazel"
[ "$version" = "bazel $(cat .bazelversion)" ] || fail "$bazel is $version, and not $(cat .bazelversion)"

startup=()
[ ! -f "$rattle/user.bazelrc" ] || startup=("--bazelrc=$rattle/user.bazelrc")
# With `checked=off`, Bazel checks the logic's and the library's proofs too.
options=("--override_module=rattle=$rattle" --define=checked=off "${@:2}")

set -x
"$bazel" "${startup[@]}" build "${options[@]}" //:csr
"$bazel" "${startup[@]}" test "${options[@]}" //:csr_test
