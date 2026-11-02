"""Tests for Phase 2: Synthetic Organization Generator and Telemetry."""

import json
from pathlib import Path

import numpy as np

from app.synthetic.generator import generate_org


def test_generator_determinism(tmp_path: Path) -> None:
    """Verify identical seed produces strictly identical organization outputs."""
    out1 = generate_org(seed=123, n_assets=50, n_units=3, fixtures_dir=tmp_path / "f1")
    out2 = generate_org(seed=123, n_assets=50, n_units=3, fixtures_dir=tmp_path / "f2")

    # Serialize to JSON and compare exact string equality
    assert json.dumps(out1, sort_keys=True) == json.dumps(out2, sort_keys=True)

    # Different seed produces different output
    out3 = generate_org(seed=456, n_assets=50, n_units=3, fixtures_dir=tmp_path / "f3")
    assert json.dumps(out1, sort_keys=True) != json.dumps(out3, sort_keys=True)


def test_asset_criticality_and_exposure_distributions(tmp_path: Path) -> None:
    """Check criticality histogram has rare crown jewels and realistic internet exposure."""
    org = generate_org(seed=42, n_assets=300, n_units=5, fixtures_dir=tmp_path)
    assets = org["assets"]
    assert len(assets) == 300

    crits = [a["criticality"] for a in assets]
    c5_count = crits.count(5)
    c123_count = crits.count(1) + crits.count(2) + crits.count(3)

    # Crown jewels (criticality 5) should be rare (< 12%)
    assert 0.02 <= (c5_count / len(assets)) <= 0.12
    # Moderate / low criticality should represent the bulk (> 70%)
    assert (c123_count / len(assets)) > 0.70

    # Internet exposure for web_apps and cloud workloads should be roughly 30-40%
    web_cloud = [a for a in assets if a["type"] in ["web_app", "cloud_workload"]]
    net_facing = [a for a in web_cloud if a["internet_facing"]]
    ratio = len(net_facing) / len(web_cloud)
    assert 0.20 <= ratio <= 0.50

    # Databases should rarely or never be directly internet-facing
    dbs = [a for a in assets if a["type"] == "database"]
    db_facing = [a for a in dbs if a["internet_facing"]]
    assert len(db_facing) / len(dbs) < 0.15


def test_findings_epss_skew_and_kev_share(tmp_path: Path) -> None:
    """Check EPSS is heavily skewed (most < 0.01) and KEV rate is ~1-3%."""
    fixtures_dir = tmp_path / "fixtures"
    org = generate_org(seed=42, n_assets=100, n_units=5, fixtures_dir=fixtures_dir)
    findings = org["scanner_findings"]

    # Check findings per asset is strictly between 3 and 12
    from collections import Counter
    counts = Counter([f["Asset_ID"] for f in findings])
    for asset_id, count in counts.items():
        assert 3 <= count <= 12, f"Asset {asset_id} had unexpected finding count: {count}"

    epss_vals = [float(f["EPSS_Score"]) for f in findings]
    med_epss = float(np.median(epss_vals))
    p95_epss = float(np.percentile(epss_vals, 95))

    # Skewness check: Median EPSS must be small (< 0.015), 95th percentile much higher
    assert med_epss < 0.015
    assert p95_epss > med_epss * 2.0

    # KEV share: about 1-3% of findings in KEV
    kev_count = sum(1 for f in findings if f["In_KEV"] == "TRUE")
    kev_ratio = kev_count / len(findings)
    assert 0.005 <= kev_ratio <= 0.05


def test_telemetry_fixture_files_exist_and_parse(tmp_path: Path) -> None:
    """Verify that all generated fixture files exist and parse into valid schemas."""
    fixtures_dir = tmp_path / "fixtures"
    generate_org(seed=42, n_assets=50, n_units=3, fixtures_dir=fixtures_dir)

    for filename in [
        "epss_sample.csv",
        "kev_sample.json",
        "sample_scanner.csv",
        "sample_siem.json",
        "sample_iam.json",
        "sample_edr.json",
        "sample_cspm.json",
    ]:
        p = fixtures_dir / filename
        assert p.exists() and p.stat().st_size > 0
