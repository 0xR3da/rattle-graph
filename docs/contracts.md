# Contract Proposals

> **Status:** Draft specification for design review. All signatures below are human-readable, non-runnable contracts intended to guide Rattle implementations and proofs. Unweighted CSR properties 1-4 (section 1) are now implemented and proved in [native/src/lib.rt](../native/src/lib.rt) alongside unweighted BFS (see [docs/native-milestone.md](native-milestone.md)); weighted CSR (property 5), `is_simple`, `is_symmetric`, `dijkstra_sssp`, and `topological_sort` have no native Rattle implementation yet, and `dijkstra_sssp` exists only as a [Python reference model and checker](#executable-reference-python).

> **Rattle Alignment Note:** Following the upstream [Rattle Guide](https://github.com/anthropics/rattle/blob/main/rattle/docs/GUIDE.md), future executable contracts will map caller obligations to `requires` (proven by the caller), return guarantees to `ensures` (guaranteed on function return), and shared mathematical predicates and lemmas to AnTT definitions under `specs/`. The prose and pseudocode here are conceptual only and do not claim real Rattle syntax.

This document specifies the foundational data-structure invariants and algorithm contracts for `rattle-graph`. Where possible, outcomes carry a **self-contained correctness certificate** that a verifier can check directly from the returned outputs and witnesses, without re-running the algorithm. For `dijkstra_sssp`, only successful results do. `Err(GraphError::DistanceOverflow)` carries no witness, so checking it means independently recomputing distances. Both `topological_sort` outcomes carry a witness.

## 1. Compressed Sparse Row (`CsrGraph`) Invariant

A directed graph $G = (V, E)$ with $n = |V|$ vertices labeled $0, 1, \dots, n - 1$ and $m = |E|$ directed edges is stored as:

- `vertex_count: usize` ($n$)
- `offsets: Array<usize>`
- `targets: Array<usize>`
- `weights: Array<W>` (optional for unweighted graphs)

### Base Validity Predicate (`is_valid_csr`)

A `CsrGraph` is valid if and only if all five properties hold:

1. **Offset length:** `offsets.len() == n + 1`.
2. **Boundary anchors:** `offsets[0] == 0` and `offsets[n] == targets.len()` (which equals $m$).
3. **Monotonicity:** For all $u \in [0, n)$, `offsets[u] <= offsets[u + 1]`.
4. **Target bounds:** For all $e \in [0, m)$, `targets[e] < n`.
5. **Weight alignment (weighted graphs):** `weights.len() == m`.

For any vertex $u \in [0, n)$, its outgoing edge slice is `offsets[u]..offsets[u + 1]`. Each index $e$ in that range represents a directed edge `(u, targets[e])` with weight `weights[e]`.

### Optional Structural Profiles

The base CSR invariant intentionally permits self-loops, parallel edges (multigraphs), and unsorted neighbor slices so that raw inputs can be ingested without hidden preprocessing costs. Algorithms that need stricter assumptions declare opt-in predicates:

- **`is_simple`:** For every vertex $u$ and edge index $e \in [\text{offsets}[u], \text{offsets}[u + 1])$, `targets[e] != u` (no self-loops), and for every adjacent pair $e, e + 1$ within that slice, `targets[e] < targets[e + 1]` (strictly sorted, hence no parallel edges).
- **`is_symmetric`:** For every directed edge `(u, v, w)` with multiplicity $k$, the reverse edge `(v, u, w)` also appears with multiplicity $k$.

## 2. Single-Source Shortest Paths (`dijkstra_sssp`)

Computes exact shortest-path distances and a shortest-path tree from `source` in a directed graph with non-negative `u64` weights.

### Preconditions

- `g.is_valid_csr()`
- `source < g.vertex_count`
- Every weight is non-negative (enforced by unsigned `u64`).

### Return Type

`Result<SsspResult, GraphError>`, where `SsspResult` contains:

- `dist: Array<Option<u64>>` (`None` represents $+\infty$, meaning unreachable)
- `pred: Array<Option<usize>>` (predecessor vertex in a shortest-path tree)
- `hops: Array<Option<usize>>` (hop count from `source` along `pred`, used as a ghost/witness field to prove acyclicity)

### Postconditions (When `Ok(r)`)

1. **Shape:** `r.dist.len() == n`, `r.pred.len() == n`, and `r.hops.len() == n`.
2. **Source base case:** `r.dist[source] == Some(0)`, `r.pred[source] == None`, and `r.hops[source] == Some(0)`.
3. **Triangle inequality (soundness upper bound):** For every edge `(u, v, w)` in `g`, if `r.dist[u] == Some(du)` then `r.dist[v] == Some(dv)` with `dv <= du + w` (in exact mathematical integers $\mathbb{Z}_{\ge 0}$, with no wraparound).
4. **Grounded predecessor tree (optimality lower bound):** For every vertex $v \ne \text{source}$:
   - If `r.dist[v] == None`, then `r.pred[v] == None` and `r.hops[v] == None`.
   - If `r.dist[v] == Some(dv)`, then there exist $p < n$ and an edge `(p, v, w)` in `g` such that:
     - `r.pred[v] == Some(p)`
     - `r.dist[p] == Some(dp)` and `dv == dp + w`
     - `r.hops[p] == Some(hp)` and `r.hops[v] == Some(hp + 1)`

### Why These Four Properties Prove Exactness

Let $\delta(s, v) \in \mathbb{Z}_{\ge 0} \cup \{+\infty\}$ denote the true shortest-path distance from `source` $s$ to $v$:

- **Upper bound (`dist[v] <= delta(s, v)`):** For any path $s = v_0 \to v_1 \to \dots \to v_k = v$ with weights $w_i \ge 0$, induction via properties 2 and 3 shows `dist[v]` is finite and satisfies `dist[v] <= w_1 + ... + w_k`. Taking the minimum over all $s$-to-$v$ paths yields `dist[v] <= delta(s, v)`.
- **Lower bound (`dist[v] >= delta(s, v)`):** If `dist[v]` is `None`, the bound holds trivially (and the upper bound forces $\delta(s, v) = +\infty$, proving unreachability). If `dist[v]` is finite, property 4 lets us follow `pred` pointers while strictly decreasing `hops` down to `0` at $s$, constructing a concrete $s$-to-$v$ path of weight `dist[v]`. Hence $\delta(s, v) \le \text{dist}[v]$.
- **Necessity of `hops`:** Without acyclicity of `pred`, an unreachable zero-weight cycle could be assigned arbitrary equal finite distances and cyclic predecessors while still satisfying the triangle inequality and local edge tightness.

### Overflow Semantics (Postcondition When `Err(GraphError::DistanceOverflow)`)

When Dijkstra settles a vertex `u` with exact shortest-path distance $\delta(\text{source}, u) \le \text{u64::MAX}$, every outgoing edge `(u, v, w)` is checked in exact mathematical integers $\mathbb{Z}_{\ge 0}$:

- **`Err(GraphError::DistanceOverflow)` is never vacuous:** Returning `Err(GraphError::DistanceOverflow)` requires that there exists a vertex `u` reachable from `source` with exact shortest-path distance $\delta(\text{source}, u) \le \text{u64::MAX}$ and an outgoing edge `(u, v, w)` in `g` such that $\delta(\text{source}, u) + w > \text{u64::MAX}$ in $\mathbb{Z}_{\ge 0}$.
- **No silent wraparound:** If no outgoing edge from any settled vertex overflows `u64::MAX`, checked relaxation never fails and `dijkstra_sssp` returns `Ok(r)` satisfying all four postconditions above. Because every prior relaxation succeeded without overflow before the first failure, the settled distance of `u` at the point of overflow equals $\delta(\text{source}, u)$.
- **Non-improving edges count:** The check applies to every outgoing edge of a settled vertex, including self-loops and edges that would not lower any distance. So `Ok(r)` also requires `du + w <= u64::MAX` for every edge `(u, v, w)` with `r.dist[u] == Some(du)`. Postconditions 1-4 do not imply this: with edges `(0, 1, 1)` and `(1, 0, u64::MAX)`, the result `dist = [Some(0), Some(1)]` satisfies all four, yet the required outcome is `Err(GraphError::DistanceOverflow)`.

### Executable Reference (Python)

[reference/](../reference/) implements this section in standard-library Python as a test oracle for future native code. It is not Rattle code, and nothing in it is machine-checked.

| Contract | Python |
| --- | --- |
| Preconditions | `validate_csr` and `validate_source` raise `PreconditionError` |
| `Ok(r)` | `SsspResult(dist, pred, hops)`, with `None` for `None` and a plain integer for `Some` |
| `Err(GraphError::DistanceOverflow)` | `DistanceOverflow()`, returned rather than raised |
| Postconditions | `find_violations(graph, source, outcome)`, empty when accepted |

Every array, in graphs and in results, must be a plain Python `list` or `tuple`. Subclasses are rejected, because one could iterate as valid integers but index as something else. The code has been tested on CPython 3.11.15 and 3.14.10.

What the checker does:

- **`Ok(r)`** is judged from the graph and the returned arrays alone, using postconditions 1-4 and the overflow condition above. It does not recompute any path.
- **`Err(DistanceOverflow)`** carries no witness, so the checker recomputes exact distances with Bellman-Ford rounds and looks for a reachable edge that overflows. This is not a self-contained certificate (see open question 4).

Limits:

- The tests are exhaustive only over the finite families listed in [tests/test_exhaustive.py](../tests/test_exhaustive.py), which have at most three vertices and a few chosen weights.
- The model and checker share the data types and precondition checks in `reference/contracts.py`, so an error there could affect both.
- `usize` is modeled as an unbounded non-negative integer. Memory limits and machine-width index overflow are not modeled.
- `is_simple`, `is_symmetric`, and `topological_sort` have no executable counterpart yet.

## 3. Topological Sort with Cycle Witness (`topological_sort`)

Decides whether a directed graph `g` is a DAG and returns either a valid topological ordering or an explicit directed cycle.

### Preconditions

- `g.is_valid_csr()` (empty graphs with $n = 0$ are allowed)

### Postconditions

Returns `Result<Array<usize>, Array<usize>>`:

- **`Ok(order)` (DAG certificate):**
  1. `order` is a permutation of `0..n` (`order.len() == n`, every entry `< n`, all entries distinct).
  2. Defining the inverse map `pos` by `pos[order[i]] == i`, every directed edge `(u, v)` in `g` satisfies `pos[u] < pos[v]`.
- **`Err(cycle)` (non-DAG witness):**
  1. `cycle.len() == k >= 1` and every entry `cycle[i] < n`.
  2. For every $i \in [0, k)$, there is a directed edge `(cycle[i], cycle[(i + 1) mod k])` in `g`. (When $k = 1$, this witnesses a self-loop `(cycle[0], cycle[0])`.)

Because a directed cycle cannot satisfy `pos[u] < pos[v]` around the cycle, the two outcomes are mutually exclusive and exhaustive.

## Open Questions for Review

1. Should `hops` remain a ghost-only verification field (zero runtime memory) or optionally be returned for callers that want shortest-path hop counts?
2. Should `dijkstra_sssp` specify deterministic tie-breaking on `pred` (for example, preferring the smallest predecessor vertex ID), or leave `pred` underspecified up to any valid shortest-path tree?
3. What weight trait hierarchy (`u32`, `u64`, checked signed integers, rational/float extensions) best aligns with [rattle-linalg](https://github.com/0xR3da/rattle-linalg)?
4. Should `GraphError::DistanceOverflow` carry a witness (for example, the overflowing edge and enough distance information to certify `delta(source, u)`), so that errors can be checked without recomputing distances?
