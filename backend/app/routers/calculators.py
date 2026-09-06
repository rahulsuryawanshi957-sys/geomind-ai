import json
import inspect
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import CalculationLog, BoreholeProfile, CalcConfiguration
from app.schemas import CalculatorRequest, BatchRunRequest, BatchCasesRequest, LiquefactionRequest, PileCapacityRequest, PileCommandRequest, LateralCapacityRequest, RetainingWallRequest, RockBearingCapacityRequest, GroundImprovementRequest, RockSocketPileRequest, PileGroupRequest, CalcConfigurationCreateRequest, SettlementMultilayerRequest, MultiBoreholeBatchRequest
from app.services.calculators import CALCULATOR_REGISTRY, run_batch_matrix, run_batch_cases, run_liquefaction_analysis, run_settlement_multilayer, MAX_BATCH_CASES, BEARING_METHOD_REGISTRY, BEARING_METHOD_LABELS, DEFAULT_BEARING_METHOD, _validate_bearing_method, SETTLEMENT_METHOD_REGISTRY, SETTLEMENT_METHOD_LABELS, DEFAULT_SETTLEMENT_METHOD, _validate_settlement_method
from app.services.pile_calculator import run_pile_capacity, parse_pile_command, run_lateral_capacity, run_pile_group_analysis
from app.services.retaining_wall_calculator import run_retaining_wall_analysis
from app.services.rock_bearing_capacity import run_rock_bearing_capacity
from app.services.ground_improvement import run_ground_improvement
from app.services.rock_socket_pile import run_rock_socket_pile
from app.services.calculators import _founding_layer, _resolve_field, resolve_layer_field
from app.services.combined_report_builder import _headline as _history_headline, CALC_TYPE_TITLES
from app.services import configurations as config_service
from app.services.calc_validation import check_common_input_ranges
from app.services.code_reference import build_code_reference

router = APIRouter(prefix="/api/calculators", tags=["calculators"])


def _finalize_result(calculator_type: str, inputs: dict, result: dict) -> dict:
    """
    Step 9 (23 Aug 2026, "Strengthen the Geotechnical Calculation Engine and
    Validation framework") -- adds the common fields every calculation
    result should carry (input echo, common-sense range warnings, and a
    verified/not-verified IS-IRC code reference from the Step 8 Knowledge
    Base) WITHOUT touching any existing key. Every original field a
    calculator already returns -- formula, steps, assumptions, warnings,
    pass/fail statuses, etc. -- passes through completely unchanged; this is
    applied here at the router layer only, so no calculator's own internal
    logic (calculators.py / pile_calculator.py / retaining_wall_calculator.py
    / rock_bearing_capacity.py / rock_socket_pile.py / ground_improvement.py)
    needed to change at all.

    `warnings` is the one exception to "untouched": this calculator's own
    warnings (if any) are combined with the new range-check warnings into a
    single list, rather than one silently overwriting the other.
    """
    range_warnings = check_common_input_ranges(inputs)
    code_ref = build_code_reference(calculator_type, inputs)
    combined_warnings = list(result.get("warnings") or []) + range_warnings

    return {
        "calculator_type": calculator_type,
        "input_values": inputs,
        "code_reference": code_ref,
        **result,
        "warnings": combined_warnings,
    }


@router.get("/history")
def calculation_history(calculator_type: str | None = None, limit: int = 100, db: Session = Depends(get_db)):
    """Every past calculator run (batch matrix, pile, rock, wall, etc), most
    recent first -- the read side of the CalculationLog every /run-style
    endpoint below already writes to. Added 14 Aug 2026 so runs can be
    picked for a Combined Project Report (see /api/reports/combined-generate)
    without re-running anything. `borehole_id` is pulled from the request
    inputs when that calculator type is borehole-aware (pile/batch/
    liquefaction/lateral/pile-group); calculators that take standalone soil
    inputs (rock bearing, retaining wall) simply won't have one."""
    query = db.query(CalculationLog).order_by(CalculationLog.created_at.desc())
    if calculator_type:
        query = query.filter(CalculationLog.calculator_type == calculator_type)
    logs = query.limit(min(limit, 200)).all()
    out = []
    for log in logs:
        try:
            inputs = json.loads(log.inputs_json) if log.inputs_json else {}
        except Exception:
            inputs = {}
        try:
            result = json.loads(log.result_json) if log.result_json else {}
        except Exception:
            result = {}
        out.append({
            "id": log.id,
            "calculator_type": log.calculator_type,
            "calculator_title": CALC_TYPE_TITLES.get(log.calculator_type, log.calculator_type),
            "created_at": log.created_at,
            "borehole_id": inputs.get("borehole_id"),
            "headline": _history_headline(log.calculator_type, result),
        })
    return out


