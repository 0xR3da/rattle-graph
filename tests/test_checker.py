"""The checker must reject forged outcomes, and for the expected reason."""

import itertools
import unittest
from dataclasses import replace

from reference.checker import find_violations
from reference.contracts import U64_MAX, CsrGraph, DistanceOverflow, SsspResult
from tests.support import FloatIndexingList, FloatIndexingTuple, from_edges

README = CsrGraph(5, [0, 2, 3, 5, 6, 6], [1, 2, 3, 1, 3, 4], [4, 1, 1, 2, 5, 3])
README_OK = SsspResult((0, 3, 1, 4, 7), (None, 2, 0, 1, 3), (0, 2, 1, 3, 4))
ZERO_CYCLES = CsrGraph(4, [0, 1, 2, 3, 4], [1, 0, 3, 2], [0, 0, 0, 0])


class CheckerCase(unittest.TestCase):
    def rules(self, graph, outcome, source=0):
        return {violation.rule for violation in find_violations(graph, source, outcome)}


class AcceptsValidWitnesses(CheckerCase):
    def test_hand_written_readme_result(self):
        self.assertEqual(self.rules(README, README_OK), set())

    def test_plain_lists_and_tuples(self):
        for kind in (list, tuple):
            with self.subTest(kind=kind.__name__):
                outcome = SsspResult(
                    kind(README_OK.dist), kind(README_OK.pred), kind(README_OK.hops)
                )
                self.assertEqual(self.rules(README, outcome), set())

    def test_both_tie_breaks(self):
        graph = CsrGraph(4, [0, 2, 3, 4, 4], [1, 2, 3, 3], [2, 2, 2, 2])
        for parent in (1, 2):
            with self.subTest(parent=parent):
                outcome = SsspResult((0, 2, 2, 4), (None, 0, 0, parent), (0, 1, 1, 2))
                self.assertEqual(self.rules(graph, outcome), set())

    def test_hops_need_not_be_minimal(self):
        graph = from_edges(3, [(0, 1, 1), (0, 2, 1), (1, 2, 0)])
        direct = SsspResult((0, 1, 1), (None, 0, 0), (0, 1, 1))
        through_1 = SsspResult((0, 1, 1), (None, 0, 1), (0, 1, 2))
        self.assertEqual(self.rules(graph, direct), set())
        self.assertEqual(self.rules(graph, through_1), set())


class RejectsForgedZeroCycle(CheckerCase):
    def forged(self, hops_2, hops_3):
        return SsspResult((0, 0, 5, 5), (None, 0, 3, 2), (0, 1, hops_2, hops_3))

    def test_only_the_hop_rule_catches_it(self):
        # This is the README soundness argument: every other rule is satisfied.
        self.assertEqual(self.rules(ZERO_CYCLES, self.forged(2, 3)), {"hops"})

    def test_no_small_hop_assignment_rescues_it(self):
        for hops_2, hops_3 in itertools.product(range(8), repeat=2):
            with self.subTest(hops_2=hops_2, hops_3=hops_3):
                self.assertIn("hops", self.rules(ZERO_CYCLES, self.forged(hops_2, hops_3)))

    def test_reachable_zero_cycle_detached_from_source(self):
        # 1 and 2 are reachable at 2, but the forged tree lets them support each other.
        graph = from_edges(3, [(0, 1, 2), (1, 2, 0), (2, 1, 0)])
        forged = SsspResult((0, 1, 1), (None, 2, 1), (0, 2, 1))
        self.assertEqual(self.rules(graph, forged), {"hops"})


