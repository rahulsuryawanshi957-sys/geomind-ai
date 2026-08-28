"""
Foundation Design Suite endpoint -- Step 11 (25 Aug 2026). See
app/services/foundation_design_suite.py's module docstring for the full
architecture, integrated modules, and safety rules. This router is
intentionally thin, same pattern as app/routers/ai_advisor.py.

Step 16 (28 Aug 2026) fix -- see CHANGELOG note in this file's /run handler:
a real cross-module integration bug found during Step 16's audit. This
endpoint never wrote a CalculationLog row, so a calculation run through the
Foundation Design Suite was invisible to the Report Generator (Step 14/15),
which only reads CalculationLog. Fixed by logging exactly like every
classic /api/calculators/* endpoint already does -- same table, same
calculator_type strings (via MODULE_REGISTRY's own code_reference_key,
which already matches CALC_TYPE_TITLES/CALCULATOR_REGISTRY's naming), same
inputs_json/result_json shape. No calculation formula touched.
"""
import json
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import CalculationLog
from app.schemas import FoundationDesignRequest
from app.services.foundation_design_suite import list_modules, run_foundation_design, MODULE_REGISTRY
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
    response = run_foundation_design(
        db=db, module_key=req.module, user_inputs=req.inputs,
        project_id=req.project_id, borehole_id=req.borehole_id,
    )

    # Only log a REAL, successfully computed result -- never a missing-data,
    # not-available, or error response, which would misrepresent an
    # unfinished calculation as a saved one in later reports/history.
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
