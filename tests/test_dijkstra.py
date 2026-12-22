"""Reference model against the README example and docs/examples edge cases."""

import unittest

from reference.checker import find_violations
from reference.contracts import U64_MAX, CsrGraph, DistanceOverflow, SsspResult
from reference.dijkstra import dijkstra_sssp
from tests.support import from_edges


class ModelCase(unittest.TestCase):
    def run_checked(self, graph, source=0):
        outcome = dijkstra_sssp(graph, source)
        self.assertEqual(find_violations(graph, source, outcome), [])
        return outcome


class DocumentedExamples(ModelCase):
    def test_readme_example(self):
        graph = CsrGraph(5, [0, 2, 3, 5, 6, 6], [1, 2, 3, 1, 3, 4], [4, 1, 1, 2, 5, 3])
        self.assertEqual(
            self.run_checked(graph),
            SsspResult(
                dist=(0, 3, 1, 4, 7),
                pred=(None, 2, 0, 1, 3),
                hops=(0, 2, 1, 3, 4),
            ),
        )

    def test_case_1b_singleton(self):
        graph = CsrGraph(1, [0, 0], [], [])
        self.assertEqual(self.run_checked(graph), SsspResult((0,), (None,), (0,)))

    def test_case_2_unreachable_component(self):
        graph = CsrGraph(4, [0, 1, 1, 2, 2], [1, 3], [2, 1])
        self.assertEqual(
            self.run_checked(graph),
            SsspResult((0, 2, None, None), (None, 0, None, None), (0, 1, None, None)),
        )

    def test_case_3_zero_weight_cycles(self):
        graph = CsrGraph(4, [0, 1, 2, 3, 4], [1, 0, 3, 2], [0, 0, 0, 0])
        self.assertEqual(
            self.run_checked(graph),
            SsspResult((0, 0, None, None), (None, 0, None, None), (0, 1, None, None)),
        )

    def test_case_4_parallel_edges_and_self_loop(self):
        graph = CsrGraph(2, [0, 3, 3], [0, 1, 1], [0, 10, 3])
        self.assertEqual(self.run_checked(graph), SsspResult((0, 3), (None, 0), (0, 1)))

    def test_case_5_overflow(self):
        graph = CsrGraph(3, [0, 1, 2, 2], [1, 2], [U64_MAX - 1, 5])
        self.assertEqual(self.run_checked(graph), DistanceOverflow())

    def test_case_6_ties(self):
        graph = CsrGraph(4, [0, 2, 3, 4, 4], [1, 2, 3, 3], [2, 2, 2, 2])
        result = self.run_checked(graph)
        self.assertEqual(result.dist, (0, 2, 2, 4))
        self.assertEqual(result.hops, (0, 1, 1, 2))
        # The contract does not fix the tie-break, so neither does this test.
        self.assertIn(result.pred[3], (1, 2))


class ZeroWeights(ModelCase):
    def test_reachable_zero_cycle_off_the_source(self):
        graph = from_edges(4, [(0, 1, 2), (1, 2, 0), (2, 3, 0), (3, 1, 0)])
        self.assertEqual(
            self.run_checked(graph),
            SsspResult((0, 2, 2, 2), (None, 0, 1, 2), (0, 1, 2, 3)),
        )

    def test_equal_distance_with_different_hop_counts(self):
        # Vertex 2 costs 1 either directly or through 1; both are valid trees.
        graph = from_edges(3, [(0, 1, 1), (0, 2, 1), (1, 2, 0)])
        self.assertEqual(self.run_checked(graph).dist, (0, 1, 1))


class OverflowBoundary(ModelCase):
    def test_sum_equal_to_u64_max_is_allowed(self):
        graph = from_edges(3, [(0, 1, U64_MAX - 1), (1, 2, 1)])
        self.assertEqual(self.run_checked(graph).dist, (0, U64_MAX - 1, U64_MAX))

    def test_sum_one_above_u64_max_overflows(self):
        graph = from_edges(3, [(0, 1, U64_MAX), (1, 2, 1)])
        self.assertEqual(self.run_checked(graph), DistanceOverflow())

    def test_non_improving_edges_still_overflow(self):
        cases = {
            "edge to settled source": [(0, 1, 1), (1, 0, U64_MAX)],
            "self-loop": [(0, 1, 1), (1, 1, U64_MAX)],
            "edge to a cheaper vertex": [(0, 1, 1), (0, 2, 2), (1, 2, U64_MAX)],
            "heavier parallel edge": [(0, 1, 1), (1, 2, 1), (1, 2, U64_MAX)],
        }
        for name, edges in cases.items():
            with self.subTest(name):
                self.assertEqual(self.run_checked(from_edges(3, edges)), DistanceOverflow())

    def test_unreachable_heavy_edges_do_not_overflow(self):
        graph = from_edges(4, [(0, 1, 1), (2, 3, U64_MAX), (3, 2, U64_MAX)])
        self.assertEqual(self.run_checked(graph).dist, (0, 1, None, None))

    def test_tentative_distance_is_not_used_for_overflow(self):
        # Vertex 1 is first seen at MAX but settles at 1, so 1 + 5 is fine.
        graph = from_edges(4, [(0, 1, U64_MAX), (0, 2, 1), (2, 1, 0), (1, 3, 5)])
        self.assertEqual(self.run_checked(graph).dist, (0, 1, 1, 6))


if __name__ == "__main__":
    unittest.main()
