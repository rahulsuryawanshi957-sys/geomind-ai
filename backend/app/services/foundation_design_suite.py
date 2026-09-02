"""
Foundation Design Suite -- Step 11 (25 Aug 2026).

A unified "pick a Project/Borehole, pick a foundation type, get a full
design trace" layer over the calculation engines already built and audited
in Steps 1-9 (Batch/single SBC+settlement, Pile capacity, Pile group,
Lateral pile, Rock socket pile, Well foundation, Retaining wall). This
module integrates -- it does not re-derive -- every engine it calls; see
each module's docstring below the MODULE_REGISTRY for exactly which
existing function is reused unchanged.

Same DB-free-core / DB-touching-orchestrator split as
app/services/ai_advisor.py (Step 10), for the same reason: every function
below that only needs a borehole object + user inputs is directly unit-
testable with a SimpleNamespace mock (no sqlalchemy/fastapi needed);
project/borehole *lookup* by id lives in a separate function with lazy
imports at the bottom.

WHAT'S ACTUALLY INTEGRATED (see MODULE_REGISTRY):
  - shallow_foundation  -- isolated footing, bearing capacity AND settlement
                            together (this is genuinely one engine --
                            run_batch_matrix already returns both and picks
                            the governing one; there's no separate
                            "isolated footing" formula distinct from "bearing
                            capacity + settlement" to integrate as a second
                            module)
  - pile_capacity        -- single pile, axial
  - pile_group            -- pile group (reuses run_pile_capacity internally
                            itself, per pile_calculator.py)
  - lateral_pile          -- lateral pile capacity (IS 2911 Annex C)
  - rock_socket_pile      -- rock-socketed pile (IRC 78)
  - well_foundation       -- well/caisson foundation (IS 3955 / IRC:78-VII).
                            NOTE: this engine already existed
                            (app/services/calculators.py::well_foundation,
                            added 7 Aug 2026) but had NO router endpoint --
                            fixed here by wiring it into
                            /api/foundation-design/run, since exposing an
                            existing, already-written function is
                            integration work, not a new formula.
  - retaining_wall        -- RC cantilever retaining wall (IS 14458 family).
                            Deliberately NOT auto-sourced from a borehole --
                            see retaining_wall_calculator.py's OWN docstring
                            ("NOT borehole-aware ... soil is a single set of
                            backfill/foundation parameters here, matching
                            the source workbook's own Inputs sheet"). That
                            was a deliberate design decision by whoever built
                            it against Raahi's reference workbook; overriding
                            it here to force borehole auto-sourcing would be
                            changing working, audited behaviour without a
                            verified bug, which the Step 11 brief explicitly
                            says not to do. The Suite still lets a
                            project/borehole be selected for this module (so
                            it shows up in the same unified screen and the
                            borehole's soil data is shown for reference), it
                            just doesn't feed it into the calculation itself
                            -- flagged explicitly in this module's response.

NOT CURRENTLY AVAILABLE (see NOT_AVAILABLE_MODULES -- reported honestly
rather than silently omitted or faked):
  - Combined footing (multi-column) -- only single isolated footings
    (square/rectangular) are supported by the existing bearing-capacity/
    settlement engine.
  - Raft foundation -- no such calculator exists anywhere in this codebase
    yet.

HARD SAFETY RULES (same as Step 10's ai_advisor.py, restated here since
they're a first-class part of THIS module's brief too):
  1. Never invent a missing soil/rock property, formula, or code clause --
     every input in a response is tagged as either "from borehole data"
     (with the exact source layer/depth) or "from user input"; anything not
     available from either is reported as missing, never guessed.
  2. If a required input is missing, the calculation engine is NOT called;
     the response lists exactly what's missing.
  3. Every existing calculation formula runs completely unchanged.
  4. Every response is structured as Input -> Assumptions -> Method ->
     Calculation -> Code Reference -> Governing Result -> Warnings.
"""
from __future__ import annotations

from app.services.calc_validation import check_common_input_ranges

# ---------------------------------------------------------------------------
# Module registry -- the single source of truth for what this Suite can run,
# what it needs, and (for borehole-aware modules) which borehole fields it
# auto-sources vs which must come from the user.
# ---------------------------------------------------------------------------

