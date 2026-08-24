"""
Tests for Step 10 (AI Geotechnical Engineer layer, 24 Aug 2026).

Run from backend/:
    pytest tests/test_ai_advisor.py -v

Same DB-free technique as every prior step's tests (see
test_traceability.py's module docstring) -- SimpleNamespace mock layers/
boreholes, no sqlalchemy/fastapi/chromadb/google-genai needed, because
app/services/ai_advisor.py's pure logic (intent detection, parameter
extraction, calculator invocation, response assembly) has zero top-level
DB/network imports, exactly like app/services/calculators.py and
app/services/pile_calculator.py already didn't.

NOT covered here (needs a live DB + network, same honest gap as every prior
step's "not yet tested against a live Render deploy" note): the DB-touching
build_ai_advisor_response()/_find_project_and_borehole() orchestration
(project/borehole lookup by id or by text match against real DB rows), the
RAG retrieve() call (needs ChromaDB + Gemini embeddings), and the actual
Gemini call inside answer_as_ai_advisor() (needs GEMINI_API_KEY + network).
Those five scenarios are instead verified here at the level directly below
that orchestration: real parameter extraction on the exact question text,
a real calculation-engine run against mock borehole data, and real
assemble_response() output shape for each scenario -- which is exactly what
build_ai_advisor_response() itself does, just without a live DB/LLM in the
loop. This mirrors the project's existing verification convention (see e.g.
PROJECT_STATUS.md Step 8/entry #100's "1 harness-only failure" notes).
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import ai_advisor as advisor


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


def two_layer_borehole():
    return make_borehole([
        make_layer(
            id="L1", from_m=0.0, to_m=3.0, classification="CI",
            cohesion_t_m2=3.0, friction_angle_deg=0.0, bulk_density_t_m3=1.8,
            specific_gravity=2.7, moisture_content_pct=22.0, n_value=6,
            compression_index_cc=0.28, initial_void_ratio_e0=0.85,
        ),
        make_layer(
            id="L2", from_m=3.0, to_m=20.0, classification="SM",
            cohesion_t_m2=0.1, friction_angle_deg=30.0, bulk_density_t_m3=1.9,
            specific_gravity=2.65, moisture_content_pct=12.0, n_value=20,
            fines_content_pct=30,
        ),
    ])


# ---------------------------------------------------------------------------
# Scenario 1: General geotechnical question -- no project/borehole, no
# calculation. Should route to the RAG/code-lookup path only.
# ---------------------------------------------------------------------------
def test_scenario_1_general_question_no_calculation_intent():
    q = "What is the difference between general shear failure and local shear failure?"
    assert advisor.detect_calculator_type(q) is None
    assert advisor.is_code_lookup_question(q) is False

    resp = advisor.assemble_response(
        question=q, project_data_basis=None, calculator_type=None,
        calc_output=None, code_reference=None,
        retrieved_chunks=[{"filename": "soil_mechanics.pdf", "text": "...", "score": 0.81,
                            "page_number": 120, "clause_number": None, "category": "Soil Mechanics"}],
        missing_params=[], ai_answer_text="General shear vs local shear explanation...",
    )
    assert resp["project_data_basis"] is None
    assert resp["result"] is None
    assert resp["calculation_method"] is None
    assert resp["status"] == "ok"
    assert resp["answer"]["source"] == "AI interpretation"
    assert len(resp["retrieved_sources"]) == 1
    print("Scenario 1 OK:", resp["status"])


# ---------------------------------------------------------------------------
# Scenario 2: Question using an existing Project/Borehole -- no calculation,
# just a project-data read (Step 6 interpretation reused).
# ---------------------------------------------------------------------------
def test_scenario_2_project_borehole_question_no_calculation():
    bh = two_layer_borehole()
    q = "Tell me about the soil conditions recorded in BH-01."
    assert advisor.detect_calculator_type(q) is None  # no calculator keyword

    basis = advisor.borehole_data_basis(bh)
    assert basis["borehole_id"] == "BH-01"
    assert basis["layer_count"] == 2
    assert basis["source"].startswith("project data")
    assert len(basis["layer_interpretation"]["summary"]) == 2
    # Layer 1 is cohesive (CI) with N=6 -> should mention consistency term
    assert "Medium stiff" in basis["layer_interpretation"]["summary"][0] or "SPT N=6" in basis["layer_interpretation"]["summary"][0]

    resp = advisor.assemble_response(
        question=q, project_data_basis=basis, calculator_type=None,
        calc_output=None, code_reference=None, retrieved_chunks=[],
        missing_params=[], ai_answer_text="This borehole has two layers...",
    )
    assert resp["project_data_basis"]["borehole_id"] == "BH-01"
    assert resp["result"] is None
    print("Scenario 2 OK:", basis["layer_interpretation"]["summary"])


# ---------------------------------------------------------------------------
# Scenario 3: Numerical calculation request -- bearing capacity, full data
# available (borehole + width/depth). Must call the REAL run_batch_matrix
# engine (same one Batch Analysis uses), never fabricate a number.
# ---------------------------------------------------------------------------
def test_scenario_3_numerical_calculation_bearing_capacity():
    bh = two_layer_borehole()
    q = "What is the safe bearing capacity for a 2m x 2m footing at 1.5m depth using BH-01?"

    calc_type = advisor.detect_calculator_type(q)
    assert calc_type == "bearing_capacity_is6403_shear"

    params = advisor.extract_footing_params(q)
    assert params == {"width_m": 2.0, "length_m": 2.0, "depth_m": 1.5}
    assert advisor.missing_required_params(calc_type, params) == []

    calc_output = advisor.run_bearing_capacity_case(bh, params)
    case = calc_output["case"]
    assert "error" not in case
    assert case["width_m"] == 2.0 and case["depth_m"] == 1.5
    assert case["recommended_sbc"] > 0
    assert case["founding_layer"].startswith("0.0-3.0m")  # 1.5m falls in layer 1

    resp = advisor.assemble_response(
        question=q, project_data_basis=advisor.borehole_data_basis(bh),
        calculator_type=calc_type, calc_output=calc_output,
        code_reference={"code_name": "IS 6403", "verified_in_knowledge_base": True,
                         "matched_document": "IS 6403:1981", "note": "verified"},
        retrieved_chunks=None, missing_params=[],
        ai_answer_text="The calculated recommended SBC is ...",
    )
    assert resp["status"] == "calculated"
    assert resp["result"]["source"] == "calculation engine (computed, not AI-generated)"
    assert resp["result"]["values"]["recommended_sbc"] == case["recommended_sbc"]
    assert resp["code_reference"]["verified_in_knowledge_base"] is True
    print("Scenario 3 OK: recommended_sbc =", case["recommended_sbc"], "t/m2, governing =", case["governing"])


# ---------------------------------------------------------------------------
# Scenario 3b: same but pile capacity, to confirm a second engine wires up
# correctly (reuses run_pile_capacity + the existing parse_pile_command).
# ---------------------------------------------------------------------------
def test_scenario_3b_numerical_calculation_pile_capacity():
    bh = two_layer_borehole()
    q = "Design a 600mm diameter pile, length 12m, using BH-01 as per IS 2911."

    calc_type = advisor.detect_calculator_type(q)
    assert calc_type == "pile_capacity"
    params = advisor.extract_pile_params(q)
    assert params["diameter_m"] == 0.6
    assert params["pile_length_m"] == 12.0
    assert params["code"] == "IS_2911"
    assert advisor.missing_required_params(calc_type, params) == []

    calc_output = advisor.run_pile_case(bh, params)
    case = calc_output["case"]
    assert "error" not in case
    assert case["allowable_compression_capacity_t"] > 0
    print("Scenario 3b OK: pile case keys =", sorted(case.keys())[:6])


# ---------------------------------------------------------------------------
# Scenario 4: Question requiring a code reference (no calculation) -- must
# route to the code-lookup path even though it also contains the phrase
# "bearing capacity", because it names a specific IS code / clause.
# ---------------------------------------------------------------------------
def test_scenario_4_code_reference_question():
    q = "What does IS 6403 say about the depth factor used in bearing capacity calculations?"
    assert advisor.is_code_lookup_question(q) is True
    # A code-lookup question is never routed into calculator-intent detection
    # by build_ai_advisor_response (is_code_lookup_question is checked first) --
    # verified structurally here since that routing line has no DB dependency
    # of its own:
    routed_calc_type = None if advisor.is_code_lookup_question(q) else advisor.detect_calculator_type(q)
    assert routed_calc_type is None

    code_ref = {
        "code_name": "IS 6403", "verified_in_knowledge_base": True,
        "matched_document": "IS 6403:1981", "document_id": "doc-1",
        "note": "This calculation is based on IS 6403. A matching indexed copy was found...",
    }
    resp = advisor.assemble_response(
        question=q, project_data_basis=None, calculator_type=None,
        calc_output=None, code_reference=code_ref,
        retrieved_chunks=[{"filename": "is6403.pdf", "code_designation": "IS 6403:1981",
                            "page_number": 14, "clause_number": "6.2", "score": 0.9,
                            "category": "IS Codes", "text": "..."}],
        missing_params=[], ai_answer_text="Per IS 6403 clause 6.2 (as retrieved)...",
    )
    assert resp["code_reference"]["verified_in_knowledge_base"] is True
    assert resp["retrieved_sources"][0]["clause_number"] == "6.2"
    print("Scenario 4 OK:", resp["code_reference"]["matched_document"])


# ---------------------------------------------------------------------------
# Scenario 5a: Missing data -- calculation intent detected, borehole found,
# but width/depth not given. Must NOT call the calculation engine.
# ---------------------------------------------------------------------------
def test_scenario_5a_missing_calculation_params():
    q = "What is the safe bearing capacity for BH-01?"
    calc_type = advisor.detect_calculator_type(q)
    assert calc_type == "bearing_capacity_is6403_shear"
    params = advisor.extract_footing_params(q)
    assert params == {}  # nothing extractable
    gaps = advisor.missing_required_params(calc_type, params)
    assert set(gaps) == {"footing width (m)", "founding depth (m)"}

    resp = advisor.assemble_response(
        question=q, project_data_basis=advisor.borehole_data_basis(two_layer_borehole()),
        calculator_type=calc_type, calc_output=None, code_reference=None,
        retrieved_chunks=None, missing_params=gaps,
        ai_answer_text="I need the footing width and founding depth before I can calculate this.",
    )
    assert resp["status"] == "missing_data"
    assert resp["result"] is None
    assert "footing width (m)" in resp["missing_data"]
    assert "founding depth (m)" in resp["missing_data"]
    print("Scenario 5a OK:", resp["missing_data"])


# ---------------------------------------------------------------------------
# Scenario 5b: Missing data -- calculation intent detected, params given,
# but no matching borehole/project at all. Must NOT invent soil properties.
# ---------------------------------------------------------------------------
def test_scenario_5b_missing_borehole_context():
    q = "Calculate the bearing capacity for a 2m x 2m footing at 1.5m depth."
    calc_type = advisor.detect_calculator_type(q)
    assert calc_type == "bearing_capacity_is6403_shear"
    params = advisor.extract_footing_params(q)
    assert advisor.missing_required_params(calc_type, params) == []  # params ARE complete

    # No borehole resolved -- this is exactly what
    # build_ai_advisor_response() does when _find_project_and_borehole()
    # returns (None, None): it prepends the "no matching borehole" message
    # to missing_params instead of calling the calculation engine at all.
    missing_params = [
        "a matching Project/Borehole (mention a borehole ID like 'BH-01', or open this "
        "question from within a project)"
    ]
    resp = advisor.assemble_response(
        question=q, project_data_basis=None, calculator_type=calc_type,
        calc_output=None, code_reference=None, retrieved_chunks=None,
        missing_params=missing_params,
        ai_answer_text="I need to know which project/borehole to use before calculating this.",
    )
    assert resp["status"] == "missing_data"
    assert resp["result"] is None
    assert resp["project_data_basis"] is None
    assert "Project/Borehole" in resp["missing_data"][0]
    print("Scenario 5b OK:", resp["missing_data"])


# ---------------------------------------------------------------------------
# Extra: a calculation-engine error (e.g. genuinely bad borehole data) must
# surface as an explicit error, never a silently-substituted number.
# ---------------------------------------------------------------------------
def test_calculation_engine_error_is_surfaced_not_hidden():
    empty_borehole = make_borehole([make_layer(id="L1", from_m=0.0, to_m=5.0)])  # no c/phi/density at all
    params = {"width_m": 2.0, "depth_m": 1.5, "length_m": 2.0}
    calc_output = advisor.run_bearing_capacity_case(empty_borehole, params)
    case = calc_output["case"]
    assert "error" in case  # no density anywhere -> the real engine itself raises

    resp = advisor.assemble_response(
        question="sbc please", project_data_basis=None, calculator_type="bearing_capacity_is6403_shear",
        calc_output=calc_output, code_reference=None, retrieved_chunks=None,
        missing_params=[], ai_answer_text="The calculation could not be completed: ...",
    )
    assert resp["status"] == "calculation_error"
    assert resp["result"]["error"]
    print("Error-surfacing OK:", resp["result"]["error"])


if __name__ == "__main__":
    test_scenario_1_general_question_no_calculation_intent()
    test_scenario_2_project_borehole_question_no_calculation()
    test_scenario_3_numerical_calculation_bearing_capacity()
    test_scenario_3b_numerical_calculation_pile_capacity()
    test_scenario_4_code_reference_question()
    test_scenario_5a_missing_calculation_params()
    test_scenario_5b_missing_borehole_context()
    test_calculation_engine_error_is_surfaced_not_hidden()
    print("\nALL AI ADVISOR TESTS PASSED")
