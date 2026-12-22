"""Contract checker for `dijkstra_sssp` outcomes.

It never calls or imports the Dijkstra model. It shares only the data types and
precondition checks in `contracts.py`.

- An `SsspResult` is judged from the returned arrays alone, using local rules.
- A `DistanceOverflow` carries no witness, so there is nothing to check locally.
  The checker recomputes exact distances with Bellman-Ford rounds instead.
"""

from dataclasses import dataclass

from .contracts import (
    U64_MAX,
    DistanceOverflow,
    SsspResult,
    is_array,
    is_uint,
    validate_csr,
    validate_source,
)


@dataclass(frozen=True)
class Violation:
    """One broken rule.

    `rule` is one of: outcome, shape, source, reachability, triangle, overflow,
    predecessor, hops.
    """

    rule: str
    detail: str


def find_violations(graph, source, outcome):
    """Return every violation found. An empty list means the outcome is accepted.

    Raises `PreconditionError` if the graph or source is invalid, because the
    contract says nothing about outcomes in that case.
    """
    validate_csr(graph)
    validate_source(graph, source)
    if isinstance(outcome, DistanceOverflow):
        return _check_overflow(graph, source)
    if isinstance(outcome, SsspResult):
        # The other rules index into the arrays, so they need a sound shape first.
        return _check_shape(graph, outcome) or _check_result(graph, source, outcome)
    return [Violation("outcome", "expected SsspResult or DistanceOverflow")]


def _edges(graph):
    for u in range(graph.vertex_count):
        for e in range(graph.offsets[u], graph.offsets[u + 1]):
            yield u, graph.targets[e], graph.weights[e]


def _check_shape(graph, result):
    """Postcondition 1, plus the element types and ranges."""
    n = graph.vertex_count
    found = []
    for name, array, maximum in (
        ("dist", result.dist, U64_MAX),
        ("pred", result.pred, n - 1),
        ("hops", result.hops, None),
    ):
        if not is_array(array) or len(array) != n:
            found.append(Violation("shape", f"{name} must be an array of {n} entries"))
            continue
        for v, value in enumerate(array):
            if value is not None and not is_uint(value, maximum):
                found.append(Violation("shape", f"{name}[{v}] is not a valid entry"))
    return found


def _check_result(graph, source, result):
    dist, pred, hops = result.dist, result.pred, result.hops
    found = []

    # Postcondition 2: source base case.
    if (dist[source], pred[source], hops[source]) != (0, None, 0):
        found.append(Violation("source", "source must have dist 0, no pred, hops 0"))

    # Postcondition 3 and the overflow clause, over every edge.
    tight = set()
    for u, v, w in _edges(graph):
        if dist[u] is None:
            continue
        total = dist[u] + w
        if total > U64_MAX:
            found.append(Violation("overflow", f"edge ({u}, {v}, {w}) exceeds u64::MAX"))
        if dist[v] is None or dist[v] > total:
            found.append(Violation("triangle", f"edge ({u}, {v}, {w}) can be relaxed"))
        if dist[v] == total:
            tight.add((u, v))

    # Postcondition 4: grounded predecessor tree.
    for v in range(graph.vertex_count):
        if v == source:
            continue
        absent = [entry[v] is None for entry in (dist, pred, hops)]
        if all(absent):
            continue
        if any(absent):
            found.append(
                Violation("reachability", f"vertex {v} mixes None and finite entries")
            )
            continue
        if (pred[v], v) not in tight:
            found.append(Violation("predecessor", f"no tight edge ({pred[v]}, {v})"))
        if hops[pred[v]] is None or hops[v] != hops[pred[v]] + 1:
            found.append(Violation("hops", f"hops[{v}] must be hops[{pred[v]}] + 1"))
    return found


def _check_overflow(graph, source):
    """Accept only if a reachable vertex has an outgoing edge that overflows."""
    exact = [None] * graph.vertex_count
    exact[source] = 0
    changed = True
    while changed:  # Terminates: weights are non-negative and integers are exact.
        changed = False
        for u, v, w in _edges(graph):
            if exact[u] is not None and (exact[v] is None or exact[u] + w < exact[v]):
                exact[v] = exact[u] + w
                changed = True
    for u, _, w in _edges(graph):
        if exact[u] is not None and exact[u] <= U64_MAX < exact[u] + w:
            return []
    return [Violation("overflow", "no reachable edge exceeds u64::MAX")]
