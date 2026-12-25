# Validated CSR Construction and BFS (Candidate Pending CI)

> **Status:** Candidate pending CI. Native Rattle source, AnTT contracts, loop invariants, proof lemmas, and generated native tests are written under [native/](../native) and checked against the Python oracle and static guards, **not yet compiled or proof-checked by the pinned Rattle compiler in CI**. Only Slice 1 (`degree` and `row_degree` at `5c9cf6d`) has a passing native CI verdict so far.

## Targets to Check in CI

All new items live inside the existing `core`-only crate in [native/BUILD.bazel](../native/BUILD.bazel) and use [native/check.sh](../native/check.sh) unchanged:

```sh
native/check.sh PATH_TO_UPSTREAM_ROOT --jobs=2
```

| Target | Role |
| --- | --- |
| `//:csr` | Builds and proof-checks [native/src/lib.rt](../native/src/lib.rt), [native/specs/Lib.antt](../native/specs/Lib.antt), [native/proofs/Invariants.antt](../native/proofs/Invariants.antt), and [native/proofs/Lib.antt](../native/proofs/Lib.antt) |
| `//:csr_test` | Proves and executes [native/src/tests.rt](../native/src/tests.rt) against all valid/invalid shared fixtures and bounded-BFS limits |
| `//:csr.dev` / `//:csr.tests.dev` | Fast incremental proof recheck during iteration (not a verdict) |

## Vertical Slice Scope

Every non-test function in [native/src/lib.rt](../native/src/lib.rt) is safe, allocation-free (`core`-only), and marked `#[total]`. No `unsafe`, `#[partial]`, `dialect`, `extern`, proof holes (`?`), or axioms are used.

### 1. Validated Unweighted CSR (`Csr<'a>`)

- **`Csr<'a>`** holds `vertex_count: usize`, `offsets: &'a [usize]`, `targets: &'a [usize]`, and `ghost valid: { specs.IsValidCsr vertex_count offsets.now targets.now }` covering properties 1-4 of [docs/contracts.md](contracts.md) (length `n + 1`, `offsets[0] == 0`, `offsets[n] == targets.len()`, monotonicity, and `targets[e] < n`).
- **`build_csr(vertex_count, offsets, targets) -> Option<Csr<'a>>`** validates all four invariants with overflow-safe length checking (`offsets.len() == 0 || offsets.len() - 1 != vertex_count`) and returns `Some(Csr)` iff `IsValidCsr` holds.
- **`csr_row_degree(graph, u)`** and **`csr_row_targets(graph, u)`** expose infallible row degree and outgoing target slices for any `u < graph.vertex_count`. `offset_le_edges` and `valid_csr_has_degree` in [native/proofs/Lib.antt](../native/proofs/Lib.antt) link `IsRowDegree` back to Slice 1's existential `HasDegree`.

### 2. Allocation-Free Level-Synchronous BFS and Bounded Slice

To remain pure `core` (no heap allocator or queue uniqueness/pigeonhole proof burden), BFS is structured as three single-loop functions plus an explicitly bounded wrapper:

- **`bfs_relax_row`**: scans `offsets[u]..offsets[u + 1]` for one vertex `u` at distance `level`, writing `dist[v] = Some(level + 1)`, `pred[v] = Some(u)`, and `pred_edge[v] = Some(e)` only when `dist[v]` is `None`.
- **`bfs_expand_level`**: scans `u in 0..n` for one frontier `level`.
- **`bfs_into`**: clears caller-provided `dist`, `pred`, and `pred_edge` slices of length `n` via `core::slice::fill_copies`, sets `dist[source] = Some(0)`, and advances `level` while `changed` is `true`.
- **`bfs_bounded`**: stack-allocated vertical slice with explicit limit **`MAX_BFS_VERTICES = 64`**. Returns `None` when `graph.vertex_count > 64` or `source >= graph.vertex_count`; otherwise delegates `0..vertex_count` prefixes to `bfs_into` and returns `Some(BoundedBfs)`.

## Contract and Proof Structure (B1-B4 Candidate)

- **B1 (Termination and bounds):** Each loop (`'offsets`, `'targets`, `'edges`, `'vertices`, `'levels`) has a decreasing measure in [native/proofs/Invariants.antt](../native/proofs/Invariants.antt). `'levels` uses `cond now.changed (now.n - now.level) 0`, justified by `count_some` strictly increasing whenever `changed` is `true` and bounded above by `length dist ≡ n`.
- **B2 (Postconditions 1-3):** `IsBfsResult` states buffer lengths, `HasAt dist source (some 0)`, existential-free `EdgesRelaxed` (via `DistLe` and `HasEdgeAt`), and `GroundedBy` using explicit `(pred, pred_edge)` witnesses. `relaxed_exists` and `grounded_exists` recover the existential forms from [docs/native-milestone.md](native-milestone.md).
- **B3 (No distance overflow):** `level_plus_one_lt_n` proves `level + 1 < n` before every `Some(level + 1)` write and `level += 1`, establishing `BoundedDist n dist` (`d < n`).
- **B4 (Exact shortest-path optimality):** Standalone AnTT theorems `dist_le_path` (upper bound over `Path`), `path_of_dist` (constructive walk of length `d`), and `unreachable_no_path` (`dist[v] = none` rules out any walk) live in [native/proofs/Lib.antt](../native/proofs/Lib.antt).

## Explicit Limits and Pending CI Verification

- **Native proofs not yet machine-checked in CI:** This host lacks AVX2, Bazel 9.3.1, and the bootstrapped `rattle` executable, so `native/check.sh` has not been run on the new code. Per-function rulesets (`*-default_tactic`) may still need targeted manual goal adapters once CI prints any remaining open obligations from `Rattle.csr.crate.needs`.
- **Explicit bounded-slice limit:** `bfs_bounded` rejects graphs with `vertex_count > 64`; larger graphs must use caller-buffered `bfs_into`.
- **Time complexity trade-off:** Level-synchronous BFS avoids heap allocation and queue-deduplication proofs at the cost of `O(D * (n + m))` work (`D < n` diameter) rather than `O(n + m)` queue BFS.
- **Python oracle separation:** [tests/native_csr.py](../tests/native_csr.py) and [tests/test_native_bfs_oracle.py](../tests/test_native_bfs_oracle.py) validate the algorithm, fixtures, bounded limits, forged-output rejection, and exhaustive 3-vertex graphs against `reference.dijkstra` and `brute_force`, but no formal proof links Python to Rattle.
