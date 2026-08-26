"""
Tests for Step 13 (Exact B x D Pair Length bug fix + Batch strengthening,
23 Aug 2026).

Run from backend/:
    pytest tests/test_step13_exact_pair_length.py -v

Scope: this file tests the BACKEND half of the fix only --
run_batch_cases()'s new `length_m` (batch-wide global) parameter and its
interaction with each case's own `c["length_m"]` override. The FRONTEND
half (parsing "B,D,L" / "CaseID,B,D,L" text lines in BatchAnalysis.tsx) has
its own standalone regression tests, framework-free, in
frontend/src/utils/__tests__/batchCaseParser.test.ts (see that file's
header for how to run it -- plain tsc+node, no jest/vitest needed).

Root cause this fixes (see PROJECT_STATUS.md for the full writeup): before
Step 13, run_batch_cases() had NO batch-wide `length_m` parameter at all --
only a per-case `c.get("length_m")` with no batch-wide fallback. This meant
the "Footing length L" field shown in the Batch Analysis UI (shared between
Grid mode and Exact-pairs mode) had literally ZERO effect while in
Exact-pairs mode, no matter what an engineer typed into it -- every exact
case silently fell back to `_run_one_batch_case`'s own hardcoded default
(square, L=B), regardless of the UI field. Separately, the frontend's line
parser never read a 4th (or 3rd-when-no-case-id) comma-separated value at
all, so there was also no way to give one case its own L. Both gaps are
fixed together here (backend) and in batchCaseParser.ts (frontend).

Grid mode (run_batch_matrix) is UNCHANGED by this step -- its own
`length_m` parameter already existed and already worked; these tests exist
only to confirm exact-pairs mode's NEW parameter doesn't disturb it.

Same DB-free SimpleNamespace mock-layer technique as every prior Batch
Analysis test file in this repo.
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app.services.calculators import run_batch_cases, run_batch_matrix


def make_layer(**kwargs):
    defaults = dict(
        id="L1", from_m=0.0, to_m=1.0, classification=None,
        cohesion_t_m2=None, friction_angle_deg=None, bulk_density_t_m3=None,
        specific_gravity=None, moisture_content_pct=None, n_value=None,
        compression_index_cc=None, initial_void_ratio_e0=None,
    )
    defaults.update(kwargs)
    return types.SimpleNamespace(**defaults)


def simple_borehole():
    """One realistic cohesive layer, deep enough for any footing depth used
    below -- these tests are about the length_m plumbing, not about
    exercising every soil-parameter edge case (that's test_batch_analysis.py
    and test_step8_hardening.py's job)."""
    return [
        make_layer(id="L1", from_m=0.0, to_m=10.0, classification="CI",
                   cohesion_t_m2=5.0, friction_angle_deg=0.0,
                   bulk_density_t_m3=1.8, specific_gravity=2.7,
                   moisture_content_pct=22.0, n_value=8,
                   compression_index_cc=0.25, initial_void_ratio_e0=0.75),
    ]


# ---------------------------------------------------------------------------
# PART A -- run_batch_cases' new global `length_m` parameter
# ---------------------------------------------------------------------------

def test_no_global_no_case_length_m_defaults_to_square():
    """Neither the batch nor the case gives a length -- must fall back to
    the pre-existing default (square, L = B), completely unchanged from
    before Step 13."""
    layers = simple_borehole()
    cases = [{"case_id": "A", "width_m": 2.4, "depth_m": 1.8}]
    result = run_batch_cases(layers=layers, water_table_depth_m=5.0, cases=cases)
    row = result["combinations"][0]
    assert row.get("error") is None
    assert row["length_m"] == 2.4  # == width_m


def test_global_length_m_applies_when_case_omits_it():
    """THE core Step 13 fix: a batch-wide length_m must actually reach a
    case that doesn't specify its own -- before this fix there was no such
    parameter, so this would have silently used the square default instead
    regardless of any 'global' value an engineer thought they'd set."""
    layers = simple_borehole()
    cases = [{"case_id": "A", "width_m": 1.5, "depth_m": 1.5}]
    result = run_batch_cases(layers=layers, water_table_depth_m=5.0, cases=cases, length_m=3.0)
    row = result["combinations"][0]
    assert row.get("error") is None
    assert row["length_m"] == 3.0


def test_case_length_m_overrides_global_for_that_case_only():
    """A case with its own length_m must win over the batch-wide global --
    and must NOT leak into a sibling case that didn't specify one."""
    layers = simple_borehole()
    cases = [
        {"case_id": "A", "width_m": 1.5, "depth_m": 1.5},                    # no override -> global
        {"case_id": "B", "width_m": 1.5, "depth_m": 1.5, "length_m": 1.2},   # its own L
    ]
    result = run_batch_cases(layers=layers, water_table_depth_m=5.0, cases=cases, length_m=3.0)
    by_id = {r["case_id"]: r for r in result["combinations"]}
    assert by_id["A"]["length_m"] == 3.0, "case without its own L must use the global"
    assert by_id["B"]["length_m"] == 1.2, "case with its own L must override the global for THAT case only"


def test_case_length_m_explicit_none_falls_back_to_global():
    """A case that explicitly sends length_m: None (e.g. a JSON null from
    the frontend when a line has no L) must be treated the same as omitting
    the key entirely -- must NOT be mistaken for 'override with None'."""
    layers = simple_borehole()
    cases = [{"case_id": "A", "width_m": 2.0, "depth_m": 2.0, "length_m": None}]
    result = run_batch_cases(layers=layers, water_table_depth_m=5.0, cases=cases, length_m=3.0)
    assert result["combinations"][0]["length_m"] == 3.0


def test_case_length_m_overrides_even_with_no_global_set():
    """A per-case L must still apply even when the batch-wide global was
    never given at all (defaults to None -> square-per-case otherwise)."""
    layers = simple_borehole()
    cases = [{"case_id": "A", "width_m": 1.5, "depth_m": 1.5, "length_m": 2.8}]
    result = run_batch_cases(layers=layers, water_table_depth_m=5.0, cases=cases)  # no length_m kwarg at all
    assert result["combinations"][0]["length_m"] == 2.8


def test_multiple_cases_different_per_case_lengths_no_cross_contamination():
    """Several cases, each with a DIFFERENT own L, plus one using the
    global -- every row must end up with exactly its own value, never a
    neighbor's (the specific failure mode a shared/mutated dict could
    cause)."""
    layers = simple_borehole()
    cases = [
        {"case_id": "A", "width_m": 1.0, "depth_m": 1.0, "length_m": 1.0},
        {"case_id": "B", "width_m": 1.5, "depth_m": 1.5, "length_m": 2.0},
        {"case_id": "C", "width_m": 2.0, "depth_m": 2.0},  # global
        {"case_id": "D", "width_m": 2.5, "depth_m": 2.5, "length_m": 4.0},
    ]
    result = run_batch_cases(layers=layers, water_table_depth_m=5.0, cases=cases, length_m=9.9)
    by_id = {r["case_id"]: r["length_m"] for r in result["combinations"]}
    assert by_id == {"A": 1.0, "B": 2.0, "C": 9.9, "D": 4.0}


# ---------------------------------------------------------------------------
# PART B -- invalid length_m is still caught (this fix must not weaken
# existing validation -- _validate_positive_finite already runs on whatever
# L is finally chosen, global or per-case, unchanged code path)
# ---------------------------------------------------------------------------

def test_negative_global_length_m_is_a_case_level_error_not_a_crash():
    layers = simple_borehole()
    cases = [{"case_id": "A", "width_m": 1.5, "depth_m": 1.5}]
    result = run_batch_cases(layers=layers, water_table_depth_m=5.0, cases=cases, length_m=-1.0)
    row = result["combinations"][0]
    assert row.get("error") is not None
    assert result["successful"] == 0


def test_negative_case_length_m_is_a_case_level_error_and_others_still_run():
    """One case's bad L must not take down the whole batch -- matches this
    engine's existing per-case error isolation (already true before Step
    13; confirmed still true with the new global-fallback code path added)."""
    layers = simple_borehole()
    cases = [
        {"case_id": "BAD", "width_m": 1.5, "depth_m": 1.5, "length_m": -2.0},
        {"case_id": "GOOD", "width_m": 1.5, "depth_m": 1.5, "length_m": 2.0},
    ]
    result = run_batch_cases(layers=layers, water_table_depth_m=5.0, cases=cases, length_m=3.0)
    by_id = {r["case_id"]: r for r in result["combinations"]}
    assert by_id["BAD"].get("error") is not None
    assert by_id["GOOD"].get("error") is None
    assert by_id["GOOD"]["length_m"] == 2.0
    assert result["successful"] == 1
    assert result["total"] == 2


# ---------------------------------------------------------------------------
# PART C -- Grid mode (run_batch_matrix) must be completely unaffected --
# it already had its own length_m parameter before Step 13 and is not
# touched by this fix at all. These are a light confirmation, not a full
# re-test of grid mode (test_batch_analysis.py already owns that).
# ---------------------------------------------------------------------------

def test_grid_mode_length_m_still_works_unchanged():
    layers = simple_borehole()
    result = run_batch_matrix(
        layers=layers, water_table_depth_m=5.0,
        widths_m=[1.5], depths_m=[1.5], length_m=2.5,
    )
    assert result["combinations"][0]["length_m"] == 2.5


def test_grid_mode_no_length_m_defaults_to_square_unchanged():
    layers = simple_borehole()
    result = run_batch_matrix(
        layers=layers, water_table_depth_m=5.0,
        widths_m=[1.8], depths_m=[1.8], length_m=None,
    )
    assert result["combinations"][0]["length_m"] == 1.8


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