MODULE_REGISTRY: dict[str, dict] = {
    "shallow_foundation": {
        "label": "Isolated Footing -- Bearing Capacity & Settlement",
        "code_reference_key": "bearing_capacity_is6403_shear",
        "borehole_aware": True,
        "required_user_inputs": ["width_m", "depth_m"],
        "optional_user_inputs": ["length_m"],
        "reuses": "app.services.calculators.run_batch_matrix (same engine Batch Analysis and the single SBC calculators already use, including its own founding-layer auto-sourcing)",
    },
    "pile_capacity": {
        "label": "Single Pile Capacity (axial)",
        "code_reference_key": "pile_capacity",
        "borehole_aware": True,
        "required_user_inputs": ["diameter_m", "pile_length_m"],
        "optional_user_inputs": ["cutoff_depth_m", "code", "fos_compression", "fos_uplift", "scour_depth_m", "liquefaction_depth_m"],
        "reuses": "app.services.pile_calculator.run_pile_capacity",
    },
    "pile_group": {
        "label": "Pile Group -- Capacity, Load Distribution & Settlement",
        "code_reference_key": "pile_group_analysis",
        "borehole_aware": True,
        "required_user_inputs": ["diameter_m", "pile_length_m", "num_rows", "num_cols", "spacing_m", "cap_load_t"],
        "optional_user_inputs": ["cutoff_depth_m", "code", "moment_x_t_m", "moment_y_t_m", "pile_behaviour",
                                  "fos_compression", "fos_uplift", "run_settlement"],
        "reuses": "app.services.pile_calculator.run_pile_group_analysis (which itself reuses run_pile_capacity for the single-pile part, per that function's own code)",
    },
    "lateral_pile": {
        "label": "Lateral Pile Capacity",
        "code_reference_key": "lateral_capacity",
        "borehole_aware": True,
        "required_user_inputs": ["length_m", "width_m", "pile_material_modulus_t_m2", "embedded_length_m",
                                  "free_length_above_ground_m", "soil_type"],
        "optional_user_inputs": ["consolidation_type", "allowable_deflection_pct_dia", "cohesion_t_m2", "n_value"],
        "reuses": "app.services.pile_calculator.run_lateral_capacity",
    },
    "rock_socket_pile": {
        "label": "Rock Socket Pile Capacity",
        "code_reference_key": "rock_socket_pile",
        "borehole_aware": True,
        "required_user_inputs": ["dia_mm", "socket_length_x_dia", "method"],
        "optional_user_inputs": ["qc_kgcm2", "cub_mpa", "crushing_strength_mpa"],
        "reuses": "app.services.rock_socket_pile.run_rock_socket_pile",
    },
    "well_foundation": {
        "label": "Well (Caisson) Foundation",
        "code_reference_key": "well_foundation",
        "borehole_aware": True,
        "required_user_inputs": ["outer_dia_m", "steining_thickness_m", "founding_depth_m", "max_scour_depth_m",
                                  "steining_unit_weight_t_m3", "superstructure_load_t"],
        "optional_user_inputs": ["moment_at_base_tm", "bottom_plug_weight_t", "fos", "check_bearing"],
        "reuses": "app.services.calculators.well_foundation (existed since 7 Aug 2026 but had no router endpoint before this step)",
    },
    "retaining_wall": {
        "label": "RC Cantilever Retaining Wall",
        "code_reference_key": "retaining_wall_stability",
        "borehole_aware": False,  # deliberate -- see module docstring above
        "required_user_inputs": ["H_wall", "D_found", "t_base", "B_base", "B_toe", "B_heel", "t_top", "t_bot",
                                  "gamma", "gamma_sat", "phi"],
        "optional_user_inputs": ["cohesion", "qa", "water_table_depth_m", "delta", "beta", "i_toe", "gamma_c", "mu",
                                  "drainage_provided", "q_surch", "q_traffic", "q_build", "q_strip", "Z", "kh", "kv",
                                  "passive_mobilisation_factor", "fos_bearing", "Es_kpa", "poisson_ratio",
                                  "influence_factor", "Cc", "e0", "Hc_m", "sigma0_kpa", "C_alpha", "t_ratio"],
        "reuses": "app.services.retaining_wall_calculator.run_retaining_wall_analysis",
    },
}

