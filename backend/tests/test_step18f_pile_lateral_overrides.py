"""
Regression tests for Steps C+D (6 Sep 2026, "everything editable" --
continuation of Steps A+B, see tests/test_step18e_layer_overrides.py's own
docstring for the full background): Pile Capacity's skin-friction segment
loop, Pile Group's own layer-wise settlement, and Lateral Capacity's
founding-layer resolution are now per-layer-override-aware via the shared
resolve_layer_field(), same as Batch Analysis already was after Steps A+B.

No database needed for Pile Capacity/Pile Group -- same plain
SimpleNamespace-layer technique as test_step18e_layer_overrides.py, since
app/services/pile_calculator.py (like app/services/calculators.py) takes
plain layer objects, not real SQLAlchemy models.

Lateral Capacity's own per-layer wiring lives in the ROUTER
(app/routers/calculators.py's `/lateral` endpoint), not in
run_lateral_capacity() itself (that function takes a single already-
resolved cohesion_t_m2/n_value scalar -- it has no concept of "layers" at
all, by design, since IS:2911's lateral method uses one representative
founding-layer condition, not a multi-layer shaft walk). The router needs
a real SQLAlchemy session, so it could NOT be tested end-to-end in this
sandbox -- stated honestly rather than skipped silently. What CAN be
confirmed here is that resolve_layer_field() itself (already tested
exhaustively in test_step18e_layer_overrides.py) is the exact function the
router now calls -- see this file's own final section for a targeted
re-confirmation of the one new call pattern the router uses
(soil_type=="cohesionless" -> cohesion_t_m2 must stay None, never
resolved at all, matching the pre-existing behavior this refactor was
careful not to change).

Run from backend/:
    pytest tests/test_step18f_pile_lateral_overrides.py -v
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.pile_calculator import run_pile_capacity, _group_settlement_layerwise  # noqa: E402
from app.services.calculators import resolve_layer_field  # noqa: E402


def make_layer(**kwargs):
    defaults = dict(
        id="L1", from_m=0.0, to_m=1.0, classification=None,
        cohesion_t_m2=None, friction_angle_deg=None, bulk_density_t_m3=None,
        n_value=None, compression_index_cc=None, initial_void_ratio_e0=None,
    )
    defaults.update(kwargs)
    return types.SimpleNamespace(**defaults)


def two_layer_borehole():
    return [
        make_layer(
            id="L1", from_m=0.0, to_m=5.0, classification="CI",
            cohesion_t_m2=3.0, friction_angle_deg=0.0, bulk_density_t_m3=1.8,
            n_value=6, compression_index_cc=0.28, initial_void_ratio_e0=0.85,
        ),
        make_layer(
            id="L2", from_m=5.0, to_m=20.0, classification="CH",
            cohesion_t_m2=5.0, friction_angle_deg=0.0, bulk_density_t_m3=1.9,
            n_value=10, compression_index_cc=0.45, initial_void_ratio_e0=1.20,
        ),
    ]


# ---------------------------------------------------------------------------
# Pile Capacity -- skin friction segment loop
# ---------------------------------------------------------------------------

def test_pile_skin_friction_per_layer_override_affects_only_that_segment():
    """The core scenario for Pile Capacity specifically: a pile's shaft
    spans both layers here (0-10m through L1 0-5m and L2 5-20m) -- a
    per-layer cohesion override on L1 only must change L1's own segment(s)
    of the skin-friction sum while every L2 segment stays exactly as it
    was."""
    layers = two_layer_borehole()
    baseline = run_pile_capacity(layers=layers, water_table_depth_m=10.0, diameter_m=0.5, pile_length_m=10.0)
    overridden = run_pile_capacity(
        layers=layers, water_table_depth_m=10.0, diameter_m=0.5, pile_length_m=10.0,
        overrides={"L1": {"cohesion_t_m2": 50.0}},
    )
    assert baseline["ultimate_skin_friction_t"] != overridden["ultimate_skin_friction_t"]

    for seg in overridden["layer_report"]:
        if seg["to_m"] <= 5.0:
            assert seg["cohesion_t_m2"] == 50.0  # L1's segment(s) -- overridden
        else:
            assert seg["cohesion_t_m2"] == 5.0  # L2's segment(s) -- L2's own untouched value


def test_pile_skin_friction_flat_override_still_applies_everywhere():
    """Backward-compat guard: a flat (non-per-layer) override must still
    apply identically to every segment, exactly as before this entry."""
    layers = two_layer_borehole()
    result = run_pile_capacity(
        layers=layers, water_table_depth_m=10.0, diameter_m=0.5, pile_length_m=10.0,
        overrides={"cohesion_t_m2": 1.5},
    )
    for seg in result["layer_report"]:
        assert seg["cohesion_t_m2"] == 1.5


# ---------------------------------------------------------------------------
# Pile Group -- layer-wise settlement
# ---------------------------------------------------------------------------

def test_pile_group_settlement_per_layer_e0_override_affects_only_that_sub_layer():
    layers = two_layer_borehole()
    baseline = _group_settlement_layerwise(
        layers=layers, water_table_depth_m=15.0, Lg=6.0, Bg=6.0,
        raft_depth_m=1.0, q_net_t_m2=10.0, influence_multiplier=1.5, overrides={},
    )
    overridden = _group_settlement_layerwise(
        layers=layers, water_table_depth_m=15.0, Lg=6.0, Bg=6.0,
        raft_depth_m=1.0, q_net_t_m2=10.0, influence_multiplier=1.5,
        overrides={"L1": {"initial_void_ratio_e0": 2.0}},
    )
    assert baseline["result"] != overridden["result"]

    l1_report = next(r for r in overridden["layer_report"] if r["from_m"] == 1.0)  # L1 clipped to raft_depth_m=1.0
    l2_report = next(r for r in overridden["layer_report"] if r["from_m"] == 5.0)
    assert l1_report["e0"] == 2.0
    assert l2_report["e0"] == 1.20  # L2's own original value, untouched


def test_pile_group_settlement_flat_override_still_applies_everywhere():
    layers = two_layer_borehole()
    result = _group_settlement_layerwise(
        layers=layers, water_table_depth_m=15.0, Lg=6.0, Bg=6.0,
        raft_depth_m=1.0, q_net_t_m2=10.0, influence_multiplier=1.5,
        overrides={"initial_void_ratio_e0": 3.0},
    )
    for r in result["layer_report"]:
        if r.get("soil_type") == "Cohesive (incl. Silt)":
            assert r["e0"] == 3.0


# ---------------------------------------------------------------------------
# Lateral Capacity -- router-level wiring could not be tested end-to-end in
# this sandbox (needs a real SQLAlchemy session -- see this file's own
# docstring); this confirms the one behavior the router refactor was most
# at risk of accidentally changing: cohesion_t_m2 must stay unresolved
# (None) for a cohesionless (sand) founding layer, exactly as before.
# ---------------------------------------------------------------------------

def test_resolve_layer_field_returns_none_for_a_field_nowhere_recorded():
    """Sanity check specifically for the Lateral Capacity router's own new
    call pattern: a sand layer's cohesion_t_m2 is genuinely absent
    (correctly, since it's cohesionless) -- resolve_layer_field must return
    None rather than inventing a 0 or any other default, so the router's
    own `if soil_type == "cohesive"` guard (which this entry did not
    change) is the only thing that should ever prevent a cohesive layer's
    real cohesion from being looked up."""
    sand_layer = make_layer(id="S1", from_m=0.0, to_m=5.0, classification="SP", cohesion_t_m2=None)
    val, _ = resolve_layer_field([sand_layer], sand_layer, "cohesion_t_m2", overrides={})
    assert val is None


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
