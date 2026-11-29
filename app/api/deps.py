"""Shared FastAPI dependencies for catalogs and database sessions."""

from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.core.catalogs import CatalogBundle, load_catalogs
from app.core.frameworks import FrameworkBundle, load_framework_maps
from app.db import get_session

__all__ = ["get_catalog_bundle", "get_framework_bundle", "get_session"]


@lru_cache(maxsize=1)
def _catalogs(data_dir: Path) -> CatalogBundle:
    return load_catalogs(data_dir)


@lru_cache(maxsize=1)
def _frameworks(data_dir: Path) -> FrameworkBundle:
    return load_framework_maps(data_dir)


def get_catalog_bundle() -> CatalogBundle:
    """Return the process-wide validated catalog bundle."""
    return _catalogs(settings.data_dir)


def get_framework_bundle() -> FrameworkBundle:
    """Return the process-wide validated framework-map bundle."""
    return _frameworks(settings.data_dir)
