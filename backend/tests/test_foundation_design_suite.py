"""
Tests for Step 11 (Foundation Design Suite, 25 Aug 2026).

Run from backend/:
    pytest tests/test_foundation_design_suite.py -v

Same DB-free technique as test_ai_advisor.py -- see that file's own header
for why this works without sqlalchemy/fastapi installed. Covers the two
scenarios the brief explicitly asked for (one shallow-foundation case, one
pile-foundation case) using real project/borehole-shaped mock data, plus
the registry/not-available/missing-data paths and a rock-socket-pile +
well-foundation + retaining-wall smoke test each, since those were also
newly wired into this Suite.

NOT covered here (needs a live DB, same honest gap as test_ai_advisor.py):
the DB-touching run_foundation_design() project/borehole lookup by id.
Instead, every module runner is exercised directly against a mock
BoreholeProfile-shaped SimpleNamespace, which is exactly what
run_foundation_design() does internally once it has resolved one.
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import foundation_design_suite as suite


def make_layer(**kwargs):
    defaults = dict(
        id="L1", from_m=0.0, to_m=1.0, classification=None,
        cohesion_t_m2=None, friction_angle_deg=None, bulk_density_t_m3=None,
        specific_gravity=None, moisture_content_pct=None, n_value=None,
        compression_index_cc=None, initial_void_ratio_e0=None,
        fines_content_pct=None, description=None,
        rock_type=None, weathering_grade=None, core_recovery_pct=None,
        rqd_pct=None, ucs_kg_cm2=None,
    )
    defaults.update(kwargs)
    return types.SimpleNamespace(**defaults)


def make_borehole(layers, water_table_depth_m=2.0, borehole_id="BH-01", project_name="Demo Site"):
    return types.SimpleNamespace(
        id="bh-uuid-1", borehole_id=borehole_id, project_name=project_name,
        water_table_depth_m=water_table_depth_m, layers=layers,
    )


def soil_borehole():
    """Real-shaped project data: a 2-layer clay-over-sand borehole, same
    fixture as Step 10's tests, reused here so both steps are verified
    against consistent 'real project data'."""
    return make_borehole([
        make_layer(
            id="L1", from_m=0.0, to_m=3.0, classification="CI",
            cohesion_t_m2=3.0, friction_angle_deg=0.0, bulk_density_t_m3=1.8,
            specific_gravity=2.7, moisture_content_pct=22.0, n_value=6,
        ),
        make_layer(
            id="L2", from_m=3.0, to_m=20.0, classification="SM",
            cohesion_t_m2=0.1, friction_angle_deg=30.0, bulk_density_t_m3=1.9,
            specific_gravity=2.65, moisture_content_pct=12.0, n_value=20,
        ),
    ])


def rock_borehole():
    """Soil overburden + a rock layer below, for rock-socket-pile testing."""
    return make_borehole([
        make_layer(id="L1", from_m=0.0, to_m=6.0, classification="SM",
                   cohesion_t_m2=0.1, friction_angle_deg=28.0, bulk_density_t_m3=1.85,
                   specific_gravity=2.65, moisture_content_pct=14.0, n_value=18),
        make_layer(id="L2", from_m=6.0, to_m=25.0, rock_type="Granite", weathering_grade="II",
                   core_recovery_pct=85.0, rqd_pct=70.0, ucs_kg_cm2=450.0),
    ], water_table_depth_m=3.0)


# ---------------------------------------------------------------------------
# Registry sanity -- every module's `required_user_inputs` name must actually
# be a parameter the real engine function accepts, so a registry typo can't
# silently produce a "missing_data" response that's actually a code bug.
# ---------------------------------------------------------------------------
def test_module_registry_matches_real_engine_signatures():
    import inspect
    from app.services.calculators import run_batch_matrix, well_foundation
    from app.services.pile_calculator import run_pile_capacity, run_pile_group_analysis, run_lateral_capacity

    sig_map = {
        # shallow_foundation deliberately excluded here: the Suite exposes
        # singular width_m/depth_m (one case), while the underlying
        # run_batch_matrix takes plural widths_m/depths_m (a grid) --
        # _run_shallow_foundation wraps them into single-item lists by
        # design. Covered directly by test_shallow_foundation_case_real_project_data instead.
        "pile_capacity": run_pile_capacity,
        "pile_group": run_pile_group_analysis,
        "lateral_pile": run_lateral_capacity,
        "well_foundation": well_foundation,
    }
    # rock_socket_pile / retaining_wall take a flat `inputs` dict rather than
    # named kwargs, so their required keys are checked functionally instead
    # (below), not via inspect.signature.
    for module_key, fn in sig_map.items():
        params = set(inspect.signature(fn).parameters.keys())
        for req in suite.MODULE_REGISTRY[module_key]["required_user_inputs"]:
            assert req in params, f"{module_key}: '{req}' is not a real parameter of {fn.__name__}"
    print("Registry-vs-signature check OK for:", list(sig_map.keys()))


def test_list_modules_reports_not_available_honestly():
    catalog = suite.list_modules()
    assert set(catalog["available"].keys()) == set(suite.MODULE_REGISTRY.keys())
    assert "combined_footing" in catalog["not_available"]
    assert "raft_foundation" in catalog["not_available"]
    print("Not-available modules:", list(catalog["not_available"].keys()))


# ---------------------------------------------------------------------------
# Scenario A (brief-required): shallow foundation case, real project data.
# ---------------------------------------------------------------------------
def test_shallow_foundation_case_real_project_data():
    bh = soil_borehole()
    inputs = {"width_m": 2.0, "depth_m": 1.5, "length_m": 2.0}
    auto = suite.soil_params_at_depth(bh.layers, inputs["depth_m"])
    assert auto["founding_layer"] == "0.0-3.0m"
    assert auto["cohesion_t_m2"]["value"] == 3.0

    engine_output = suite._run_shallow_foundation(bh, inputs)
    assert "error" not in engine_output
    assert engine_output["recommended_sbc"] > 0

    resp = suite.assemble_module_response(
        module_key="shallow_foundation", project_data_basis={"borehole_id": "BH-01"},
        user_inputs=inputs, auto_sourced=auto, missing=[], engine_output=engine_output,
        engine_error=None, code_reference={"code_name": "IS 6403", "verified_in_knowledge_base": True},
    )
    assert resp["status"] == "calculated"
    assert resp["governing_result"]["recommended_sbc_t_m2"] == engine_output["recommended_sbc"]
    assert resp["input"]["user_provided"] == inputs
    assert resp["calculation"]["full_output"] == engine_output
    print("Shallow foundation OK: recommended_sbc =", engine_output["recommended_sbc"], "governing =", engine_output["governing"])


# ---------------------------------------------------------------------------
# Scenario B (brief-required): pile foundation case, real project data.
# ---------------------------------------------------------------------------
def test_pile_capacity_case_real_project_data():
    bh = soil_borehole()
    inputs = {"diameter_m": 0.6, "pile_length_m": 12.0, "code": "IS_2911"}
    engine_output = suite._run_pile_capacity(bh, inputs)
    assert "error" not in engine_output
    assert engine_output["allowable_compression_capacity_t"] > 0

    resp = suite.assemble_module_response(
        module_key="pile_capacity", project_data_basis={"borehole_id": "BH-01"},
        user_inputs=inputs, auto_sourced=None, missing=[], engine_output=engine_output,
        engine_error=None, code_reference={"code_name": "IS 2911", "verified_in_knowledge_base": True},
    )
    assert resp["status"] == "calculated"
    assert resp["governing_result"]["allowable_compression_capacity_t"] == engine_output["allowable_compression_capacity_t"]
    print("Pile capacity OK: allowable compression =", engine_output["allowable_compression_capacity_t"], "t")


def test_pile_group_case():
    bh = soil_borehole()
    inputs = {"diameter_m": 0.5, "pile_length_m": 10.0, "code": "IS_2911",
              "num_rows": 2, "num_cols": 2, "spacing_m": 1.5, "cap_load_t": 150.0}
    engine_output = suite._run_pile_group(bh, inputs)
    assert "error" not in engine_output
    resp = suite.assemble_module_response(
        "pile_group", None, inputs, None, [], engine_output, None,
        {"code_name": "IS 2911", "verified_in_knowledge_base": True},
    )
    assert resp["status"] == "calculated"
    assert resp["governing_result"]["governing_group_capacity_t"] == engine_output["governing_group_capacity_t"]
    print("Pile group OK: governing mode =", engine_output["governing_mode"],
          "capacity =", engine_output["governing_group_capacity_t"], "t")


def test_rock_socket_pile_auto_sourced_from_rock_layer():
    bh = rock_borehole()
    rock = suite.rock_params_from_borehole(bh.layers)
    assert rock["rock_top_depth_m"]["value"] == 6.0
    assert rock["cr_percent"]["value"] == 85.0
    assert rock["rqd_percent"]["value"] == 70.0

    inputs = {
        "dia_mm": 600, "socket_length_x_dia": 2.0, "method": "method_1",
        "rock_top_depth_m": rock["rock_top_depth_m"]["value"],
        "cr_percent": rock["cr_percent"]["value"], "rqd_percent": rock["rqd_percent"]["value"],
        "qc_kgcm2": rock["qc_kgcm2"]["value"],
    }
    engine_output = suite._run_rock_socket_pile(bh, inputs)
    assert "safe_pile_capacity_compression_t" in engine_output
    print("Rock socket pile OK:", engine_output["safe_pile_capacity_compression_t"], "t (", engine_output["method"], ")")


def test_well_foundation_wired_and_runs():
    bh = soil_borehole()
    inputs = {
        "outer_dia_m": 6.0, "steining_thickness_m": 0.75, "founding_depth_m": 12.0,
        "max_scour_depth_m": 8.0, "steining_unit_weight_t_m3": 2.4, "superstructure_load_t": 800.0,
        "cohesion_t_m2": 0.1, "friction_angle_deg": 30.0,
        "gamma_avg_above_t_m3": 1.85, "gamma_at_base_t_m3": 1.9,
    }
    engine_output = suite._run_well_foundation(bh, inputs)
    assert "error" not in engine_output
    assert "grip_length" in engine_output and "base_pressure" in engine_output
    resp = suite.assemble_module_response(
        "well_foundation", None, inputs, None, [], engine_output, None,
        {"code_name": "IS 3955", "verified_in_knowledge_base": True},
    )
    assert resp["governing_result"]["grip_length_adequate"] == engine_output["grip_length"]["adequate"]
    print("Well foundation OK: grip length adequate =", engine_output["grip_length"]["adequate"])


def test_retaining_wall_not_borehole_auto_sourced_by_design():
    assert suite.MODULE_REGISTRY["retaining_wall"]["borehole_aware"] is False
    inputs = {
        "H_wall": 4.0, "D_found": 1.2, "t_base": 0.5, "B_base": 3.0, "B_toe": 0.8,
        "B_heel": 1.7, "t_top": 0.3, "t_bot": 0.5, "gamma": 18.0, "gamma_sat": 20.0, "phi": 30.0,
    }
    engine_output = suite._run_retaining_wall(None, inputs)
    assert "error" not in engine_output
    resp = suite.assemble_module_response(
        "retaining_wall", None, inputs, None, [], engine_output, None,
        {"code_name": "IS 14458", "verified_in_knowledge_base": True},
    )
    assert resp["governing_result"]["sliding_status"]["static"] in ("PASS", "FAIL")
    assert any("not auto-sourced" in w for w in resp["warnings"])
    print("Retaining wall OK: static sliding =", resp["governing_result"]["sliding_status"]["static"],
          "overturning =", resp["governing_result"]["overturning_status"]["static"])


def test_missing_data_not_run():
    resp = suite.assemble_module_response(
        module_key="shallow_foundation", project_data_basis=None, user_inputs={"width_m": 2.0},
        auto_sourced=None, missing=["depth_m"], engine_output=None, engine_error=None, code_reference=None,
    )
    assert resp["status"] == "missing_data"
    assert resp["calculation"] is None
    assert resp["governing_result"] is None
    print("Missing-data path OK:", resp["missing_inputs"])


def test_not_available_module_reported_honestly():
    resp = suite.assemble_module_response(
        "raft_foundation", None, {}, None, [], None, None, None,
    )
    assert resp["status"] == "not_available"
    assert "No raft foundation calculator" in resp["note"]
    print("Not-available module OK:", resp["note"])


if __name__ == "__main__":
    test_module_registry_matches_real_engine_signatures()
    test_list_modules_reports_not_available_honestly()
    test_shallow_foundation_case_real_project_data()
    test_pile_capacity_case_real_project_data()
    test_pile_group_case()
    test_rock_socket_pile_auto_sourced_from_rock_layer()
    test_well_foundation_wired_and_runs()
    test_retaining_wall_not_borehole_auto_sourced_by_design()
    test_missing_data_not_run()
    test_not_available_module_reported_honestly()
    print("\nALL FOUNDATION DESIGN SUITE TESTS PASSED")
