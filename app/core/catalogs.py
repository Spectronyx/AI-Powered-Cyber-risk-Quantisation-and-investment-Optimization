"""Pure loader for YAML priors, threat scenarios and remediation controls.

No FastAPI, SQLModel or database imports are allowed in this module.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.schemas.action import RemediationAction
from app.schemas.priors import Priors
from app.schemas.scenario import ThreatScenario

PRIORS_FILE = "priors.yaml"
SCENARIOS_FILE = "threat_scenarios.yaml"
CONTROLS_FILE = "controls_catalog.yaml"
CATALOG_FILES = (PRIORS_FILE, SCENARIOS_FILE, CONTROLS_FILE)


@dataclass(frozen=True, slots=True)
class CatalogBundle:
    """Validated, immutable view of all assumption catalogs."""

    priors: Priors
    scenarios: tuple[ThreatScenario, ...]
    actions: tuple[RemediationAction, ...]
    input_hash: str


def load_yaml(path: Path) -> dict[str, Any]:
    """Parse a YAML mapping, failing loudly on malformed or non-mapping content."""
    with path.open("r", encoding="utf-8") as handle:
        payload: Any = yaml.safe_load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: expected a YAML mapping, got {type(payload).__name__}")
    return payload


def compute_input_hash(raw_files: dict[str, bytes]) -> str:
    """Stable SHA-256 over sorted catalog filenames and their raw bytes."""
    digest = hashlib.sha256()
    for name in sorted(raw_files):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(raw_files[name])
        digest.update(b"\0")
    return digest.hexdigest()


def _require_list(payload: dict[str, Any], key: str, path: Path) -> list[Any]:
    value = payload.get(key)
    if not isinstance(value, list):
        raise ValueError(f"{path}: expected a non-empty '{key}' list")
    return value


def load_catalogs(data_dir: Path) -> CatalogBundle:
    """Load and validate every catalog from ``data_dir`` into typed domain objects."""
    raw_files = {name: (data_dir / name).read_bytes() for name in CATALOG_FILES}

    priors = Priors.model_validate(load_yaml(data_dir / PRIORS_FILE))

    scenario_payload = load_yaml(data_dir / SCENARIOS_FILE)
    scenarios = tuple(
        ThreatScenario.model_validate(item)
        for item in _require_list(scenario_payload, "scenarios", data_dir / SCENARIOS_FILE)
    )

    action_payload = load_yaml(data_dir / CONTROLS_FILE)
    actions = tuple(
        RemediationAction.model_validate(item)
        for item in _require_list(action_payload, "actions", data_dir / CONTROLS_FILE)
    )

    if not scenarios:
        raise ValueError(f"{data_dir / SCENARIOS_FILE}: no scenarios defined")
    if not actions:
        raise ValueError(f"{data_dir / CONTROLS_FILE}: no actions defined")

    return CatalogBundle(
        priors=priors,
        scenarios=scenarios,
        actions=actions,
        input_hash=compute_input_hash(raw_files),
    )
