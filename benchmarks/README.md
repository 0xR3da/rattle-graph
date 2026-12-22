# Python Reference Model Benchmarks

Compact, reproducible baseline benchmarks for the existing Python reference model ([`reference/dijkstra.py`](../reference/dijkstra.py)) and independent contract checker ([`reference/checker.py`](../reference/checker.py)).

These numbers establish a Python reference baseline for later native Rattle comparisons. There is no Rattle code or native timing data yet.

## Running

From the repository root, using only the Python standard library:

```sh
python3 -m benchmarks.reference --size 256 --repeat 5
```

CLI options: `--size` (default `256`), `--repeat` (default `5`), and `--warmup` (default `1`) must all be positive integers (`>= 1`).

Output is a JSON object written to `stdout` with top-level keys:
- `benchmark`: target identifier (`"python-reference-dijkstra-sssp"`).
- `environment`: `python_version`, `python_implementation`, `system`, `machine` (no private hostnames or local paths).
- `workload`: `name`, `size`, `edge_count`, `directed`, `source`, `edge_rules`, `max_out_degree`, `max_expected_distance`.
- `parameters`: `repeat`, `warmup`, `clock`, `generation_excluded`.
- `validation`: `expected_answer_checked`, `certificate_checked`, `samples_accepted`.
- `timings`: `model` and `checker`, each containing raw `samples_ns` and `median_ns` (warmups excluded).

## Workload (`chain_shortcuts`)

For any `size = n >= 1` and `source = 0`, `build_workload(n)` builds a deterministic directed sparse CSR graph on vertices `0 .. n - 1` from `(stride, weight)` rules `EDGES = ((1, 10), (2, 25), (4, 15))`:

- **Chain `(u, u + 1, 10)`:** backbone across all vertices.
- **Chord `(u, u + 2, 25)`:** suboptimal bypass (`25 > 20`) initially relaxed from `u` and later strictly improved through `u + 1`, exercising decrease-key updates and stale heap entries.
- **Shortcut `(u, u + 4, 15)`:** strictly beats four chain steps (`15 < 40`) and settles vertices out of index order (for example, `dist[4] = 15 < dist[2] = 20`).

Any path `0 -> v` taking `c1`, `c2`, `c4` edges of each rule satisfies `c1 + 2*c2 + 4*c4 = v` and has weight `10*v + 5*c2 - 25*c4`, uniquely minimized at `c2 = 0`, `c4 = v // 4`, `c1 = v % 4`:

```text
dist[v] = 15 * (v // 4) + 10 * (v % 4)
```

For `size = 256`, `edge_count = 761`, `max_out_degree = 3`, and `max_expected_distance = 975`.

## Methodology

- **Generation excluded:** CSR graph construction and initial precondition validation run once before warmup and outside all timed regions.
- **Warmup excluded from reported timings:** Both `dijkstra_sssp` and `find_violations` run `warmup` validated iterations before measured samples; warmup timings are discarded.
- **Separate timings:** Model execution (`dijkstra_sssp`) and independent certificate verification (`find_violations`) are timed separately with `time.perf_counter_ns()`.
- **Pre-acceptance validation:** Every warmup and measured sample checks that the outcome is an `SsspResult` matching the closed-form expected distances and that `find_violations` returns no violations before accepting the sample.
- **No timing thresholds in tests:** [`tests/test_benchmark.py`](../tests/test_benchmark.py) verifies determinism, brute-force oracle agreement on small sizes, validation rejection, CLI bounds, JSON schema, and clock isolation via a synthetic clock—never wall-clock latency thresholds.

## Limits

- **Python interpreter baseline only:** Timings reflect pure-Python execution (`heapq`, boxed integers, tuple allocation), not native compiled code.
- **Per-call CSR validation overhead:** Both `reference.dijkstra.dijkstra_sssp` and `reference.checker.find_violations` call `validate_csr` (`O(V + E)`) on every invocation. Because this benchmark measures the existing functions unmodified, that check is included in both timings; future native Rattle comparisons should account for whether CSR invariants are checked per call or enforced at construction.
- **Single synthetic topology:** `chain_shortcuts` is a regular, acyclic forward sparse graph with small positive weights. It does not cover road networks, scale-free graphs, zero-weight cycles, or the `DistanceOverflow` checker path (Bellman-Ford rounds).
- **Measurement noise:** Single-process timings remain subject to OS scheduling, CPU frequency scaling, and Python garbage collection. Compare medians across matched hardware, Python version, and workload parameters.