class RejectsForgedFields(CheckerCase):
    def test_single_field_forgeries(self):
        cases = {
            "source distance": (dict(dist=(1, 3, 1, 4, 7)), "source"),
            "source predecessor": (dict(pred=(1, 2, 0, 1, 3)), "source"),
            "source hops": (dict(hops=(1, 2, 1, 3, 4)), "source"),
            "distance too large": (dict(dist=(0, 4, 1, 4, 7)), "triangle"),
            "distance too small": (dict(dist=(0, 3, 1, 4, 6)), "predecessor"),
            "false unreachable": (
                dict(
                    dist=(0, 3, 1, 4, None),
                    pred=(None, 2, 0, 1, None),
                    hops=(0, 2, 1, 3, None),
                ),
                "triangle",
            ),
            "predecessor without an edge": (dict(pred=(None, 2, 0, 0, 3)), "predecessor"),
            "predecessor edge not tight": (dict(pred=(None, 0, 0, 1, 3)), "predecessor"),
            "hop off by one": (dict(hops=(0, 2, 1, 3, 5)), "hops"),
            "finite without predecessor": (dict(pred=(None, 2, 0, 1, None)), "reachability"),
            "finite without hops": (dict(hops=(0, 2, 1, 3, None)), "reachability"),
        }
        for name, (change, rule) in cases.items():
            with self.subTest(name):
                self.assertIn(rule, self.rules(README, replace(README_OK, **change)))

    def test_unreachable_vertex_with_leftover_witnesses(self):
        graph = from_edges(2, [])
        for pred, hops in [((None, 0), (0, None)), ((None, None), (0, 1))]:
            with self.subTest(pred=pred, hops=hops):
                outcome = SsspResult((0, None), pred, hops)
                self.assertEqual(self.rules(graph, outcome), {"reachability"})

    def test_parallel_edge_must_be_the_tight_one(self):
        graph = CsrGraph(2, [0, 3, 3], [0, 1, 1], [0, 10, 3])
        self.assertEqual(self.rules(graph, SsspResult((0, 3), (None, 0), (0, 1))), set())
        self.assertEqual(
            self.rules(graph, SsspResult((0, 10), (None, 0), (0, 1))), {"triangle"}
        )

    def test_shapes_and_types(self):
        cases = {
            "dist short": dict(dist=(0, 3, 1, 4)),
            "pred long": dict(pred=(None, 2, 0, 1, 3, 3)),
            "hops not an array": dict(hops=None),
            "dist bool": dict(dist=(False, 3, 1, 4, 7)),
            "dist float": dict(dist=(0, 3.0, 1, 4, 7)),
            "dist negative": dict(dist=(0, -3, 1, 4, 7)),
            "dist above u64": dict(dist=(0, 3, 1, 4, U64_MAX + 1)),
            "pred out of range": dict(pred=(None, 5, 0, 1, 3)),
            "pred negative": dict(pred=(None, -3, 0, 1, 3)),
            "hops negative": dict(hops=(0, 2, 1, 3, -1)),
            "hops bool": dict(hops=(0, 2, True, 3, 4)),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.assertEqual(self.rules(README, replace(README_OK, **change)), {"shape"})

    def test_list_and_tuple_subclasses(self):
        for kind in (FloatIndexingList, FloatIndexingTuple):
            for field in ("dist", "pred", "hops"):
                with self.subTest(kind=kind.__name__, field=field):
                    array = kind(getattr(README_OK, field))
                    outcome = replace(README_OK, **{field: array})
                    self.assertEqual(self.rules(README, outcome), {"shape"})

    def test_unknown_outcome_type(self):
        for outcome in (None, "DistanceOverflow", DistanceOverflow):
            with self.subTest(outcome=outcome):
                self.assertEqual(self.rules(README, outcome), {"outcome"})


class OverflowOutcomes(CheckerCase):
    def test_rejects_wrapped_distance(self):
        graph = from_edges(3, [(0, 1, U64_MAX - 1), (1, 2, 5)])
        wrapped = SsspResult((0, U64_MAX - 1, 3), (None, 0, 1), (0, 1, 2))
        self.assertIn("overflow", self.rules(graph, wrapped))

    def test_rejects_ok_when_only_a_non_improving_edge_overflows(self):
        # Postconditions 1-4 all hold here; only the overflow clause is broken.
        graph = from_edges(2, [(0, 1, 1), (1, 0, U64_MAX)])
        outcome = SsspResult((0, 1), (None, 0), (0, 1))
        self.assertEqual(self.rules(graph, outcome), {"overflow"})

    def test_accepts_justified_overflow(self):
        for edges in (
            [(0, 1, U64_MAX - 1), (1, 2, 5)],
            [(0, 1, 1), (1, 0, U64_MAX)],
        ):
            with self.subTest(edges=edges):
                self.assertEqual(self.rules(from_edges(3, edges), DistanceOverflow()), set())

    def test_rejects_vacuous_overflow(self):
        cases = {
            "no heavy edges": [(0, 1, 1)],
            "exactly u64::MAX": [(0, 1, U64_MAX)],
            "heavy edges unreachable": [(1, 2, U64_MAX), (2, 1, U64_MAX)],
            "heavy only on a non-shortest path": [
                (0, 1, U64_MAX),
                (0, 1, 0),
                (1, 2, 5),
            ],
        }
        for name, edges in cases.items():
            with self.subTest(name):
                self.assertEqual(
                    self.rules(from_edges(3, edges), DistanceOverflow()), {"overflow"}
                )


if __name__ == "__main__":
    unittest.main()
