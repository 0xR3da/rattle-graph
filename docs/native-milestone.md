# First Native Milestone: CSR Rows and BFS

> **Status:** Slice 1 is written in [native/](../native) but is **not proved yet**. The first compiler run failed on the proof of `row_degree-returns`, and its fix hasn't been run. It is a build candidate until `native/check.sh` passes. BFS is specified below and not written.

The upstream revision is `anthropics/rattle` at `3237c1496bb7566637d2bacf51c67d8c984d4e56`, with Bazel 9.3.1.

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

Both are `#[total]`, so the proof also has to show that they end, never panic, read in bounds, and don't overflow.

`Some` describes one row. It doesn't show that the whole graph is valid: `offsets[0] == 0`, `offsets[n] == m`, the other rows, and the targets are not checked. No theorem yet says that a valid graph gives `Some` for every `u < n`.

### Building It

```sh
native/check.sh PATH_TO_UPSTREAM_ROOT --jobs=2
```

This needs x86-64 Linux with AVX2, Bazel 9.3.1 (as `bazel`, or set `BAZEL`), and a git checkout of the commit above in which `bootstrap.sh` has built `build/rattle`. It refuses another commit or edited tracked files. It runs `bazel build //:csr`, which fails unless every proof checks, and then `bazel test //:csr_test`. It prints the log of a test that fails. It reads no `.bazelrc`, passes on no option but `--jobs`, and rechecks the logic and library proofs instead of taking recorded results.

If a goal stays open, the build prints it. The two likeliest are `row_degree-returns`, whose hand-written answer relies on the names that the compiler gives to facts, and the `None` cases, which rely on the default tactic.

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

1. Run `native/check.sh` where the compiler runs, fix what it reports, and record the command and output.
2. Add a validated CSR type, and prove that each of its rows has a degree.
3. Write slice 2 with proofs of B1-B3, and then B4.
