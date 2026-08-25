"""
Advanced Geotechnical Analysis Suite endpoint -- Step 12 (23 Aug 2026). See
app/services/advanced_geotech_suite.py's module docstring for the full
audit, integrated modules, and safety rules. This router is intentionally
thin, same pattern as app/routers/foundation_design.py (Step 11).
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas import AdvancedGeotechRequest
from app.services.advanced_geotech_suite import list_modules, run_advanced_geotech_analysis
from app.config import logger

router = APIRouter(prefix="/api/advanced-geotech", tags=["advanced-geotech"])


@router.get("/modules")
def get_advanced_geotech_modules():
    """Catalog of every advanced analysis type this Suite can (and can't
    yet) run -- drives a unified Advanced Geotechnical Analysis landing
    screen."""
    return list_modules()


@router.post("/run")
def run_advanced_geotech(req: AdvancedGeotechRequest, db: Session = Depends(get_db)):
    logger.info(
        f"[advanced-geotech] module={req.module!r} project_id={req.project_id} "
        f"borehole_id={req.borehole_id}"
    )
    return run_advanced_geotech_analysis(
        db=db, module_key=req.module, user_inputs=req.inputs,
        project_id=req.project_id, borehole_id=req.borehole_id,
    )
