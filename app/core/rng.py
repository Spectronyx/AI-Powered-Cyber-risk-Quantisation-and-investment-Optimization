"""Deterministic random number generator factory and Common Random Numbers (CRN) utilities."""

import hashlib
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray


def get_rng(seed: int | None = None) -> np.random.Generator:
    """Create a seeded numpy Generator instance for reproducible stochastic simulations."""
    if seed is None:
        seed = 42
    return np.random.default_rng(seed)


def derive_scenario_seed(global_seed: int, scenario_instance_id: str) -> int:
    """Derive a deterministic integer seed for a scenario instance using SHA-256.

    This ensures spatial independence: adding or reordering assets does not perturb
    the random draws of other scenario instances.
    """
    key = f"{global_seed}:{scenario_instance_id}".encode()
    digest = hashlib.sha256(key).hexdigest()
    # 64-bit unsigned integer suitable for numpy BitGenerator seeding
    return int(digest[:16], 16)


def generate_uniform_vector(
    rng: np.random.Generator,
    size: int,
) -> NDArray[np.float64]:
    """Generate uniform random draws in (0, 1) for probability integral transforms (CRN)."""
    # Avoid exact 0.0 or 1.0 to prevent infinite values when inverted via PPF
    u = rng.uniform(0.0, 1.0, size=size)
    eps = np.finfo(np.float64).eps
    return np.clip(u, eps, 1.0 - eps)


def generate_uniform_matrix(
    rng: np.random.Generator,
    shape: Sequence[int],
) -> NDArray[np.float64]:
    """Generate a multidimensional array of uniform random draws in (0, 1)."""
    u = rng.uniform(0.0, 1.0, size=shape)
    eps = np.finfo(np.float64).eps
    return np.clip(u, eps, 1.0 - eps)
