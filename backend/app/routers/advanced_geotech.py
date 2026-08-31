"""
Advanced Geotechnical Analysis Suite endpoint -- Step 12 (23 Aug 2026). See
app/services/advanced_geotech_suite.py's module docstring for the full
audit, integrated modules, and safety rules. This router is intentionally
thin, same pattern as app/routers/foundation_design.py (Step 11).

Step 16 (28 Aug 2026) fix -- same real integration bug as
app/routers/foundation_design.py, found during Step 16's cross-module
audit: this endpoint never wrote a CalculationLog row either, so an
Advanced Analysis run through this Suite was also invisible to the Report
Generator. Fixed the same way -- see foundation_design.py's own note for
the full reasoning. No calculation formula touched.
"""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import CalculationLog
from app.schemas import AdvancedGeotechRequest
from app.services.advanced_geotech_suite import list_modules, run_advanced_geotech_analysis, MODULE_REGISTRY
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
    # Step 18 (30 Aug 2026) fix -- same bug/fix as foundation_design.py's
    # own /run handler: an unknown `module` value previously fell through to
    # a raw 500 via an uncaught internal ValueError. Now a clean 422. No
    # calculation logic touched.
    try:
        response = run_advanced_geotech_analysis(
            db=db, module_key=req.module, user_inputs=req.inputs,
            project_id=req.project_id, borehole_id=req.borehole_id,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    if response.get("status") == "calculated":
        calc_type = MODULE_REGISTRY.get(req.module, {}).get("code_reference_key", req.module)
        log = CalculationLog(
            calculator_type=calc_type,
            inputs_json=json.dumps({**req.inputs, "borehole_id": req.borehole_id, "project_id": req.project_id}),
            result_json=json.dumps(response["calculation"]["full_output"]),
        )
        db.add(log)
        db.commit()

    return response
