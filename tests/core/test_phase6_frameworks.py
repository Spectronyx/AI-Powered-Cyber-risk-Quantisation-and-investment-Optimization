"""Tests for the pure framework coverage mapper."""

from pathlib import Path

import pytest

from app.core.catalogs import load_catalogs
from app.core.frameworks import (
    compute_framework_coverage,
    load_framework_maps,
    validate_framework_action_ids,
)
from app.schemas.framework import FrameworkControlStatus

_DATA = Path("data")


def test_framework_maps_load_deterministically() -> None:
    first = load_framework_maps(_DATA)
    second = load_framework_maps(_DATA)

    assert len(first.maps) == 5
    assert first.input_hash == second.input_hash
    assert {item.key for item in first.maps} == {
        "cert_in_2022",
        "cis_v8",
        "dpdp_2023",
        "iso_27001_2022",
        "nist_csf_2",
    }


def test_framework_action_ids_are_valid_against_catalog() -> None:
    bundle = load_framework_maps(_DATA)
    catalogs = load_catalogs(_DATA)
    validate_framework_action_ids(bundle, [action.id for action in catalogs.actions])

    with pytest.raises(ValueError, match="unknown action ids"):
        validate_framework_action_ids(bundle, [])


def test_coverage_distinguishes_covered_partial_and_gap() -> None:
    bundle = load_framework_maps(_DATA)
    all_actions = tuple(action.id for action in load_catalogs(_DATA).actions)

    full = compute_framework_coverage(bundle, all_actions, "cis_v8")[0]
    assert full.covered_controls == full.total_controls
    assert full.gap_controls == 0
    assert full.coverage_ratio == 1.0

    empty = compute_framework_coverage(bundle, (), "cis_v8")[0]
    assert empty.gap_controls == empty.total_controls
    assert empty.coverage_ratio == 0.0

    partial = compute_framework_coverage(bundle, ("act_mfa_privileged",), "cis_v8")[0]
    statuses = {item.status for item in partial.controls}
    assert FrameworkControlStatus.COVERED in statuses
    assert FrameworkControlStatus.GAP in statuses
    assert 0.0 < partial.coverage_ratio < 1.0


def test_unknown_framework_key_fails_loudly() -> None:
    bundle = load_framework_maps(_DATA)
    with pytest.raises(ValueError, match="unknown framework key"):
        compute_framework_coverage(bundle, (), "missing_framework")
