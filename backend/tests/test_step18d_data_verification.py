"""
Regression tests for the 4 Sep 2026 "full trust in calculations" request:
verify uploaded lab data is in range, calculation inputs are checked the
same way, and unusual (but not strictly out-of-range) lab data is flagged
too, e.g. a clay/silt layer with no void ratio recorded.

app/services/lab_data.py imports app/config.py at the top level, which
pulls in pydantic_settings (not installed in this sandbox, no network to
install it -- same standing limitation as everywhere else in this
project). Stubs app.config the same way tests/test_report_generator.py
already does (see that file's own docstring) -- a bare logger namespace is
all lab_data.py's module-level import actually needs, never a real
Settings value for the functions tested here.

app/services/calc_validation.py has zero imports of its own, so it needs
no stubbing at all -- confirmed importable standalone.

Run from backend/:
    pytest tests/test_step18d_data_verification.py -v
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

_fake_config = types.ModuleType("app.config")
_fake_config.logger = types.SimpleNamespace(
    info=lambda *a, **k: None, warning=lambda *a, **k: None,
    error=lambda *a, **k: None, exception=lambda *a, **k: None, debug=lambda *a, **k: None,
)
_fake_config.settings = types.SimpleNamespace()
sys.modules["app.config"] = _fake_config

from app.services.lab_data import validate_layer_ranges, validate_borehole_ranges, check_clay_silt_missing_void_ratio  # noqa: E402
from app.services.calc_validation import check_common_input_ranges  # noqa: E402


# ---------------------------------------------------------------------------
# validate_layer_ranges -- the 4 newly-added fields (cohesion, Cc, e0, UCS)
# ---------------------------------------------------------------------------

def test_cohesion_out_of_range_flagged():
    issues = validate_layer_ranges({"cohesion_t_m2": 250})  # plausible transcription slip, e.g. meant 2.5
    assert any("Cohesion" in i and "250" in i for i in issues)


def test_cohesion_in_range_not_flagged():
    assert validate_layer_ranges({"cohesion_t_m2": 3.5}) == []


def test_compression_index_out_of_range_flagged():
    issues = validate_layer_ranges({"compression_index_cc": 15})
    assert any("Compression index" in i for i in issues)


def test_void_ratio_out_of_range_flagged():
    issues = validate_layer_ranges({"initial_void_ratio_e0": 0.05})
    assert any("void ratio" in i for i in issues)


def test_ucs_out_of_range_flagged():
    issues = validate_layer_ranges({"ucs_kg_cm2": -10})
    assert any("UCS" in i for i in issues)


def test_previously_unchecked_fields_do_not_crash_on_non_numeric():
    """Same non-numeric-placeholder-safety guarantee (Step 7's own fix) must
    extend to these 4 newly-checked fields, not just the original ones."""
    issues = validate_layer_ranges({
        "cohesion_t_m2": "-", "compression_index_cc": "#VALUE!",
        "initial_void_ratio_e0": None, "ucs_kg_cm2": "n/a",
    })
    assert len(issues) == 3  # the three non-numeric strings; None is silently skipped, same as every other field
    assert all("not a valid number" in i for i in issues)


def test_all_four_fields_plausible_together_produce_no_warnings():
    issues = validate_layer_ranges({
        "cohesion_t_m2": 2.0, "compression_index_cc": 0.3,
        "initial_void_ratio_e0": 0.8, "ucs_kg_cm2": 150,
    })
    assert issues == []


# ---------------------------------------------------------------------------
# validate_borehole_ranges -- new function, water_table_depth_m
# ---------------------------------------------------------------------------

def test_water_table_depth_out_of_range_flagged():
    issues = validate_borehole_ranges({"water_table_depth_m": -5})
    assert any("Water table depth" in i for i in issues)


def test_water_table_depth_in_range_not_flagged():
    assert validate_borehole_ranges({"water_table_depth_m": 3.2}) == []


def test_water_table_depth_missing_not_flagged():
    assert validate_borehole_ranges({}) == []
    assert validate_borehole_ranges({"water_table_depth_m": None}) == []


def test_water_table_depth_non_numeric_does_not_crash():
    issues = validate_borehole_ranges({"water_table_depth_m": "-"})
    assert len(issues) == 1
    assert "not a valid number" in issues[0]


# ---------------------------------------------------------------------------
# check_clay_silt_missing_void_ratio -- "report weird lab data" request
# ---------------------------------------------------------------------------

def test_clay_missing_e0_flagged():
    warning = check_clay_silt_missing_void_ratio({"classification": "CI", "initial_void_ratio_e0": None})
    assert warning is not None
    assert "CI" in warning and "void ratio" in warning


def test_silt_missing_e0_flagged():
    warning = check_clay_silt_missing_void_ratio({"classification": "ML"})  # key absent entirely, not just None
    assert warning is not None


def test_clay_with_e0_present_not_flagged():
    assert check_clay_silt_missing_void_ratio({"classification": "CI", "initial_void_ratio_e0": 0.8}) is None


def test_sand_missing_e0_not_flagged():
    """Sand/gravel (S.../G... USCS symbols) legitimately has no e0 in most
    real lab reports -- only clay/silt should trigger this."""
    assert check_clay_silt_missing_void_ratio({"classification": "SP", "initial_void_ratio_e0": None}) is None


def test_lowercase_classification_still_matches():
    """The frontend's own check uppercases first -- this must match that
    behavior exactly, or the same layer could show the hint in one place
    and not the other."""
    assert check_clay_silt_missing_void_ratio({"classification": "ci", "initial_void_ratio_e0": None}) is not None


def test_blank_or_missing_classification_not_flagged():
    assert check_clay_silt_missing_void_ratio({"classification": None, "initial_void_ratio_e0": None}) is None
    assert check_clay_silt_missing_void_ratio({"initial_void_ratio_e0": None}) is None
    assert check_clay_silt_missing_void_ratio({"classification": "", "initial_void_ratio_e0": None}) is None


# ---------------------------------------------------------------------------
# calc_validation.check_common_input_ranges -- the n_field->n_value bug fix
# and the newly-added geotechnical parameter ranges
# ---------------------------------------------------------------------------

def test_n_value_now_actually_gets_checked():
    """Bug found 4 Sep 2026: this range existed under the WRONG key
    ("n_field", never a real input field name anywhere in the app) since
    Step 9 first added it, so it silently never fired on any real
    calculator input. This test would have FAILED before the fix (an
    implausible N-value of 900 would have produced zero warnings, since
    "n_field" never matched the real "n_value" key any calculator actually
    passes in)."""
    warnings = check_common_input_ranges({"n_value": 900})
    assert any("n_value" in w and "900" in w for w in warnings)


def test_n_value_in_range_not_flagged():
    assert check_common_input_ranges({"n_value": 25}) == []


def test_cohesion_t_m2_now_checked_at_calculation_time_too():
    warnings = check_common_input_ranges({"cohesion_t_m2": 100})
    assert any("cohesion_t_m2" in w for w in warnings)


def test_bulk_density_and_specific_gravity_checked_consistently_with_upload():
    """Same field, same range, as validate_layer_ranges' own checks above --
    a value that would pass upload-time validation must also pass here,
    and vice versa, for the exact numbers used as each function's own
    boundary in this file."""
    inputs = {"bulk_density_t_m3": 1.8, "specific_gravity": 2.65}
    assert check_common_input_ranges(inputs) == []
    assert validate_layer_ranges(inputs) == []

    bad_inputs = {"bulk_density_t_m3": 5.0, "specific_gravity": 0.5}
    assert len(check_common_input_ranges(bad_inputs)) == 2
    assert len(validate_layer_ranges(bad_inputs)) == 2


def test_ucs_kg_cm2_and_ucs_t_m2_both_checked_as_the_same_physical_quantity():
    """ucs_t_m2's range (0-30000) must be exactly 10x ucs_kg_cm2's (0-3000)
    -- the real unit-conversion factor between them (1 kg/cm2 = 10 t/m2) --
    so the SAME physical rock strength value doesn't pass in one unit and
    fail in the other."""
    assert check_common_input_ranges({"ucs_kg_cm2": 3000}) == []
    assert check_common_input_ranges({"ucs_t_m2": 30000}) == []
    assert check_common_input_ranges({"ucs_kg_cm2": 3001}) != []
    assert check_common_input_ranges({"ucs_t_m2": 30001}) != []


def test_elastic_modulus_and_similar_wide_range_fields_deliberately_not_checked():
    """Confirms the deliberate scope decision documented in
    calc_validation.py's own comment: fields spanning multiple orders of
    magnitude by legitimate material variation (soft clay vs. dense rock)
    are NOT given a range here, since any single range wide enough to
    never false-flag a real value would be too wide to ever catch a real
    mistake either. A wildly implausible value for these must not produce
    a warning -- silence here is intentional, not a missed case."""
    absurd = {
        "elastic_modulus_t_m2": -999999,
        "pile_material_modulus_t_m2": -999999,
        "limit_pressure_t_m2": -999999,
        "plate_load_field_value_t_m2": -999999,
        "required_sbc_t_m2": -999999,
    }
    assert check_common_input_ranges(absurd) == []


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
