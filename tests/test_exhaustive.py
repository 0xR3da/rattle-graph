"""Exhaustive tiny-graph checks of both the model and the checker.

"Exhaustive" means every graph in the finite families below, nothing larger.
"""

import itertools
import unittest

from reference.checker import find_violations
from reference.contracts import U64_MAX, DistanceOverflow, SsspResult
from reference.dijkstra import dijkstra_sssp
from tests.support import brute_force, from_edges


def simple_graphs(n, weights, self_loops=True):
    """Every graph with at most one edge per ordered vertex pair."""
    pairs = [(u, v) for u in range(n) for v in range(n) if self_loops or u != v]
    for choice in itertools.product((None, *weights), repeat=len(pairs)):
        yield [(u, v, w) for (u, v), w in zip(pairs, choice) if w is not None]


def multigraphs(n, weights, max_edges):
    """Every edge sequence up to `max_edges`, so parallel edges in every order."""
    kinds = list(itertools.product(range(n), range(n), weights))
    for size in range(max_edges + 1):
        yield from (list(edges) for edges in itertools.product(kinds, repeat=size))


class ModelMatchesBruteForce(unittest.TestCase):
    def compare(self, n, graphs):
        ok = overflowed = 0
        for edges in graphs:
            graph = from_edges(n, edges)
            for source in range(n):
                dist, overflows = brute_force(n, edges, source)
                outcome = dijkstra_sssp(graph, source)
                context = (n, edges, source, outcome)
                if overflows:
                    overflowed += 1
                    self.assertEqual(outcome, DistanceOverflow(), context)
                else:
                    ok += 1
                    self.assertIsInstance(outcome, SsspResult, context)
                    self.assertEqual(outcome.dist, dist, context)
                self.assertEqual(find_violations(graph, source, outcome), [], context)
        return ok, overflowed

    def test_up_to_two_vertices(self):
        weights = (0, 1, 2, U64_MAX - 1, U64_MAX)
        ok_1, over_1 = self.compare(1, simple_graphs(1, weights))
        ok_2, over_2 = self.compare(2, simple_graphs(2, weights))
        self.assertEqual((ok_1 + over_1, ok_2 + over_2), (6, 2 * 6**4))
        self.assertGreater(over_2, 0)

    def test_three_vertices_small_weights(self):
        ok, overflowed = self.compare(3, simple_graphs(3, (0, 1)))
        self.assertEqual((ok, overflowed), (3 * 3**9, 0))

    def test_three_vertices_overflow_weights(self):
        ok, overflowed = self.compare(3, simple_graphs(3, (1, U64_MAX)))
        self.assertEqual(ok + overflowed, 3 * 3**9)
        self.assertGreater(ok, 0)
        self.assertGreater(overflowed, 0)

    def test_two_vertex_multigraphs(self):
        ok, overflowed = self.compare(2, multigraphs(2, (0, 1, U64_MAX), 3))
        self.assertEqual(ok + overflowed, 2 * (1 + 12 + 12**2 + 12**3))
        self.assertGreater(overflowed, 0)


class CheckerAcceptsOnlyExactResults(unittest.TestCase):
    """Try every candidate in a small domain, including nonsense ones."""

    def assert_grounded(self, edges, source, result, context):
        """Walk `pred` to the source, without relying on any checker rule."""
        for vertex, dist in enumerate(result.dist):
            if dist is None:
                continue
            at, steps, total = vertex, 0, 0
            while at != source:
                parent = result.pred[at]
                total += min(w for u, v, w in edges if (u, v) == (parent, at))
                at, steps = parent, steps + 1
                self.assertLessEqual(steps, len(result.dist), context)
            self.assertEqual((total, steps), (dist, result.hops[vertex]), context)

    def check_all(self, n, graphs, source, candidates):
        tried = 0
        for edges in graphs:
            graph = from_edges(n, edges)
            dist, _ = brute_force(n, edges, source)
            accepted = 0
            for candidate in candidates:
                tried += 1
                if not find_violations(graph, source, candidate):
                    accepted += 1
                    context = (n, edges, source, candidate)
                    self.assertEqual(candidate.dist, dist, context)
                    self.assert_grounded(edges, source, candidate, context)
            self.assertGreater(accepted, 0, (n, edges, source))
        return tried

    def test_two_vertices_every_candidate(self):
        entries = list(itertools.product((None, 0, 1, 2), (None, 0, 1), (None, 0, 1, 2)))
        candidates = [
            SsspResult(*zip(*rows)) for rows in itertools.product(entries, repeat=2)
        ]
        for source in range(2):
            tried = self.check_all(2, multigraphs(2, (0, 1), 2), source, candidates)
            self.assertEqual(tried, (1 + 8 + 8**2) * 48**2)

    def test_three_vertices_zero_weights_every_non_source_candidate(self):
        # Three vertices are the smallest size with a zero cycle off the source.
        entries = list(itertools.product((None, 0, 1), (None, 0, 1, 2), (None, 0, 1, 2)))
        candidates = [
            SsspResult(*zip((0, None, 0), *rows))
            for rows in itertools.product(entries, repeat=2)
        ]
        graphs = simple_graphs(3, (0,), self_loops=False)
        tried = self.check_all(3, graphs, 0, candidates)
        self.assertEqual(tried, 2**6 * 48**2)


if __name__ == "__main__":
    unittest.main()
