"""Offline EPSS / CISA KEV enrichment of normalised findings."""

import csv
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.ingest.normalise import parse_float
from app.schemas.finding import FindingCreate


@dataclass(frozen=True, slots=True)
class EnrichmentStats:
    epss_imputed: int
    kev_flagged: int


@dataclass(frozen=True, slots=True)
class EnrichedFindings:
    findings: tuple[FindingCreate, ...]
    stats: EnrichmentStats


def load_epss_index(raw: bytes) -> dict[str, float]:
    """Build a cve_id -> EPSS map from an offline FIRST EPSS CSV export."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if reader.fieldnames is None or not {"cve", "epss"}.issubset(reader.fieldnames):
        raise ValueError("EPSS CSV must have 'cve' and 'epss' columns")
    index: dict[str, float] = {}
    for row in reader:
        cve = str(row.get("cve") or "").strip().upper()
        if not cve:
            continue
        index[cve] = parse_float(row.get("epss"), "epss")
    return index


def load_kev_set(raw: bytes) -> set[str]:
    """Build a set of known-exploited CVE IDs from an offline CISA KEV JSON export."""
    payload: Any = json.loads(raw.decode("utf-8-sig"))
    rows = payload.get("vulnerabilities") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("KEV JSON must have a 'vulnerabilities' array")
    return {
        str(row.get("cveID") or "").strip().upper()
        for row in rows
        if isinstance(row, dict) and row.get("cveID")
    }


def enrich_findings(
    findings: Sequence[FindingCreate],
    epss_index: dict[str, float],
    kev_set: set[str],
) -> EnrichedFindings:
    """Fill missing EPSS values and raise KEV flags without overwriting supplied data."""
    enriched: list[FindingCreate] = []
    epss_imputed = 0
    kev_flagged = 0

    for finding in findings:
        cve = finding.cve_id.strip().upper() if finding.cve_id else None
        update: dict[str, Any] = {}
        if cve is not None:
            if finding.epss_30d is None and cve in epss_index:
                update["epss_30d"] = epss_index[cve]
                epss_imputed += 1
            if not finding.in_kev and cve in kev_set:
                update["in_kev"] = True
                kev_flagged += 1
        enriched.append(finding.model_copy(update=update) if update else finding)

    return EnrichedFindings(
        findings=tuple(enriched),
        stats=EnrichmentStats(epss_imputed=epss_imputed, kev_flagged=kev_flagged),
    )
