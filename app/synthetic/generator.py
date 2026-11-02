"""Synthetic organization and telemetry generator for Cyber Risk Quantification (SIH26105).

Generates realistic enterprise assets, vulnerability scanner findings, posture metrics,
and SIEM incident telemetry using a single deterministic seeded generator.
Outputs matching standard ingestion formats into data/fixtures/.
"""

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np

from app.core.rng import get_rng

BUSINESS_UNITS = [
    "Retail Banking",
    "Corporate Payments",
    "Wealth Management",
    "Digital Lending",
    "Core Infrastructure",
]

ASSET_TYPES = [
    "web_app",
    "database",
    "endpoint_fleet",
    "identity_provider",
    "cloud_workload",
    "network_device",
    "ot_system",
]

ASSET_TYPE_WEIGHTS = [0.22, 0.18, 0.15, 0.05, 0.25, 0.10, 0.05]

CRITICALITY_DISTRIBUTION = [1, 2, 3, 4, 5]
CRITICALITY_WEIGHTS = [0.18, 0.32, 0.30, 0.14, 0.06]  # Rare crown jewels (6% at level 5)


def generate_cve_catalog(rng: np.random.Generator, n_cves: int = 500) -> list[dict[str, Any]]:
    """Generate a realistic offline catalog of CVEs with heavy-skewed EPSS and ~1.5% KEV."""
    cves: list[dict[str, Any]] = []

    # EPSS distribution: Log-normal skew matching empirical FIRST EPSS telemetry
    # Mode around 0.0008, 90th percentile ~0.02, 99th percentile ~0.35
    epss_raw = rng.lognormal(mean=-6.0, sigma=1.6, size=n_cves)
    epss_values = np.clip(epss_raw, 0.0001, 0.96)

    # CVSS scores: Beta-like distribution between 2.0 and 10.0
    cvss_values = np.round(rng.beta(a=3.5, b=2.2, size=n_cves) * 8.0 + 2.0, 1)

    # KEV: about 1.5% of CVEs
    n_kev = max(3, int(n_cves * 0.016))
    kev_indices = set(rng.choice(n_cves, size=n_kev, replace=False))

    years = rng.choice([2021, 2022, 2023, 2024], size=n_cves, p=[0.15, 0.25, 0.35, 0.25])
    seq_nums = rng.choice(90000, size=n_cves, replace=False) + 10000

    titles = [
        "Remote Code Execution via Memory Corruption",
        "SQL Injection in Authentication Query",
        "Path Traversal leading to Arbitrary File Read",
        "Privilege Escalation via Unquoted Service Path",
        "Cross-Site Scripting in Admin Dashboard",
        "Information Disclosure of Session Tokens",
        "Server-Side Request Forgery in Webhook Handler",
        "Insecure Deserialization in Management Service",
        "Broken Access Control in REST API",
        "Denial of Service via Malformed Packet Flood",
    ]

    for i in range(n_cves):
        is_kev = i in kev_indices
        # If in KEV, EPSS is typically higher
        epss = float(max(0.18, epss_values[i])) if is_kev else float(epss_values[i])
        cve_id = f"CVE-{years[i]}-{seq_nums[i]}"
        cves.append({
            "cve_id": cve_id,
            "cvss": float(cvss_values[i]),
            "epss": round(epss, 5),
            "in_kev": is_kev,
            "title": str(rng.choice(titles)),
        })

    return cves


