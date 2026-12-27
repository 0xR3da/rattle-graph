# Validated Unweighted CSR and Level-Synchronous BFS

> **Status:** Proved, built, and tested in CI at [`29f4ce1`](https://github.com/0xR3da/rattle-graph/commit/29f4ce1533d46c6c49ce1dd26ad40f12ab7ce255). `native/check.sh` checked all proofs in `//:csr` and passed `//:csr_test` ([CI run](https://github.com/0xR3da/rattle-graph/actions/runs/51862851260/job/160341635279)) against `anthropics/rattle` at `3237c1496bb7566637d2bacf51c67d8c984d4e56` with Bazel 9.3.1. The official [0.1.0 release](../README.md#installation) has the same code, specs, and proofs, and [its archive passed too](https://github.com/0xR3da/rattle-graph/actions/runs/52076044347).

## Checked Targets

All items live inside the existing `core`-only crate in [native/BUILD.bazel](../native/BUILD.bazel) and are checked with [native/check.sh](../native/check.sh):

```sh
native/check.sh PATH_TO_UPSTREAM_ROOT --jobs=2
```

| Target | Role |
| --- | --- |
| `//:csr` | Builds and proof-checks [native/src/lib.rt](../native/src/lib.rt), [native/specs/Lib.antt](../native/specs/Lib.antt), [native/proofs/Invariants.antt](../native/proofs/Invariants.antt), and [native/proofs/Lib.antt](../native/proofs/Lib.antt) |
| `//:csr_test` | Proves and executes [native/src/tests.rt](../native/src/tests.rt) against all valid/invalid shared fixtures, empty-graph handling, and bounded-BFS limits |
| `//:csr.dev` / `//:csr.tests.dev` | Fast incremental proof recheck during iteration (not a verdict) |

## Checked Scope and Preconditions

Every non-test function in [native/src/lib.rt](../native/src/lib.rt) is safe, allocation-free (`core`-only), and marked `#[total]`. No `unsafe`, `#[partial]`, `dialect`, `extern`, proof holes (`?`), or axioms are used.

### 1. Single-Row Degree Helpers (Slice 1)

- **`degree(start, end)`**: requires `start <= end`; ensures `start + result == end`.
- **`row_degree(offsets, edges, u)`**: no precondition; returns `Some(d)` iff `offsets[u]` and `offsets[u + 1]` exist with `offsets[u + 1] == offsets[u] + d <= edges`, without validating the rest of the graph.

### 2. Validated Unweighted CSR (`Csr<'a>`)

- **`Csr<'a>`** holds `vertex_count: usize`, `offsets: &'a [usize]`, `targets: &'a [usize]`, and private `ghost valid: { specs.IsValidCsr vertex_count offsets.now targets.now }` covering unweighted properties 1-4 of [docs/contracts.md](contracts.md) (length `n + 1`, `offsets[0] == 0`, `offsets[n] == targets.len()`, monotonicity, and `targets[e] < n`). Self-loops, parallel edges, unsorted neighbor lists, and empty graphs (`vertex_count == 0`) are allowed.
- **`build_csr(vertex_count, offsets, targets) -> Option<Csr<'a>>`** has no precondition, checks length without overflow (`offsets.len() == 0 || offsets.len() - 1 != vertex_count`), and returns `Some(Csr)` iff `IsValidCsr` holds.
- **`csr_row_degree(graph, u)`** and **`csr_row_targets(graph, u)`** require `u < graph.vertex_count` and return the row out-degree and outgoing target slice `targets[offsets[u]..offsets[u + 1]]`. `offset_le_edges` and `valid_csr_has_degree` in [native/proofs/Lib.antt](../native/proofs/Lib.antt) link `IsRowDegree` back to Slice 1's existential `HasDegree`.

### 3. Allocation-Free Level-Synchronous BFS and Bounded Slice

To remain pure `core` (no heap allocator or queue uniqueness/pigeonhole proof burden), BFS is structured as three single-loop functions plus an explicitly bounded wrapper:

- **`bfs_relax_row`**: requires `source < n`, `u < n`, `level < n`, `dist[u] == Some(level)`, and `BfsRowPre`. Scans `offsets[u]..offsets[u + 1]`, writing `dist[v] = Some(level + 1)`, `pred[v] = Some(u)`, and `pred_edge[v] = Some(e)` only when `dist[v]` is `None`, ensuring `BfsRowPost`.
- **`bfs_expand_level`**: requires `source < n`, `level < n`, and `BfsOuterState`. Scans `u in 0..n` for one frontier `level`, ensuring `BfsAfterLevel`.
- **`bfs_into`**: requires a validated `Csr`, `source < n`, and caller-provided `dist`, `pred`, and `pred_edge` slices of length `n`. Clears them via `core::slice::fill_copies`, sets `dist[source] = Some(0)`, advances `level` while `changed` is `true`, and ensures `IsBfsResult`.
- **`bfs_bounded`**: takes any validated `Csr` with no extra precondition and enforces the explicit stack limit **`MAX_BFS_VERTICES = 64`**. Returns `None` iff `graph.vertex_count > 64` or `source >= graph.vertex_count` (including empty graphs); otherwise delegates `0..vertex_count` prefixes to `bfs_into` and returns `Some(BoundedBfs)` whose `0..vertex_count` prefixes satisfy `IsBfsResult`.

## Contract and Proof Structure (B1-B4)

- **B1 (Termination and bounds):** Each loop (`'offsets`, `'targets`, `'edges`, `'vertices`, `'levels`) has a decreasing measure in [native/proofs/Invariants.antt](../native/proofs/Invariants.antt). `'levels` uses `cond now.changed (now.graph.vertex_count - now.level) 0`, justified by `count_some` strictly increasing whenever `changed` is `true` and bounded above by `length dist ≡ n`.
- **B2 (Postconditions 1-3):** `IsBfsResult` states buffer lengths, `HasAt dist source (some 0)`, existential-free `EdgesRelaxed` (via `DistLe` and `HasEdgeAt`), and `GroundedBy` using explicit `(pred, pred_edge)` witnesses. `relaxed_exists` and `grounded_exists` recover the existential forms from [docs/native-milestone.md](native-milestone.md).
- **B3 (No distance overflow):** `level_plus_one_lt_n` proves `level + 1 < n` before every `Some(level + 1)` write and `level += 1`, establishing `BoundedDist n dist` (`d < n`).
- **B4 (Exact shortest-path optimality):** Standalone AnTT theorems `dist_le_path` (upper bound over `Path`), `path_of_dist` (constructive walk of length `d`), and `unreachable_no_path` (`dist[v] = none` rules out any walk) are proved in [native/proofs/Lib.antt](../native/proofs/Lib.antt) and checked when `//:csr` builds.
- **Tactics and handwritten MIR goals:** Per-function rulesets (`*-default_tactic`) close the standard obligations, while six direct proof terms in [native/proofs/Lib.antt](../native/proofs/Lib.antt) (`row_degree-returns`, `bfs_relax_row-edges-preserved`, `bfs_relax_row-returns`, `bfs_into-levels-init`, `bfs_into-levels-preserved`, and `bfs_bounded-returns`) discharge the transition and prefix-projection goals.

## Explicit Limits and Trust Base

- **Unweighted graphs only (no native Dijkstra):** `//:csr` does not cover weighted CSR (property 5), `is_simple`, `is_symmetric`, weighted `dijkstra_sssp`, or `topological_sort`. Weighted `dijkstra_sssp` exists only as the unverified Python reference model in [reference/](../reference/).
- **Not in the older mirror:** The unofficial Rattle on Legs package `0.0.0-20261222` mirrors `acd577c` (`degree` and `row_degree` only). For validated CSR and BFS, use the official [0.1.0 release](../README.md#installation).
- **Explicit bounded-slice limit:** `bfs_bounded` rejects graphs with `vertex_count > 64` or `source >= vertex_count` (including `vertex_count == 0`), and its postcondition constrains only the `0..vertex_count` prefix of each returned array; larger graphs must use caller-buffered `bfs_into`.
- **Time complexity trade-off:** Level-synchronous BFS avoids heap allocation and queue-deduplication proofs at the cost of `O(D * (n + m))` work (`D < n` reachable diameter) rather than `O(n + m)` queue BFS.
- **No deterministic witness tie-breaking:** `dist` is uniquely determined, whereas `pred` and `pred_edge` are constrained only to be valid shortest-path witnesses.
- **Library proof and trusted tools:** `//:csr` is a library proof; per Rattle's [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md), rely on library contracts only from a verified program. The check trusts AnTT, Rattle's front end and logic definitions, Bazel 9.3.1, and the bootstrapped `rattle` executable.
- **Python oracle separation:** [tests/native_csr.py](../tests/native_csr.py) and [tests/test_native_bfs_oracle.py](../tests/test_native_bfs_oracle.py) test the algorithm, fixtures, bounded limits, forged-output rejection, and exhaustive 3-vertex graphs against `reference.dijkstra` and `brute_force`, but no formal proof links Python to Rattle.
