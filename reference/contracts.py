"""Data types and preconditions from docs/contracts.md, sections 1 and 2."""

from dataclasses import dataclass
from typing import Optional, Sequence

U64_MAX = 2**64 - 1


class PreconditionError(ValueError):
    """The caller broke a precondition. This is not a `GraphError` outcome."""


@dataclass(frozen=True)
class CsrGraph:
    """A weighted CSR graph. Construction does not validate; see `validate_csr`."""

    vertex_count: int
    offsets: Sequence[int]
    targets: Sequence[int]
    weights: Sequence[int]


@dataclass(frozen=True)
class SsspResult:
    """The `Ok(r)` outcome. `None` entries mean unreachable (or no predecessor)."""

    dist: Sequence[Optional[int]]
    pred: Sequence[Optional[int]]
    hops: Sequence[Optional[int]]


@dataclass(frozen=True)
class DistanceOverflow:
    """The `Err(GraphError::DistanceOverflow)` outcome. It carries no witness."""


def is_uint(value, maximum=None):
    """True for a non-negative `int`, at most `maximum` if given. Rejects `bool`."""
    return type(value) is int and value >= 0 and (maximum is None or value <= maximum)


def is_array(value):
    """True for a plain `list` or `tuple`.

    Subclasses are rejected: one can iterate as valid integers but index as
    something else, so checking its elements would prove nothing about later reads.
    """
    return type(value) in (list, tuple)


def validate_csr(graph):
    """Raise `PreconditionError` unless `graph` is a valid u64-weighted CSR graph."""

    def require(condition, message):
        if not condition:
            raise PreconditionError(message)

    require(isinstance(graph, CsrGraph), "graph must be a CsrGraph")
    n, offsets = graph.vertex_count, graph.offsets
    targets, weights = graph.targets, graph.weights

    require(is_uint(n), "vertex_count must be a non-negative integer")
    for name, array in (("offsets", offsets), ("targets", targets), ("weights", weights)):
        require(is_array(array), f"{name} must be a plain list or tuple")
    for name, array in (("offsets", offsets), ("targets", targets)):
        for i, value in enumerate(array):
            require(is_uint(value), f"{name}[{i}] must be a non-negative integer")
    for e, weight in enumerate(weights):
        require(is_uint(weight, U64_MAX), f"weights[{e}] must be a u64 integer")

    require(len(offsets) == n + 1, "offsets must have vertex_count + 1 entries")
    require(offsets[0] == 0, "offsets[0] must be 0")
    require(offsets[n] == len(targets), "offsets[vertex_count] must equal len(targets)")
    for u in range(n):
        require(offsets[u] <= offsets[u + 1], f"offsets must not decrease at vertex {u}")
    for e, target in enumerate(targets):
        require(target < n, f"targets[{e}] must be less than vertex_count")
    require(len(weights) == len(targets), "weights must have one entry per edge")


def validate_source(graph, source):
    """Raise `PreconditionError` unless `source < vertex_count`."""
    if not is_uint(source) or source >= graph.vertex_count:
        raise PreconditionError("source must be an integer in [0, vertex_count)")
