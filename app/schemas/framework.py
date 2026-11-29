"""Contracts for public framework-control coverage and gap reporting."""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.common import ProvenanceMixin


class FrameworkControlStatus(StrEnum):
    """Coverage state of one mapped framework control."""

    COVERED = "covered"
    PARTIAL = "partial"
    GAP = "gap"


class FrameworkControl(BaseModel):
    """One framework control and the catalog actions mapped to it."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    category: str = Field(min_length=1)
    action_ids: tuple[str, ...] = Field(min_length=1)


class FrameworkMap(BaseModel):
    """Validated contents of one ``data/frameworks/*.json`` mapping file."""

    key: str = Field(min_length=1)
    framework: str = Field(min_length=1)
    version: str = Field(min_length=1)
    source: str = Field(min_length=1)
    controls: tuple[FrameworkControl, ...] = Field(min_length=1)


class FrameworkControlCoverage(BaseModel):
    """Coverage state of a single control for a supplied action portfolio."""

    id: str
    title: str
    category: str
    status: FrameworkControlStatus
    required_action_ids: tuple[str, ...]
    selected_action_ids: tuple[str, ...]


class FrameworkCoverage(BaseModel):
    """Coverage roll-up for one framework; no monetary values are emitted here."""

    key: str
    framework: str
    version: str
    source: str
    total_controls: int = Field(ge=1)
    covered_controls: int = Field(ge=0)
    partial_controls: int = Field(ge=0)
    gap_controls: int = Field(ge=0)
    coverage_ratio: float = Field(ge=0.0, le=1.0)
    controls: tuple[FrameworkControlCoverage, ...]


class FrameworkCatalogResponse(ProvenanceMixin):
    """All framework maps available to the coverage engine."""

    frameworks: tuple[FrameworkMap, ...]
    input_hash: str = Field(min_length=1)


class FrameworkCoverageResponse(ProvenanceMixin):
    """Distribution-free coverage results for one or all frameworks."""

    selected_actions: tuple[str, ...]
    coverage: tuple[FrameworkCoverage, ...]
