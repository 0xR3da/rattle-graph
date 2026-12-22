"""Run the README graph through the Python reference model and contract checker.

From the repository root: python3 -m examples.dijkstra_reference
"""

from reference.checker import find_violations
from reference.contracts import U64_MAX, CsrGraph, SsspResult
from reference.dijkstra import dijkstra_sssp


def show(title, graph, outcome, expect_accepted):
    violations = find_violations(graph, 0, outcome)
    print(title)
    print(f"  outcome: {outcome}")
    print(f"  checker: {'rejected' if violations else 'accepted'}")
    for violation in violations:
        print(f"    {violation.rule}: {violation.detail}")
    if expect_accepted == bool(violations):
        raise SystemExit("unexpected checker verdict")


def main():
    readme = CsrGraph(
        vertex_count=5,
        offsets=[0, 2, 3, 5, 6, 6],
        targets=[1, 2, 3, 1, 3, 4],
        weights=[4, 1, 1, 2, 5, 3],
    )
    show("README graph", readme, dijkstra_sssp(readme, 0), expect_accepted=True)

    # Vertices 2 and 3 are unreachable, but support each other around a zero cycle.
    cycles = CsrGraph(4, [0, 1, 2, 3, 4], [1, 0, 3, 2], [0, 0, 0, 0])
    forged = SsspResult(dist=(0, 0, 5, 5), pred=(None, 0, 3, 2), hops=(0, 1, 2, 3))
    show("Forged zero-weight cycle", cycles, forged, expect_accepted=False)

    # The edge back to the source improves nothing, yet its sum exceeds u64::MAX.
    heavy = CsrGraph(2, [0, 1, 2], [1, 0], [1, U64_MAX])
    show("Non-improving overflow", heavy, dijkstra_sssp(heavy, 0), expect_accepted=True)


if __name__ == "__main__":
    main()
