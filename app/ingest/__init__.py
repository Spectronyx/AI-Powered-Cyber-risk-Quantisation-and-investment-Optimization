"""Source adapters, normalisation and enrichment for canonical risk inputs."""

from app.ingest.base import Adapter, IngestionResult, RowError, TelemetryObservation, merge_results
from app.ingest.cspm import CspmPostureAdapter
from app.ingest.edr import EdrPostureAdapter
from app.ingest.enrich import EnrichedFindings, EnrichmentStats, enrich_findings
from app.ingest.iam import IamPostureAdapter
from app.ingest.normalise import normalise_finding, normalise_posture_metric
from app.ingest.posture import PostureEffect, posture_to_effectiveness
from app.ingest.scanner import ScannerCsvAdapter
from app.ingest.siem import SiemJsonAdapter

__all__ = [
    "Adapter",
    "CspmPostureAdapter",
    "EdrPostureAdapter",
    "EnrichedFindings",
    "EnrichmentStats",
    "IamPostureAdapter",
    "IngestionResult",
    "PostureEffect",
    "RowError",
    "ScannerCsvAdapter",
    "SiemJsonAdapter",
    "TelemetryObservation",
    "enrich_findings",
    "merge_results",
    "normalise_finding",
    "normalise_posture_metric",
    "posture_to_effectiveness",
]
