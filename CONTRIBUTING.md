# Contributing to rattle-graph

Thank you for your interest in `rattle-graph`. This repository is an independent project by `0xR3da` (not affiliated with Anthropic) and is at an **early stage**: most contracts are still proposals; the native crate proves unweighted CSR validation, row queries, and unweighted BFS, while weighted `dijkstra_sssp` exists only in Python.

## What Contributions Are Helpful Right Now

Until the core contracts stabilize, we are focusing on documentation and mathematical rigor. The runnable code is the Python reference model and checker for `dijkstra_sssp`, and a small [Rattle](https://github.com/anthropics/rattle) crate for unweighted CSR and BFS. The highest-value contributions are:

1. **Contract reviews and counterexamples:** Find unsound postconditions, hidden assumptions (such as integer overflow or zero-weight cycles), or overly restrictive preconditions in [docs/contracts.md](docs/contracts.md).
2. **Edge-case specifications:** Propose concrete small graphs with hand-verified inputs, outputs, and proof obligations for [examples/edge-cases.md](examples/edge-cases.md).
3. **API and interoperability design:** Suggest clean representation invariants that pair well with sparse matrices in [rattle-linalg](https://github.com/0xR3da/rattle-linalg).
4. **Reference model fixes:** Report or fix any graph where [reference/](reference/) disagrees with [docs/contracts.md](docs/contracts.md), with a test that fails first.

Phase 1 implementation is underway (see the [roadmap](README.md#planned-features-and-roadmap)). Please still hold off on unsolicited submissions of new native Rattle code, reference models for other algorithms, or packaging files: get agreement on the scope in an issue first.

## Working on the Reference Model

Run these from the repository root. They need no installed packages and have been tested on CPython 3.11.15 and 3.14.10:

```sh
python3 -m unittest discover -s tests -t .
python3 -m examples.dijkstra_reference
```

- Add the failing test before the change, and confirm it fails for the reason you expect.
- Use only the standard library.
- Keep the three implementations separate: `reference/checker.py` must not import `reference/dijkstra.py`, and the brute-force oracle in `tests/support.py` must not use either algorithm.
- Do not assert a particular `pred` among ties. The contract allows any valid shortest-path tree.
- Describe results as tested, not proven.

## Native Code and Fixtures

[docs/native-milestone.md](docs/native-milestone.md) describes the native CSR and BFS code, what is proved about it, and the CI runs that checked it. Fixture corrections and new cases are welcome now:

- Work out `degrees` and `dist` by hand; do not copy them from the model's output.
- Make each invalid graph break the one CSR property it names.
- Run `python3 -m tests.native_csr` to regenerate the native tests, and then `python3 -m unittest tests.test_unit_weight_fixtures tests.test_native_sources`.
- Never skip a proof: no `proved = False`, `unproved` module, axiom, or hole.
- Do not describe native code as compiled or verified without the exact upstream commit, command, and output. The recorded results are for `29f4ce1` and the 0.1.0 archive, so a change under `native/` needs a new passing run of `native/check.sh`.

## Design Standards

- **Soundness over convenience:** Every proposed contract should clearly distinguish between preconditions (caller obligations), postconditions (algorithm guarantees), and structural invariants (data-type guarantees).
- **Witness-backed failure modes:** Where an algorithm can reject an input (such as a cycle in topological sort or a negative cycle in Bellman-Ford), prefer returning a machine-checkable witness over a bare boolean or error code.
- **Explicit arithmetic boundaries:** State how weight sums handle overflow, whether by precondition bound or checked arithmetic.
- **Clear, direct prose:** Keep documentation concise, mathematically accurate, and consistent across files.

## Submitting Changes

1. Open an issue first for substantial contract additions or changes to core invariants.
2. Keep pull requests small and focused on one contract, edge case, or documentation section.
3. Verify all worked examples by hand (CSR index bounds, path weights, cycle indices, and invariants) before submitting.

## Licensing

By contributing to `rattle-graph`, you agree that your contributions will be licensed under the [MIT License](LICENSE).
