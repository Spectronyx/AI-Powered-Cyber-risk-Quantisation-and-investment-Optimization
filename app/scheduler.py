"""Continuous re-quantification job, disabled unless explicitly enabled."""

from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from sqlmodel import Session

from app.api.analysis import ANALYSIS_CACHE, load_model_inputs, make_request
from app.api.deps import get_catalog_bundle
from app.api.events import event_hub
from app.config import settings
from app.core.quant import run_quantification
from app.db import get_engine
from app.ingest.persist import upsert_snapshot
from app.schemas.common import InputProvenance
from app.schemas.events import RiskUpdateEvent
from app.schemas.snapshot import RiskSnapshotResponse

_scheduler: BackgroundScheduler | None = None


def requantify_once(
    n_trials: int | None = None,
    seed: int | None = None,
    publish: bool = True,
    provenance: InputProvenance = InputProvenance.SYNTHETIC,
) -> RiskSnapshotResponse | None:
    """Run one quantification, persist its snapshot and optionally broadcast it."""
    catalogs = get_catalog_bundle()
    trials = settings.n_trials if n_trials is None else n_trials
    run_seed = settings.seed if seed is None else seed
    generated_at = datetime.now(UTC)

    with Session(get_engine()) as session:
        inputs = load_model_inputs(session)
        if not inputs.assets:
            return None
        request = make_request(
            catalogs,
            inputs.assets,
            inputs.findings,
            run_seed,
            trials,
            provenance,
            created_at=generated_at,
        )
        result = run_quantification(request, ANALYSIS_CACHE)
        upsert_snapshot(session, result.snapshot)

    if publish:
        event_hub.publish(
            RiskUpdateEvent(
                generated_at=generated_at,
                run_id=result.snapshot.run_id,
                input_hash=result.snapshot.input_hash,
                org_ale_summary=result.snapshot.org_ale_summary,
                input_provenance=provenance,
            )
        )
    return result.snapshot


def start_scheduler() -> BackgroundScheduler | None:
    """Start the interval job when continuous mode is enabled."""
    global _scheduler
    if not settings.enable_scheduler:
        return None
    if _scheduler is not None and _scheduler.running:
        return _scheduler
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        requantify_once,
        trigger="interval",
        minutes=settings.requant_interval_min,
        id="continuous_requantification",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    scheduler.start()
    _scheduler = scheduler
    return scheduler


def stop_scheduler() -> None:
    """Stop the continuous job if it was started."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None


def scheduler_status() -> str:
    """Return a human-readable status for health/diagnostic output."""
    if _scheduler is None or not _scheduler.running:
        return "disabled"
    return f"running_every_{settings.requant_interval_min}min"
