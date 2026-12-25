#!/bin/bash
# check.sh PATH_TO_UPSTREAM_ROOT [--jobs=N]: proves both published crates and this consumer of them,
# and then runs the consumer's tests. README.md says what the path needs. This changes nothing there.
set -euo pipefail

commit=3237c1496bb7566637d2bacf51c67d8c984d4e56

fail() { echo "check.sh: $*" >&2; exit 1; }
usage() { echo "usage: check.sh PATH_TO_UPSTREAM_ROOT [--jobs=N]" >&2; exit 2; }

[ $# -ge 1 ] && [ $# -le 2 ] || usage
# Nothing else is passed on, since some of Bazel's options would skip or replace the proofs.
[ $# = 1 ] || [[ $2 =~ ^--jobs=[1-9][0-9]*$ ]] || usage

rattle=$(realpath -e -- "$1/rattle") || fail "$1 has no rattle folder"
cd "$(dirname "$(realpath "$0")")"

found=$(git -C "$rattle" rev-parse HEAD) || fail "$rattle isn't in a git checkout"
[ "$found" = "$commit" ] || fail "$rattle is at $found, but this needs $commit"
changed=$(git -C "$rattle" status --porcelain --untracked-files=no)
[ -z "$changed" ] || fail "$rattle has edited files:"$'\n'"$changed"
[ -x "$rattle/build/rattle" ] || fail "$rattle/build/rattle is missing, so run ./bootstrap.sh there first"
grep -qw avx2 /proc/cpuinfo || fail "the compiler needs a processor with AVX2"

cmp -s .bazelversion "$rattle/.bazelversion" || fail ".bazelversion isn't Rattle's"
version=$(bazel --version) || fail "can't run bazel"
[ "$version" = "bazel $(cat .bazelversion)" ] || fail "bazel is $version, and not $(cat .bazelversion)"

# MODULE.bazel names the other registry, for the two packages only.
modules=("--override_module=rattle=$rattle" --registry=https://bcr.bazel.build/ --lockfile_mode=off)
# With `checked=off`, Bazel checks the logic's and the library's proofs too.
options=(
  "${modules[@]}"
  --define=checked=off
  --incompatible_strict_action_env
  --sandbox_default_allow_network=false
  --symlink_prefix=/
  --verbose_failures
  "${@:2}"
)

# No rc file is read, since a user's, the system's or Rattle's could skip or replace the proofs.
set -x
# This prints each package's archive and its integrity hash.
bazel --ignore_all_rc_files mod show_repo "${modules[@]}" @rattle_graph @rattle_linalg
bazel --ignore_all_rc_files build "${options[@]}" @rattle_graph//:csr @rattle_linalg//dense:dense //:consumer
bazel --ignore_all_rc_files test "${options[@]}" --nocache_test_results --test_output=all //:consumer_test
