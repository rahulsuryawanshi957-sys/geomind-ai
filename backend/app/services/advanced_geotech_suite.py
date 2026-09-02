"""
Advanced Geotechnical Analysis Suite -- Step 12 (23 Aug 2026).

A unified "pick a Project/Borehole (where relevant), pick an advanced
analysis type, get a full trace" layer over calculation engines already
built and audited in earlier steps -- same pattern as Step 11's
foundation_design_suite.py, applied to a different, adjacent set of
modules. This module integrates -- it does not re-derive -- every engine
it calls.

AUDIT PERFORMED FIRST (per the Step 12 brief), before writing anything:

  - Liquefaction analysis -- ALREADY fully built and wired
    (calculators.py::run_liquefaction_analysis, live at
    POST /api/calculators/liquefaction since before this step, already
    Step 9 validated). Nothing to fix; included in this Suite's catalog
    for a unified picker, reusing the exact same engine call.

  - Consolidation/settlement analysis -- ENGINE EXISTED, NO STANDALONE
    ENDPOINT. calculators.py::run_settlement_multilayer is a mature,
    workbook-verified multi-layer settlement engine, but was only ever
    called internally by the Batch/matrix engine
    (_run_one_batch_case) -- there was no way to run JUST a settlement
    analysis on its own, the same "existing engine, missing endpoint" gap
    Step 11 found for well_foundation. Fixed: a new standalone
    POST /api/calculators/settlement endpoint (own commit, see
    routers/calculators.py) gives it the same direct entry point every
    other calculator already has, PLUS this Suite wraps it for the
    unified picker. The engine function itself was not touched.

  - Slope stability -- AUDITED, DOES NOT EXIST. No factor-of-safety-on-a-
    slip-surface calculator (Bishop/Janbu/Fellenius method of slices, or
    any equivalent) exists anywhere in this codebase. Building one would
    be new calculation-engine work, not integration -- out of scope for
    "do not rebuild or replace working calculations" / "never invent
    missing... formulas". Reported honestly via NOT_AVAILABLE_MODULES.

  - Seepage analysis -- AUDITED, DOES NOT EXIST. No flow-net / Darcy's-law
    / exit-gradient / uplift-pressure calculator exists anywhere in this
    codebase. Same reasoning as slope stability -- reported honestly.

  - Ground improvement -- ALREADY fully built and wired
    (ground_improvement.py::run_ground_improvement, live at
    POST /api/calculators/ground-improvement, already Step 9 validated).
    Confirmed NOT borehole-aware by its own existing design (4
    independent sub-tools -- stone column / PVD / vibro-compaction /
    recommendation -- each takes a self-contained set of design
    parameters, not a soil-layer profile); left that way, matching Step
    11's precedent for retaining_wall (don't force borehole-sourcing onto
    a calculator whose own author explicitly designed it not to need
    one). Included in this Suite's catalog reusing the exact same engine.

  - Rock engineering analysis (incl. Pressuremeter / Plate Load Test) --
    ALREADY fully built and wired. rock_bearing_capacity.py's single
    entry function (run_rock_bearing_capacity, live at
    POST /api/calculators/rock-sbc) already bundles FIVE methods in one
    call -- classification table, RMR, core-strength, Pressuremeter
    (Cl 7.2), and Plate Load Test (Cl 8) -- and already reports the
    governing (minimum) SBC across whichever methods have enough inputs.
    So "Pressuremeter/plate-load/advanced test interpretation" from the
    brief is NOT a separate module to build -- it's already inside this
    one, and was already Step 9 validated. What THIS Suite adds: partial
    borehole auto-sourcing of `rock_type` and `ucs_t_m2` (unit-converted
    from the borehole's stored `ucs_kg_cm2`) from the first recorded rock
    layer, reusing Step 11's `rock_params_from_borehole()` unchanged in
    logic (two new keys added to its return dict, additive only -- see
    that function's docstring). Pressuremeter limit pressure, plate-load
    field readings, RMR, and joint geometry are genuine field-test/design
    values that were never stored on a SoilLayer and remain manual inputs
    -- never invented from something else.

  - Also found and fixed DURING this audit (not a new module, a stale
    label on a working one): `routers/calculators.py`'s
    `PLANNED_CALCULATORS` list -- used by the generic /api/calculators/run
    endpoint to 501-reject anything on it as "not implemented yet" --
    still listed `"lateral_pile"` and `"plate_load_test"`, both of which
    ARE already implemented (lateral capacity has its own /lateral
    endpoint, calculator_type "lateral_capacity"; plate load test is one
    of rock_bearing_capacity's five bundled methods, reachable via
    /rock-sbc) -- just under different calculator_type names / bundled
    into a different endpoint than this stale list assumed. Removed both
    stale entries with a comment explaining where each one actually lives
    now, so /api/calculators/available stops reporting working
    functionality as "planned".

HARD SAFETY RULES (identical to Step 10/11 -- restated here since they're
first-class requirements of THIS module's brief too):
  1. Never invent a missing soil/rock property, formula, or code clause --
     every input is tagged "from borehole data" (with exact source) or
     "from user input"; anything unavailable from either is reported
     missing, never guessed.
  2. If a required input is missing, the calculation engine is NOT called.
  3. Every existing calculation formula runs completely unchanged.
  4. Every response is structured Input -> Assumptions -> Method ->
     Calculation -> Code Reference -> Result -> Warnings (Step 12's own
     brief; same shape as Step 11's Governing Result, renamed slightly
     since "governing" implies a design PASS/FAIL choice that doesn't
     apply to every module here, e.g. liquefaction's result is a
     factor-of-safety profile, not a single governing capacity number).

Same DB-free-core / DB-touching-orchestrator split as ai_advisor.py (Step
10) and foundation_design_suite.py (Step 11), for the same reason: every
function below that only needs a borehole object + user inputs is
directly unit-testable with a SimpleNamespace mock.
"""
from __future__ import annotations