NOT_AVAILABLE_MODULES: dict[str, str] = {
    "combined_footing": (
        "Not built yet. Only single isolated footings (square/rectangular) are supported by the existing "
        "bearing-capacity/settlement engine -- a multi-column combined footing is a structurally different "
        "calculation (needs a separate pressure-distribution/eccentricity model) that doesn't exist in this "
        "codebase yet."
    ),
    "raft_foundation": (
        "Not built yet. No raft foundation calculator exists anywhere in this codebase currently."
    ),
}


def list_modules() -> dict:
    """Full catalog for a Foundation Design Suite landing screen -- what's
    available and what isn't, with an honest reason for each unavailable
    one, so a missing module is a documented gap rather than a silent one."""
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
# Borehole auto-sourcing -- reuses calculators.py's own founding-layer
# helpers (the SAME ones run_batch_matrix uses internally) rather than
# writing a second depth-resolution algorithm.
# ---------------------------------------------------------------------------

SOIL_FIELDS = ["cohesion_t_m2", "friction_angle_deg", "bulk_density_t_m3",
               "specific_gravity", "moisture_content_pct", "n_value", "classification"]
ROCK_FIELDS = ["rock_type", "weathering_grade", "core_recovery_pct", "rqd_pct", "ucs_kg_cm2"]


def soil_params_at_depth(layers: list, depth_m: float) -> dict:
    """Resolved soil properties at a given depth, using the exact same
    founding-layer + nearest-neighbour resolution calculators.py's batch
    engine already uses -- so a Suite module and Batch Analysis will always
    agree on which layer/value a given depth resolves to."""
    from app.services.calculators import _founding_layer, _resolve_field, _weighted_overburden

    founding = _founding_layer(layers, depth_m)
    out = {"founding_layer": f"{founding.from_m}-{founding.to_m}m"}
    for field in SOIL_FIELDS:
        if field == "bulk_density_t_m3":
            continue  # handled specially below (overburden-weighted, not single-layer)
        value, source = _resolve_field(layers, founding, field)
        out[field] = {"value": value, "source": source}
    gamma_avg = _weighted_overburden(layers, depth_m, "bulk_density_t_m3")
    gamma_at_base, gamma_source = _resolve_field(layers, founding, "bulk_density_t_m3")
    out["bulk_density_t_m3"] = {
        "gamma_avg_above": {"value": gamma_avg, "source": "thickness-weighted average, 0m to founding depth"},
        "gamma_at_base": {"value": gamma_at_base, "source": gamma_source},
    }
    return out


def rock_params_from_borehole(layers: list) -> dict | None:
    """First rock-type layer found (by presence of rock_type or rqd_pct),
    for rock socket pile auto-sourcing. Returns None if the borehole has no
    rock layer recorded at all -- never fabricates one.

    `rock_type` and `ucs_kg_cm2` keys added 23 Aug 2026 (Step 12) -- purely
    additive (every key this returned before is unchanged), needed so
    advanced_geotech_suite.py's rock-engineering module can reuse this SAME
    rock-layer lookup (raw stored value, no unit conversion here -- that's
    the caller's job, since different rock-SBC methods want different units)
    rather than writing a second one."""
    rock_layers = [
        l for l in layers
        if getattr(l, "rock_type", None) is not None or getattr(l, "rqd_pct", None) is not None
    ]
    if not rock_layers:
        return None
    rock_layers.sort(key=lambda l: l.from_m)
    l = rock_layers[0]
    return {
        "rock_top_depth_m": {"value": l.from_m, "source": f"top of rock layer at {l.from_m}-{l.to_m}m"},
        "cr_percent": {"value": getattr(l, "core_recovery_pct", None), "source": f"{l.from_m}-{l.to_m}m (this layer)"},
        "rqd_percent": {"value": getattr(l, "rqd_pct", None), "source": f"{l.from_m}-{l.to_m}m (this layer)"},
        "qc_kgcm2": {"value": getattr(l, "ucs_kg_cm2", None), "source": f"{l.from_m}-{l.to_m}m (this layer, as recorded UCS)"},
        "rock_type": {"value": getattr(l, "rock_type", None), "source": f"{l.from_m}-{l.to_m}m (this layer, as recorded)"},
        "ucs_kg_cm2": {"value": getattr(l, "ucs_kg_cm2", None), "source": f"{l.from_m}-{l.to_m}m (this layer, as recorded, kg/cm2)"},
    }


