![rattle-graph](assets/social-preview.png)

# rattle-graph

A project to build formally verified graph algorithms and data structures in [Rattle](https://github.com/anthropics/rattle). The first native piece is proved: the out-degree of one row of a compressed sparse row (CSR) graph.

```rust
// From native/src/tests.rt. The offsets of a graph with 5 vertices and 6 edges:
assert!(matches!(row_degree(&[0, 2, 3, 5, 6, 6], 6, 0), Some(2)));
assert!(matches!(row_degree(&[0, 2, 3, 5, 6, 6], 6, 4), Some(0)));
assert!(matches!(row_degree(&[0, 2, 3, 5, 6, 6], 6, 5), None)); // There is no vertex 5.

// Invalid offsets, where row 0 ends past the only edge:
assert!(matches!(row_degree(&[0, 2, 1], 1, 0), None));
```

[A CI run](https://github.com/0xR3da/rattle-graph/actions/runs/51067910551/job/157680686089) of `native/check.sh` with `--jobs=2` at [`5c9cf6d`](https://github.com/0xR3da/rattle-graph/commit/5c9cf6dd46e424ce1208070fc33bdfd16db56acf) checked the proofs, built `//:csr`, and passed `//:csr_test`, which has these assertions.

**Status:** Early stage, with no upstream release yet (an unofficial Bazel mirror is listed under [Installation](#installation)). Only `degree` and `row_degree` are proved. There is no native shortest-path or BFS code. `dijkstra_sssp` exists only as a [Python reference model and checker](#python-reference-model), which is tested but not verified. `rattle-graph` is an independent project by [0xR3da](https://github.com/0xR3da), not affiliated with or endorsed by Anthropic, developed alongside sibling project [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

## What Is Proved

The contracts are in [native/src/lib.rt](native/src/lib.rt), and they cover every input, not only the tested ones:

- **`degree(start, end)`** requires `start <= end` and ensures `start + result == end`.
- **`row_degree(offsets, edges, u)`** has no precondition.
  - `Some(d)` means that `offsets[u]` and `offsets[u + 1]` exist, the second is the first plus `d`, and it is at most `edges`.
  - `None` means that `u` has no such row: an offset is missing, the two decrease, or the row ends past `edges`.
- Both are `#[total]`: they terminate, and they never panic, read out of bounds, or overflow.

What this doesn't show:

- **That a graph is valid.** `row_degree` reads two offsets and never sees the targets. `row_degree(&[1, 1], 1, 0)` is `Some(0)`, although a valid graph's offsets start at 0.
- **That any program using the crate is verified.** `//:csr` is a library, and Rattle's [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md) says to rely on a library's contracts only from a verified program, since some checks need the whole program.
- **That the tools are correct.** The proofs are about the compiler's intermediate representation. They rely on AnTT (the proof checker), Rattle's front end and definitions, and the `rattle` executable, which is not itself verified.

To check it yourself, bootstrap the pinned Rattle commit, which takes hours, and then run:

```sh
native/check.sh PATH_TO_UPSTREAM_ROOT --jobs=2
```

This trusts the compiler that you built. [docs/native-milestone.md](docs/native-milestone.md) has the requirements, the CI record, and the plan for BFS.

## Installation

There is no official upstream release yet. An unofficial Bazel package is published on the [Rattle on Legs](https://rattle.onle.gs) registry by @papaonlegs: it mirrors `native/` at [`acd577c`](https://github.com/0xR3da/rattle-graph/commit/acd577cc65485dd3e147bf0ba997b043053de6f6) with a license and version overlay, exposing `@rattle_graph//:csr` (`degree` and `row_degree` only; no native graph validator, BFS, or Dijkstra).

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
python3 -m unittest discover -s tests -t .   # full test suite, about 20 seconds
```

- [`reference/dijkstra.py`](reference/dijkstra.py) validates the CSR graph, runs Dijkstra, and returns `dist`, `pred`, and `hops`, or `DistanceOverflow`.
- [`reference/checker.py`](reference/checker.py) judges any outcome against the contract without calling the model. `find_violations` returns an empty list when it accepts.

Passing tests are evidence about the graphs tested, not a proof. See [what the checker does and does not establish](docs/contracts.md#executable-reference-python).

## Planned Features and Roadmap

- **Phase 0 (current):** Compressed sparse row (CSR) invariants, `dijkstra_sssp` and `topological_sort` contracts, edge-case catalog, Python reference model and checker for `dijkstra_sssp`, and the proved native `degree` and `row_degree`.
- **Phase 1:** Verified CSR builder (`is_simple` and `is_symmetric` profiles), BFS, DFS, topological sort with cycle witnesses.
- **Phase 2:** Dijkstra, Bellman-Ford with negative-cycle witnesses, connected components, Tarjan/Kosaraju SCC.
- **Phase 3:** Minimum spanning trees (Kruskal, Prim) and sparse CSR interoperability with [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

## Review, Benchmarks, and CI

- **Source checkout:** Clone to review the specs, run the Python reference model, or check the native proofs: `git clone https://github.com/0xR3da/rattle-graph.git`. To depend on `@rattle_graph//:csr` via Bazel, see [Installation](#installation).
- **Benchmarks:** A stdlib Python reference baseline lives in [benchmarks/](benchmarks/README.md) (`python3 -m benchmarks.reference --size 256 --repeat 5`) for the existing `dijkstra_sssp` model and checker; native Rattle suites will track CSR build cost, runtime overhead, and proof-checking time on synthetic and road-like graphs once Phase 1 opens.
- **Testing and CI:** A [GitHub Actions workflow](.github/workflows/test.yml) runs the Python tests, which cover the `dijkstra_sssp` cases in [examples/edge-cases.md](examples/edge-cases.md) and compare the model with brute force on every graph in several tiny families. That workflow doesn't build native code, which was checked in [a separate CI job](https://github.com/0xR3da/rattle-graph/actions/runs/51067910551/job/157680686089). Differential tests of native algorithms are planned.

## Contributing and License

Contract reviews and counterexamples are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE) (2026 0xR3da).