@router.delete("/history/{log_id}")
def delete_calculation(log_id: str, db: Session = Depends(get_db)):
    """Delete a single saved calculation. Added 14 Aug 2026, per Raahi's
    request for a place to see every saved calculation and clear out ones
    no longer needed."""
    log = db.query(CalculationLog).filter(CalculationLog.id == log_id).first()
    if not log:
        raise HTTPException(404, "That calculation was not found -- it may already be deleted.")
    db.delete(log)
    db.commit()
    return {"deleted": 1}


@router.post("/history/delete-bulk")
def delete_calculations_bulk(body: dict, db: Session = Depends(get_db)):
    """Delete several saved calculations at once. Body: {"log_ids": ["...", "..."]}."""
    log_ids = body.get("log_ids") or []
    if not log_ids:
        raise HTTPException(422, "Provide at least one log_id to delete.")
    deleted = db.query(CalculationLog).filter(CalculationLog.id.in_(log_ids)).delete(synchronize_session=False)
    db.commit()
    return {"deleted": deleted}


@router.delete("/history")
def delete_calculations_all(confirm: bool = False, calculator_type: str | None = None, db: Session = Depends(get_db)):
    """Delete ALL saved calculations (optionally scoped to one calculator_type).
    Requires ?confirm=true -- this is a destructive, irreversible action, so it
    deliberately doesn't fire on a bare call with no query params."""
    if not confirm:
        raise HTTPException(422, "Pass ?confirm=true to delete all saved calculations -- this cannot be undone.")
    query = db.query(CalculationLog)
    if calculator_type:
        query = query.filter(CalculationLog.calculator_type == calculator_type)
    deleted = query.delete(synchronize_session=False)
    db.commit()
    return {"deleted": deleted}

# Calculators requested in the spec that aren't fully implemented with formulas yet.
# Listed explicitly (rather than silently 404ing) so the frontend can show
# "coming soon" instead of pretending the feature exists.
# NOTE: pile_capacity moved OUT of this list (27 Jul 2026) -- it now has its
# own dedicated /pile endpoint below, same pattern as /batch and /liquefaction.
# retaining_wall_stability moved OUT (3 Aug 2026) -- own /retaining-wall
# endpoint below, geotechnical checks only (Phase 1+2), see
# retaining_wall_calculator.py's module docstring for exact scope.
# rock_bearing_capacity moved OUT (4 Aug 2026) -- own /rock-sbc endpoint
# below, see rock_bearing_capacity.py's module docstring.
# Driven piles and rock sockets are still not implemented -- see
# pile_calculator.py's module docstring for exactly what Phase 1 covers.
# pile group analysis (group_efficiency + block failure + cap load distribution +
# settlement) moved OUT of this list (14 Aug 2026) -- own dedicated /pile-group
# endpoint below, same pattern as /pile and /lateral.
# "lateral_pile" and "plate_load_test" REMOVED from this list (23 Aug 2026,
# Step 12 audit) -- both were stale: lateral capacity has had its own
# dedicated /lateral endpoint (calculator_type "lateral_capacity") since
# before this audit, and plate load test is one of rock_bearing_capacity's
# five bundled methods, reachable via /rock-sbc with
# `plate_load_field_value_t_m2` -- neither was ever actually unimplemented,
# this list just wasn't updated when each one shipped. See
# app/services/advanced_geotech_suite.py's module docstring for the full
# Step 12 audit.
PLANNED_CALCULATORS = [
    "raft_foundation", "isolated_footing",
    "safe_bearing_capacity", "modulus_subgrade_reaction",
]

# Step 6 (Formula Configuration & Versioning, Aug 2026) -- which individual
# `calculator_type` values a saved configuration can apply to, and which
# calculation method (a BEARING_METHOD_REGISTRY key) each one corresponds
# to, for the method-compatibility check in resolve_configuration(). Only
# calculator types that map to a REAL registered method are here -- this is
# deliberately a small hand-maintained whitelist, not "every calculator that
# happens to accept a `fos` kwarg," so a configuration can never silently
# apply itself to a calculator it wasn't created for. See PROJECT_STATUS.md
# Step 6 section for why this list has exactly one entry today.
CALCULATOR_TYPE_TO_METHOD = {
    "bearing_capacity_is6403_shear": "IS_6403",
}


@router.get("/available")
def available_calculators():
    return {
        "implemented": list(CALCULATOR_REGISTRY.keys()),
        "planned": PLANNED_CALCULATORS,
    }


