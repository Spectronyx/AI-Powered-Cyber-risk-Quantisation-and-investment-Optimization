"""Tests for Sprint 3 Track C: typed catalog loading and framework mappings."""

import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.core.catalogs import compute_input_hash, load_catalogs
from app.schemas.common import DistributionSummary, Effectiveness, PERTBounds

DATA_DIR = Path("data")
FRAMEWORKS_DIR = DATA_DIR / "frameworks"


def test_catalogs_load_all_entities() -> None:
    bundle = load_catalogs(DATA_DIR)
    assert len(bundle.scenarios) == 6
    assert len(bundle.actions) == 7
    assert len(bundle.priors.threat_event_frequencies) == 6
    assert len(bundle.priors.loss_magnitudes.__dict__) >= 6
    assert bundle.input_hash


def test_catalog_input_hash_stable_and_sensitive(tmp_path: Path) -> None:
    first = load_catalogs(DATA_DIR)
    second = load_catalogs(DATA_DIR)
    assert first.input_hash == second.input_hash
    assert len(first.input_hash) == 64

    names = ("priors.yaml", "threat_scenarios.yaml")
    raw = {name: (DATA_DIR / name).read_bytes() for name in names}
    assert compute_input_hash(raw) == compute_input_hash(dict(reversed(list(raw.items()))))
    assert compute_input_hash(raw) != compute_input_hash({**raw, "priors.yaml": b"changed"})
    assert tmp_path.exists()


def test_scenario_tefs_carry_source_and_confidence() -> None:
    bundle = load_catalogs(DATA_DIR)
    for scenario in bundle.scenarios:
        assert scenario.tef.source.startswith("data/priors.yaml:")
        assert scenario.tef.confidence.value in {"low", "med", "high"}
        assert scenario.tef.min <= scenario.tef.mode <= scenario.tef.max


def test_priors_have_posture_targets_with_provenance() -> None:
    priors = load_catalogs(DATA_DIR).priors
    posture = priors.posture_effectiveness
    assert len(posture) == 7
    for params in posture.values():
        assert params.source
        assert params.confidence.value in {"low", "med", "high"}
        assert params.min <= params.mode <= params.max


def test_malformed_catalog_is_rejected(tmp_path: Path) -> None:
    for name in ("priors.yaml", "threat_scenarios.yaml", "controls_catalog.yaml"):
        (tmp_path / name).write_bytes((DATA_DIR / name).read_bytes())
    payload = yaml.safe_load((tmp_path / "threat_scenarios.yaml").read_text())
    payload["scenarios"] = {"not": "a list"}
    (tmp_path / "threat_scenarios.yaml").write_text(yaml.safe_dump(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="scenarios"):
        load_catalogs(tmp_path)


def test_framework_control_ids_match_action_catalog() -> None:
    known = {
        control
        for action in load_catalogs(DATA_DIR).actions
        for control in action.framework_controls
    }
    files = sorted(FRAMEWORKS_DIR.glob("*.json"))
    assert len(files) == 5
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        controls = payload["controls"]
        assert controls
        for control in controls:
            assert control["id"] in known
            assert control["action_ids"]


def test_schema_guards_against_bad_numeric_contracts() -> None:
    with pytest.raises(ValidationError):
        PERTBounds(min=10.0, mode=5.0, max=20.0)
    with pytest.raises(ValidationError):
        Effectiveness(min=0.1, mode=0.5, max=1.4)
    with pytest.raises(ValidationError):
        DistributionSummary(mean=1.0, p10=1.0, p50=2.0, p90=1.5, p95=3.0, p99=4.0)
