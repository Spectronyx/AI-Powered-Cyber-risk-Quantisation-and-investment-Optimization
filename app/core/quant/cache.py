"""Bounded, deterministic cache for expensive scenario simulations.

Pure module: no FastAPI, SQLModel or database imports. Keys are explicit strings so
invalidation is reproducible from catalog/input hashes and simulation settings.
"""

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class CacheStats:
    hits: int
    misses: int
    evictions: int
    entries: int


class ScenarioSampleCache(Generic[T]):
    """Small LRU cache keyed by a deterministic scenario-simulation key."""

    def __init__(self, max_entries: int = 64) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._store: OrderedDict[str, T] = OrderedDict()
        self._max_entries = max_entries
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def get_or_compute(self, key: str, producer: Callable[[], T]) -> T:
        """Return a cached value or compute, store and return it."""
        if key in self._store:
            self._hits += 1
            self._store.move_to_end(key)
            return self._store[key]
        self._misses += 1
        value = producer()
        self._store[key] = value
        if len(self._store) > self._max_entries:
            self._store.popitem(last=False)
            self._evictions += 1
        return value

    def stats(self) -> CacheStats:
        """Return hit/miss/eviction counters."""
        return CacheStats(
            hits=self._hits,
            misses=self._misses,
            evictions=self._evictions,
            entries=self.size,
        )

    @property
    def size(self) -> int:
        """Number of retained entries."""
        return len(self._store)

    def clear(self) -> None:
        """Drop all cached values but keep the cumulative counters."""
        self._store.clear()

    @staticmethod
    def build_key(
        input_hash: str,
        scenario_id: str,
        seed: int,
        n_trials: int,
        variant: str = "baseline",
    ) -> str:
        """Compose a collision-resistant, reproducible cache key."""
        return f"{input_hash}:{scenario_id}:{seed}:{n_trials}:{variant}"