@router.post("/run")
def run_calculator(req: CalculatorRequest, db: Session = Depends(get_db)):
    if req.calculator_type in PLANNED_CALCULATORS:
        raise HTTPException(501, f"'{req.calculator_type}' is on the roadmap but not implemented yet. "
                                  f"See README > Extending the calculators.")
    fn = CALCULATOR_REGISTRY.get(req.calculator_type)
    if not fn:
        raise HTTPException(404, f"Unknown calculator '{req.calculator_type}'.")

    inputs = dict(req.inputs)
    if req.configuration_id:
        # Step 6: individual-calculator integration -- same resolution
        # mechanism as Batch (services/configurations.py), so a configuration
        # created for a method behaves identically whether it's applied from
        # Batch or from this single-shot calculator (Step 6 brief section 11).
        method = CALCULATOR_TYPE_TO_METHOD.get(req.calculator_type)
        if method is None:
            raise HTTPException(
                422,
                f"Calculator '{req.calculator_type}' doesn't support saved configurations "
                f"(no calculation method is registered for it -- see CALCULATOR_TYPE_TO_METHOD).",
            )
        config_row = db.query(CalcConfiguration).filter(
            CalcConfiguration.configuration_id == req.configuration_id,
            CalcConfiguration.is_active == True,  # noqa: E712
        ).first()
        try:
            overrides = config_service.resolve_configuration(
                req.configuration_id, method, [config_row] if config_row else [],
            )
        except ValueError as e:
            raise HTTPException(422, str(e))
        # Only inject a parameter (a) this configuration actually overrides,
        # (b) the target function actually accepts as a keyword (via
        # inspect.signature -- e.g. don't try to hand `consolidation_type`
        # to a shear function that has no such parameter), and (c) the
        # caller's own `inputs` didn't already explicitly set -- an explicit
        # input always wins over a saved configuration.
        accepted_params = set(inspect.signature(fn).parameters)
        for key, value in overrides.items():
            if key in accepted_params and key not in inputs:
                inputs[key] = value

    try:
        result = fn(**inputs)
    except TypeError as e:
        raise HTTPException(422, f"Invalid inputs for {req.calculator_type}: {e}")
    except ValueError as e:
        # Fixed 8 Aug 2026 -- several calculators (settlement_sbc_is8009_*,
        # well_foundation, etc.) raise ValueError for bad/out-of-range inputs
        # (e.g. N-value <= 3, negative founding depth). Without this, that
        # ValueError went uncaught here and FastAPI returned a raw 500 with
        # no readable message instead of a clean validation error. Same
        # pattern already used by the dedicated /liquefaction endpoint below.
        raise HTTPException(422, f"Invalid inputs for {req.calculator_type}: {e}")

    finalized = _finalize_result(req.calculator_type, inputs, result)

    log = CalculationLog(
        calculator_type=req.calculator_type,
        inputs_json=json.dumps(inputs),  # merged inputs (any Step 6 configuration overrides already
        # applied) -- so inputs_json alone is enough to reproduce this exact result later, even if
        # the configuration is archived or a new version is created afterward.
        result_json=json.dumps(finalized),  # Step 9: the ENVELOPED result (code reference + range
        # warnings included), not just the bare calculation -- so the saved trace shows exactly what
        # was verified/flagged at the time, even if the Knowledge Base changes later.
    )
    db.add(log)
    db.commit()

    return finalized



@router.get("/batch-methods")
def batch_methods():
    """Step 5 (Calculation Method Selection, Aug 2026) -- the bearing-capacity
    methods Batch Analysis actually supports, for the frontend's method
    dropdown to read instead of hard-coding names. See
    services/calculators.py's BEARING_METHOD_REGISTRY docstring for the
    audit of why this list currently has exactly one entry."""
    return {
        "methods": [
            {"key": key, "label": BEARING_METHOD_LABELS.get(key, key)}
            for key in BEARING_METHOD_REGISTRY
        ],
        "default": DEFAULT_BEARING_METHOD,
    }


@router.get("/batch-settlement-methods")
def batch_settlement_methods():
    """19 Aug 2026 (second reference workbook -- PROJECT_STATUS.md entry
    #99) -- the settlement-calculation methods Batch Analysis supports, for
    the frontend's settlement-method dropdown. Sibling to /batch-methods
    above (bearing-capacity methods), same shape."""
    return {
        "methods": [
            {"key": key, "label": SETTLEMENT_METHOD_LABELS.get(key, key)}
            for key in sorted(SETTLEMENT_METHOD_REGISTRY)
        ],
        "default": DEFAULT_SETTLEMENT_METHOD,
    }


