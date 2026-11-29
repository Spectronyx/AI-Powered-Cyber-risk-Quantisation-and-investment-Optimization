"""Tests for pure what-if transformations."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.core.catalogs import load_catalogs
from app.core.scenarios import apply_what_if
from app.schemas.asset import AssetCreate
from app.schemas.common import FindingStatus
from app.schemas.finding import FindingCreate
from app.schemas.whatif import WhatIfTransform

_ASSET = AssetCreate(
    id="ast-test-1",
    name="Test web app",
    type="web_app",
    business_unit="Engineering",
    criticality=3,
    internet_facing=True,
    records_held=1000,
    revenue_per_hour_inr=100000.0,
    downtime_tolerance_hours=4.0,
    owner="test@example.in",
)
_FINDING = FindingCreate(
    id="fnd-test-1",
    asset_id=_ASSET.id,
    source_tool="test",
    cve_id=None,
    title="Test finding",
    cvss=5.0,
    epss_30d=0.1,
    in_kev=False,
    exposure="internal",
    status=FindingStatus.OPEN,
    first_seen=datetime(2024, 1, 1, tzinfo=UTC),
    last_seen=datetime(2024, 1, 2, tzinfo=UTC),
)


def _state() -> tuple[object, tuple[AssetCreate, ...], tuple[FindingCreate, ...]]:
    catalogs = load_catalogs(Path("data"))
    return catalogs, (_ASSET,), (_FINDING,)


def test_what_if_uses_copies_and_reports_applied_counts() -> None:
    catalogs, assets, findings = _state()
    transform = WhatIfTransform(
        name="test",
        criticality_delta={"ast-test-1": 1},
        finding_status={"fnd-test-1": FindingStatus.REMEDIATED},
        tef_multiplier={"scen_account_takeover": 2.0},
        action_effect_multiplier={"act_mfa_privileged": 1.05},
    )

    result = apply_what_if(catalogs, assets, findings, transform)  # type: ignore[arg-type]

    assert result.assets[0].criticality == 4
    assert assets[0].criticality == 3
    assert result.findings[0].status == FindingStatus.REMEDIATED
    assert findings[0].status == FindingStatus.OPEN
    assert result.applied == {
        "criticality_delta": 1,
        "finding_status": 1,
        "tef_multiplier": 1,
        "action_effect_multiplier": 1,
    }
    assert result.input_hash != catalogs.input_hash
    assert result.catalogs.input_hash == result.input_hash


def test_what_if_is_deterministic_and_ignores_noop_edits() -> None:
    catalogs, assets, findings = _state()
    transform = WhatIfTransform(criticality_delta={"ast-test-1": 0})

    first = apply_what_if(catalogs, assets, findings, transform)  # type: ignore[arg-type]
    second = apply_what_if(catalogs, assets, findings, transform)  # type: ignore[arg-type]

    assert first.input_hash == second.input_hash
    assert first.applied["criticality_delta"] == 0


def test_what_if_rejects_unknown_ids_and_invalid_bounds() -> None:
    catalogs, assets, findings = _state()

    with pytest.raises(ValueError, match="unknown ids"):
        apply_what_if(
            catalogs,  # type: ignore[arg-type]
            assets,
            findings,
            WhatIfTransform(criticality_delta={"missing": 1}),
        )
    with pytest.raises(ValueError, match="expected 1..5"):
        apply_what_if(
            catalogs,  # type: ignore[arg-type]
            assets,
            findings,
            WhatIfTransform(criticality_delta={"ast-test-1": 4}),
        )
    with pytest.raises(ValueError, match="effectiveness bounds"):
        apply_what_if(
            catalogs,  # type: ignore[arg-type]
            assets,
            findings,
            WhatIfTransform(action_effect_multiplier={"act_mfa_privileged": 2.0}),
        )
