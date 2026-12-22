"""Checks the hand-written unit-weight fixtures meant for a future native BFS.

There is no native code yet. These tests only show that the expected values in
`fixtures/unit_weight_csr.json` agree with the Python reference and brute force.
"""

import json
import unittest
from pathlib import Path

from reference.checker import find_violations
from reference.contracts import CsrGraph, PreconditionError, validate_csr
from reference.dijkstra import dijkstra_sssp
from tests.support import brute_force

FIXTURES = Path(__file__).parent / "fixtures" / "unit_weight_csr.json"

# CSR property number in docs/contracts.md section 1 -> message from validate_csr.
REJECTION = {
    "1": r"vertex_count \+ 1 entries",
    "2a": r"offsets\[0\] must be 0",
    "2b": r"must equal len\(targets\)",
    "3": r"must not decrease",
    "4": r"must be less than vertex_count",
}


def unit_graph(case):
    targets = case["targets"]
    return CsrGraph(case["vertex_count"], case["offsets"], targets, [1] * len(targets))


class UnitWeightFixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))

    def for_each(self, kind, check):
        for case in self.fixtures[kind]:
            with self.subTest(case["name"]):
                check(case)

    def test_fixtures_are_present_and_uniquely_named(self):
        for kind in ("valid", "invalid"):
            names = [case["name"] for case in self.fixtures[kind]]
            self.assertTrue(names)
            self.assertEqual(len(set(names)), len(names))

    def test_row_degrees(self):
        def check(case):
            validate_csr(unit_graph(case))
            offsets, degrees = case["offsets"], case["degrees"]
            self.assertEqual(len(degrees), case["vertex_count"])
            for u, degree in enumerate(degrees):
                self.assertEqual(offsets[u] + degree, offsets[u + 1])
            self.assertEqual(sum(degrees), len(case["targets"]))

        self.for_each("valid", check)

    def test_distances_match_dijkstra(self):
        def check(case):
            graph, source = unit_graph(case), case["source"]
            outcome = dijkstra_sssp(graph, source)
            self.assertEqual(find_violations(graph, source, outcome), [])
            self.assertEqual(list(outcome.dist), case["dist"])
            # With unit weights, distance and hop count are the same number.
            self.assertEqual(outcome.hops, outcome.dist)

        self.for_each("valid", check)

    def test_distances_match_brute_force(self):
        def check(case):
            offsets, targets = case["offsets"], case["targets"]
            edges = [
                (u, v, 1)
                for u in range(case["vertex_count"])
                for v in targets[offsets[u] : offsets[u + 1]]
            ]
            exact, _ = brute_force(case["vertex_count"], edges, case["source"])
            self.assertEqual(list(exact), case["dist"])

        self.for_each("valid", check)

    def test_invalid_graphs_break_the_stated_property(self):
        def check(case):
            with self.assertRaisesRegex(PreconditionError, REJECTION[case["property"]]):
                validate_csr(unit_graph(case))

        self.for_each("invalid", check)

    def test_every_csr_property_has_an_invalid_case(self):
        covered = {case["property"] for case in self.fixtures["invalid"]}
        self.assertEqual(covered, set(REJECTION))


if __name__ == "__main__":
    unittest.main()
