# Specification Edge Cases for Review

> **Status:** Review scenarios paired with [docs/contracts.md](../docs/contracts.md). The `dijkstra_sssp` parts run as Python tests in [tests/](../tests/); the `topological_sort` parts are not executable yet. Each case captures a boundary condition where naive graph implementations or incomplete formal contracts fail.

## Case 1: Empty Graph and Singleton Graph

### 1a. Empty Graph ($n = 0, m = 0$)

- **CSR representation:** `vertex_count = 0`, `offsets = [0]`, `targets = []`, `weights = []`.
- **CSR check:** `offsets.len() == 1 == n + 1`, `offsets[0] == 0 == m`. Valid.
- **`dijkstra_sssp(g, source)`:** Precondition `source < 0` is unsatisfiable; any call is rejected statically (or at boundary validation).
- **`topological_sort(g)`:** Returns `Ok([])`. Vacuously a permutation of `0..0` with no violated edges.

### 1b. Singleton Graph ($n = 1, m = 0$)

- **CSR representation:** `vertex_count = 1`, `offsets = [0, 0]`, `targets = []`, `weights = []`.
- **`dijkstra_sssp(g, 0)`:** `Ok(dist = [Some(0)], pred = [None], hops = [Some(0)])`.
- **`topological_sort(g)`:** `Ok([0])`.

**Why it matters:** Catches off-by-one bugs on `offsets.len() == n + 1` and accidental dereferencing of `targets[0]` when `m == 0`.

## Case 2: Disconnected Components

- **Graph ($n = 4, m = 2$):** Edges `(0, 1, 2)` and `(2, 3, 1)`.
- **CSR representation:**
  - `offsets = [0, 1, 1, 2, 2]`
  - `targets = [1, 3]`
  - `weights = [2, 1]`
- **`dijkstra_sssp(g, 0)`:**
  - `dist = [Some(0), Some(2), None, None]`
  - `pred = [None, Some(0), None, None]`
  - `hops = [Some(0), Some(1), None, None]`

**Why it matters:** Ensures unreachable components remain `None` rather than receiving uninitialized sentinel values or triggering out-of-bounds queue reads.

## Case 3: Reachable and Unreachable Zero-Weight Cycles

- **Graph ($n = 4, m = 4$):** Edges `(0, 1, 0)`, `(1, 0, 0)`, `(2, 3, 0)`, `(3, 2, 0)`.
- **CSR representation:**
  - `offsets = [0, 1, 2, 3, 4]`
  - `targets = [1, 0, 3, 2]`
  - `weights = [0, 0, 0, 0]`
- **`dijkstra_sssp(g, 0)`:**
  - `dist = [Some(0), Some(0), None, None]`
  - `pred = [None, Some(0), None, None]`
  - `hops = [Some(0), Some(1), None, None]`

**Why it matters (contract soundness counterexample):** Suppose a buggy implementation returned `dist = [Some(0), Some(0), Some(5), Some(5)]` and `pred = [None, Some(0), Some(3), Some(2)]`.
- Every edge still satisfies the triangle inequality (`0 <= 0 + 0` and `5 <= 5 + 0`).
- Every non-source vertex with finite `dist` still satisfies local predecessor tightness (`dist[2] == dist[3] + 0` and `dist[3] == dist[2] + 0`).
- Yet vertices `2` and `3` are completely unreachable from `0`!

The `hops` witness in [docs/contracts.md](../docs/contracts.md) rejects this bogus output because no finite integer assignment satisfies both `hops[2] == hops[3] + 1` and `hops[3] == hops[2] + 1`.

## Case 4: Parallel Edges and Self-Loops (Multigraph)

- **Graph ($n = 2, m = 3$):** Edges `(0, 0, 0)`, `(0, 1, 10)`, `(0, 1, 3)`.
- **CSR representation:**
  - `offsets = [0, 3, 3]`
  - `targets = [0, 1, 1]`
  - `weights = [0, 10, 3]`
- **CSR check:** `is_valid_csr()` is `true`; `is_simple()` is `false` (self-loop at `0` and duplicate target `1`).
- **`dijkstra_sssp(g, 0)`:**
  - `dist = [Some(0), Some(3)]`
  - `pred = [None, Some(0)]`
  - `hops = [Some(0), Some(1)]`
  - Triangle inequality holds across all three edges: `0 <= 0 + 0`, `3 <= 0 + 10`, and `3 <= 0 + 3`.
- **`topological_sort(g)`:** `Err([0])`, witnessing the length-1 cycle `(0, 0)`.

**Why it matters:** Verifies that the existential edge quantifier in the `dijkstra_sssp` predecessor condition handles parallel edges cleanly (matching the minimum-weight edge `(0, 1, 3)`) and that length-1 cycle witnesses work without special-casing self-loops.

## Case 5: Path-Sum Overflow on Valid Individual Weights

- **Graph ($n = 3, m = 2$):** Edges `(0, 1, u64::MAX - 1)` and `(1, 2, 5)`, where `u64::MAX = 18_446_744_073_709_551_615`.
- **CSR representation:**
  - `offsets = [0, 1, 2, 2]`
  - `targets = [1, 2]`
  - `weights = [18_446_744_073_709_551_614, 5]`
- **Exact mathematical distance to vertex `2`:** `(2^64 - 2) + 5 = 2^64 + 3`, which exceeds `u64::MAX`.
- **`dijkstra_sssp(g, 0)`:** Must return `Err(GraphError::DistanceOverflow)`.

**Non-improving variant ($n = 2, m = 2$):** Edges `(0, 1, 1)` and `(1, 0, u64::MAX)` must also return `Err(GraphError::DistanceOverflow)`. The second edge improves nothing, but `1 + u64::MAX` still exceeds `u64::MAX`, and every outgoing edge of a settled vertex is checked.

**Why it matters:** Unchecked modular addition wraps `(u64::MAX - 1) + 5` to `3`, producing an absurdly short distance for vertex `2`. Checked arithmetic guarantees that `Ok(r)` is only returned when every relaxed distance fits in `u64`.

## Case 6: Non-Unique Shortest Paths (Tie-Breaking)

- **Graph ($n = 4, m = 4$):** Edges `(0, 1, 2)`, `(0, 2, 2)`, `(1, 3, 2)`, `(2, 3, 2)`.
- **CSR representation:**
  - `offsets = [0, 2, 3, 4, 4]`
  - `targets = [1, 2, 3, 3]`
  - `weights = [2, 2, 2, 2]`
- **`dijkstra_sssp(g, 0)`:**
  - `dist` is uniquely `[Some(0), Some(2), Some(2), Some(4)]`.
  - Both `pred = [None, Some(0), Some(0), Some(1)]` and `pred = [None, Some(0), Some(0), Some(2)]` (each with `hops = [Some(0), Some(1), Some(1), Some(2)]`) satisfy the contract.

**Why it matters:** Separates mathematically unique outputs (`dist`) from valid witness choices (`pred`), preventing brittle specifications that over-constrain priority-queue tie-breaking unless deterministic tie-breaking is explicitly opted into.