def generate_org(
    seed: int = 42,
    n_assets: int = 200,
    n_units: int = 5,
    fixtures_dir: Path | None = None,
) -> dict[str, Any]:
    """Generate a realistic synthetic organization and populate fixture files.

    Args:
        seed: Random seed for determinism.
        n_assets: Total assets in the organization (default 200).
        n_units: Number of business units (default 5).
        fixtures_dir: Directory where JSON and CSV fixtures are written.

    Returns:
        Dictionary containing generated assets, findings, metrics, and SIEM counts.
    """
    rng = get_rng(seed)
    units = BUSINESS_UNITS[:n_units]

    if fixtures_dir is None:
        fixtures_dir = Path(__file__).resolve().parent.parent.parent / "data" / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    # 1. Generate CVE Catalog and EPSS/KEV samples
    cve_catalog = generate_cve_catalog(rng, n_cves=500)

    # Write data/fixtures/epss_sample.csv
    epss_file = fixtures_dir / "epss_sample.csv"
    with epss_file.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["cve", "epss", "percentile"])
        sorted_epss = sorted([c["epss"] for c in cve_catalog])
        for item in cve_catalog:
            # Percentile rank
            p_rank = round(
                float(np.searchsorted(sorted_epss, item["epss"])) / len(sorted_epss),
                4,
            )
            writer.writerow([item["cve_id"], item["epss"], p_rank])

    # Write data/fixtures/kev_sample.json
    kev_file = fixtures_dir / "kev_sample.json"
    kev_list = [
        {
            "cveID": c["cve_id"],
            "vendorProject": "Enterprise Vendor",
            "product": "Core System Component",
            "vulnerabilityName": c["title"],
            "dateAdded": "2023-08-15",
            "shortDescription": c["title"],
            "requiredAction": "Apply vendor remediation patch",
            "dueDate": "2023-09-05",
        }
        for c in cve_catalog
        if c["in_kev"]
    ]
    with kev_file.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "title": "CISA Known Exploited Vulnerabilities Catalog",
                "catalogVersion": "2024.01",
                "count": len(kev_list),
                "vulnerabilities": kev_list,
            },
            f,
            indent=2,
        )

    # 2. Generate Assets
    assets: list[dict[str, Any]] = []
    asset_types = rng.choice(ASSET_TYPES, size=n_assets, p=ASSET_TYPE_WEIGHTS)
    criticalities = rng.choice(CRITICALITY_DISTRIBUTION, size=n_assets, p=CRITICALITY_WEIGHTS)
    assigned_units = rng.choice(units, size=n_assets)

    owners = [
        "secops-lead@enterprise.in",
        "payments-platform@enterprise.in",
        "core-banking-ops@enterprise.in",
        "cloud-infrastructure@enterprise.in",
        "data-engineering@enterprise.in",
    ]

    for i in range(n_assets):
        asset_id = f"ast-{i+1:04d}"
        a_type = str(asset_types[i])
        crit = int(criticalities[i])
        unit = str(assigned_units[i])

        # ~30% internet facing for web/cloud types, rare for databases, 0 for ot
        if a_type in ["web_app", "cloud_workload"]:
            is_internet = bool(rng.random() < 0.35)
        elif a_type == "network_device":
            is_internet = bool(rng.random() < 0.25)
        elif a_type == "database":
            is_internet = bool(rng.random() < 0.05)
        else:
            is_internet = False

        # Records held: DBs and Web Apps hold customer records
        if a_type in ["database", "web_app"]:
            records = int(rng.lognormal(mean=10.5, sigma=1.8))
            records = int(np.clip(records, 1_000, 20_000_000))
        elif a_type == "cloud_workload":
            records = int(rng.lognormal(mean=8.0, sigma=1.5))
            records = int(np.clip(records, 0, 500_000))
        else:
            records = 0

        # Revenue per hour in INR based on criticality
        base_rev = {1: 5_000.0, 2: 25_000.0, 3: 85_000.0, 4: 250_000.0, 5: 750_000.0}
        rev_multiplier = float(rng.uniform(0.7, 1.4))
        revenue_per_hour = round(base_rev[crit] * rev_multiplier, 2)

        # Downtime tolerance in hours (lower for high criticality)
        dt_tolerance = {1: 48.0, 2: 24.0, 3: 12.0, 4: 4.0, 5: 1.0}[crit]

        name = f"{unit.replace(' ', '_')}_{a_type.capitalize()}_{i+1:03d}"

        assets.append({
            "id": asset_id,
            "name": name,
            "type": a_type,
            "business_unit": unit,
            "criticality": crit,
            "internet_facing": is_internet,
            "records_held": records,
            "revenue_per_hour_inr": revenue_per_hour,
            "downtime_tolerance_hours": dt_tolerance,
            "owner": str(rng.choice(owners)),
        })

    # 3. Generate Findings (3 to 12 findings per asset)
    scanner_rows: list[dict[str, Any]] = []
    finding_counter = 1

    for asset in assets:
        n_findings = int(rng.integers(3, 13))
        selected_idx = rng.choice(len(cve_catalog), size=n_findings, replace=False)
        selected_cves = [cve_catalog[idx] for idx in selected_idx]

        for cve_item in selected_cves:
            finding_id = f"fnd-{finding_counter:05d}"
            finding_counter += 1

            if asset["internet_facing"]:
                exp = str(rng.choice(["internet", "internal"], p=[0.45, 0.55]))
            else:
                exp = str(rng.choice(["internal", "isolated"], p=[0.85, 0.15]))

            status = str(rng.choice(["open", "remediated", "accepted"], p=[0.75, 0.20, 0.05]))
            ftype = str(
                rng.choice(
                    [
                        "vulnerability",
                        "misconfiguration",
                        "identity_weakness",
                        "coverage_gap",
                    ],
                    p=[0.70, 0.15, 0.10, 0.05],
                )
            )

            scanner_rows.append({
                "Finding_ID": finding_id,
                "Asset_ID": asset["id"],
                "Source_Tool": "Qualys_Vulnerability_Management",
                "CVE": cve_item["cve_id"],
                "Finding_Title": cve_item["title"],
                "CVSS_Score": cve_item["cvss"],
                "EPSS_Score": cve_item["epss"],
                "In_KEV": "TRUE" if cve_item["in_kev"] else "FALSE",
                "Exposure": exp,
                "Status": status,
                "Finding_Type": ftype,
                "First_Seen": "2024-01-10",
                "Last_Seen": "2024-03-25",
            })

    # Write data/fixtures/sample_scanner.csv
    scanner_file = fixtures_dir / "sample_scanner.csv"
    with scanner_file.open("w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "Finding_ID",
            "Asset_ID",
            "Source_Tool",
            "CVE",
            "Finding_Title",
            "CVSS_Score",
            "EPSS_Score",
            "In_KEV",
            "Exposure",
            "Status",
            "Finding_Type",
            "First_Seen",
            "Last_Seen",
        ]
        dict_writer = csv.DictWriter(f, fieldnames=fieldnames)
        dict_writer.writeheader()
        dict_writer.writerows(scanner_rows)

    # 4. Generate SIEM Event Telemetry
    siem_data = {
        "reporting_period_years": 1.0,
        "source": "Splunk_Enterprise_SIEM",
        "events": [
            {
                "threat_type": "ransomware",
                "observed_events": int(rng.poisson(0.2)),
                "timeframe_years": 1.0,
            },
            {
                "threat_type": "data_exfiltration",
                "observed_events": int(rng.poisson(0.4)),
                "timeframe_years": 1.0,
            },
            {
                "threat_type": "account_takeover",
                "observed_events": int(rng.poisson(1.2)),
                "timeframe_years": 1.0,
            },
            {
                "threat_type": "ddos",
                "observed_events": int(rng.poisson(0.5)),
                "timeframe_years": 1.0,
            },
            {
                "threat_type": "insider_misuse",
                "observed_events": int(rng.poisson(0.1)),
                "timeframe_years": 1.0,
            },
            {
                "threat_type": "third_party_compromise",
                "observed_events": int(rng.poisson(0.3)),
                "timeframe_years": 1.0,
            },
        ],
    }
    with (fixtures_dir / "sample_siem.json").open("w", encoding="utf-8") as f:
        json.dump(siem_data, f, indent=2)

    # 5. Generate IAM Telemetry
    iam_metrics: list[dict[str, Any]] = [
        {
            "asset_id": "org",
            "metric": "mfa_coverage",
            "value": round(float(rng.uniform(0.78, 0.92)), 3),
            "source_tool": "Okta_Identity_Cloud",
            "observed_at": "2024-03-25T10:00:00Z",
        },
        {
            "asset_id": "org",
            "metric": "privileged_accounts_without_mfa",
            "value": int(rng.integers(2, 8)),
            "source_tool": "Azure_Active_Directory",
            "observed_at": "2024-03-25T10:00:00Z",
        },
    ]
    for unit in units:
        iam_metrics.append({
            "asset_id": f"unit:{unit}",
            "metric": "mfa_coverage",
            "value": round(float(rng.uniform(0.70, 0.95)), 3),
            "source_tool": "Okta_Identity_Cloud",
            "observed_at": "2024-03-25T10:00:00Z",
        })
    with (fixtures_dir / "sample_iam.json").open("w", encoding="utf-8") as f:
        json.dump({"metrics": iam_metrics}, f, indent=2)

    # 6. Generate EDR Telemetry
    edr_metrics: list[dict[str, Any]] = [
        {
            "asset_id": "org",
            "metric": "edr_coverage",
            "value": round(float(rng.uniform(0.82, 0.94)), 3),
            "source_tool": "CrowdStrike_Falcon",
            "observed_at": "2024-03-25T10:00:00Z",
        }
    ]
    for unit in units:
        edr_metrics.append({
            "asset_id": f"unit:{unit}",
            "metric": "edr_coverage",
            "value": round(float(rng.uniform(0.75, 0.96)), 3),
            "source_tool": "CrowdStrike_Falcon",
            "observed_at": "2024-03-25T10:00:00Z",
        })
    with (fixtures_dir / "sample_edr.json").open("w", encoding="utf-8") as f:
        json.dump({"metrics": edr_metrics}, f, indent=2)

    # 7. Generate CSPM Telemetry
    cspm_metrics: list[dict[str, Any]] = [
        {
            "asset_id": "org",
            "metric": "public_buckets",
            "value": int(rng.integers(1, 5)),
            "source_tool": "Wiz_Cloud_Security",
            "observed_at": "2024-03-25T10:00:00Z",
        },
        {
            "asset_id": "org",
            "metric": "backup_tested",
            "value": 1.0 if rng.random() > 0.2 else 0.0,
            "source_tool": "AWS_Backup_Audit",
            "observed_at": "2024-03-25T10:00:00Z",
        },
        {
            "asset_id": "org",
            "metric": "patch_sla_compliance",
            "value": round(float(rng.uniform(0.68, 0.88)), 3),
            "source_tool": "Qualys_Patch_Management",
            "observed_at": "2024-03-25T10:00:00Z",
        },
        {
            "asset_id": "org",
            "metric": "log_coverage",
            "value": round(float(rng.uniform(0.85, 0.98)), 3),
            "source_tool": "Splunk_Cloud",
            "observed_at": "2024-03-25T10:00:00Z",
        },
    ]
    with (fixtures_dir / "sample_cspm.json").open("w", encoding="utf-8") as f:
        json.dump({"metrics": cspm_metrics}, f, indent=2)

    # Also save canonical assets fixture
    with (fixtures_dir / "sample_assets.json").open("w", encoding="utf-8") as f:
        json.dump(assets, f, indent=2)

    return {
        "assets": assets,
        "scanner_findings": scanner_rows,
        "siem": siem_data,
        "iam": iam_metrics,
        "edr": edr_metrics,
        "cspm": cspm_metrics,
    }


if __name__ == "__main__":
    generate_org(seed=42, n_assets=200, n_units=5)
    print("Successfully generated synthetic organization fixtures in data/fixtures/.")
