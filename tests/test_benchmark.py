"""Tests for the Python reference model benchmark harness."""

import json
import platform
import subprocess
import sys
import unittest
from dataclasses import replace

from benchmarks.reference import (
    BenchmarkValidationError,
    EDGES,
    SOURCE,
    build_workload,
    run_benchmark,
)
from reference.checker import find_violations
from reference.contracts import DistanceOverflow, SsspResult, validate_csr, validate_source
from reference.dijkstra import dijkstra_sssp
from tests.support import brute_force


def _csr_to_edges(graph):
    return [
        (u, graph.targets[e], graph.weights[e])
        for u in range(graph.vertex_count)
        for e in range(graph.offsets[u], graph.offsets[u + 1])
    ]


class WorkloadTests(unittest.TestCase):
    def test_rejects_non_positive_size(self):
        for bad in (0, -1, True, False, 1.5, "16"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    build_workload(bad)

    def test_deterministic_sparse_graph_and_shortcuts(self):
        graph, expected = build_workload(32)
        self.assertEqual((graph, expected), build_workload(32))
        validate_csr(graph)
        validate_source(graph, SOURCE)
        self.assertEqual(len(graph.targets), sum(max(0, 32 - s) for s, _ in EDGES))
        # Shortcut 0 -> 4 (15) beats chain 0->1->2 (20) and 0->1->2->3->4 (40).
        self.assertEqual((expected[2], expected[4]), (20, 15))

        graph256, expected256 = build_workload(256)
        outcome = dijkstra_sssp(graph256, SOURCE)
        self.assertIsInstance(outcome, SsspResult)
        self.assertEqual(outcome.dist, expected256)
        self.assertEqual(find_violations(graph256, SOURCE, outcome), [])

    def test_expected_distances_match_brute_force(self):
        for size in range(1, 10):
            with self.subTest(size=size):
                graph, expected = build_workload(size)
                exact, overflows = brute_force(size, _csr_to_edges(graph), SOURCE)
                self.assertFalse(overflows)
                self.assertEqual(expected, exact)


class HarnessTests(unittest.TestCase):
    def test_rejects_non_positive_bounds(self):
        for kwargs in (
            dict(size=0),
            dict(size=-5),
            dict(repeat=0),
            dict(repeat=-2),
            dict(warmup=0),
            dict(warmup=-1),
            dict(size=True),
            dict(repeat=False),
            dict(warmup=True),
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    run_benchmark(**kwargs)

    def test_excludes_generation_and_warmup_and_computes_medians(self):
        # Warmup: (900, 800) discarded; samples: (300, 50), (100, 90), (200, 70).
        deltas = iter([900, 800, 300, 50, 100, 90, 200, 70])
        now = [10_000]
        events = []

        def timed_model(graph, source):
            events.append("model")
            now[0] += next(deltas)
            return dijkstra_sssp(graph, source)

        def timed_checker(graph, source, outcome):
            events.append("checker")
            now[0] += next(deltas)
            return find_violations(graph, source, outcome)

        report = run_benchmark(
            size=16,
            repeat=3,
            warmup=1,
            model_fn=timed_model,
            checker_fn=timed_checker,
            clock_ns=lambda: now[0],
        )

        self.assertEqual(events, ["model", "checker"] * 4)
        self.assertTrue(report["parameters"]["generation_excluded"])
        self.assertEqual(report["validation"]["samples_accepted"], 3)
        self.assertEqual(report["timings"]["model"], {"samples_ns": [300, 100, 200], "median_ns": 200})
        self.assertEqual(report["timings"]["checker"], {"samples_ns": [50, 90, 70], "median_ns": 70})

    def test_rejects_invalid_outcomes_and_forged_certificates(self):
        def wrong_dist(graph, source):
            res = dijkstra_sssp(graph, source)
            return replace(res, dist=(*res.dist[:-1], res.dist[-1] + 1))

        def forged_hops(graph, source):
            res = dijkstra_sssp(graph, source)
            return replace(res, hops=tuple(0 for _ in res.hops))

        cases = {
            "wrong distances": wrong_dist,
            "unexpected overflow": lambda g, s: DistanceOverflow(),
            "forged hops with exact distances": forged_hops,
        }
        for name, bad_model in cases.items():
            with self.subTest(name=name):
                with self.assertRaises(BenchmarkValidationError):
                    run_benchmark(size=8, repeat=1, warmup=1, model_fn=bad_model)


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "benchmarks.reference", *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_json_schema_and_privacy(self):
        proc = self.run_cli("--size", "32", "--repeat", "3", "--warmup", "1")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)

        self.assertEqual(
            set(data),
            {"benchmark", "environment", "workload", "parameters", "validation", "timings"},
        )
        env = data["environment"]
        self.assertEqual(set(env), {"python_version", "python_implementation", "system", "machine"})
        self.assertEqual(env["python_version"], platform.python_version())

        node = platform.node()
        generic = {v.lower() for v in env.values()} | {""}
        if node and node.lower() not in generic:
            self.assertNotIn(node, proc.stdout)

        wl = data["workload"]
        self.assertEqual((wl["name"], wl["size"], wl["edge_count"], wl["source"]), ("chain_shortcuts", 32, 89, 0))
        self.assertTrue(wl["directed"])
        self.assertEqual(wl["max_out_degree"], 3)

        self.assertEqual(
            data["parameters"],
            {"repeat": 3, "warmup": 1, "clock": "time.perf_counter_ns", "generation_excluded": True},
        )
        self.assertEqual(
            data["validation"],
            {"expected_answer_checked": True, "certificate_checked": True, "samples_accepted": 3},
        )

        self.assertEqual(set(data["timings"]), {"model", "checker"})
        for key in ("model", "checker"):
            section = data["timings"][key]
            self.assertEqual(set(section), {"samples_ns", "median_ns"})
            self.assertEqual(len(section["samples_ns"]), 3)
            self.assertTrue(all(isinstance(t, int) and t >= 0 for t in section["samples_ns"]))
            self.assertGreaterEqual(section["median_ns"], 0)

    def test_cli_rejects_non_positive_args(self):
        for args in (
            ("--size", "0"),
            ("--size", "-4"),
            ("--repeat", "0"),
            ("--repeat", "-3"),
            ("--warmup", "0"),
        ):
            with self.subTest(args=args):
                self.assertNotEqual(self.run_cli(*args).returncode, 0)


if __name__ == "__main__":
    unittest.main()
