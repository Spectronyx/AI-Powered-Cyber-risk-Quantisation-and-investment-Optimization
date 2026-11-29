"""Headline demo: FAIR baseline versus one illustrative control, using common random numbers.

Run with ``make demo``. All rupee figures are distribution summaries, never point estimates.
"""

import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from app.config import settings
from app.core.catalogs import CatalogBundle, load_catalogs
from app.core.money import format_inr
from app.core.quant import (
    QuantificationRequest,
    run_quantification,
    summarise_distribution,
)
from app.ingest.enrich import enrich_findings, load_epss_index, load_kev_set
from app.ingest.scanner import ScannerCsvAdapter
from app.schemas.asset import AssetCreate
from app.schemas.common import DistributionSummary, InputProvenance
from app.schemas.finding import FindingCreate

DEMO_ACTION_ID = "act_mfa_privileged"
DEMO_SCENARIO_ID = "scen_account_takeover"


def _row(label: str, summary: DistributionSummary) -> str:
    """Render one distribution as a range-aware table row."""
    return (
        f"{label:<22} {format_inr(summary.mean):>12} "
        f"{format_inr(summary.p50):>12} {format_inr(summary.p10):>12} "
        f"{format_inr(summary.p99):>12}"
    )


def _fixtures() -> tuple[list[AssetCreate], Sequence[FindingCreate]]:
    fixtures = settings.data_dir / "fixtures"
    assets = [
        AssetCreate.model_validate(row)
        for row in json.loads((fixtures / "sample_assets.json").read_text(encoding="utf-8"))
    ]
    findings = enrich_findings(
        ScannerCsvAdapter().parse((fixtures / "sample_scanner.csv").read_bytes()).findings,
        load_epss_index((fixtures / "epss_sample.csv").read_bytes()),
        load_kev_set((fixtures / "kev_sample.json").read_bytes()),
    ).findings
    return assets, findings


def _mitigation_factor(n_trials: int) -> NDArray[np.float64]:
    """Effectiveness of one sourced action, constant across trials and events."""
    catalogs = load_catalogs(Path(settings.data_dir))
    action = next(a for a in catalogs.actions if a.id == DEMO_ACTION_ID)
    effect = next(
        e
        for e in action.scenario_effects
        if e.threat_type is not None and e.threat_type == "account_takeover"
    )
    max_events = catalogs.priors.simulation.max_annual_events_vectorized
    factor = 1.0 - effect.effectiveness.mode
    return np.full((n_trials, max_events), factor, dtype=np.float64)


def _request(
    catalogs: CatalogBundle,
    assets: Sequence[AssetCreate],
    findings: Sequence[FindingCreate],
    n_trials: int,
    mitigation_factors: Mapping[str, NDArray[np.float64]] | None = None,
) -> QuantificationRequest:
    """Build a seeded demo request with synthetic provenance."""
    return QuantificationRequest(
        catalogs=catalogs,
        assets=assets,
        findings=findings,
        seed=settings.seed,
        n_trials=n_trials,
        input_provenance=InputProvenance.SYNTHETIC,
        mitigation_factors=mitigation_factors or {},
    )


def main() -> None:
    """Print the demo comparison to stdout."""
    n_trials = int(sys.argv[1]) if len(sys.argv) > 1 else settings.n_trials
    catalogs = load_catalogs(Path(settings.data_dir))
    assets, findings = _fixtures()
    baseline = run_quantification(_request(catalogs, assets, findings, n_trials))
    mitigated = run_quantification(
        _request(
            catalogs,
            assets,
            findings,
            n_trials,
            mitigation_factors={DEMO_SCENARIO_ID: _mitigation_factor(n_trials)},
        )
    )

    print("RiskOpt — FAIR quantification demo (synthetic inputs, INR)")
    print("Inputs are modelled assumptions. The decision logic is what is being demonstrated.")
    print(f"seed={settings.seed}  trials={n_trials}  input_hash={baseline.input_hash[:16]}")
    print()
    print(f"{'Portfolio':<22} {'Mean':>12} {'P50':>12} {'P10':>12} {'P99':>12}")
    print("-" * 72)
    print(_row("Baseline ALE", baseline.snapshot.org_ale_summary))
    print(_row("MFA only (illustrative)", mitigated.snapshot.org_ale_summary))
    print()

    avoided = summarise_distribution(baseline.annual_losses - mitigated.annual_losses)
    print(f"{'Avoided loss (ΔALE)':<22} {'Mean':>12} {'P50':>12} {'P10':>12} {'P99':>12}")
    print("-" * 72)
    print(_row("Common-random-numbers", avoided))
    print()
    print("Per-scenario distributions (baseline):")
    for scenario_id, summary in baseline.scenario_summaries.items():
        print(f"  {scenario_id:<26} mean={format_inr(summary.mean):>12} "
              f"p10={format_inr(summary.p10):>12} p99={format_inr(summary.p99):>12}")


if __name__ == "__main__":
    main()
