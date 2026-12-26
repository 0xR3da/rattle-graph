![rattle-graph](assets/social-preview.png)

# rattle-graph

A project to build formally verified graph algorithms and data structures in [Rattle](https://github.com/anthropics/rattle). The native `//:csr` crate proves unweighted compressed sparse row (CSR) validation, row queries, and level-synchronous breadth-first search (BFS).

```rust
// From native/src/tests.rt. Validated unweighted CSR and BFS on the 5-vertex topology:
match build_csr(5, &[0, 2, 3, 5, 6, 6], &[1, 2, 3, 1, 3, 4]) {
    Some(g) => {
        assert!(csr_row_degree(g, 0) == 2);
        match bfs_bounded(g, 0) {
            Some(res) => {
                assert!(matches!(res.dist[0], Some(0)));
                assert!(matches!(res.dist[3], Some(2)));
                assert!(matches!(res.dist[4], Some(3)));
            }
            None => assert!(false),
        }
    }
    None => assert!(false),
}

// Invalid offsets, where row 0 ends past the only edge:
assert!(matches!(row_degree(&[0, 2, 1], 1, 0), None));
assert!(matches!(build_csr(2, &[0, 2, 1], &[0]), None));
```

[A CI run](https://github.com/0xR3da/rattle-graph/actions/runs/51862851260/job/160341635279) of `native/check.sh` at [`29f4ce1`](https://github.com/0xR3da/rattle-graph/commit/29f4ce1533d46c6c49ce1dd26ad40f12ab7ce255) checked the proofs, built `//:csr`, and passed `//:csr_test`, which runs these assertions across all shared fixtures and bounded-BFS limits.

**Status:** Early stage, with no upstream release yet (an unofficial Bazel mirror of an older commit exposing `degree` and `row_degree` only is listed under [Installation](#installation)). Native Rattle proves unweighted CSR validation (`Csr`, `build_csr`), row queries (`degree`, `row_degree`, `csr_row_degree`, `csr_row_targets`), and unweighted level-synchronous BFS (`bfs_into`, `bfs_bounded`, and frontier helpers). There is no native weighted CSR, `dijkstra_sssp`, or `topological_sort` code. Weighted `dijkstra_sssp` exists only as a [Python reference model and checker](#python-reference-model), which is tested but not verified. `rattle-graph` is an independent project by [0xR3da](https://github.com/0xR3da), not affiliated with or endorsed by Anthropic, developed alongside sibling project [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

## What Is Proved

The contracts are in [native/src/lib.rt](native/src/lib.rt) with specifications in [native/specs/Lib.antt](native/specs/Lib.antt), loop invariants in [native/proofs/Invariants.antt](native/proofs/Invariants.antt), and proofs in [native/proofs/Lib.antt](native/proofs/Lib.antt). They cover every input satisfying each function's preconditions, not only the tested fixtures:

- **Single-row degree helpers (Slice 1):**
  - **`degree(start, end)`** requires `start <= end` and ensures `start + result == end`.
  - **`row_degree(offsets, edges, u)`** has no precondition. `Some(d)` means `offsets[u]` and `offsets[u + 1]` exist with `offsets[u + 1] == offsets[u] + d <= edges`; `None` means no such row exists.
- **Validated unweighted CSR (`Csr<'a>`):**
  - **`Csr<'a>`** carries ghost invariant `IsValidCsr` covering unweighted properties 1-4 of [docs/contracts.md](docs/contracts.md): `offsets.len() == vertex_count + 1`, `offsets[0] == 0`, `offsets[vertex_count] == targets.len()`, non-decreasing `offsets`, and `targets[e] < vertex_count`. Empty graphs (`vertex_count == 0`), self-loops, parallel edges, and unsorted neighbor lists are permitted.
  - **`build_csr(vertex_count, offsets, targets)`** has no precondition and returns `Some(Csr)` if and only if `IsValidCsr` holds, avoiding `vertex_count + 1` overflow.
  - **`csr_row_degree(graph, u)`** and **`csr_row_targets(graph, u)`** require `u < graph.vertex_count` and return the row's out-degree and outgoing target slice `targets[offsets[u]..offsets[u + 1]]`. Standalone lemma `valid_csr_has_degree` connects `IsRowDegree` back to `HasDegree`.
- **Unweighted level-synchronous BFS:**
  - **`bfs_into(graph, source, dist, pred, pred_edge)`** requires a validated `Csr`, `source < graph.vertex_count`, and three caller-owned mutable slices of length `graph.vertex_count`. It ensures `IsBfsResult`: `dist[source] == Some(0)`, every finite distance satisfies `d < graph.vertex_count` (no overflow), the unit-weight triangle inequality holds across every edge (`EdgesRelaxed`), and every vertex has consistent parent-vertex and edge-index witnesses (`GroundedBy`). `bfs_relax_row` and `bfs_expand_level` are public `#[total]` helpers with explicit frontier-state preconditions (`BfsRowPre`, `BfsOuterState`).
  - **`bfs_bounded(graph, source)`** takes any validated `Csr` with no extra precondition. It enforces `MAX_BFS_VERTICES = 64`, returning `None` if and only if `graph.vertex_count > 64` or `source >= graph.vertex_count` (including empty graphs), and otherwise returning `Some(BoundedBfs)` whose `0..graph.vertex_count` prefixes satisfy `IsBfsResult`.
  - **Shortest-path optimality (B4):** Standalone AnTT theorems in [native/proofs/Lib.antt](native/proofs/Lib.antt) (`dist_le_path`, `path_of_dist`, `unreachable_no_path`) prove that `IsValidCsr` and `IsBfsResult` imply exact unweighted shortest-path distances and unreachability over directed `Path` walks.
- **Totality and safety:** Every non-test function in [native/src/lib.rt](native/src/lib.rt) is safe, allocation-free (`core`-only), and `#[total]`: it terminates and never panics, reads out of bounds, or overflows. No `unsafe`, `#[partial]`, `dialect`, `extern`, axioms, or proof holes (`?`) are used.

What this doesn't show (limits and trust base):

- **No weighted graphs or native Dijkstra.** `//:csr` covers unweighted CSR and BFS only. Weighted CSR (property 5), `is_simple`, `is_symmetric`, `dijkstra_sssp`, and `topological_sort` have no native Rattle implementation yet.
- **Bounded capacity and asymptotic work.** `bfs_bounded` rejects graphs with `vertex_count > 64` (larger graphs must provide caller-owned slices to `bfs_into`), and its contract constrains only the `0..vertex_count` prefix of each fixed array. Level-synchronous BFS avoids allocation and queue-uniqueness proofs at the cost of `O(D * (n + m))` work (`D < n` reachable diameter) rather than `O(n + m)`. The contract does not specify deterministic tie-breaking for `pred` or `pred_edge`.
- **Single-row `row_degree` does not validate a graph.** `row_degree` still reads only two offsets and ignores targets (`row_degree(&[1, 1], 1, 0)` is `Some(0)`); full unweighted CSR validation requires `build_csr`.
- **That any program using the crate is verified.** `//:csr` is a library, and Rattle's [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md) says to rely on a library's contracts only from a verified program, since some checks need the whole program.
- **That the tools are correct.** The proofs are about the compiler's intermediate representation (MIR). They rely on AnTT (the proof checker), Rattle's front end and definitions, Bazel 9.3.1, and the `rattle` executable, which is not itself verified.

To check it yourself, bootstrap the pinned Rattle commit, which takes hours, and then run:

```sh
native/check.sh PATH_TO_UPSTREAM_ROOT --jobs=2
```

This trusts the compiler that you built. [docs/native-milestone.md](docs/native-milestone.md) and [docs/verified-csr-bfs-candidate.md](docs/verified-csr-bfs-candidate.md) have the requirements, exact contracts, proof structure, and CI record.

## Installation

There is no official upstream release yet. An unofficial Bazel package is published on the [Rattle on Legs](https://rattle.onle.gs) registry by @papaonlegs: it mirrors `native/` at [`acd577c`](https://github.com/0xR3da/rattle-graph/commit/acd577cc65485dd3e147bf0ba997b043053de6f6) with a license and version overlay, exposing `@rattle_graph//:csr` (`degree` and `row_degree` only; it does not include the validated CSR or BFS proved at `29f4ce1`, and there is no native Dijkstra).

In your root `MODULE.bazel` (so only `rattle_graph` is fetched from `https://rattle.onle.gs`):

```starlark
bazel_dep(name = "rattle")
bazel_dep(name = "rattle_graph", version = "0.0.0-20261222")

single_version_override(
    module_name = "rattle_graph",
    registry = "https://rattle.onle.gs",
)
```

Depend on `@rattle_graph//:csr` in a `rattle_library` target (`deps = ["@rattle_graph//:csr"]`) and import `use csr::row_degree;` in Rattle source.

Build with Bazel 9.3.1 (x86-64 Linux with AVX2) against a bootstrapped checkout of `anthropics/rattle` pinned at [`3237c14`](https://github.com/anthropics/rattle/commit/3237c1496bb7566637d2bacf51c67d8c984d4e56), passing `--define=checked=off` so Bazel checks the logic and library proofs:

```sh
bazel build \
  --override_module=rattle=/path/to/bootstrapped-upstream/rattle \
  --define=checked=off \
  @rattle_graph//:csr
```

This flow is verified by the standalone consumer at [`ci/consumer`](https://github.com/0xR3da/rattle-graph/tree/36d8cfb/ci/consumer) ([passing CI run](https://github.com/0xR3da/rattle-graph/actions/runs/51853531629)), which proves `@rattle_graph//:csr` and a downstream `#[total]` caller of `csr::row_degree` and passes its consumer tests. That check covers this mirror version, Rattle `3237c14`, and x86-64 Linux; building locally trusts your bootstrapped compiler and the mirror registry.

## Why Contracts Come First

Even standard shortest-path postconditions hide soundness bugs. If a specification checks only `dist[source] == 0`, the triangle inequality across edges, and local predecessor tightness (`dist[v] == dist[pred[v]] + w`), an unreachable zero-weight cycle `2 <-> 3` can be assigned bogus finite distances (`dist[2] = dist[3] = 5`, `pred[2] = 3`, `pred[3] = 2`) and still pass every check. See [Case 3 in examples/edge-cases.md](examples/edge-cases.md#case-3-reachable-and-unreachable-zero-weight-cycles).

Adding a strict hop-depth witness (`hops[v] == hops[pred[v]] + 1`, with `hops[source] == 0`) forces `pred` to form a well-founded tree rooted at `source`. Together with the triangle inequality and checked overflow handling, this certifies exact optimality and unreachability. Full contract proposals live in [docs/contracts.md](docs/contracts.md).

## Illustrative Call (Non-Runnable Pseudocode)

```text
// Illustrative pseudocode only (not valid or runnable Rattle syntax).
// Graph: 5 vertices, edges (0,1,4), (0,2,1), (1,3,1), (2,1,2), (2,3,5), (3,4,3)
let g = CsrGraph {
    vertex_count: 5,
    offsets: [0, 2, 3, 5, 6, 6],
    targets: [1, 2, 3, 1, 3, 4],
    weights: [4, 1, 1, 2, 5, 3],
};
let expected = dijkstra_sssp(&g, 0);
```

Expected result under the contract (reproduced by the Python reference model, not by any Rattle code): `dist = [Some(0), Some(3), Some(1), Some(4), Some(7)]`, `pred = [None, Some(2), Some(0), Some(1), Some(3)]`, and `hops = [Some(0), Some(2), Some(1), Some(3), Some(4)]`. The route `0 -> 2 -> 1 -> 3` costs `4`, compared with `6` for `0 -> 2 -> 3`.

## Python Reference Model

`reference/` holds an executable version of the `dijkstra_sssp` contract, meant as a test oracle for a future native Rattle implementation. It uses only the standard library and has been tested on CPython 3.11.15 and 3.14.10. Graph and result arrays must be plain `list` or `tuple` values, not subclasses. From the repository root:

```sh
python3 -m examples.dijkstra_reference       # README graph, a forged result, an overflow
python3 -m unittest discover -s tests -t .   # full test suite, about 20-35 seconds
```

- [`reference/dijkstra.py`](reference/dijkstra.py) validates the CSR graph, runs Dijkstra, and returns `dist`, `pred`, and `hops`, or `DistanceOverflow`.
- [`reference/checker.py`](reference/checker.py) judges any outcome against the contract without calling the model. `find_violations` returns an empty list when it accepts.

Passing tests are evidence about the graphs tested, not a proof. See [what the checker does and does not establish](docs/contracts.md#executable-reference-python).

## Planned Features and Roadmap

- **Phase 0 (done):** Compressed sparse row (CSR) invariants, `dijkstra_sssp` and `topological_sort` contracts, edge-case catalog, Python reference model and checker for `dijkstra_sssp`, and proved native `degree` and `row_degree`.
- **Phase 1 (in progress):** Proved native unweighted CSR (`Csr`, `build_csr`, `csr_row_degree`, `csr_row_targets`) and level-synchronous BFS (`bfs_into`, `bfs_bounded`, B1-B4 proofs) are checked at `29f4ce1`; remaining: `is_simple` and `is_symmetric` profiles, DFS, topological sort with cycle witnesses.
- **Phase 2:** Weighted CSR and native Dijkstra, Bellman-Ford with negative-cycle witnesses, connected components, Tarjan/Kosaraju SCC.
- **Phase 3:** Minimum spanning trees (Kruskal, Prim) and sparse CSR interoperability with [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

## Review, Benchmarks, and CI

- **Source checkout:** Clone to review the specs, run the Python reference model, or check the native proofs: `git clone https://github.com/0xR3da/rattle-graph.git`. To depend on the older `acd577c` mirror of `@rattle_graph//:csr` (`degree` and `row_degree` only) via Bazel, see [Installation](#installation).
- **Benchmarks:** A stdlib Python reference baseline lives in [benchmarks/](benchmarks/README.md) (`python3 -m benchmarks.reference --size 256 --repeat 5`) for the existing `dijkstra_sssp` model and checker; native Rattle suites will track CSR build cost, runtime overhead, and proof-checking time on synthetic and road-like graphs once native benchmarks are added.
- **Testing and CI:** A [GitHub Actions workflow](.github/workflows/test.yml) runs the Python tests, which cover the `dijkstra_sssp` cases in [examples/edge-cases.md](examples/edge-cases.md), compare the models with brute force on small graph families, and run static guards and an independent Python oracle for the unweighted CSR and BFS specification. That workflow doesn't build native code, which was checked at `29f4ce1` in [a separate CI job](https://github.com/0xR3da/rattle-graph/actions/runs/51862851260/job/160341635279).

## Contributing and License

Contract reviews and counterexamples are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE) (2026 0xR3da).
