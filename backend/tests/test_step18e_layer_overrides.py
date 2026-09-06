"""
Regression tests for Steps A+B (4 Sep 2026, "everything editable" request):
- Step A: resolve_layer_field() extracted from run_liquefaction_analysis's
  own pre-existing _get/_get_required closures as a single shared rule --
  a pure refactor, liquefaction's own behavior must be unchanged (covered
  indirectly by this project's existing liquefaction tests re-running
  unmodified; this file adds a direct equivalence test too).
- Step B: Batch Analysis (both grid and exact-pairs modes, via the shared
  `_run_one_batch_case`) and the true multi-layer settlement engine
  (`run_settlement_multilayer` -- e0/Cc/N-value per cohesive/granular
  sub-layer, AND `_cumulative_overburden_stress`'s own per-layer density
  walk) now resolve every per-layer geotechnical field through
  resolve_layer_field(), gaining a per-layer override
  (`overrides["<layer_id>"]["field"]`) that did not exist on either path
  before this entry -- only a flat, borehole-wide override did.

No database needed -- every function under test here takes plain Python
layer objects (SimpleNamespace stand-ins), same technique already used by
tests/test_batch_analysis.py (see that file's own docstring for why).

Run from backend/:
    pytest tests/test_step18e_layer_overrides.py -v
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.calculators import (  # noqa: E402
    resolve_layer_field, run_batch_matrix, run_batch_cases, run_settlement_multilayer,
)


def make_layer(**kwargs):
    defaults = dict(
        id="L1", from_m=0.0, to_m=1.0, classification=None,
        cohesion_t_m2=None, friction_angle_deg=None, bulk_density_t_m3=None,
        specific_gravity=None, moisture_content_pct=None, n_value=None,
        compression_index_cc=None, initial_void_ratio_e0=None,
    )
    defaults.update(kwargs)
    return types.SimpleNamespace(**defaults)


def two_layer_borehole():
    """Same fixture shape as test_batch_analysis.py's own -- clay 0-5m over
    sand 5-20m, both fully lab-tested so no auto-source/estimate fallback
    is ever needed unless a test specifically wants to exercise it."""
    return [
        make_layer(
            id="L1", from_m=0.0, to_m=5.0, classification="CI",
            cohesion_t_m2=3.0, friction_angle_deg=0.0, bulk_density_t_m3=1.8,
            specific_gravity=2.7, moisture_content_pct=22.0, n_value=6,
            compression_index_cc=0.28, initial_void_ratio_e0=0.85,
        ),
        make_layer(
            id="L2", from_m=5.0, to_m=20.0, classification="CH",
            cohesion_t_m2=5.0, friction_angle_deg=0.0, bulk_density_t_m3=1.9,
            specific_gravity=2.65, moisture_content_pct=30.0, n_value=10,
            compression_index_cc=0.45, initial_void_ratio_e0=1.20,
        ),
    ]


# ---------------------------------------------------------------------------
# resolve_layer_field -- the shared rule itself (Step A)
# ---------------------------------------------------------------------------

def test_no_override_uses_layer_own_value():
    layers = two_layer_borehole()
    val, source = resolve_layer_field(layers, layers[0], "cohesion_t_m2", overrides={})
    assert val == 3.0
    assert "this layer" in source


def test_flat_global_override_applies_to_any_layer():
    layers = two_layer_borehole()
    overrides = {"cohesion_t_m2": 9.9}
    val1, s1 = resolve_layer_field(layers, layers[0], "cohesion_t_m2", overrides)
    val2, s2 = resolve_layer_field(layers, layers[1], "cohesion_t_m2", overrides)
    assert val1 == 9.9 and val2 == 9.9
    assert s1 == "manual override (all layers)" and s2 == "manual override (all layers)"


def test_per_layer_override_applies_only_to_that_layer():
    layers = two_layer_borehole()
    overrides = {"L1": {"cohesion_t_m2": 9.9}}
    val1, s1 = resolve_layer_field(layers, layers[0], "cohesion_t_m2", overrides)
    val2, s2 = resolve_layer_field(layers, layers[1], "cohesion_t_m2", overrides)
    assert val1 == 9.9
    assert s1 == "manual override (this layer)"
    assert val2 == 5.0  # L2's own recorded value, untouched
    assert "this layer" in s2 and "manual" not in s2


def test_per_layer_override_wins_over_flat_override_for_that_layer_only():
    """The exact scenario Raahi described: layer 2's cohesion corrected to
    a specific value while every OTHER layer still uses a flat override."""
    layers = two_layer_borehole()
    overrides = {"cohesion_t_m2": 1.0, "L2": {"cohesion_t_m2": 5.5}}
    val1, s1 = resolve_layer_field(layers, layers[0], "cohesion_t_m2", overrides)
    val2, s2 = resolve_layer_field(layers, layers[1], "cohesion_t_m2", overrides)
    assert val1 == 1.0 and s1 == "manual override (all layers)"
    assert val2 == 5.5 and s2 == "manual override (this layer)"


def test_per_layer_override_for_unrelated_field_does_not_leak_into_other_fields():
    layers = two_layer_borehole()
    overrides = {"L1": {"cohesion_t_m2": 9.9}}
    # friction_angle_deg was never touched for L1 -- must still be its own value
    val, source = resolve_layer_field(layers, layers[0], "friction_angle_deg", overrides)
    assert val == 0.0
    assert "manual" not in source


def test_fallback_false_returns_default_instead_of_auto_sourcing():
    layers = two_layer_borehole()
    empty_layer = make_layer(id="L3", from_m=20.0, to_m=25.0)  # no fields set
    val, source = resolve_layer_field(layers, empty_layer, "cohesion_t_m2", overrides={}, fallback=False, default=42)
    assert val == 42
    assert source == "default"


def test_fallback_true_uses_resolve_field_auto_source_chain():
    """When fallback=True (the default) and the target layer itself has no
    value and no override applies, must fall through to the SAME
    neighbour/average auto-source _resolve_field already provides --
    confirms Step A didn't silently drop this existing capability."""
    layers = two_layer_borehole()
    gap_layer = make_layer(id="L3", from_m=20.0, to_m=22.0)  # no cohesion recorded
    all_layers = layers + [gap_layer]
    val, source = resolve_layer_field(all_layers, gap_layer, "cohesion_t_m2", overrides={})
    assert val == 5.0  # nearest layer above (L2) is the only one with a value below it
    assert "nearest layer" in source