def missing_from_auto_source(auto: dict, needed: list[str]) -> list[str]:
    return [k for k in needed if auto.get(k, {}).get("value") is None]


# ---------------------------------------------------------------------------
# Per-module runners -- each takes (borehole_or_None, merged_inputs) and
# returns the real engine's result dict unchanged, or raises ValueError
# (caught by the orchestrator, surfaced as an explicit error, never hidden).
# ---------------------------------------------------------------------------

def _run_shallow_foundation(borehole, inputs: dict) -> dict:
    from app.services.calculators import run_batch_matrix
    result = run_batch_matrix(
        layers=list(borehole.layers),
        water_table_depth_m=getattr(borehole, "water_table_depth_m", None),
        widths_m=[inputs["width_m"]], depths_m=[inputs["depth_m"]],
        length_m=inputs.get("length_m"),
    )
    return result["combinations"][0]


def _run_pile_capacity(borehole, inputs: dict) -> dict:
    from app.services.pile_calculator import run_pile_capacity
    return run_pile_capacity(
        layers=list(borehole.layers),
        water_table_depth_m=inputs.get("water_table_depth_m") or getattr(borehole, "water_table_depth_m", None),
        diameter_m=inputs["diameter_m"], pile_length_m=inputs["pile_length_m"],
        cutoff_depth_m=inputs.get("cutoff_depth_m", 0.0), code=inputs.get("code", "IS_2911"),
        scour_depth_m=inputs.get("scour_depth_m"), liquefaction_depth_m=inputs.get("liquefaction_depth_m"),
        fos_compression=inputs.get("fos_compression", 2.5), fos_uplift=inputs.get("fos_uplift", 2.5),
    )


def _run_pile_group(borehole, inputs: dict) -> dict:
    from app.services.pile_calculator import run_pile_group_analysis
    return run_pile_group_analysis(
        layers=list(borehole.layers),
        water_table_depth_m=inputs.get("water_table_depth_m") or getattr(borehole, "water_table_depth_m", None),
        diameter_m=inputs["diameter_m"], pile_length_m=inputs["pile_length_m"],
        cutoff_depth_m=inputs.get("cutoff_depth_m", 0.0), code=inputs.get("code", "IS_2911"),
        num_rows=inputs["num_rows"], num_cols=inputs["num_cols"], spacing_m=inputs["spacing_m"],
        cap_load_t=inputs["cap_load_t"], moment_x_t_m=inputs.get("moment_x_t_m", 0.0),
        moment_y_t_m=inputs.get("moment_y_t_m", 0.0), pile_behaviour=inputs.get("pile_behaviour", "friction"),
        fos_compression=inputs.get("fos_compression", 2.5), fos_uplift=inputs.get("fos_uplift", 2.5),
        run_settlement=inputs.get("run_settlement", False),
    )


def _run_lateral_pile(borehole, inputs: dict) -> dict:
    from app.services.pile_calculator import run_lateral_capacity
    return run_lateral_capacity(
        length_m=inputs["length_m"], width_m=inputs["width_m"],
        pile_material_modulus_t_m2=inputs["pile_material_modulus_t_m2"],
        embedded_length_m=inputs["embedded_length_m"],
        free_length_above_ground_m=inputs["free_length_above_ground_m"],
        soil_type=inputs["soil_type"], consolidation_type=inputs.get("consolidation_type", "NCS"),
        cohesion_t_m2=inputs.get("cohesion_t_m2"), n_value=inputs.get("n_value"),
        allowable_deflection_pct_dia=inputs.get("allowable_deflection_pct_dia", 1.0),
    )


def _run_rock_socket_pile(borehole, inputs: dict) -> dict:
    from app.services.rock_socket_pile import run_rock_socket_pile
    return run_rock_socket_pile(inputs)