from app.services.calc_validation import check_common_input_ranges

KG_CM2_TO_T_M2 = 10.0  # 1 kg/cm2 = 10 t/m2 -- unit note lives here, not silently baked into a formula elsewhere

MODULE_REGISTRY: dict[str, dict] = {
    "liquefaction": {
        "label": "Liquefaction Potential Analysis",
        "code_reference_key": "liquefaction_analysis",
        "borehole_aware": True,
        "required_user_inputs": ["earthquake_magnitude_mw"],
        "optional_user_inputs": ["earthquake_zone", "pga_g", "overrides"],
        "reuses": "app.services.calculators.run_liquefaction_analysis (same engine the standalone /api/calculators/liquefaction endpoint already uses)",
    },
    "settlement_consolidation": {
        "label": "Consolidation / Settlement Analysis (multi-layer)",
        "code_reference_key": "settlement_multilayer",
        "borehole_aware": True,
        "required_user_inputs": ["length_m", "width_m", "depth_m", "allowable_settlement_mm"],
        "optional_user_inputs": ["consolidation_type", "rigidity_factor", "influence_multiplier",
                                  "include_elastic", "lambda_correction", "elastic_modulus_t_m2",
                                  "shape", "settlement_method"],
        "reuses": "app.services.calculators.run_settlement_multilayer (existed since before Step 12, used internally by Batch Analysis -- this Suite and the new standalone /api/calculators/settlement endpoint are its first direct single-case entry points)",
    },
    "ground_improvement": {
        "label": "Ground Improvement (Stone Columns / PVD / Vibro-compaction / Recommendation)",
        "code_reference_key": "ground_improvement",
        "borehole_aware": False,  # deliberate -- see module docstring above
        "required_user_inputs": [],  # self-selecting: engine itself runs whichever of its 4 sub-tools has enough inputs
        "optional_user_inputs": ["column_dia_m", "sc_spacing_m", "sc_pattern", "stress_ratio_n", "applied_stress_kpa",
                                  "mv_m2_per_kn", "treated_depth_m", "untreated_settlement_mm",
                                  "pvd_spacing_m", "pvd_pattern", "drain_width_mm", "drain_thickness_mm",
                                  "ch_m2_per_year", "cv_m2_per_year", "drainage_path_m", "target_U_percent",
                                  "elapsed_time_years", "fines_content_percent", "d50_mm",
                                  "fs_liquefaction", "predicted_settlement_mm"],
        "reuses": "app.services.ground_improvement.run_ground_improvement (same engine the standalone /api/calculators/ground-improvement endpoint already uses)",
    },
    "rock_engineering": {
        "label": "Rock Bearing Capacity (Classification / RMR / Core Strength / Pressuremeter / Plate Load Test)",
        "code_reference_key": "rock_bearing_capacity",
        "borehole_aware": True,  # partial -- see module docstring above
        "required_user_inputs": [],  # self-selecting: engine runs whichever of its 5 methods has enough inputs
        "optional_user_inputs": ["rock_type", "rmr", "ucs_t_m2", "joint_spacing_cm", "joint_aperture_mm",
                                  "joint_filled_with_soil", "footing_width_cm", "limit_pressure_t_m2",
                                  "gamma_t_m3", "depth_m", "footing_radius_m", "plate_load_field_value_t_m2",
                                  "correction_factor"],
        "reuses": "app.services.rock_bearing_capacity.run_rock_bearing_capacity (same engine the standalone /api/calculators/rock-sbc endpoint already uses; bundles classification/RMR/core-strength/pressuremeter/plate-load-test already)",
    },
}