def _fetch_active_config_rows(db: Session, ids: set) -> dict:
    """Step 6 -- one query for every distinct configuration_id a request
    references (batch-wide default + every case's own override), instead of
    one query per case -- see services/configurations.py's module docstring
    on why this file (the router) does all DB access, never
    services/calculators.py or services/configurations.py directly."""
    ids = {i for i in ids if i}
    if not ids:
        return {}
    rows = db.query(CalcConfiguration).filter(
        CalcConfiguration.configuration_id.in_(ids),
        CalcConfiguration.is_active == True,  # noqa: E712 -- SQLAlchemy filter, not a Python bool compare
    ).all()
    return {r.configuration_id: r for r in rows}


@router.post("/batch")
def run_batch(req: BatchRunRequest, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == req.borehole_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found.")
    if not profile.layers:
        raise HTTPException(422, "This borehole has no soil layers recorded.")
    if len(req.widths_m) * len(req.depths_m) > MAX_BATCH_CASES:
        raise HTTPException(422, f"Grid too large (max {MAX_BATCH_CASES} combinations at once) -- narrow the width/depth lists.")

    try:
        # Step 5: validate the method BEFORE Step 6 configuration resolution,
        # so an unsupported method name gets Step 5's clear message rather
        # than being mistaken for a configuration/method mismatch below.
        resolved_method = _validate_bearing_method(req.method)
        # Step 6 (Formula Configuration & Versioning): resolve the batch-wide
        # configuration (if any) into EFFECTIVE fos/allowable_settlement_mm/
        # rigidity_factor/consolidation_type -- None -> this request's own
        # values, unchanged (pre-Step-6 behavior). See services/configurations.py.
        config_rows = _fetch_active_config_rows(db, {req.configuration_id})
        effective = config_service.resolve_effective_params(
            req.configuration_id, resolved_method,
            [config_rows[req.configuration_id]] if req.configuration_id in config_rows else [],
            fos=req.fos, allowable_settlement_mm=req.allowable_settlement_mm,
            rigidity_factor=req.rigidity_factor, consolidation_type=req.consolidation_type,
        )
        result = run_batch_matrix(
            layers=list(profile.layers), water_table_depth_m=profile.water_table_depth_m,
            widths_m=req.widths_m, depths_m=req.depths_m,
            length_m=req.length_m, shape=req.shape, fos=effective["fos"],
            allowable_settlement_mm=effective["allowable_settlement_mm"],
            consolidation_type=effective["consolidation_type"],
            rigidity_factor=effective["rigidity_factor"],
            overrides=req.overrides,
            replacement=req.replacement.model_dump() if req.replacement else None,
            method=req.method, configuration_id=req.configuration_id,
            settlement_method=req.settlement_method,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    log = CalculationLog(
        calculator_type="batch_matrix",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(result),
    )
    db.add(log)
    db.commit()

    result["borehole_id"] = profile.borehole_id
    return result


# ---------------------------------------------------------------------------
# Step 13 Part B (23 Aug 2026) -- multi-borehole batch. Reuses run_batch_cases
# completely unchanged, once per selected borehole, via
# app/services/batch_orchestrator.py. See that module's docstring for the
# full audit of what already existed vs. what this genuinely adds.
# ---------------------------------------------------------------------------
@router.post("/batch-multi-borehole")
def run_multi_borehole_batch_endpoint(req: MultiBoreholeBatchRequest, db: Session = Depends(get_db)):
    from app.services.batch_orchestrator import run_project_batch

    case_dicts = [c.model_dump() for c in req.cases]
    if len(case_dicts) > MAX_BATCH_CASES:
        raise HTTPException(422, f"Too many cases ({len(case_dicts)}) -- max {MAX_BATCH_CASES} per request.")

    try:
        result = run_project_batch(
            db=db, project_id=req.project_id, borehole_ids=req.borehole_ids, cases=case_dicts,
            shape=req.shape, length_m=req.length_m, fos=req.fos,
            allowable_settlement_mm=req.allowable_settlement_mm,
            consolidation_type=req.consolidation_type, rigidity_factor=req.rigidity_factor,
            overrides=req.overrides, default_method=req.method,
            default_settlement_method=req.settlement_method, configuration_id=req.configuration_id,
            required_sbc_t_m2=req.required_sbc_t_m2,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    log = CalculationLog(
        calculator_type="batch_multi_borehole",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(result),
    )
    db.add(log)
    db.commit()
    return result


@router.post("/batch-cases")
def run_batch_cases_endpoint(req: BatchCasesRequest, db: Session = Depends(get_db)):
    """Exact B x D pair mode (Step 2, Aug 2026) -- sibling to /batch (grid
    mode, unchanged above). Logs under the SAME calculator_type="batch_matrix"
    as grid mode, deliberately -- both report_builder.py's build_batch_report_docx
    and combined_report_builder.py's _add_batch_matrix_section only read
    result fields via .get(), so they already handle this result shape
    (extra `case_id` per row, extra top-level `mode` field) with no changes
    needed there; keeping the same calculator_type is what makes that work
    automatically rather than needing a second set of report sections."""
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == req.borehole_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found.")
    if not profile.layers:
        raise HTTPException(422, "This borehole has no soil layers recorded.")
    if len(req.cases) > MAX_BATCH_CASES:
        raise HTTPException(422, f"Too many cases (max {MAX_BATCH_CASES} at once) -- split into smaller batches.")

    try:
        resolved_default_method = _validate_bearing_method(req.method)
        # Step 6: one query for every configuration_id this request touches
        # (batch-wide default + every case's own override), then resolve
        # each -- a case with its own configuration_id is validated against
        # ITS OWN effective method (case method override, if any, else the
        # batch default), same "case is independent" pattern as Step 5's
        # per-case method and Step 3's per-case replacement.
        all_ids = {req.configuration_id} | {c.configuration_id for c in req.cases if c.configuration_id}
        config_rows = _fetch_active_config_rows(db, all_ids)

        batch_effective = config_service.resolve_effective_params(
            req.configuration_id, resolved_default_method,
            [config_rows[req.configuration_id]] if req.configuration_id in config_rows else [],
            fos=req.fos, allowable_settlement_mm=req.allowable_settlement_mm,
            rigidity_factor=req.rigidity_factor, consolidation_type=req.consolidation_type,
        )

        case_dicts = []
        for c in req.cases:
            cd = c.model_dump()
            case_method = c.method or resolved_default_method
            if c.configuration_id:
                matching = [config_rows[c.configuration_id]] if c.configuration_id in config_rows else []
                case_effective = config_service.resolve_effective_params(
                    c.configuration_id, case_method, matching,
                    fos=batch_effective["fos"], allowable_settlement_mm=batch_effective["allowable_settlement_mm"],
                    rigidity_factor=batch_effective["rigidity_factor"], consolidation_type=batch_effective["consolidation_type"],
                )
            else:
                case_effective = batch_effective
            cd["fos"] = case_effective["fos"]
            cd["allowable_settlement_mm"] = case_effective["allowable_settlement_mm"]
            cd["rigidity_factor"] = case_effective["rigidity_factor"]
            cd["consolidation_type"] = case_effective["consolidation_type"]
            cd["configuration_id"] = c.configuration_id or req.configuration_id
            case_dicts.append(cd)

        result = run_batch_cases(
            layers=list(profile.layers), water_table_depth_m=profile.water_table_depth_m,
            cases=case_dicts,
            shape=req.shape, length_m=req.length_m, fos=batch_effective["fos"],
            allowable_settlement_mm=batch_effective["allowable_settlement_mm"],
            consolidation_type=batch_effective["consolidation_type"],
            rigidity_factor=batch_effective["rigidity_factor"],
            overrides=req.overrides,
            default_method=req.method, configuration_id=req.configuration_id,
            default_settlement_method=req.settlement_method,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    log = CalculationLog(
        calculator_type="batch_matrix",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(result),
    )
    db.add(log)
    db.commit()

    result["borehole_id"] = profile.borehole_id
    return result


# ---------------------------------------------------------------------------
# Step 6 (Formula Configuration & Versioning, Aug 2026) -- CRUD for saved,
# named, versioned parameter configurations. See services/configurations.py
# for the validation/resolution logic (deliberately DB-session-free) and
# PROJECT_STATUS.md's Step 6 section for the full audit of what's safe to
# expose here (a small whitelist of already-request-level parameters --
# fos/allowable_settlement_mm/rigidity_factor/consolidation_type -- NEVER an
# internal formula coefficient or IS-code constant).
# ---------------------------------------------------------------------------

@router.get("/configurations")
def list_configurations(method: str | None = None, db: Session = Depends(get_db)):
    """Every ACTIVE (non-archived) configuration version, newest first,
    optionally filtered to one method -- for the frontend's configuration
    dropdown. The untouched DEFAULT is never a row here (see
    services/configurations.py's resolve_configuration docstring) -- the
    frontend adds its own "Default" option with configuration_id=null."""
    query = db.query(CalcConfiguration).filter(CalcConfiguration.is_active == True)  # noqa: E712
    if method:
        query = query.filter(CalcConfiguration.method == method)
    rows = query.order_by(CalcConfiguration.config_group_id, CalcConfiguration.version.desc()).all()
    return [
        {
            "configuration_id": r.configuration_id, "method": r.method,
            "config_group_id": r.config_group_id, "config_name": r.config_name,
            "project_name": r.project_name, "version": r.version,
            "parameters": json.loads(r.parameters_json),
            "source_configuration_id": r.source_configuration_id,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/configurations/{configuration_id}")
def get_configuration(configuration_id: str, db: Session = Depends(get_db)):
    row = db.query(CalcConfiguration).filter(CalcConfiguration.configuration_id == configuration_id).first()
    if not row:
        raise HTTPException(404, f"Unknown configuration '{configuration_id}'.")
    return {
        "configuration_id": row.configuration_id, "method": row.method,
        "config_group_id": row.config_group_id, "config_name": row.config_name,
        "project_name": row.project_name, "version": row.version,
        "parameters": json.loads(row.parameters_json),
        "source_configuration_id": row.source_configuration_id,
        "is_active": row.is_active,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/configurations")
def create_configuration(req: CalcConfigurationCreateRequest, db: Session = Depends(get_db)):
    """Create a new, immutable configuration VERSION -- always an INSERT,
    never an UPDATE (see services/configurations.build_new_version and
    PROJECT_STATUS.md Step 6 section 'Delete / Edit rules'). If
    `base_configuration_id` names an existing ACTIVE version, the new
    version's overrides start from that version's own overrides (letting a
    later change create v2 without repeating everything v1 already set) --
    otherwise the new version starts from the untouched DEFAULT."""
    base_row = None
    if req.base_configuration_id:
        base_row = db.query(CalcConfiguration).filter(
            CalcConfiguration.configuration_id == req.base_configuration_id,
            CalcConfiguration.is_active == True,  # noqa: E712
        ).first()
        if not base_row:
            raise HTTPException(422, f"Unknown (or archived) base configuration '{req.base_configuration_id}'.")

    existing_group_rows = db.query(CalcConfiguration).filter(CalcConfiguration.method == req.method).all()

    try:
        fields = config_service.build_new_version(
            method=req.method, config_name=req.config_name, parameters=req.parameters,
            project_name=req.project_name, base_row=base_row, existing_group_rows=existing_group_rows,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    row = CalcConfiguration(**fields)
    db.add(row)
    db.commit()
    return {
        "configuration_id": row.configuration_id, "method": row.method,
        "config_group_id": row.config_group_id, "config_name": row.config_name,
        "project_name": row.project_name, "version": row.version,
        "parameters": json.loads(row.parameters_json),
        "source_configuration_id": row.source_configuration_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/configurations/{configuration_id}/archive")
def archive_configuration(configuration_id: str, db: Session = Depends(get_db)):
    """Soft-delete only -- sets is_active=False so it stops being OFFERED
    for new calculations, but the row itself is never removed or edited.
    Always safe even if the configuration has already been used: every
    calculation result already carries its own resolved-parameter snapshot
    (`resolved_parameters` on each Batch row) rather than a live pointer, so
    archiving can never change what a past result means -- see
    services/configurations.py's resolve_configuration docstring."""
    row = db.query(CalcConfiguration).filter(CalcConfiguration.configuration_id == configuration_id).first()
    if not row:
        raise HTTPException(404, f"Unknown configuration '{configuration_id}'.")
    row.is_active = False
    db.commit()
    return {"configuration_id": configuration_id, "is_active": False}


@router.post("/liquefaction")
def run_liquefaction(req: LiquefactionRequest, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == req.borehole_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found.")
    if not profile.layers:
        raise HTTPException(422, "This borehole has no soil layers recorded.")

    try:
        result = run_liquefaction_analysis(
            layers=list(profile.layers),
            earthquake_magnitude_mw=req.earthquake_magnitude_mw,
            earthquake_zone=req.earthquake_zone,
            pga_g=req.pga_g,
            water_table_depth_m=profile.water_table_depth_m,
            overrides=req.overrides,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("liquefaction_analysis", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="liquefaction_analysis",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    finalized["borehole_id"] = profile.borehole_id
    return finalized


# ---------------------------------------------------------------------------
# Step 12 (23 Aug 2026) -- standalone single-case Consolidation/Settlement
# endpoint. run_settlement_multilayer() itself is untouched, pre-existing
# code (already used internally by /batch and /batch-cases via
# _run_one_batch_case) -- this just gives it the same direct single-case
# entry point every other calculator already has (mirrors /liquefaction
# immediately above, and Step 11's well_foundation "existing engine, no
# endpoint" pattern).
# ---------------------------------------------------------------------------
@router.post("/settlement")
def run_settlement(req: SettlementMultilayerRequest, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == req.borehole_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found.")
    if not profile.layers:
        raise HTTPException(422, "This borehole has no soil layers recorded.")

    try:
        result = run_settlement_multilayer(
            layers=list(profile.layers),
            length_m=req.length_m, width_m=req.width_m, depth_m=req.depth_m,
            allowable_settlement_mm=req.allowable_settlement_mm,
            rigidity_factor=req.rigidity_factor, influence_multiplier=req.influence_multiplier,
            consolidation_type=req.consolidation_type, include_elastic=req.include_elastic,
            lambda_correction=req.lambda_correction, elastic_modulus_t_m2=req.elastic_modulus_t_m2,
            overrides=req.overrides, water_table_depth_m=profile.water_table_depth_m,
            shape=req.shape, settlement_method=req.settlement_method,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("settlement_multilayer", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="settlement_multilayer",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    finalized["borehole_id"] = profile.borehole_id
    return finalized


@router.post("/pile")
def run_pile(req: PileCapacityRequest, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == req.borehole_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found.")
    if not profile.layers:
        raise HTTPException(422, "This borehole has no soil layers recorded.")

    try:
        result = run_pile_capacity(
            layers=list(profile.layers),
            water_table_depth_m=req.water_table_depth_m if req.water_table_depth_m is not None else profile.water_table_depth_m,
            diameter_m=req.diameter_m,
            pile_length_m=req.pile_length_m,
            cutoff_depth_m=req.cutoff_depth_m,
            code=req.code,
            scour_depth_m=req.scour_depth_m,
            liquefaction_depth_m=req.liquefaction_depth_m,
            critical_depth_factor=req.critical_depth_factor,
            fos_compression=req.fos_compression,
            fos_uplift=req.fos_uplift,
            overrides=req.overrides,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("pile_capacity", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="pile_capacity",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    finalized["borehole_id"] = profile.borehole_id
    return finalized


@router.post("/pile-group")
def run_pile_group(req: PileGroupRequest, db: Session = Depends(get_db)):
    """Pile Group Analysis -- group efficiency (Converse-Labarre), block failure
    (equivalent pier), pile cap load distribution, and optional equivalent-raft
    settlement. Reuses the same BoreholeProfile as /pile. See
    run_pile_group_analysis()'s module section in pile_calculator.py for scope."""
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == req.borehole_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found.")
    if not profile.layers:
        raise HTTPException(422, "This borehole has no soil layers recorded.")

    try:
        result = run_pile_group_analysis(
            layers=list(profile.layers),
            water_table_depth_m=req.water_table_depth_m if req.water_table_depth_m is not None else profile.water_table_depth_m,
            diameter_m=req.diameter_m,
            pile_length_m=req.pile_length_m,
            cutoff_depth_m=req.cutoff_depth_m,
            code=req.code,
            num_rows=req.num_rows,
            num_cols=req.num_cols,
            spacing_m=req.spacing_m,
            cap_load_t=req.cap_load_t,
            moment_x_t_m=req.moment_x_t_m,
            moment_y_t_m=req.moment_y_t_m,
            pile_behaviour=req.pile_behaviour,
            scour_depth_m=req.scour_depth_m,
            liquefaction_depth_m=req.liquefaction_depth_m,
            critical_depth_factor=req.critical_depth_factor,
            fos_compression=req.fos_compression,
            fos_uplift=req.fos_uplift,
            overrides=req.overrides,
            run_settlement=req.run_settlement,
            settlement_influence_multiplier=req.settlement_influence_multiplier,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("pile_group_analysis", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="pile_group_analysis",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    finalized["borehole_id"] = profile.borehole_id
    return finalized


@router.post("/lateral")
def run_lateral(req: LateralCapacityRequest, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == req.borehole_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found.")
    if not profile.layers:
        raise HTTPException(422, "This borehole has no soil layers recorded.")

    layers = list(profile.layers)
    founding = _founding_layer(layers, req.free_length_above_ground_m)
    overrides = req.overrides or {}

    classification = (getattr(founding, "classification", None) or "").strip().upper()
    if overrides.get("soil_type"):
        soil_type = overrides["soil_type"]
    elif classification:
        soil_type = "cohesive" if classification[0] in ("C", "M") else "cohesionless"
    else:
        soil_type = "cohesive" if founding.compression_index_cc is not None else "cohesionless"

    consolidation_type = overrides.get("consolidation_type", "NCS")

    # Step D (6 Sep 2026, "everything editable" continuation of Steps A+B+C):
    # now per-layer-override-aware via resolve_layer_field(), consistent with
    # every other calculator in this app -- Lateral Capacity only ever
    # resolves ONE founding layer (the pile's soil condition at its
    # embedment depth, per IS:2911's simplified equivalent-cantilever
    # method, not a multi-layer shaft walk like Pile Capacity's skin
    # friction), so a per-layer override here mainly matters for targeting
    # that SPECIFIC founding layer precisely rather than every layer in the
    # borehole -- still a real improvement over the old flat-only form,
    # which could not distinguish "override this pile's founding layer"
    # from "override this value everywhere on the borehole".
    cohesion_t_m2 = None
    if soil_type == "cohesive":
        cohesion_t_m2, _ = resolve_layer_field(layers, founding, "cohesion_t_m2", overrides)

    n_value, _ = resolve_layer_field(layers, founding, "n_value", overrides)

    try:
        result = run_lateral_capacity(
            length_m=None, width_m=req.width_m,
            pile_material_modulus_t_m2=req.pile_material_modulus_t_m2,
            embedded_length_m=req.embedded_length_m,
            free_length_above_ground_m=req.free_length_above_ground_m,
            soil_type=soil_type, consolidation_type=consolidation_type,
            cohesion_t_m2=cohesion_t_m2, n_value=n_value,
            allowable_deflection_pct_dia=req.allowable_deflection_pct_dia,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("lateral_capacity", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="lateral_capacity",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    finalized["borehole_id"] = profile.borehole_id
    finalized["founding_layer"] = f"{founding.from_m}-{founding.to_m}m" + (f" ({founding.classification})" if founding.classification else "")
    return finalized


@router.post("/retaining-wall")
def run_retaining_wall(req: RetainingWallRequest, db: Session = Depends(get_db)):
    """Not borehole-aware (unlike the other calculators here) -- retaining
    wall soil properties are a single backfill/foundation parameter set, per
    the source reference workbook's own Inputs sheet, not a layered borehole
    profile. Geotechnical checks only (Phase 1+2) -- see
    retaining_wall_calculator.py's module docstring for exact scope."""
    try:
        result = run_retaining_wall_analysis(req.model_dump())
    except (ValueError, ZeroDivisionError) as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("retaining_wall_stability", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="retaining_wall_stability",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    return finalized


@router.post("/rock-sbc")
def run_rock_sbc(req: RockBearingCapacityRequest, db: Session = Depends(get_db)):
    """Not borehole-aware (same reasoning as /retaining-wall) -- rock inputs are
    a single parameter set per IS 12070's own methods, not a layered soil
    borehole profile. See rock_bearing_capacity.py's module docstring, in
    particular the source-fidelity note on the Clause 7 (pressuremeter) formula."""
    try:
        result = run_rock_bearing_capacity(req.model_dump())
    except (ValueError, ZeroDivisionError) as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("rock_bearing_capacity", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="rock_bearing_capacity",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    return finalized


@router.post("/ground-improvement")
def run_ground_improvement_endpoint(req: GroundImprovementRequest, db: Session = Depends(get_db)):
    """Runs whichever of the 4 sub-tools (stone column / PVD / vibro-compaction /
    recommendation) have enough inputs -- see ground_improvement.py's module
    docstring for formula sources/confidence per sub-tool."""
    try:
        result = run_ground_improvement(req.model_dump())
    except (ValueError, ZeroDivisionError) as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("ground_improvement", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="ground_improvement",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    return finalized


@router.post("/rock-socket-pile")
def run_rock_socket_pile_endpoint(req: RockSocketPileRequest, db: Session = Depends(get_db)):
    """Safe axial (compression + uplift) capacity of a pile socketed into rock,
    IRC:78 Appendix-5 Cl 9, Method 1 or Method 2 (caller picks via req.method).
    Not borehole-aware (same reasoning as /rock-sbc, /retaining-wall) -- rock
    socket inputs are a single parameter set per borehole, not a layered soil
    profile. See rock_socket_pile.py's module docstring for exactly what's
    implemented and what's deliberately deferred."""
    try:
        result = run_rock_socket_pile(req.model_dump())
    except (ValueError, ZeroDivisionError) as e:
        raise HTTPException(422, str(e))

    finalized = _finalize_result("rock_socket_pile", req.model_dump(), result)
    log = CalculationLog(
        calculator_type="rock_socket_pile",
        inputs_json=json.dumps(req.model_dump()),
        result_json=json.dumps(finalized),
    )
    db.add(log)
    db.commit()

    return finalized


@router.post("/pile/parse-command")
def parse_pile_ai_command(req: PileCommandRequest):
    """Step 6 of the spec: turn a typed command ('Design a 1000mm pile',
    'Use IRC:78') into structured fields the frontend can merge into the
    pile capacity form. Deterministic regex parser, not an LLM call --
    see parse_pile_command's docstring for why."""
    return {"parsed": parse_pile_command(req.text), "borehole_id": req.borehole_id}
