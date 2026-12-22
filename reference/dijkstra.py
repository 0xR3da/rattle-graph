"""Reference Dijkstra over a validated CSR graph, with hop and predecessor witnesses."""

import heapq

from .contracts import (
    U64_MAX,
    DistanceOverflow,
    SsspResult,
    validate_csr,
    validate_source,
)


def dijkstra_sssp(graph, source):
    """Return `SsspResult` or `DistanceOverflow`; raise `PreconditionError` on bad input.

    The predecessor chosen among ties is an implementation detail, not a guarantee.
    """
    validate_csr(graph)
    validate_source(graph, source)

    n = graph.vertex_count
    dist = [None] * n
    pred = [None] * n
    hops = [None] * n
    settled = [False] * n
    dist[source] = 0
    hops[source] = 0
    queue = [(0, source)]

    while queue:
        du, u = heapq.heappop(queue)
        if settled[u]:
            continue
        settled[u] = True

        for e in range(graph.offsets[u], graph.offsets[u + 1]):
            v = graph.targets[e]
            candidate = du + graph.weights[e]  # Exact: Python integers do not wrap.
            # The contract checks every outgoing edge, so this comes before asking
            # whether the edge improves anything.
            if candidate > U64_MAX:
                return DistanceOverflow()
            if dist[v] is None or candidate < dist[v]:
                dist[v] = candidate
                pred[v] = u
                hops[v] = hops[u] + 1
                heapq.heappush(queue, (candidate, v))

    return SsspResult(tuple(dist), tuple(pred), tuple(hops))