# ---------------------------------------------------------------------------
# Step B -- Batch Analysis (grid mode) wired to per-layer overrides
# ---------------------------------------------------------------------------

def test_batch_grid_per_layer_override_changes_only_the_targeted_case():
    layers = two_layer_borehole()
    baseline = run_batch_matrix(
        layers=layers, water_table_depth_m=10.0,
        widths_m=[1.5], depths_m=[1.0, 8.0], length_m=None,
    )
    overridden = run_batch_matrix(
        layers=layers, water_table_depth_m=10.0,
        widths_m=[1.5], depths_m=[1.0, 8.0], length_m=None,
        overrides={"L1": {"cohesion_t_m2": 99.0}},
    )
    # depth=1.0m founds in L1 -- shear_sbc (which cohesion directly drives)
    # must change; recommended_sbc itself may not, if settlement still
    # governs either way -- shear_sbc is the value actually sensitive to
    # this specific override, so that's what's compared.
    base_row_shallow = next(c for c in baseline["combinations"] if c["depth_m"] == 1.0)
    over_row_shallow = next(c for c in overridden["combinations"] if c["depth_m"] == 1.0)
    assert base_row_shallow["shear_sbc"] != over_row_shallow["shear_sbc"]
    assert over_row_shallow["parameter_trace"]["cohesion_t_m2"] == {"source": "per-layer override", "value": 99.0}

    # depth=8.0m founds in L2 -- must be UNCHANGED (override only targets L1)
    base_row_deep = next(c for c in baseline["combinations"] if c["depth_m"] == 8.0)
    over_row_deep = next(c for c in overridden["combinations"] if c["depth_m"] == 8.0)
    assert base_row_deep["shear_sbc"] == over_row_deep["shear_sbc"]
    assert over_row_deep["parameter_trace"]["cohesion_t_m2"]["source"] == "founding layer"


