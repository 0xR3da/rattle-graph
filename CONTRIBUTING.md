# Contributing to rattle-graph

Thank you for your interest in `rattle-graph`. This repository is an independent project by `0xR3da` (not affiliated with Anthropic) and is currently in its **early design and specification stage**.

## What Contributions Are Helpful Right Now

Until the core contracts stabilize and upstream [Rattle](https://github.com/anthropics/rattle) integration begins, we are focusing strictly on documentation and mathematical rigor rather than runnable code. The highest-value contributions are:

1. **Contract reviews and counterexamples:** Find unsound postconditions, hidden assumptions (such as integer overflow or zero-weight cycles), or overly restrictive preconditions in [docs/contracts.md](docs/contracts.md).
2. **Edge-case specifications:** Propose concrete small graphs with hand-verified inputs, outputs, and proof obligations for [examples/edge-cases.md](examples/edge-cases.md).
3. **API and interoperability design:** Suggest clean representation invariants that pair well with sparse matrices in [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

Please hold off on submitting implementation code, CI workflows, or packaging files until Phase 1 opens.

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
