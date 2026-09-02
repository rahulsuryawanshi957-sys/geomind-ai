"""
Regression test for Audit finding B2 (31 Aug 2026 full-codebase audit --
"QA/QC range-checking (calc_validation.check_common_input_ranges) is not
wired into the Foundation Design Suite or Advanced Geotech Suite"), fixed
the same day.

Before this fix: `/api/calculators/*` (app/routers/calculators.py's
_finalize_result) and the AI Advisor both ran every input dict through
check_common_input_ranges() and surfaced any implausible-value warning
(e.g. phi_deg=80) -- but `foundation_design_suite.py` and
`advanced_geotech_suite.py`'s own `assemble_module_response()` never did,
so the exact same implausible input produced a calculated result with NO
warning when run through the Suites (Pile Group, Rock Socket, Lateral
Pile, Well Foundation, Retaining Wall, Liquefaction, Ground Improvement,
Rock Analysis -- everything routed through these two files).

Fix: both `assemble_module_response()` functions now also call the exact
same shared `check_common_input_ranges()` and append its warnings to the
list they were already assembling. No new range-checking logic was
written; this only wires up the existing, already-tested function.

`assemble_module_response()` is a pure function (no DB/FastAPI needed,
same convention as the rest of this project's DB-free-core functions), so
this test calls it directly with plain dicts -- no mock objects needed.

Run from backend/:
    pytest tests/test_step18b_audit_b2_qaqc_wiring.py -v
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import foundation_design_suite as fsuite
from app.services import advanced_geotech_suite as asuite


def test_foundation_design_suite_flags_implausible_phi():
    """phi_deg=80 is outside calc_validation's -5..55 degree range for any
    `_deg`-suffixed field -- this must now show up as a warning on a
    Foundation Design Suite response, exactly as it already would on the
    older /api/calculators/* path."""
    resp = fsuite.assemble_module_response(
        module_key="shallow_foundation",
        project_data_basis=None,
        user_inputs={"width_m": 2.0, "depth_m": 1.5, "phi_deg": 80},
        auto_sourced=None,
        missing=[],
        engine_output={"recommended_sbc": 10.0, "governing": "bearing", "warnings": []},
        engine_error=None,
        code_reference=None,
    )
    assert any("phi_deg" in w and "80" in w for w in resp["warnings"]), resp["warnings"]


def test_foundation_design_suite_no_false_positive_on_plausible_input():
    """A perfectly normal input must NOT get a spurious warning -- this
    guards against the fix being overzealous."""
    resp = fsuite.assemble_module_response(
        module_key="shallow_foundation",
        project_data_basis=None,
        user_inputs={"width_m": 2.0, "depth_m": 1.5, "phi_deg": 28},
        auto_sourced=None,
        missing=[],
        engine_output={"recommended_sbc": 10.0, "governing": "bearing", "warnings": []},
        engine_error=None,
        code_reference=None,
    )
    assert not any("phi_deg" in w for w in resp["warnings"]), resp["warnings"]


def test_foundation_design_suite_existing_warnings_still_preserved():
    """The fix must ADD to the warnings list, never replace it -- the
    retaining_wall-specific "not auto-sourced" note (pre-existing, Step 11)
    must still be present alongside any new range warning."""
    resp = fsuite.assemble_module_response(
        module_key="retaining_wall",
        project_data_basis=None,
        user_inputs={"phi_deg": 80},
        auto_sourced=None,
        missing=[],
        engine_output={"warnings": []},
        engine_error=None,
        code_reference=None,
    )
    assert any("not auto-sourced" in w for w in resp["warnings"])
    assert any("phi_deg" in w for w in resp["warnings"])


def test_advanced_geotech_suite_flags_implausible_fos():
    """fos_compression=0.5 is below calc_validation's 1.0..5.0 range for
    any `fos`-prefixed field."""
    resp = asuite.assemble_module_response(
        module_key="rock_engineering",
        project_data_basis=None,
        user_inputs={"rmr": 55, "fos_compression": 0.5},
        auto_sourced=None,
        missing=[],
        engine_output={"warnings": []},
        engine_error=None,
        code_reference=None,
    )
    assert any("fos_compression" in w and "0.5" in w for w in resp["warnings"]), resp["warnings"]


def test_advanced_geotech_suite_existing_warnings_still_preserved():
    """Same non-destructive check as the Foundation Design Suite test
    above, but for advanced_geotech_suite.py's own pre-existing
    ground_improvement "not auto-sourced" note."""
    resp = asuite.assemble_module_response(
        module_key="ground_improvement",
        project_data_basis=None,
        user_inputs={"fos_compression": 0.5},
        auto_sourced=None,
        missing=[],
        engine_output={"warnings": []},
        engine_error=None,
        code_reference=None,
    )
    assert any("not auto-sourced" in w for w in resp["warnings"])
    assert any("fos_compression" in w for w in resp["warnings"])


def test_unknown_module_still_returns_not_available_unaffected():
    """Sanity check the fix's scope is right: the "not available" early
    return (a module simply not built, e.g. raft_foundation) never even
    reaches the warnings-assembly code this fix touched -- must stay a
    clean not_available response with no warnings field at all."""
    resp = fsuite.assemble_module_response(
        module_key="raft_foundation",
        project_data_basis=None, user_inputs={}, auto_sourced=None,
        missing=[], engine_output=None, engine_error=None, code_reference=None,
    )
    assert resp["status"] == "not_available"
    assert "warnings" not in resp


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
