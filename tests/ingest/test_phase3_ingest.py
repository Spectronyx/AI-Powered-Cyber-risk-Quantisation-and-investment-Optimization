"""Tests for Sprint 3 Track D: adapters, enrichment and posture mapping."""

from datetime import UTC
from pathlib import Path

import pytest

from app.core.catalogs import load_catalogs
from app.ingest.base import IngestionResult, merge_results
from app.ingest.cspm import CspmPostureAdapter
from app.ingest.edr import EdrPostureAdapter
from app.ingest.enrich import enrich_findings, load_epss_index, load_kev_set
from app.ingest.iam import IamPostureAdapter
from app.ingest.normalise import normalise_finding, parse_bool, parse_datetime
from app.ingest.posture import posture_to_effectiveness
from app.ingest.scanner import ScannerCsvAdapter
from app.ingest.siem import SiemJsonAdapter
from app.schemas.common import PostureMetricName, ThreatType
from app.schemas.finding import FindingCreate, PostureMetricCreate

FIXTURES = Path("data/fixtures")


def _finding(cve: str, epss: float | None, in_kev: bool) -> FindingCreate:
    return FindingCreate(
        id=f"f-{cve}",
        asset_id="ast-0001",
        source_tool="scanner",
        cve_id=cve,
        title="test finding",
        cvss=7.5,
        epss_30d=epss,
        in_kev=in_kev,
        exposure="internal",
        first_seen="2024-01-01T00:00:00Z",
        last_seen="2024-01-02T00:00:00Z",
    )


def test_scanner_adapter_parses_shipped_fixture() -> None:
    raw = (FIXTURES / "sample_scanner.csv").read_bytes()
    first = ScannerCsvAdapter().parse(raw)
    second = ScannerCsvAdapter().parse(raw)
    assert len(first.findings) == 1461
    assert not first.errors
    assert first.accepted_rows == 1461
    assert [f.model_dump() for f in first.findings] == [f.model_dump() for f in second.findings]
    assert any(f.in_kev for f in first.findings)
    assert any(f.epss_30d is not None for f in first.findings)


def test_scanner_bad_row_is_reported_not_raised() -> None:
    header = (FIXTURES / "sample_scanner.csv").read_text(encoding="utf-8").splitlines()[0]
    good = (
        "fnd-1,ast-0001,Qualys,CVE-2024-0001,Test,7.5,0.02,FALSE,internal,open,"
        "vulnerability,2024-01-01,2024-01-02"
    )
    bad = (
        "fnd-2,ast-0001,Qualys,CVE-2024-0002,Test,not-a-number,0.02,FALSE,internal,open,"
        "vulnerability,2024-01-01,2024-01-02"
    )
    raw = "\n".join((header, good, bad)).encode()
    result = ScannerCsvAdapter().parse(raw)
    assert len(result.findings) == 1
    assert len(result.errors) == 1
    assert result.errors[0].row_index == 2
    assert "CVSS_Score" in result.errors[0].reason


def test_scanner_missing_columns_raises() -> None:
    with pytest.raises(ValueError, match="missing columns"):
        ScannerCsvAdapter().parse(b"Finding_ID,Asset_ID\nf1,ast-1\n")


def test_siem_adapter_produces_six_telemetry_observations() -> None:
    result = SiemJsonAdapter().parse((FIXTURES / "sample_siem.json").read_bytes())
    assert len(result.telemetry) == 6
    assert not result.errors
    assert {item.threat_type for item in result.telemetry} == {t.value for t in ThreatType}


@pytest.mark.parametrize(
    ("adapter", "filename"),
    [
        (IamPostureAdapter(), "sample_iam.json"),
        (EdrPostureAdapter(), "sample_edr.json"),
        (CspmPostureAdapter(), "sample_cspm.json"),
    ],
)
def test_posture_adapters(adapter: object, filename: str) -> None:
    result = adapter.parse((FIXTURES / filename).read_bytes())  # type: ignore[attr-defined]
    assert result.accepted_rows >= 3
    assert not result.errors
    assert all(metric.source_tool for metric in result.posture_metrics)


def test_merge_results_preserves_all_errors() -> None:
    first = IngestionResult(source_tool="a", findings=(_finding("CVE-1", None, False),))
    second = IngestionResult(source_tool="b", errors=[])
    merged = merge_results([first, second])
    assert len(merged.findings) == 1
    assert merged.accepted_rows == 1


def test_enrichment_fills_missing_values_only() -> None:
    index = {"CVE-2024-0001": 0.42}
    kev = {"CVE-2024-0001"}
    findings = [
        _finding("CVE-2024-0001", None, False),
        _finding("CVE-2024-0002", 0.9, True),
    ]
    result = enrich_findings(findings, index, kev)
    assert result.stats.epss_imputed == 1
    assert result.stats.kev_flagged == 1
    assert result.findings[0].epss_30d == 0.42
    assert result.findings[0].in_kev is True
    assert result.findings[1].epss_30d == 0.9
    assert result.findings[1].in_kev is True


def test_enrichment_is_deterministic() -> None:
    index = load_epss_index((FIXTURES / "epss_sample.csv").read_bytes())
    kev = load_kev_set((FIXTURES / "kev_sample.json").read_bytes())
    findings = ScannerCsvAdapter().parse((FIXTURES / "sample_scanner.csv").read_bytes()).findings
    assert enrich_findings(findings, index, kev) == enrich_findings(findings, index, kev)


def test_posture_to_effectiveness_uses_weakest_relevant_metric() -> None:
    catalogs = load_catalogs(Path("data"))
    metrics = [
        PostureMetricCreate(
            id="pm1",
            asset_id="org",
            metric=PostureMetricName.MFA_COVERAGE,
            value=0.45,
            source_tool="iam",
            observed_at="2024-01-01T00:00:00Z",
        ),
        PostureMetricCreate(
            id="pm2",
            asset_id="org",
            metric=PostureMetricName.EDR_COVERAGE,
            value=0.95,
            source_tool="edr",
            observed_at="2024-01-01T00:00:00Z",
        ),
    ]
    effects = posture_to_effectiveness(metrics, catalogs.actions, catalogs.priors)
    assert effects
    assert all(0.0 <= effect.modifier <= 1.0 for effect in effects)
    mfa = next(
        e
        for e in effects
        if e.action_id == "act_mfa_privileged" and e.threat_type == "account_takeover"
    )
    edr = next(
        e for e in effects if e.action_id == "act_edr_managed" and e.threat_type == "ransomware"
    )
    assert mfa.modifier == pytest.approx(0.45 / 0.90)
    assert edr.modifier == pytest.approx(1.0)


def test_scalar_parsers() -> None:
    assert parse_bool("TRUE") is True
    assert parse_bool("no") is False
    assert parse_datetime("2024-03-25", "first_seen").tzinfo == UTC
    assert parse_datetime("2024-03-25T10:00:00Z", "first_seen").hour == 10
    with pytest.raises(ValueError, match="Exposure"):
        normalise_finding(
            {
                "Finding_ID": "f1",
                "Asset_ID": "ast-1",
                "Finding_Title": "x",
                "Exposure": "spaceship",
                "First_Seen": "2024-01-01",
                "Last_Seen": "2024-01-02",
            },
            "scanner",
            1,
        )
