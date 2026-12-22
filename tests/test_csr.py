"""CSR validity, element types, and the `dijkstra_sssp` preconditions."""

import unittest
from dataclasses import replace

from reference.checker import find_violations
from reference.contracts import (
    U64_MAX,
    CsrGraph,
    DistanceOverflow,
    PreconditionError,
    validate_csr,
)
from reference.dijkstra import dijkstra_sssp
from tests.support import FloatIndexingList, FloatIndexingTuple


class ValidCsr(unittest.TestCase):
    def test_accepts_valid_graphs(self):
        cases = {
            "empty": CsrGraph(0, [0], [], []),
            "singleton": CsrGraph(1, [0, 0], [], []),
            "self-loop and parallel edges": CsrGraph(2, [0, 3, 3], [0, 1, 1], [0, 10, 3]),
            "unsorted slice": CsrGraph(3, [0, 2, 2, 2], [2, 1], [1, 1]),
            "largest weight": CsrGraph(2, [0, 1, 1], [1], [U64_MAX]),
            "tuples": CsrGraph(2, (0, 1, 1), (1,), (7,)),
        }
        for name, graph in cases.items():
            with self.subTest(name):
                validate_csr(graph)


class InvalidCsr(unittest.TestCase):
    def test_rejects_invalid_graphs(self):
        cases = {
            "not a graph": {"vertex_count": 0},
            "vertex_count negative": CsrGraph(-1, [], [], []),
            "vertex_count bool": CsrGraph(True, [0, 0], [], []),
            "vertex_count float": CsrGraph(1.0, [0, 0], [], []),
            "offsets not an array": CsrGraph(1, "00", [], []),
            "offsets empty": CsrGraph(0, [], [], []),
            "offsets too short": CsrGraph(2, [0, 0], [], []),
            "offsets too long": CsrGraph(1, [0, 0, 0], [], []),
            "offsets first not zero": CsrGraph(1, [1, 1], [0], [0]),
            "offsets last not m": CsrGraph(1, [0, 0], [0], [0]),
            "offsets past m": CsrGraph(1, [0, 2], [0], [0]),
            "offsets decreasing": CsrGraph(3, [0, 2, 1, 2], [1, 2], [0, 0]),
            "offsets negative": CsrGraph(2, [0, -1, 0], [], []),
            "offsets bool": CsrGraph(1, [False, 0], [], []),
            "target out of range": CsrGraph(1, [0, 1], [1], [0]),
            "target negative": CsrGraph(1, [0, 1], [-1], [0]),
            "target bool": CsrGraph(1, [0, 1], [False], [0]),
            "weights missing": CsrGraph(1, [0, 0], [], None),
            "weights too short": CsrGraph(1, [0, 1], [0], []),
            "weights too long": CsrGraph(1, [0, 0], [], [1]),
            "weight negative": CsrGraph(1, [0, 1], [0], [-1]),
            "weight above u64": CsrGraph(1, [0, 1], [0], [U64_MAX + 1]),
            "weight float": CsrGraph(1, [0, 1], [0], [1.0]),
            "weight bool": CsrGraph(1, [0, 1], [0], [True]),
            "weight None": CsrGraph(1, [0, 1], [0], [None]),
        }
        for name, graph in cases.items():
            with self.subTest(name):
                with self.assertRaises(PreconditionError):
                    validate_csr(graph)
                # Both entry points must refuse the graph, not only the validator.
                with self.assertRaises(PreconditionError):
                    dijkstra_sssp(graph, 0)
                with self.assertRaises(PreconditionError):
                    find_violations(graph, 0, DistanceOverflow())


class ArraySubclasses(unittest.TestCase):
    def test_rejects_list_and_tuple_subclasses(self):
        plain = CsrGraph(2, [0, 1, 1], [1], [7])
        validate_csr(plain)
        for kind in (FloatIndexingList, FloatIndexingTuple):
            for field in ("offsets", "targets", "weights"):
                graph = replace(plain, **{field: kind(getattr(plain, field))})
                for name, call in (
                    ("validate_csr", lambda: validate_csr(graph)),
                    ("dijkstra_sssp", lambda: dijkstra_sssp(graph, 0)),
                    (
                        "find_violations",
                        lambda: find_violations(graph, 0, DistanceOverflow()),
                    ),
                ):
                    with self.subTest(kind=kind.__name__, field=field, call=name):
                        with self.assertRaises(PreconditionError):
                            call()


class SourcePrecondition(unittest.TestCase):
    def test_rejects_bad_sources(self):
        empty = CsrGraph(0, [0], [], [])
        single = CsrGraph(1, [0, 0], [], [])
        for graph, source in [
            (empty, 0),
            (single, 1),
            (single, -1),
            (single, False),
            (single, 0.0),
            (single, None),
        ]:
            with self.subTest(n=graph.vertex_count, source=source):
                with self.assertRaises(PreconditionError):
                    dijkstra_sssp(graph, source)
                with self.assertRaises(PreconditionError):
                    find_violations(graph, source, DistanceOverflow())


if __name__ == "__main__":
    unittest.main()