NOT_AVAILABLE_MODULES: dict[str, str] = {
    "slope_stability": (
        "Not built yet. No slope-stability calculator (e.g. Bishop/Janbu/Fellenius method of slices, "
        "or any factor-of-safety-on-a-slip-surface engine) exists anywhere in this codebase currently -- "
        "this would be new calculation-engine work, not an integration gap like several other modules here."
    ),
    "seepage_analysis": (
        "Not built yet. No seepage/flow-net calculator (Darcy's-law flow rate, exit gradient, uplift "
        "pressure under a structure, etc.) exists anywhere in this codebase currently -- same as slope "
        "stability, this would be new calculation-engine work, not integration."
    ),
}


def list_modules() -> dict:
    """Full catalog for an Advanced Geotechnical Analysis landing screen --
    what's available and what isn't, with an honest reason for each
    unavailable one."""
    return {
        "available": {
            key: {"label": m["label"], "borehole_aware": m["borehole_aware"],
                  "required_user_inputs": m["required_user_inputs"],
                  "optional_user_inputs": m["optional_user_inputs"]}
            for key, m in MODULE_REGISTRY.items()
        },
        "not_available": NOT_AVAILABLE_MODULES,
    }


# ---------------------------------------------------------------------------
# Per-module runners -- each takes (borehole_or_None, merged_inputs) and
# returns the real engine's result dict unchanged, or raises ValueError/
# ZeroDivisionError (caught by the orchestrator, surfaced as an explicit
# error, never hidden).
# ---------------------------------------------------------------------------

def _run_liquefaction(borehole, inputs: dict) -> dict:
    from app.services.calculators import run_liquefaction_analysis
    return run_liquefaction_analysis(
        layers=list(borehole.layers),
        earthquake_magnitude_mw=inputs["earthquake_magnitude_mw"],
        earthquake_zone=inputs.get("earthquake_zone"),
        pga_g=inputs.get("pga_g"),
        water_table_depth_m=inputs.get("water_table_depth_m") or getattr(borehole, "water_table_depth_m", None),
        overrides=inputs.get("overrides"),
    )


def _run_settlement_consolidation(borehole, inputs: dict) -> dict:
    from app.services.calculators import run_settlement_multilayer
    return run_settlement_multilayer(
        layers=list(borehole.layers),
        length_m=inputs["length_m"], width_m=inputs["width_m"], depth_m=inputs["depth_m"],
        allowable_settlement_mm=inputs["allowable_settlement_mm"],
        rigidity_factor=inputs.get("rigidity_factor", 1.0),
        influence_multiplier=inputs.get("influence_multiplier", 1.5),
        consolidation_type=inputs.get("consolidation_type", "NCS"),
        include_elastic=inputs.get("include_elastic", False),
        lambda_correction=inputs.get("lambda_correction"),
        elastic_modulus_t_m2=inputs.get("elastic_modulus_t_m2"),
        water_table_depth_m=inputs.get("water_table_depth_m") or getattr(borehole, "water_table_depth_m", None),
        shape=inputs.get("shape", "square"),
        settlement_method=inputs.get("settlement_method"),
    )


def _run_ground_improvement(borehole, inputs: dict) -> dict:
    from app.services.ground_improvement import run_ground_improvement
    return run_ground_improvement(inputs)


