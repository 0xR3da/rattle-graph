"""Oracle and contract-checker tests for the native unweighted CSR + BFS vertical slice.

These tests check the Python executable model of `native/src/lib.rt` and
`native/specs/Lib.antt` against:
- the shared unit-weight fixtures in `tests/fixtures/unit_weight_csr.json`,
- the weighted `reference.dijkstra` and `reference.contracts` models at weight 1,
- exhaustive brute-force shortest paths on tiny directed graphs, and
- forged BFS outcomes and explicit bounded-slice limits (`MAX_BFS_VERTICES = 64`).
"""

import itertools
import unittest

from reference.contracts import CsrGraph, PreconditionError, validate_csr
from reference.dijkstra import dijkstra_sssp
from tests.native_csr import (
    MAX_BFS_VERTICES,
    bfs_bounded,
    bfs_into,
    build_csr,
    csr_row_degree,
    csr_row_targets,
    find_bfs_violations,
    load_fixtures,
)
from tests.support import brute_force, from_edges


def unit_graph(vertex_count, offsets, targets):
    return CsrGraph(vertex_count, list(offsets), list(targets), [1] * len(targets))


class UnweightedCsrOracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = load_fixtures()

    def test_accepts_valid_fixtures_and_empty_graph(self):
        empty = build_csr(0, [0], [])
        self.assertIsNotNone(empty)
        self.assertEqual(empty.vertex_count, 0)

        for case in self.fixtures["valid"]:
            with self.subTest(case["name"]):
                csr = build_csr(case["vertex_count"], case["offsets"], case["targets"])
                self.assertIsNotNone(csr)
                self.assertEqual(csr.vertex_count, case["vertex_count"])
                self.assertEqual(
                    [csr_row_degree(csr, u) for u in range(csr.vertex_count)],
                    case["degrees"],
                )
                rebuilt = []
                for u in range(csr.vertex_count):
                    row = csr_row_targets(csr, u)
                    self.assertEqual(len(row), case["degrees"][u])
                    rebuilt.extend(row)
                self.assertEqual(rebuilt, case["targets"])

    def test_rejects_invalid_fixtures_and_edge_cases(self):
        for case in self.fixtures["invalid"]:
            with self.subTest(case["name"]):
                self.assertIsNone(
                    build_csr(case["vertex_count"], case["offsets"], case["targets"])
                )

        extra_invalid = [
            ("empty offsets", 0, [], []),
            ("empty offsets with n=1", 1, [], []),
            ("too many offsets", 1, [0, 0, 0], []),
            ("last offset short of targets", 1, [0, 0], [0]),
            ("interior decrease", 3, [0, 2, 1, 2], [0, 1]),
            ("target past n", 2, [0, 1, 2], [0, 2]),
        ]
        for name, n, offsets, targets in extra_invalid:
            with self.subTest(name):
                self.assertIsNone(build_csr(n, offsets, targets))
                with self.assertRaises(PreconditionError):
                    validate_csr(unit_graph(n, offsets, targets))


class BfsOracleAndContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = load_fixtures()

    def test_matches_fixtures_dijkstra_and_contract_checker(self):
        for case in self.fixtures["valid"]:
            with self.subTest(case["name"]):
                csr = build_csr(case["vertex_count"], case["offsets"], case["targets"])
                self.assertIsNotNone(csr)
                res = bfs_into(csr, case["source"])
                self.assertEqual(list(res.dist), case["dist"])
                self.assertEqual(
                    find_bfs_violations(
                        csr.vertex_count,
                        csr.offsets,
                        csr.targets,
                        case["source"],
                        res.dist,
                        res.pred,
                        res.pred_edge,
                    ),
                    [],
                )

                bounded = bfs_bounded(csr, case["source"])
                self.assertIsNotNone(bounded)
                self.assertEqual(bounded.vertex_count, csr.vertex_count)
                self.assertEqual(len(bounded.dist), MAX_BFS_VERTICES)
                self.assertEqual(list(bounded.dist[: csr.vertex_count]), case["dist"])
                self.assertEqual(
                    find_bfs_violations(
                        csr.vertex_count,
                        csr.offsets,
                        csr.targets,
                        case["source"],
                        bounded.dist[: csr.vertex_count],
                        bounded.pred[: csr.vertex_count],
                        bounded.pred_edge[: csr.vertex_count],
                    ),
                    [],
                )

                weighted = unit_graph(csr.vertex_count, csr.offsets, csr.targets)
                dijkstra = dijkstra_sssp(weighted, case["source"])
                self.assertEqual(res.dist, dijkstra.dist)

    def test_bounded_slice_limits(self):
        self.assertEqual(MAX_BFS_VERTICES, 64)

        empty = build_csr(0, [0], [])
        self.assertIsNone(bfs_bounded(empty, 0))

        singleton = build_csr(1, [0, 0], [])
        self.assertIsNone(bfs_bounded(singleton, 1))

        # Exact upper bound: 64-vertex directed chain 0 -> 1 -> ... -> 63.
        n = MAX_BFS_VERTICES
        offsets = list(range(n)) + [n - 1]
        targets = list(range(1, n))
        chain = build_csr(n, offsets, targets)
        self.assertIsNotNone(chain)
        bounded = bfs_bounded(chain, 0)
        self.assertIsNotNone(bounded)
        self.assertEqual(list(bounded.dist), list(range(n)))
        self.assertEqual(
            find_bfs_violations(
                n, offsets, targets, 0, bounded.dist, bounded.pred, bounded.pred_edge
            ),
            [],
        )
        weighted = unit_graph(n, offsets, targets)
        self.assertEqual(bounded.dist, dijkstra_sssp(weighted, 0).dist)

        # One past the explicit limit: rejected by bfs_bounded, still handled by bfs_into.
        n_over = MAX_BFS_VERTICES + 1
        offsets_over = list(range(n_over)) + [n_over - 1]
        targets_over = list(range(1, n_over))
        over = build_csr(n_over, offsets_over, targets_over)
        self.assertIsNotNone(over)
        self.assertIsNone(bfs_bounded(over, 0))
        unbounded = bfs_into(over, 0)
        self.assertEqual(list(unbounded.dist), list(range(n_over)))
        self.assertEqual(
            find_bfs_violations(
                n_over,
                offsets_over,
                targets_over,
                0,
                unbounded.dist,
                unbounded.pred,
                unbounded.pred_edge,
            ),
            [],
        )

    def test_contract_checker_rejects_forged_bfs_results(self):
        # Graph: 4 vertices, edges 0->1, 2->3, 3->2 (unreachable cycle 2<->3).
        n, offsets, targets, source = 4, [0, 1, 1, 2, 3], [1, 3, 2], 0
        good = bfs_into(build_csr(n, offsets, targets), source)
        self.assertEqual(
            find_bfs_violations(n, offsets, targets, source, good.dist, good.pred, good.pred_edge),
            [],
        )

        forgeries = {
            "wrong source distance": (
                [1, 2, None, None],
                [None, 0, None, None],
                [None, 0, None, None],
            ),
            "unrelaxed edge": (
                [0, None, None, None],
                [None, None, None, None],
                [None, None, None, None],
            ),
            "overestimated distance": (
                [0, 2, None, None],
                [None, 0, None, None],
                [None, 0, None, None],
            ),
            "forged unreachable cycle": (
                [0, 1, 2, 3],
                [None, 0, 3, 2],
                [None, 0, 2, 1],
            ),
            "wrong pred_edge index": (
                [0, 1, None, None],
                [None, 0, None, None],
                [None, 1, None, None],
            ),
            "missing pred witness": (
                [0, 1, None, None],
                [None, None, None, None],
                [None, 0, None, None],
            ),
            "distance not bounded by n": (
                [0, 4, None, None],
                [None, 0, None, None],
                [None, 0, None, None],
            ),
        }
        for name, (dist, pred, pred_edge) in forgeries.items():
            with self.subTest(name):
                self.assertTrue(
                    find_bfs_violations(n, offsets, targets, source, dist, pred, pred_edge)
                )

    def test_exhaustive_three_vertex_graphs_match_brute_force(self):
        # All 2^9 = 512 simple directed graphs on 3 vertices (including self-loops).
        n = 3
        all_edges = [(u, v) for u in range(n) for v in range(n)]
        for bits in itertools.product((0, 1), repeat=len(all_edges)):
            edges = [(u, v, 1) for (u, v), present in zip(all_edges, bits) if present]
            weighted = from_edges(n, edges)
            csr = build_csr(n, weighted.offsets, weighted.targets)
            self.assertIsNotNone(csr)
            for source in range(n):
                exact, _ = brute_force(n, edges, source)
                res = bfs_into(csr, source)
                self.assertEqual(res.dist, exact)
                self.assertEqual(
                    find_bfs_violations(
                        n,
                        csr.offsets,
                        csr.targets,
                        source,
                        res.dist,
                        res.pred,
                        res.pred_edge,
                    ),
                    [],
                )


if __name__ == "__main__":
    unittest.main()
