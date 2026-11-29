"""HTTP ingestion endpoints for documented CSV/JSON source exports."""

from collections.abc import Sequence
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlmodel import Session

from app.config import settings
from app.db import get_session
from app.ingest.base import Adapter, RowError
from app.ingest.cspm import CspmPostureAdapter
from app.ingest.edr import EdrPostureAdapter
from app.ingest.enrich import (
    EnrichedFindings,
    EnrichmentStats,
    enrich_findings,
    load_epss_index,
    load_kev_set,
)
from app.ingest.iam import IamPostureAdapter
from app.ingest.persist import upsert_findings, upsert_posture_metrics, upsert_telemetry
from app.ingest.scanner import ScannerCsvAdapter
from app.ingest.siem import SiemJsonAdapter
from app.schemas.common import InputProvenance, ProvenanceMixin
from app.schemas.finding import FindingCreate

router = APIRouter(prefix="/api/ingest", tags=["Ingestion"])

SourceName = Literal["scanner", "siem", "iam", "edr", "cspm"]

ADAPTERS: dict[SourceName, type[Adapter]] = {
    "scanner": ScannerCsvAdapter,
    "siem": SiemJsonAdapter,
    "iam": IamPostureAdapter,
    "edr": EdrPostureAdapter,
    "cspm": CspmPostureAdapter,
}


class IngestCounts(BaseModel):
    findings: int
    posture_metrics: int
    telemetry: int
    errors: int
    duplicates_updated: int


class IngestResponse(ProvenanceMixin):
    source: str
    counts: IngestCounts
    errors: list[RowError]
    epss_imputed: int
    kev_flagged: int
    input_provenance: InputProvenance = InputProvenance.INGESTED


def _offline_enrichment(findings: Sequence[FindingCreate]) -> EnrichedFindings:
    """Apply offline EPSS/KEV enrichment when the fixture catalogs are available."""
    fixtures = settings.data_dir / "fixtures"
    try:
        epss_index = load_epss_index((fixtures / "epss_sample.csv").read_bytes())
        kev_set = load_kev_set((fixtures / "kev_sample.json").read_bytes())
    except (OSError, ValueError):
        return EnrichedFindings(
            findings=tuple(findings), stats=EnrichmentStats(epss_imputed=0, kev_flagged=0)
        )
    return enrich_findings(findings, epss_index, kev_set)


@router.post("/{source}", response_model=IngestResponse, summary="Ingest a source export")
async def ingest_source(
    source: SourceName,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> IngestResponse:
    """Parse, enrich and upsert one source export; rejected rows are returned, not raised."""
    adapter_class = ADAPTERS.get(source)
    if adapter_class is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown source")

    raw = await file.read()
    try:
        result = adapter_class().parse(raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    enriched = _offline_enrichment(result.findings)
    new_findings, updated_findings = upsert_findings(session, enriched.findings)
    new_metrics, updated_metrics = upsert_posture_metrics(session, result.posture_metrics)
    new_telemetry, updated_telemetry = upsert_telemetry(session, result.telemetry, source)

    return IngestResponse(
        source=source,
        counts=IngestCounts(
            findings=new_findings,
            posture_metrics=new_metrics,
            telemetry=new_telemetry,
            errors=len(result.errors),
            duplicates_updated=updated_findings + updated_metrics + updated_telemetry,
        ),
        errors=list(result.errors),
        epss_imputed=enriched.stats.epss_imputed,
        kev_flagged=enriched.stats.kev_flagged,
    )
