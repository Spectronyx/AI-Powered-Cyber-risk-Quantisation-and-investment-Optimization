"""Natural-language query endpoint with a full tool audit trail."""

from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api.deps import get_catalog_bundle, get_framework_bundle, get_session
from app.core.catalogs import CatalogBundle
from app.core.frameworks import FrameworkBundle
from app.nlq import answer_question
from app.schemas.nlq import NLQRequest, NLQResponse

router = APIRouter(prefix="/api/nlq", tags=["Natural language"])


@router.post("/query", response_model=NLQResponse, summary="Ask a question about risk")
def query(
    payload: NLQRequest,
    session: Session = Depends(get_session),
    catalogs: CatalogBundle = Depends(get_catalog_bundle),
    frameworks: FrameworkBundle = Depends(get_framework_bundle),
) -> NLQResponse:
    """Answer by dispatching deterministic tools; never by asking an LLM to compute."""
    return answer_question(payload, session, catalogs, frameworks)
