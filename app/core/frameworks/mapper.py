"""Pure loader and coverage engine for public framework-control mappings.

No FastAPI, SQLModel or database imports are allowed here. A control is
``covered`` when every mapped action is selected, ``partial`` when some are, and
``gap`` when none are. Coverage deliberately reports control IDs and counts only;
it never emits a monetary point estimate.
"""

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.catalogs import compute_input_hash
from app.schemas.framework import (
    FrameworkControl,
    FrameworkControlCoverage,
    FrameworkControlStatus,
    FrameworkCoverage,
    FrameworkMap,
)

FRAMEWORK_SUBDIR = "frameworks"
FRAMEWORK_GLOB = "*.json"


@dataclass(frozen=True, slots=True)
class FrameworkBundle:
    """All validated framework maps plus a deterministic raw-file digest."""

    maps: tuple[FrameworkMap, ...]
    input_hash: str

    def by_key(self) -> dict[str, FrameworkMap]:
        """Index maps by their stable filename stem."""
        return {item.key: item for item in self.maps}


def _parse_map(path: Path) -> FrameworkMap:
    """Validate one framework JSON file and attach its filename stem as the key."""
    payload: Any = json.loads(path.read_bytes().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return FrameworkMap.model_validate({**payload, "key": path.stem})


def load_framework_maps(data_dir: Path) -> FrameworkBundle:
    """Load and validate every framework mapping under ``data_dir/frameworks``."""
    directory = data_dir / FRAMEWORK_SUBDIR
    if not directory.is_dir():
        raise ValueError(f"framework directory does not exist: {directory}")
    paths = tuple(sorted(directory.glob(FRAMEWORK_GLOB)))
    if not paths:
        raise ValueError(f"no framework maps found in {directory}")
    raw_files = {path.name: path.read_bytes() for path in paths}
    maps = tuple(_parse_map(path) for path in paths)
    return FrameworkBundle(maps=maps, input_hash=compute_input_hash(raw_files))


def validate_framework_action_ids(
    bundle: FrameworkBundle,
    known_action_ids: Collection[str],
) -> None:
    """Ensure every mapped action id exists in the remediation catalog."""
    known = set(known_action_ids)
    unknown = sorted(
        {
            action_id
            for framework in bundle.maps
            for control in framework.controls
            for action_id in control.action_ids
            if action_id not in known
        }
    )
    if unknown:
        raise ValueError(f"framework maps reference unknown action ids: {unknown}")


def _control_status(
    control: FrameworkControl,
    selected: frozenset[str],
) -> tuple[FrameworkControlStatus, tuple[str, ...]]:
    """Classify one control and return the mapped actions present in the portfolio."""
    chosen = tuple(action_id for action_id in control.action_ids if action_id in selected)
    if not chosen:
        return FrameworkControlStatus.GAP, chosen
    if len(chosen) == len(control.action_ids):
        return FrameworkControlStatus.COVERED, chosen
    return FrameworkControlStatus.PARTIAL, chosen


def _coverage_item(
    control: FrameworkControl,
    selected: frozenset[str],
) -> FrameworkControlCoverage:
    """Build one control-coverage record from its classification."""
    status, chosen = _control_status(control, selected)
    return FrameworkControlCoverage(
        id=control.id,
        title=control.title,
        category=control.category,
        status=status,
        required_action_ids=control.action_ids,
        selected_action_ids=chosen,
    )


def coverage_for_map(
    framework: FrameworkMap,
    selected_actions: Sequence[str] | frozenset[str],
) -> FrameworkCoverage:
    """Compute coverage for a single framework and action portfolio."""
    selected = frozenset(selected_actions)
    controls = tuple(_coverage_item(control, selected) for control in framework.controls)
    covered = sum(item.status == FrameworkControlStatus.COVERED for item in controls)
    partial = sum(item.status == FrameworkControlStatus.PARTIAL for item in controls)
    gaps = sum(item.status == FrameworkControlStatus.GAP for item in controls)
    return FrameworkCoverage(
        key=framework.key,
        framework=framework.framework,
        version=framework.version,
        source=framework.source,
        total_controls=len(controls),
        covered_controls=covered,
        partial_controls=partial,
        gap_controls=gaps,
        coverage_ratio=float(covered / len(controls)),
        controls=controls,
    )


def compute_framework_coverage(
    bundle: FrameworkBundle,
    selected_actions: Sequence[str] | frozenset[str],
    key: str | None = None,
) -> tuple[FrameworkCoverage, ...]:
    """Compute coverage for one named framework or for every loaded framework."""
    maps: Mapping[str, FrameworkMap] = bundle.by_key()
    if key is not None:
        selected_map = maps.get(key)
        if selected_map is None:
            raise ValueError(f"unknown framework key: {key}")
        return (coverage_for_map(selected_map, selected_actions),)
    return tuple(coverage_for_map(item, selected_actions) for item in bundle.maps)
