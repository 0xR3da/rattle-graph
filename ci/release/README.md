# Release gate

Proves and tests the two v0.1.0 archives, from the very files that will be published. Nothing is packaged again here, since another zlib version can compress the same files to other bytes.

`check.sh` first runs `unpack.py`. That compares both archives with their `SHA256SUMS`, refuses any other module, version or layout, and hands on its own copies of the bytes that it checked. Then there are three parts, each in a new Bazel workspace:

| Part | What has to pass |
|---|---|
| `rattle_graph` | The unpacked archive's own `check.sh`, which proves and builds `//:csr` and runs `//:csr_test` |
| `rattle_linalg` | The same for `//dense:dense` and `//dense:dense_test` |
| `consumer` | [A separate module](consumer) that depends on version 0.1.0 of both. A local registry gives it these two archives and their hashes, and nothing else. |

The consumer states again all that v0.1.0 promises of `row_degree`, `build_csr`, `bfs_bounded`, `matvec` and `dot_slice`, so an archive that promises less fails here. It also calls `csr_row_degree` and `dot_bounded`, and has to prove what they require. `//:consumer_test` then runs all seven, and compares the results with values worked out by hand.

A build that passes prints nothing about proofs. So the last step builds `//refused`, which doesn't meet those two requirements, and has to fail at both. Its errors in the log are expected.

## Running it

You need what [the mirror's test](../consumer/README.md#running-it) needs, and Python 3.12 or later. The archives and their `SHA256SUMS` can be in any folder. From the repository's root:

```sh
ci/release/check.sh /path/to/rattle-clone /path/to/archives --jobs=2
ci/release/check.sh /path/to/rattle-clone /path/to/archives --jobs=2 consumer  # only this part
```

To only check and unpack the archives, which needs neither the compiler nor AVX2:

```sh
python3 -I ci/release/unpack.py /path/to/archives /path/to/new-folder
```

To test the gate itself, with made-up archives and a stand-in for Bazel, which checks no proof:

```sh
python3 -m unittest tests.test_release_gate
```

## In CI

[The workflow](../../.github/workflows/release.yml) reads the archives from `ci/consumer/` in the commit that was pushed, and gives each part its own job. It fails if they aren't there. So copy the three files there as they are, and push them together with the gate:

```sh
git add ci/consumer/SHA256SUMS ci/consumer/rattle_graph-0.1.0.tar.gz ci/consumer/rattle_linalg-0.1.0.tar.gz
```

Only a run of "Rattle release gate" says anything about the archives. "Rattle downstream consumer" is the mirror's test. It never reads them, so it can pass whatever they hold.

## What a pass doesn't show

- It covers one Rattle commit and x86-64 Linux.
- The consumer's contracts use the definitions in the archives' own `specs/`. Whether those say what they should is for a reader to judge.
- The consumer never calls `degree`, `csr_row_targets`, `bfs_relax_row`, `bfs_expand_level`, `bfs_into`, `widening_mul` or `dot`. Those are only proved with their crates.
- What the first two parts check is up to the archive's own `check.sh`. The third proves both crates without it, but doesn't run their tests.
- It doesn't compare the archives with a commit, or try the URLs that they will be published at.