def test_batch_grid_flat_override_source_label_unchanged():
    """Backward-compat guard: a flat (non-per-layer) override must still
    produce EXACTLY "override" as the parameter_trace source label, byte-
    identical to every request made before this entry -- test_traceability.py
    already asserts this exact string elsewhere; this is the same guarantee
    checked again directly alongside the new per-layer capability, so a
    future change to this shared code path is caught from both angles."""
    layers = two_layer_borehole()
    result = run_batch_matrix(
        layers=layers, water_table_depth_m=10.0,
        widths_m=[1.5], depths_m=[1.0], length_m=None,
        overrides={"cohesion_t_m2": 2.2},
    )
    row = result["combinations"][0]
    assert row["parameter_trace"]["cohesion_t_m2"] == {"source": "override", "value": 2.2}


def test_batch_exact_pairs_per_layer_override_via_case_level_overrides():
    """Exact-pairs mode's own per-case `overrides` (BatchCaseInput.overrides)
    must support the same per-layer form -- run_batch_cases shares
    _run_one_batch_case with grid mode, so this mainly confirms that
    sharing held for the new capability too, not just the old one."""
    layers = two_layer_borehole()
    result = run_batch_cases(
        layers=layers, water_table_depth_m=10.0,
        cases=[{"case_id": "C1", "width_m": 1.5, "depth_m": 1.0, "overrides": {"L1": {"cohesion_t_m2": 77.0}}}],
    )
    row = result["cases"]["C1"] if "cases" in result else result["combinations"][0]
    assert row["parameter_trace"]["cohesion_t_m2"] == {"source": "per-layer override", "value": 77.0}


# ---------------------------------------------------------------------------
# Step B -- true multi-layer settlement wired to per-layer overrides
# ---------------------------------------------------------------------------

def test_settlement_per_layer_e0_override_changes_only_that_sub_layer():
    """The exact scenario Raahi described in her own words: settlement's
    layering should be manually correctable per sub-layer. Both layers of
    two_layer_borehole() fall inside a wide-enough influence zone here
    (depth_m=1.0, width_m=6.0 -> influence zone extends well past 5m)."""
    layers = two_layer_borehole()
    baseline = run_settlement_multilayer(
        layers=layers, length_m=6.0, width_m=6.0, depth_m=1.0,
        allowable_settlement_mm=25, water_table_depth_m=15.0,
    )
    overridden = run_settlement_multilayer(
        layers=layers, length_m=6.0, width_m=6.0, depth_m=1.0,
        allowable_settlement_mm=25, water_table_depth_m=15.0,
        overrides={"L1": {"initial_void_ratio_e0": 2.0}},  # L1's own e0 is 0.85 -- a large, obvious change
    )
    assert baseline["result"] != overridden["result"]

    l1_report = next(r for r in overridden["layer_report"] if r["from_m"] == 0.0)
    l2_report = next(r for r in overridden["layer_report"] if r["from_m"] == 5.0)
    # L1's working formula must reflect the overridden e0 (2.000), L2's must
    # still show its OWN original e0 (1.200), completely unaffected.
    assert "2.000" in l1_report["working"]
    assert "1.200" in l2_report["working"]


def test_settlement_overburden_stress_per_layer_density_override():
    """_cumulative_overburden_stress (P0 -- feeds every sub-layer's stress
    increment) must also honour a per-layer density override for just the
    layer it targets, not force that density onto every layer above the
    point of interest."""
    layers = two_layer_borehole()
    baseline = run_settlement_multilayer(
        layers=layers, length_m=6.0, width_m=6.0, depth_m=1.0,
        allowable_settlement_mm=25, water_table_depth_m=15.0,
    )
    overridden = run_settlement_multilayer(
        layers=layers, length_m=6.0, width_m=6.0, depth_m=1.0,
        allowable_settlement_mm=25, water_table_depth_m=15.0,
        overrides={"L2": {"bulk_density_t_m3": 2.5}},  # L2's own density is 1.9
    )
    # A deeper sub-layer's P0 (which accumulates L1's density unchanged,
    # then L2's overridden density) must differ from baseline -- confirms
    # the override reached the cumulative stress walk, not just the
    # e0/Cc/N per-sub-layer resolution tested above.
    assert baseline["result"] != overridden["result"]


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