def _run_rock_engineering(borehole, inputs: dict) -> dict:
    from app.services.rock_bearing_capacity import run_rock_bearing_capacity
    return run_rock_bearing_capacity(inputs)


MODULE_RUNNERS = {
    "liquefaction": _run_liquefaction,
    "settlement_consolidation": _run_settlement_consolidation,
    "ground_improvement": _run_ground_improvement,
    "rock_engineering": _run_rock_engineering,
}


# ---------------------------------------------------------------------------
# Borehole auto-sourcing -- reuses Step 11's rock_params_from_borehole()
# unchanged (two additive keys, see that function's own docstring) rather
# than writing a second rock-layer lookup.
# ---------------------------------------------------------------------------

def rock_engineering_auto_source(layers: list) -> dict:
    """rock_type + ucs_t_m2 (unit-converted from stored ucs_kg_cm2) from the
    borehole's first recorded rock layer -- everything else rock-sbc can use
    (RMR, joint geometry, pressuremeter, plate-load) is a field-test/design
    value not stored on a SoilLayer, so it is deliberately NOT auto-sourced
    here; returns {} (nothing to suggest) rather than guessing at those."""
    from app.services.foundation_design_suite import rock_params_from_borehole

    rock = rock_params_from_borehole(layers)
    if not rock:
        return {}
    auto: dict = {}
    if rock["rock_type"]["value"] is not None:
        auto["rock_type"] = rock["rock_type"]
    ucs_kgcm2 = rock["ucs_kg_cm2"]["value"]
    if ucs_kgcm2 is not None:
        auto["ucs_t_m2"] = {
            "value": round(ucs_kgcm2 * KG_CM2_TO_T_M2, 2),
            "source": rock["ucs_kg_cm2"]["source"] + f" (converted: {ucs_kgcm2} kg/cm2 x {KG_CM2_TO_T_M2} = ucs_t_m2)",
        }
    return auto


# ---------------------------------------------------------------------------
# Response assembly -- pure function. Builds the Input / Assumptions /
# Method / Calculation / Code Reference / Result / Warnings structure the
# Step 12 brief asked for.
# ---------------------------------------------------------------------------

def assemble_module_response(
    module_key: str,
    project_data_basis: dict | None,
    user_inputs: dict,
    auto_sourced: dict | None,
    missing: list[str],
    engine_output: dict | None,
    engine_error: str | None,
    code_reference: dict | None,
) -> dict:
    module = MODULE_REGISTRY.get(module_key)
    if not module:
        return {
            "module": module_key,
            "status": "not_available",
            "note": NOT_AVAILABLE_MODULES.get(module_key, "This analysis type is not in the Suite's module registry."),
        }

    status = "ok"
    if missing:
        status = "missing_data"
    elif engine_error:
        status = "calculation_error"
    elif engine_output is not None:
        status = "calculated"

    warnings = list((engine_output or {}).get("warnings", []) or [])
    # Audit-B2 fix (31 Aug 2026 full-codebase audit finding B2) -- same
    # fix/reasoning as foundation_design_suite.py's own assemble_module_
    # response: this Suite never ran user_inputs through the shared
    # implausible-value checker every /api/calculators/* endpoint already
    # gets. Uses the same already-tested function, adds to the warnings
    # list already being assembled here, changes no existing warning.
    warnings += check_common_input_ranges(user_inputs)
    if module_key == "ground_improvement" and engine_output and engine_output.get("errors"):
        # run_ground_improvement's own convention: partial success across its
        # 4 independent sub-tools is reported via an `errors` list alongside
        # whichever sub-tools DID compute, rather than an all-or-nothing
        # raise -- surfaced here as warnings so a partial result isn't
        # mistaken for a fully clean one.
        warnings.extend(f"Not computed: {e}" for e in engine_output["errors"])
    if module_key == "ground_improvement":
        warnings.append(
            "This module is not auto-sourced from borehole data by design (4 independent sub-tools, each its "
            "own self-contained design parameters, matching the existing engine's own structure) -- inputs above "
            "must be entered manually even when a project/borehole is selected."
        )
    if module_key == "rock_engineering":
        warnings.append(
            "Only rock_type and ucs_t_m2 are auto-sourced from a borehole's rock layer (when one is recorded). "
            "RMR, joint geometry, pressuremeter limit pressure, and plate-load readings are field-test/design "
            "values not stored on a soil layer and must be entered manually."
        )

    return {
        "module": module_key,
        "label": module["label"],
        "status": status,
        # 1. Input
        "input": {
            "user_provided": user_inputs,
            "auto_sourced_from_borehole": auto_sourced,
        },
        # 2. Assumptions
        "assumptions": {
            "reused_engine": module["reuses"],
            "project_data_basis": project_data_basis,
        },
        # 3. Method
        "method": f"Ran the existing, unmodified engine: {module['reuses']}.",
        # 4. Calculation
        "calculation": {"full_output": engine_output} if engine_output else None,
        # 5. Code Reference
        "code_reference": code_reference,
        # 6. Result
        "result": engine_output if engine_output and not engine_error else None,
        # 7. Warnings
        "warnings": warnings,
        "missing_inputs": missing,
        "error": engine_error,
    }


