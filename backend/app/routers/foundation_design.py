"""
Foundation Design Suite endpoint -- Step 11 (25 Aug 2026). See
app/services/foundation_design_suite.py's module docstring for the full
architecture, integrated modules, and safety rules. This router is
intentionally thin, same pattern as app/routers/ai_advisor.py.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas import FoundationDesignRequest
from app.services.foundation_design_suite import list_modules, run_foundation_design
from app.config import logger

router = APIRouter(prefix="/api/foundation-design", tags=["foundation-design"])


@router.get("/modules")
def get_foundation_modules():
    """Catalog of every foundation type this Suite can (and can't yet) run --
    drives a unified Foundation Design landing screen."""
    return list_modules()


@router.post("/run")
def run_foundation(req: FoundationDesignRequest, db: Session = Depends(get_db)):
    logger.info(
        f"[foundation-design] module={req.module!r} project_id={req.project_id} "
        f"borehole_id={req.borehole_id}"
    )
    return run_foundation_design(
        db=db, module_key=req.module, user_inputs=req.inputs,
        project_id=req.project_id, borehole_id=req.borehole_id,
    )
