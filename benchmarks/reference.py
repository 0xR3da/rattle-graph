"""Reproducible baseline benchmark for the Python reference model and checker.

From the repository root:
    python3 -m benchmarks.reference --size 256 --repeat 5
"""

import argparse
import json
import platform
import statistics
import time

from reference.checker import find_violations
from reference.contracts import CsrGraph, SsspResult, validate_csr, validate_source
from reference.dijkstra import dijkstra_sssp

# Directed sparse edges from u to u + stride: chain, suboptimal chord, fast shortcut.
EDGES = ((1, 10), (2, 25), (4, 15))
SOURCE = 0


class BenchmarkValidationError(ValueError):
    """A benchmark sample failed expected-distance or certificate validation."""


def _positive_int(name, value):
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def build_workload(size):
    """Build the deterministic chain+shortcuts CSR graph and exact shortest distances.

    Any path 0 -> v uses c1*(+1,10), c2*(+2,25), c4*(+4,15) with c1 + 2*c2 + 4*c4 = v,
    having weight 10*v + 5*c2 - 25*c4, uniquely minimized at c2=0, c4=v//4, c1=v%4.
    """
    n = _positive_int("size", size)
    offsets, targets, weights = [0], [], []
    for u in range(n):
        for stride, weight in EDGES:
            if u + stride < n:
                targets.append(u + stride)
                weights.append(weight)
        offsets.append(len(targets))
    graph = CsrGraph(n, tuple(offsets), tuple(targets), tuple(weights))
    validate_csr(graph)
    validate_source(graph, SOURCE)
    expected = tuple(15 * (v // 4) + 10 * (v % 4) for v in range(n))
    return graph, expected


def _validate(expected, outcome, violations):
    if not isinstance(outcome, SsspResult):
        raise BenchmarkValidationError(f"expected SsspResult, got {type(outcome).__name__}")
    if outcome.dist != expected:
        raise BenchmarkValidationError("model distances do not match expected distances")
    if violations:
        rules = ", ".join(sorted({v.rule for v in violations}))
        raise BenchmarkValidationError(f"certificate check failed ({rules})")


def run_benchmark(
    size=256,
    repeat=5,
    warmup=1,
    *,
    model_fn=dijkstra_sssp,
    checker_fn=find_violations,
    clock_ns=time.perf_counter_ns,
):
    """Benchmark model and checker separately, excluding graph generation and warmups."""
    size = _positive_int("size", size)
    repeat = _positive_int("repeat", repeat)
    warmup = _positive_int("warmup", warmup)
    graph, expected = build_workload(size)

    def step():
        t0 = clock_ns()
        outcome = model_fn(graph, SOURCE)
        t1 = clock_ns()
        t2 = clock_ns()
        violations = checker_fn(graph, SOURCE, outcome)
        t3 = clock_ns()
        _validate(expected, outcome, violations)
        return t1 - t0, t3 - t2

    for _ in range(warmup):
        step()

    model_ns, checker_ns = [], []
    for _ in range(repeat):
        m_ns, c_ns = step()
        model_ns.append(m_ns)
        checker_ns.append(c_ns)

    max_out = max(graph.offsets[u + 1] - graph.offsets[u] for u in range(size))
    return {
        "benchmark": "python-reference-dijkstra-sssp",
        "environment": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "workload": {
            "name": "chain_shortcuts",
            "size": size,
            "edge_count": len(graph.targets),
            "directed": True,
            "source": SOURCE,
            "edge_rules": [{"stride": s, "weight": w} for s, w in EDGES],
            "max_out_degree": max_out,
            "max_expected_distance": max(expected),
        },
        "parameters": {
            "repeat": repeat,
            "warmup": warmup,
            "clock": "time.perf_counter_ns",
            "generation_excluded": True,
        },
        "validation": {
            "expected_answer_checked": True,
            "certificate_checked": True,
            "samples_accepted": len(model_ns),
        },
        "timings": {
            "model": {"samples_ns": model_ns, "median_ns": statistics.median(model_ns)},
            "checker": {"samples_ns": checker_ns, "median_ns": statistics.median(checker_ns)},
        },
    }


def _cli_positive_int(raw):
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if value < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m benchmarks.reference")
    parser.add_argument("--size", type=_cli_positive_int, default=256)
    parser.add_argument("--repeat", type=_cli_positive_int, default=5)
    parser.add_argument("--warmup", type=_cli_positive_int, default=1)
    args = parser.parse_args(argv)
    print(json.dumps(run_benchmark(args.size, args.repeat, args.warmup), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