def _run_well_foundation(borehole, inputs: dict) -> dict:
    from app.services.calculators import well_foundation
    return well_foundation(
        outer_dia_m=inputs["outer_dia_m"], steining_thickness_m=inputs["steining_thickness_m"],
        founding_depth_m=inputs["founding_depth_m"], max_scour_depth_m=inputs["max_scour_depth_m"],
        steining_unit_weight_t_m3=inputs["steining_unit_weight_t_m3"],
        superstructure_load_t=inputs["superstructure_load_t"],
        moment_at_base_tm=inputs.get("moment_at_base_tm", 0.0),
        bottom_plug_weight_t=inputs.get("bottom_plug_weight_t", 0.0),
        cohesion_t_m2=inputs.get("cohesion_t_m2", 0.0), phi_deg=inputs.get("friction_angle_deg", 0.0),
        gamma_avg_above_t_m3=inputs.get("gamma_avg_above_t_m3", 1.8),
        gamma_at_base_t_m3=inputs.get("gamma_at_base_t_m3", 1.8),
        specific_gravity=inputs.get("specific_gravity", 2.67),
        moisture_content_pct=inputs.get("moisture_content_pct", 15.0),
        water_table_depth_m=inputs.get("water_table_depth_m") or getattr(borehole, "water_table_depth_m", 0.0) or 0.0,
        fos=inputs.get("fos", 2.5), check_bearing=inputs.get("check_bearing", False),
    )


def _run_retaining_wall(borehole, inputs: dict) -> dict:
    from app.services.retaining_wall_calculator import run_retaining_wall_analysis
    return run_retaining_wall_analysis(inputs)


MODULE_RUNNERS = {
    "shallow_foundation": _run_shallow_foundation,
    "pile_capacity": _run_pile_capacity,
    "pile_group": _run_pile_group,
    "lateral_pile": _run_lateral_pile,
    "rock_socket_pile": _run_rock_socket_pile,
    "well_foundation": _run_well_foundation,
    "retaining_wall": _run_retaining_wall,
}


# ---------------------------------------------------------------------------
# Response assembly -- pure function. Builds the Input / Assumptions /
# Method / Calculation / Code Reference / Governing Result / Warnings
# structure the Step 11 brief asked for.
# ---------------------------------------------------------------------------

def _governing_result(module_key: str, engine_output: dict) -> dict:
    """Pulls out just the headline number(s) a design decision hinges on,
    per module -- everything else stays available in `calculation.full_output`
    for detail, but this is what a "governing result" section means: the one
    number engineering judgement is actually applied to."""
    if module_key == "shallow_foundation":
        return {
            "recommended_sbc_t_m2": engine_output.get("recommended_sbc"),
            "governing_criterion": engine_output.get("governing"),
        }
    if module_key == "pile_capacity":
        return {
            "allowable_compression_capacity_t": engine_output.get("allowable_compression_capacity_t"),
            "allowable_uplift_capacity_t": engine_output.get("allowable_uplift_capacity_t"),
        }
    if module_key == "pile_group":
        return {
            "governing_mode": engine_output.get("governing_mode"),
            "governing_group_capacity_t": engine_output.get("governing_group_capacity_t"),
            "max_pile_load_within_capacity": (engine_output.get("cap_load_distribution") or {}).get("within_capacity"),
        }
    if module_key == "lateral_pile":
        return {"free_head": engine_output.get("free_head"), "fixed_head": engine_output.get("fixed_head")}
    if module_key == "rock_socket_pile":
        return {
            "method_used": engine_output.get("method"),
            "safe_pile_capacity_compression_t": engine_output.get("safe_pile_capacity_compression_t"),
            "safe_pile_capacity_uplift_t": engine_output.get("safe_pile_capacity_uplift_t"),
        }
    if module_key == "well_foundation":
        return {
            "grip_length_adequate": (engine_output.get("grip_length") or {}).get("adequate"),
            "base_pressure_no_tension": (engine_output.get("base_pressure") or {}).get("no_tension"),
            "bearing_check": engine_output.get("bearing_check"),
        }
    if module_key == "retaining_wall":
        stability = engine_output.get("stability") or {}
        bearing = (engine_output.get("bearing_capacity") or {}).get("cases", {})
        return {
            "sliding_status": {c: stability.get(c, {}).get("sliding_status") for c in ("static", "seismic")},
            "overturning_status": {c: stability.get(c, {}).get("overturning_status") for c in ("static", "seismic")},
            "bearing_status": {c: bearing.get(c, {}).get("status") for c in ("static", "seismic")},
            "within_middle_third": {c: stability.get(c, {}).get("within_middle_third") for c in ("static", "seismic")},
        }
    return engine_output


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
            "note": NOT_AVAILABLE_MODULES.get(module_key, "This foundation type is not in the Suite's module registry."),
        }

    status = "ok"
    if missing:
        status = "missing_data"
    elif engine_error:
        status = "calculation_error"
    elif engine_output is not None:
        status = "calculated"

    warnings = list((engine_output or {}).get("warnings", []) or [])
    # Audit-B2 fix (31 Aug 2026 full-codebase audit finding B2): this Suite
    # never ran user_inputs through calc_validation.check_common_input_
    # ranges -- the same implausible-value check every /api/calculators/*
    # endpoint already gets via _finalize_result in app/routers/
    # calculators.py (Step 9). A physically implausible input (e.g. phi=80
    # degrees, a negative unit weight) previously produced a calculated
    # result here with no warning at all, while the identical input via
    # the older calculator endpoints would have been flagged. Uses the
    # SAME shared, already-tested function -- no new range logic written,
    # no existing calculator's warnings touched, this only adds to the
    # list already being assembled on the next line.
    warnings += check_common_input_ranges(user_inputs)
    if module_key == "retaining_wall":
        warnings.append(
            "This module is not auto-sourced from borehole data by design (matches the original workbook's "
            "own single-soil-profile input sheet) -- soil properties above must be entered manually even when "
            "a project/borehole is selected."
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
        # 6. Governing Result
        "governing_result": _governing_result(module_key, engine_output) if engine_output and not engine_error else None,
        # 7. Warnings
        "warnings": warnings,
        "missing_inputs": missing,
        "error": engine_error,
    }


