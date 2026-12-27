#!/bin/bash
# check.sh PATH_TO_UPSTREAM_ROOT ARCHIVE_DIR [--jobs=N] [PART]: proves and tests the v0.1.0 archives in ARCHIVE_DIR.
#
# PART is rattle_graph or rattle_linalg, to run that archive's own check.sh, or consumer, to prove and run a crate that
# uses both. The default is all three. README.md says what each path needs. This changes nothing in either.
set -euo pipefail

commit=3237c1496bb7566637d2bacf51c67d8c984d4e56

fail() { echo "check.sh: $*" >&2; exit 1; }
usage() { echo "usage: check.sh PATH_TO_UPSTREAM_ROOT ARCHIVE_DIR [--jobs=N] [PART]" >&2; exit 2; }

[ $# -ge 2 ] || usage
upstream=$1 archives=$2
shift 2
jobs=() parts=(rattle_graph rattle_linalg consumer)
# Nothing else is passed on, since some of Bazel's options would skip or replace the proofs.
if [[ ${1:-} =~ ^--jobs=[1-9][0-9]*$ ]]; then jobs=("$1"); shift; fi
if [[ ${1:-} =~ ^(rattle_graph|rattle_linalg|consumer)$ ]]; then parts=("$1"); shift; fi
[ $# = 0 ] || usage

here=$(dirname "$(realpath "$0")")
work=$(mktemp -d)
workspace=
# Each part has a new Bazel workspace, so no earlier result counts. What Bazel keeps for it goes when the part ends.
clean() {
  [ -z "$workspace" ] || (cd "$workspace" && bazel --ignore_all_rc_files clean --expunge) || true
  workspace=
}
trap 'status=$?; clean; rm -rf "$work"; exit $status' EXIT

# This is first, since it needs no compiler. All that follows uses only its copies of the bytes that it checked.
python3 -I "$here/unpack.py" "$archives" "$work"
cp -R "$here/consumer" "$work/consumer"

rattle=$(realpath -e -- "$upstream/rattle") || fail "$upstream has no rattle folder"
found=$(git -C "$rattle" rev-parse HEAD) || fail "$rattle isn't in a git checkout"
[ "$found" = "$commit" ] || fail "$rattle is at $found, but this needs $commit"
changed=$(git -C "$rattle" status --porcelain --untracked-files=no)
[ -z "$changed" ] || fail "$rattle has edited files:"$'\n'"$changed"
[ -x "$rattle/build/rattle" ] || fail "$rattle/build/rattle is missing, so run ./bootstrap.sh there first"
grep -qw avx2 /proc/cpuinfo || fail "the compiler needs a processor with AVX2"

cmp -s "$work/consumer/.bazelversion" "$rattle/.bazelversion" || fail "consumer/.bazelversion isn't Rattle's"
wanted="bazel $(cat "$rattle/.bazelversion")"
version=$(cd "$work/consumer" && bazel --version) || fail "can't run bazel"
[ "$version" = "$wanted" ] || fail "bazel is $version, and not $wanted"

consumer() (
  cd "$workspace"
  # unpack.py's registry has only the two archives. It is first, and all other modules come from the BCR.
  modules=(
    "--override_module=rattle=$rattle"
    "--registry=file://$work/registry"
    --registry=https://bcr.bazel.build/
    --lockfile_mode=off
  )
  # With `checked=off`, Bazel checks the logic's and the library's proofs too.
  options=(
    "${modules[@]}"
    --define=checked=off
    --incompatible_strict_action_env
    --sandbox_default_allow_network=false
    --symlink_prefix=/
    --verbose_failures
    "${jobs[@]}"
  )

  # No rc file is read, since a user's, the system's or Rattle's could skip or replace the proofs.
  set -x
  # This prints each archive's URL and its integrity hash.
  bazel --ignore_all_rc_files mod show_repo "${modules[@]}" @rattle_graph @rattle_linalg
  bazel --ignore_all_rc_files build "${options[@]}" @rattle_graph//:csr @rattle_linalg//dense:dense //:consumer
  bazel --ignore_all_rc_files test "${options[@]}" --nocache_test_results --test_output=all //:consumer_test

  # A build that passes prints nothing about proofs. So this one has to fail, at the two goals that it can't meet.
  echo "check.sh: //refused has to fail now, at csr_row_degree-requires and dot_bounded-requires"
  if bazel --ignore_all_rc_files build "${options[@]}" //refused 2>&1 | tee "$work/refused.log"; then
    fail "//refused built, so proofs aren't checked, or an archive's contract is weaker"
  fi
  for callee in csr_row_degree dot_bounded; do
    grep -qF "goal $callee-requires" "$work/refused.log" || fail "//refused failed, but not at $callee-requires"
  done
)

for part in "${parts[@]}"; do
  if [ "$part" = consumer ]; then
    workspace=$work/consumer
    consumer
  else
    workspace=$work/$part-0.1.0
    # The archive's own script. BAZEL could make it run another Bazel than the one above.
    env -u BAZEL bash "$workspace/check.sh" "$upstream" "${jobs[@]}"
  fi
  clean
  echo "check.sh: $part passed"
done
