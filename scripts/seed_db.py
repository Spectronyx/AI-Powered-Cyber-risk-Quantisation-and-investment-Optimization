"""Seed SQLite with the shipped synthetic assets, catalogs and telemetry fixtures."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.config import settings
from app.core.catalogs import load_catalogs
from app.db import init_db, make_engine
from app.ingest.base import Adapter, IngestionResult
from app.ingest.cspm import CspmPostureAdapter
from app.ingest.edr import EdrPostureAdapter
from app.ingest.enrich import enrich_findings, load_epss_index, load_kev_set
from app.ingest.iam import IamPostureAdapter
from app.ingest.persist import (
    upsert_assets,
    upsert_findings,
    upsert_posture_metrics,
    upsert_telemetry,
)
from app.ingest.scanner import ScannerCsvAdapter
from app.ingest.siem import SiemJsonAdapter
from app.models.control import ActionRecord
from app.models.scenario import ScenarioRecord
from app.schemas.asset import AssetCreate

FEEDS: tuple[tuple[str, Adapter, str], ...] = (
    ("scanner", ScannerCsvAdapter(), "sample_scanner.csv"),
    ("siem", SiemJsonAdapter(), "sample_siem.json"),
    ("iam", IamPostureAdapter(), "sample_iam.json"),
    ("edr", EdrPostureAdapter(), "sample_edr.json"),
    ("cspm", CspmPostureAdapter(), "sample_cspm.json"),
)


@dataclass(frozen=True, slots=True)
class SeedSummary:
    assets: int
    scenarios: int
    actions: int
    findings: int
    posture_metrics: int
    telemetry: int
    errors: int


def _load_assets(path: Path) -> list[AssetCreate]:
    payload: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError(f"{path}: expected a JSON array of assets")
    return [AssetCreate.model_validate(row) for row in payload]


def seed_database(data_dir: Path, engine: Engine) -> SeedSummary:
    """Populate every table from shipped fixtures; safe to run repeatedly."""
    init_db(engine)
    fixtures = data_dir / "fixtures"
    catalogs = load_catalogs(data_dir)
    assets = _load_assets(fixtures / "sample_assets.json")
    epss_index = load_epss_index((fixtures / "epss_sample.csv").read_bytes())
    kev_set = load_kev_set((fixtures / "kev_sample.json").read_bytes())

    findings_count = 0
    posture_count = 0
    telemetry_count = 0
    error_count = 0

    with Session(engine) as session:
        upsert_assets(session, assets)
        for scenario in catalogs.scenarios:
            if session.get(ScenarioRecord, scenario.id) is None:
                session.add(
                    ScenarioRecord(
                        id=scenario.id,
                        name=scenario.name,
                        mode=scenario.mode,
                        payload_json=scenario.model_dump_json(),
                    )
                )
        for action in catalogs.actions:
            if session.get(ActionRecord, action.id) is None:
                session.add(
                    ActionRecord(
                        id=action.id,
                        name=action.name,
                        kind=action.kind,
                        payload_json=action.model_dump_json(),
                    )
                )
        session.commit()

        results: list[IngestionResult] = []
        for source, adapter, filename in FEEDS:
            result = adapter.parse((fixtures / filename).read_bytes())
            results.append(result)
            enriched = enrich_findings(result.findings, epss_index, kev_set)
            upsert_findings(session, enriched.findings)
            upsert_posture_metrics(session, result.posture_metrics)
            upsert_telemetry(session, result.telemetry, source)
            findings_count += len(enriched.findings)
            posture_count += len(result.posture_metrics)
            telemetry_count += len(result.telemetry)
            error_count += len(result.errors)

    return SeedSummary(
        assets=len(assets),
        scenarios=len(catalogs.scenarios),
        actions=len(catalogs.actions),
        findings=findings_count,
        posture_metrics=posture_count,
        telemetry=telemetry_count,
        errors=error_count,
    )


def main() -> None:
    """CLI entry point used by ``make seed``."""
    summary = seed_database(settings.data_dir, make_engine(settings.db_url))
    print(
        f"Seeded {summary.assets} assets, {summary.scenarios} scenarios, "
        f"{summary.actions} actions"
    )
    print(
        f"Ingested {summary.findings} findings, {summary.posture_metrics} posture metrics, "
        f"{summary.telemetry} telemetry observations ({summary.errors} row errors)"
    )


if __name__ == "__main__":
    main()
