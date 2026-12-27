# First Native Milestone: CSR Rows, Validated CSR, and BFS

> **Status:** Both Slice 1 (row degrees, first checked at [`5c9cf6d`](https://github.com/0xR3da/rattle-graph/commit/5c9cf6dd46e424ce1208070fc33bdfd16db56acf)) and Slice 2 (validated unweighted CSR and level-synchronous BFS with B1-B4 proofs, including bounded `MAX_BFS_VERTICES = 64`) in [native/](../native) are **proved, built, and tested** at [`29f4ce1`](https://github.com/0xR3da/rattle-graph/commit/29f4ce1533d46c6c49ce1dd26ad40f12ab7ce255). Detailed implementation and proof notes live in [docs/verified-csr-bfs-candidate.md](verified-csr-bfs-candidate.md). Both are in the official [0.1.0 release](../README.md#installation), whose archive passed the same check. There is no native weighted CSR or Dijkstra.

| CI record | Value |
| --- | --- |
| Checked commit | `29f4ce1533d46c6c49ce1dd26ad40f12ab7ce255` |
| Command | `native/check.sh` |
| Result | [Passed](https://github.com/0xR3da/rattle-graph/actions/runs/51862851260/job/160341635279): `//:csr` proved and built, `//:csr_test` passed |
| 0.1.0 archive | `rattle_graph-0.1.0.tar.gz`, SHA-256 `f36e346ddb4964f56933fba825700d0565f70b13e01ef5086ecda092609f2a63` ([passed](https://github.com/0xR3da/rattle-graph/actions/runs/52076044347): its own `check.sh`, and a separate module that depends on it) |
| 0.1.0 source | [`b6f1af9`](https://github.com/0xR3da/rattle-graph/commit/b6f1af943c8ca418144cbb8c2a65c10f3d329dfb), where `native/` differs from `29f4ce1` only in the version in `MODULE.bazel` |
| Earlier Slice 1 record | [`5c9cf6d`](https://github.com/0xR3da/rattle-graph/commit/5c9cf6dd46e424ce1208070fc33bdfd16db56acf), `native/check.sh` with `--jobs=2` ([passed](https://github.com/0xR3da/rattle-graph/actions/runs/51067910551/job/157680686089)) |
| Rattle | `anthropics/rattle` at `3237c1496bb7566637d2bacf51c67d8c984d4e56`, with Bazel 9.3.1 |
| Compiler | [Bootstrapped from source](https://github.com/0xR3da/rattle-graph/actions/runs/50955927716) at that Rattle commit |

## Crate Layout

| What | Where |
| --- | --- |
| Code and contracts | [native/src/lib.rt](../native/src/lib.rt) |
| Definitions that the contracts use | [native/specs/Lib.antt](../native/specs/Lib.antt) |
| Loop invariants and termination measures | [native/proofs/Invariants.antt](../native/proofs/Invariants.antt) |
| Proofs, tactics, and B4 theorems | [native/proofs/Lib.antt](../native/proofs/Lib.antt) |
| Native tests, generated from the fixtures | [native/src/tests.rt](../native/src/tests.rt) |
| Targets | `//:csr` (code and proofs), `//:csr_test` (tests), `//:csr.dev` / `//:csr.tests.dev` (quick recheck, no verdict) |

## Slice 1: Row Degree

`degree(start, end)` requires `start <= end` and ensures `start + result == end`.

`row_degree(offsets, edges, u)` accepts any input, including an invalid graph. In exact integers:

- **`Some(d)`** ensures that some `start` has `offsets[u] == start`, `offsets[u + 1] == start + d`, and `start + d <= edges`.
- **`None`** ensures that no `start <= end <= edges` has `offsets[u] == start` and `offsets[u + 1] == end`. That includes a `u` with no such offsets.

Both are `#[total]`, so the proof also shows that they terminate, never panic, read in bounds, and don't overflow.

`row_degree` still inspects only one row and does not validate the whole graph (`row_degree(&[1, 1], 1, 0)` is `Some(0)`). Full unweighted CSR validation is handled by `Csr` and `build_csr` below, and `valid_csr_has_degree` in [native/proofs/Lib.antt](../native/proofs/Lib.antt) connects validated CSR rows back to Slice 1's `HasDegree`.

## Slice 2: Validated Unweighted CSR and BFS Distances (Proved and Tested)

All Slice 2 items live in the same `core`-only, allocation-free crate as Slice 1, and every non-test function is `#[total]`.

### Validated Unweighted CSR

- **`Csr<'a>`** stores `vertex_count`, `offsets`, `targets`, and a private ghost invariant `IsValidCsr` enforcing unweighted properties 1-4 of [docs/contracts.md](contracts.md): `offsets.len() == vertex_count + 1`, `offsets[0] == 0`, `offsets[vertex_count] == targets.len()`, non-decreasing `offsets`, and `targets[e] < vertex_count`. Empty graphs (`vertex_count == 0`), self-loops, parallel edges, and unsorted neighbor lists are permitted.
- **`build_csr(vertex_count, offsets, targets)`** has no precondition and returns `Some(Csr)` if and only if `IsValidCsr` holds, using `offsets.len() == 0 || offsets.len() - 1 != vertex_count` to avoid `vertex_count + 1` overflow.
- **`csr_row_degree(graph, u)`** and **`csr_row_targets(graph, u)`** require `u < graph.vertex_count`. `csr_row_degree` ensures `IsRowDegree` (linked to `HasDegree` by `valid_csr_has_degree`), and `csr_row_targets` returns the exact slice `targets[offsets[u]..offsets[u + 1]]`.

### Level-Synchronous BFS and Bounded Slice

- **`bfs_into(graph, source, dist, pred, pred_edge)`** requires a validated `Csr`, `source < graph.vertex_count`, and three caller-owned mutable slices of length `graph.vertex_count`. It resets the buffers and expands frontiers `level = 0, 1, ...` via public `#[total]` helpers `bfs_expand_level` (requiring `BfsOuterState`) and `bfs_relax_row` (requiring `BfsRowPre` and `dist[u] == Some(level)`).
- **`bfs_bounded(graph, source)`** takes any validated `Csr` with no extra precondition. It enforces `MAX_BFS_VERTICES = 64`: returning `None` if and only if `graph.vertex_count > 64` or `source >= graph.vertex_count` (including empty graphs), and otherwise delegating `0..vertex_count` prefixes of fixed-size stack arrays to `bfs_into` and returning `Some(BoundedBfs)`.

### Proved Postconditions and Targets (B1-B4)

`bfs_into` ensures `IsBfsResult` on its output slices, and `bfs_bounded` ensures `IsBfsResult` on the `0..graph.vertex_count` prefixes of `res.dist`, `res.pred`, and `res.pred_edge`:

1. `dist.len() == pred.len() == pred_edge.len() == n` and `dist[source] == Some(0)`.
2. For every edge `(u, v)` at index `e` with `dist[u] == Some(d)`, `dist[v]` is `Some(dv)` with `dv <= d + 1` (`EdgesRelaxed`; existential form proved in `relaxed_exists`).
3. For every vertex `v`, `GroundedBy` certifies that `dist[v] == None` has `None` witnesses, `dist[v] == Some(0)` holds only at `v == source` with `None` witnesses, and `dist[v] == Some(q + 1)` has `pred[v] == Some(p)` and `pred_edge[v] == Some(e)` witnessing an edge `(p, v)` at index `e` with `dist[p] == Some(q)` (existential form proved in `grounded_exists`).

All four proof targets are checked as part of `//:csr`:

- **B1 (Termination and bounds):** Every loop (`'offsets`, `'targets`, `'edges`, `'vertices`, `'levels`) has a decreasing measure in [native/proofs/Invariants.antt](../native/proofs/Invariants.antt) and all slice accesses are proved in bounds.
- **B2 (Postconditions 1-3):** Proved as `IsBfsResult` on `bfs_into` and on the `0..vertex_count` prefixes of `bfs_bounded`.
- **B3 (No distance overflow):** `level_plus_one_lt_n` proves `level + 1 < n` before each write and level increment, yielding `BoundedDist n dist` (`d < n`).
- **B4 (Exact shortest-path optimality):** Standalone AnTT theorems `dist_le_path`, `path_of_dist`, and `unreachable_no_path` in [native/proofs/Lib.antt](../native/proofs/Lib.antt) prove that `IsValidCsr` and `IsBfsResult` determine exact unweighted shortest-path distances and unreachability over directed `Path` walks.

### Explicit Limits

- **Unweighted graphs only:** There is no native weighted CSR, `is_simple`/`is_symmetric` profile check, `dijkstra_sssp`, or `topological_sort`.
- **Stack bound on `bfs_bounded`:** Graphs with `vertex_count > 64` are rejected with `None` and must use caller-buffered `bfs_into`. The `bfs_bounded` postcondition constrains only `0..vertex_count`.
- **Level-synchronous work:** Avoiding heap allocation and queue-uniqueness proofs trades `O(n + m)` queue BFS for `O(D * (n + m))` work (`D < n` reachable diameter).
- **Tie-breaking:** `dist` is uniquely determined by B4, while `pred` and `pred_edge` are unconstrained beyond being valid shortest-path witnesses.

### What the Result Rests On

- **It is a library proof.** `//:csr` has no `unsafe`, `#[partial]`, `dialect`, `extern`, unproved modules, added axioms, or proof holes (`?`). Still, Rattle runs some checks only on a whole program, and its [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md) says to rely on a library's contracts only from a verified program. The only program here is `//:csr_test`, which covers just the calls that the tests make.
- **The tests are examples.** Their assertions passed when run. The guarantee for all inputs satisfying the preconditions comes from the contracts, not from the tests.
- **The tools are trusted.** The proofs are about MIR, the compiler's intermediate representation. They rely on AnTT, the front end that lowers source to MIR, the logic's definitions, Bazel 9.3.1, and the `rattle` executable. That executable is not verified, even when it is bootstrapped from source.
- **A local run trusts the local compiler.** `check.sh` checks the commit and tracked files of the Rattle checkout, but not `build/rattle` itself.
- **Python is separate.** The reference model, BFS oracle, checker, and fixtures are tested, not proved, and no proof links them to the native code.

### Building It

```sh
native/check.sh PATH_TO_UPSTREAM_ROOT --jobs=2
```

This needs x86-64 Linux with AVX2, Bazel 9.3.1 (as `bazel`, or set `BAZEL`), and a git checkout of the Rattle commit above in which `bootstrap.sh` has built `build/rattle`. It refuses another commit or edited tracked files. It runs `bazel build //:csr`, which fails unless every proof checks, and then `bazel test //:csr_test`. It prints the log of a test that fails. It reads no `.bazelrc`, passes on no option but `--jobs`, and rechecks the logic and library proofs instead of taking recorded results.

If a goal stays open after editing [native/src/lib.rt](../native/src/lib.rt), check the handwritten MIR goal proofs in [native/proofs/Lib.antt](../native/proofs/Lib.antt) (`row_degree-returns`, `bfs_relax_row-edges-preserved`, `bfs_relax_row-returns`, `bfs_into-levels-init`, `bfs_into-levels-preserved`, and `bfs_bounded-returns`), which reference compiler-generated fact names.

## Fixtures

[tests/fixtures/unit_weight_csr.json](../tests/fixtures/unit_weight_csr.json) holds hand-computed cases: valid graphs with row degrees and BFS distances, and invalid graphs that each break one CSR property. [tests/test_unit_weight_fixtures.py](../tests/test_unit_weight_fixtures.py) compares the distances with the Python Dijkstra model at weight 1 and with brute force, and [tests/test_native_bfs_oracle.py](../tests/test_native_bfs_oracle.py) cross-checks an independent Python model of the unweighted CSR and BFS contracts:

```sh
python3 -m unittest tests.test_unit_weight_fixtures tests.test_native_bfs_oracle tests.test_native_sources
```

This checks the expected values and static guards. It says nothing about native compilation or proofs. `python3 -m tests.native_csr` regenerates [native/src/tests.rt](../native/src/tests.rt) after a fixture changes, and [tests/test_native_sources.py](../tests/test_native_sources.py) fails if they are out of date.

## Next Steps

1. Add `is_simple` and `is_symmetric` CSR profiles, DFS, and topological sort with cycle witnesses.
2. Add weighted CSR and native `dijkstra_sssp` with checked overflow handling.