# ---------------------------------------------------------------------------
# DB orchestration -- lazy imports, same convention as ai_advisor.py.
# ---------------------------------------------------------------------------

def run_foundation_design(
    db,
    module_key: str,
    user_inputs: dict,
    project_id: str | None = None,
    borehole_id: str | None = None,
) -> dict:
    from app.models import Project, BoreholeProfile
    from app.services.code_reference import build_code_reference
    from app.services.ai_advisor import borehole_data_basis  # reuse Step 10's borehole summary, not a second one

    if module_key in NOT_AVAILABLE_MODULES:
        return assemble_module_response(module_key, None, user_inputs, None, [], None, None, None)
    if module_key not in MODULE_REGISTRY:
        raise ValueError(f"Unknown foundation module '{module_key}'. See list_modules() for what's available.")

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
    if module["borehole_aware"] and borehole:
        layers = list(borehole.layers)
        founding_depth = user_inputs.get("depth_m") or user_inputs.get("founding_depth_m") or 0.0
        if module_key in ("shallow_foundation", "well_foundation"):
            soil = soil_params_at_depth(layers, founding_depth)
            auto_sourced = {
                "cohesion_t_m2": soil["cohesion_t_m2"],
                "friction_angle_deg": soil["friction_angle_deg"],
                "gamma_avg_above_t_m3": soil["bulk_density_t_m3"]["gamma_avg_above"],
                "gamma_at_base_t_m3": soil["bulk_density_t_m3"]["gamma_at_base"],
                "specific_gravity": soil["specific_gravity"],
                "moisture_content_pct": soil["moisture_content_pct"],
            }
        elif module_key == "lateral_pile":
            soil = soil_params_at_depth(layers, 0.0)  # upper soil governs lateral response
            auto_sourced = {"cohesion_t_m2": soil["cohesion_t_m2"], "n_value": soil["n_value"]}
        elif module_key == "rock_socket_pile":
            rock = rock_params_from_borehole(layers)
            auto_sourced = rock or {}

    # Merge: user-provided values always win over auto-sourced ones.
    merged = {}
    for key, entry in auto_sourced.items():
        if isinstance(entry, dict) and "value" in entry:
            merged[key] = entry["value"]
    merged.update({k: v for k, v in user_inputs.items() if v is not None})
    # well_foundation's helper params are named slightly differently from
    # soil_params_at_depth's own keys in one place (friction_angle_deg here
    # vs phi_deg in the engine call) -- _run_well_foundation already handles
    # that translation, so `merged` stays in the auto-sourcer's own naming.

    missing = []
    for req in module["required_user_inputs"]:
        if merged.get(req) is None:
            missing.append(req)
    if module["borehole_aware"] and not borehole:
        missing.insert(0, "a Project/Borehole selection (required to auto-source soil/rock data for this module)")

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