# ---------------------------------------------------------------------------
# DB orchestration -- lazy imports, same convention as ai_advisor.py /
# foundation_design_suite.py.
# ---------------------------------------------------------------------------

def run_advanced_geotech_analysis(
    db,
    module_key: str,
    user_inputs: dict,
    project_id: str | None = None,
    borehole_id: str | None = None,
) -> dict:
    from app.models import BoreholeProfile
    from app.services.code_reference import build_code_reference
    from app.services.ai_advisor import borehole_data_basis  # reuse Step 10's borehole summary, not a second one

    if module_key in NOT_AVAILABLE_MODULES:
        return assemble_module_response(module_key, None, user_inputs, None, [], None, None, None)
    if module_key not in MODULE_REGISTRY:
        raise ValueError(f"Unknown advanced geotech module '{module_key}'. See list_modules() for what's available.")

    module = MODULE_REGISTRY[module_key]
    borehole = None
    project_data_basis = None
    if borehole_id:
        borehole = db.query(BoreholeProfile).filter(BoreholeProfile.id == borehole_id).first()
    elif project_id:
        boreholes = db.query(BoreholeProfile).filter(BoreholeProfile.project_id == project_id).all()
        if len(boreholes) == 1:
            borehole = boreholes[0]
    if borehole:
        project_data_basis = borehole_data_basis(borehole)

    auto_sourced: dict = {}
    if module["borehole_aware"] and borehole and module_key == "rock_engineering":
        auto_sourced = rock_engineering_auto_source(list(borehole.layers))
    # liquefaction and settlement_consolidation don't pre-merge auto-sourced
    # scalar inputs the way shallow_foundation/rock_socket_pile did in Step
    # 11 -- their engines take `layers`/`water_table_depth_m` directly (see
    # the runners above), so there's nothing to show as a separate
    # "auto_sourced" merge for those two; the borehole's own data enters via
    # `assumptions.project_data_basis` instead, same as every module here.

    merged = {}
    for key, entry in auto_sourced.items():
        if isinstance(entry, dict) and "value" in entry:
            merged[key] = entry["value"]
    merged.update({k: v for k, v in user_inputs.items() if v is not None})

    missing = []
    for req in module["required_user_inputs"]:
        if merged.get(req) is None:
            missing.append(req)
    if module["borehole_aware"] and module_key in ("liquefaction", "settlement_consolidation") and not borehole:
        missing.insert(0, "a Project/Borehole selection (required -- this module reads the borehole's own soil layers)")
    if module_key == "liquefaction" and not missing:
        if merged.get("earthquake_zone") is None and merged.get("pga_g") is None:
            missing.append("earthquake_zone OR pga_g (at least one is required to determine peak ground acceleration)")

    engine_output = None
    engine_error = None
    code_reference = None
    if not missing:
        try:
            engine_output = MODULE_RUNNERS[module_key](borehole, merged)
            code_reference = build_code_reference(module["code_reference_key"], merged)
        except (ValueError, ZeroDivisionError) as e:
            engine_error = str(e)

    return assemble_module_response(
        module_key=module_key, project_data_basis=project_data_basis, user_inputs=user_inputs,
        auto_sourced=auto_sourced or None, missing=missing, engine_output=engine_output,
        engine_error=engine_error, code_reference=code_reference,
    )
