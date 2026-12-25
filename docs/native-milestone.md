# First Native Milestone: CSR Rows and BFS

> **Status:** Slice 1, in [native/](../native), is **proved, built, and tested** at [`5c9cf6d`](https://github.com/0xR3da/rattle-graph/commit/5c9cf6dd46e424ce1208070fc33bdfd16db56acf). A validated CSR + level-synchronous BFS candidate (including bounded `MAX_BFS_VERTICES = 64` and B1-B4 AnTT contracts/proofs) is now staged in [native/](../native) and documented in [docs/verified-csr-bfs-candidate.md](verified-csr-bfs-candidate.md) (**candidate pending CI**; not yet verified by `native/check.sh`).

| CI record | Value |
| --- | --- |
| Checked commit | `5c9cf6dd46e424ce1208070fc33bdfd16db56acf` |
| Command | `native/check.sh` with `--jobs=2` |
| Result | [Passed](https://github.com/0xR3da/rattle-graph/actions/runs/51067910551/job/157680686089): `//:csr` proved and built, `//:csr_test` passed |
| Rattle | `anthropics/rattle` at `3237c1496bb7566637d2bacf51c67d8c984d4e56`, with Bazel 9.3.1 |
| Compiler | [Bootstrapped from source](https://github.com/0xR3da/rattle-graph/actions/runs/50955927716) at that Rattle commit, with its digest checked in CI |

## Slice 1: Row Degree

| What | Where |
| --- | --- |
| Code and contracts | [native/src/lib.rt](../native/src/lib.rt) |
| Definitions that the contracts use | [native/specs/Lib.antt](../native/specs/Lib.antt) |
| Proofs | [native/proofs/Lib.antt](../native/proofs/Lib.antt) |
| Native tests, generated from the fixtures | [native/src/tests.rt](../native/src/tests.rt) |
| Targets | `//:csr` (code and proofs), `//:csr_test` (tests), `//:csr.dev` (quick recheck, no verdict) |

`degree(start, end)` requires `start <= end` and ensures `start + result == end`.

`row_degree(offsets, edges, u)` accepts any input, including an invalid graph. In exact integers:

- **`Some(d)`** ensures that some `start` has `offsets[u] == start`, `offsets[u + 1] == start + d`, and `start + d <= edges`.
- **`None`** ensures that no `start <= end <= edges` has `offsets[u] == start` and `offsets[u + 1] == end`. That includes a `u` with no such offsets.

Both are `#[total]`, so the proof also shows that they end, never panic, read in bounds, and don't overflow.

`Some` describes one row. It doesn't show that the whole graph is valid: `offsets[0] == 0`, `offsets[n] == m`, the other rows, and the targets are not checked. No theorem yet says that a valid graph gives `Some` for every `u < n`.

### What the Result Rests On

- **It is a library proof.** `//:csr` has no unproved modules, added axioms, or foreign code. Still, Rattle runs some checks only on a whole program, and its [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md) says to rely on a library's contracts only from a verified program. The only program here is the test harness, which covers just the calls that the tests make.
- **The tests are examples.** Their assertions passed when run. The guarantee for all inputs comes from the contracts, not from them.
- **The tools are trusted.** The proofs are about MIR, the compiler's intermediate representation. They rely on AnTT, the front end that lowers source to MIR, the logic's definitions, Bazel, and the `rattle` executable. That executable is not verified, even when it is bootstrapped from source.
- **A local run trusts the local compiler.** `check.sh` checks the commit and tracked files of the Rattle checkout, but not `build/rattle` itself. The digest check was part of CI and isn't in the script.
- **Python is separate.** The reference model, checker, and fixtures are tested, not proved, and no proof links them to the native code.

### Building It

```sh
native/check.sh PATH_TO_UPSTREAM_ROOT --jobs=2
```

This needs x86-64 Linux with AVX2, Bazel 9.3.1 (as `bazel`, or set `BAZEL`), and a git checkout of the Rattle commit above in which `bootstrap.sh` has built `build/rattle`. It refuses another commit or edited tracked files. It runs `bazel build //:csr`, which fails unless every proof checks, and then `bazel test //:csr_test`. It prints the log of a test that fails. It reads no `.bazelrc`, passes on no option but `--jobs`, and rechecks the logic and library proofs instead of taking recorded results.

If a goal stays open, the build prints it. After an edit to `row_degree`, look first at `row_degree-returns`, whose hand-written proof uses the names that the compiler gives to facts.

## Slice 2: BFS Distances (Not Written)

Preconditions are `is_valid_csr` without weights and `source < n`. The result is `dist`, with `None` for unreachable vertices.

Postconditions:

1. `dist.len() == n` and `dist[source] == Some(0)`.
2. For every edge `(u, v)` with `dist[u] == Some(d)`, `dist[v]` is `Some(e)` with `e <= d + 1`.
3. For every `v != source` with `dist[v] == Some(d)`, some edge `(p, v)` has `dist[p] == Some(q)` and `d == q + 1`.

These determine `dist` exactly. By 1 and 2, `dist[v]` is at most the length of any path to `v`. By 3, following such edges backwards lowers `dist` by one each step, so it stops, and it can only stop at `source`. That gives a path of length `dist[v]`. No separate `hops` witness is needed, because no edge has weight zero.

Proof targets:

- **B1:** Termination, with every array access in bounds.
- **B2:** Postconditions 1-3.
- **B3:** Finite distances are at most `n - 1`, so the arithmetic cannot overflow.
- **B4:** Postconditions 1-3 imply that `dist` is the true shortest-path distance. This is a separate lemma; until it is proved, only B2 may be claimed.

## Fixtures

[tests/fixtures/unit_weight_csr.json](../tests/fixtures/unit_weight_csr.json) holds hand-computed cases: valid graphs with row degrees and BFS distances, and invalid graphs that each break one CSR property. [tests/test_unit_weight_fixtures.py](../tests/test_unit_weight_fixtures.py) compares the distances with the Python Dijkstra model at weight 1 and with brute force:

```sh
python3 -m unittest tests.test_unit_weight_fixtures
```

This checks the expected values. It says nothing about native code. `python3 -m tests.native_csr` regenerates the native tests after a fixture changes, and [tests/test_native_sources.py](../tests/test_native_sources.py) fails if they are out of date.

## Next Steps

1. Add a validated CSR type, and prove that each of its rows has a degree.
2. Write slice 2 with proofs of B1-B3, and then B4.
