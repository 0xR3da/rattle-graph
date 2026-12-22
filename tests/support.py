"""Test helpers: an edge-list CSR builder and a brute-force shortest-path oracle.

`brute_force` deliberately shares no algorithm with `reference.dijkstra` (a heap)
or `reference.checker` (local certificate rules, Bellman-Ford rounds). It lists
every simple path. With non-negative weights, some shortest walk is a simple path,
so the minimum over simple paths is the exact distance. Only usable on tiny graphs.
"""

from reference.contracts import U64_MAX, CsrGraph


class _FloatIndexing:
    """Iterates as the stored integers, but indexes as floats (None stays None)."""

    def __getitem__(self, index):
        value = super().__getitem__(index)
        return float(value) if type(value) is int else value


class FloatIndexingList(_FloatIndexing, list):
    pass


class FloatIndexingTuple(_FloatIndexing, tuple):
    pass


def from_edges(n, edges):
    """Build a CSR graph from `(u, v, w)` triples, keeping order within each slice."""
    offsets, targets, weights = [0], [], []
    for u in range(n):
        for a, v, w in edges:
            if a == u:
                targets.append(v)
                weights.append(w)
        offsets.append(len(targets))
    return CsrGraph(n, tuple(offsets), tuple(targets), tuple(weights))


def brute_force(n, edges, source):
    """Return `(exact_distances, overflows)` using unbounded integers.

    `exact_distances[v]` is None when `v` is unreachable. `overflows` is the
    contract's error condition: some reachable `u` with distance <= u64::MAX has
    an outgoing edge whose exact sum exceeds u64::MAX.
    """
    best = [None] * n

    def walk(u, total, visited):
        if best[u] is None or total < best[u]:
            best[u] = total
        for a, v, w in edges:
            if a == u and v not in visited:
                walk(v, total + w, visited | {v})

    walk(source, 0, {source})
    overflows = any(
        best[u] is not None and best[u] <= U64_MAX and best[u] + w > U64_MAX
        for u, _, w in edges
    )
    return tuple(best), overflows
