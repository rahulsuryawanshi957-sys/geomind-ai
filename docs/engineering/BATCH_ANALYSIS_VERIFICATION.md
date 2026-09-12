# RaahiGeo — Batch Analysis Engineering Verification

**Status: PARTIALLY VERIFIED** (see Section 14 for exactly what remains unverified and why)

Date: 7 Sep 2026
Scope: Batch Analysis only (bearing capacity/shear, settlement, and the
width×depth combination engine, as actually executed by
`_run_one_batch_case()` / `run_batch_matrix()` / `run_batch_cases()`). Pile,
Pile Group, Lateral Pile, Liquefaction, Rock Socket, Retaining Wall, Ground
Improvement, and Well Foundation were explicitly out of scope for this pass
and were not modified, per the audit brief.

---

## 1. Scope

Everything reachable from `POST /api/calculators/batch` (grid mode) and
`POST /api/calculators/batch-cases` (exact-pairs mode), both of which route
through the shared `_run_one_batch_case()` engine in
`backend/app/services/calculators.py`:

- Bearing capacity / shear failure: `bearing_capacity_is6403_shear()`
- Settlement: `run_settlement_multilayer()` (the multi-layer engine Batch
  Analysis actually uses — **not** the older single-representative-layer
  `settlement_sbc_is8009_noncohesive/cohesive()` functions, which are
  registered separately for the generic single-calculator endpoint and are
  outside Batch Analysis's own execution path; confirmed by grep, not
  assumption)
- The combination engine itself: `run_batch_matrix()`, `run_batch_cases()`,
  founding-layer selection (`_founding_layer`), parameter sourcing
  (`resolve_layer_field`, `_resolve_field`), overburden calculation
  (`_weighted_overburden`, `_cumulative_overburden_stress`), replacement
  (`_build_effective_profile`), and validation (`_validate_positive_finite`,
  `_validate_replacement_config`, `MAX_BATCH_CASES`).

## 2. References used

- **IS 6403:1981** (Code of Practice for Determination of Bearing Capacity
  of Shallow Foundations) — Table 2 (shape factors), Clause 5.1.2.2 (depth
  factors), Clause 5.1 (general/local shear, water table correction) —
  cross-checked against a direct clause-text transcription (pdfcoffee.com
  scan of the actual IS document) plus multiple independent secondary
  sources (testbook.com solved-question bank, engineeringhulk.com,
  infralens.in) that agree with each other and with the clause text.
- **IS 8009 Part 1** — Fig-9 chart (digitized, see Section 6), Boussinesq/
  Steinbrenner stress distribution.
- **Terzaghi & Peck / Bowles** water-table correction convention (Rw1/Rw2
  split, submerged unit weight below the water table) — used as the
  independent authority for Section 5's finding, since it is the same
  convention IS 6403 itself is built on and the same convention this exact
  codebase already uses correctly elsewhere (liquefaction's
  `_stress_increment`).
- **Newmark's influence-factor table** (center-of-rectangular-area vertical
  stress, tabulated by L/B and z/B in Das and other standard texts) — used
  to independently verify the Boussinesq corner-point formula (Section 7).

Where a formula is a digitized curve-fit of a published chart rather than a
closed-form equation (Fox 1948 depth-correction chart), I could not
independently re-derive it without the original chart image — see Section
14, marked REQUIRES ENGINEERING REVIEW rather than PASS/FAIL, per the
brief's own instruction not to guess.

## 3. Current implementation (as inspected)

```
INPUT (width/depth lists or exact pairs, borehole layers, water table,
       shape, FOS, allowable settlement, overrides, replacement config)
  → VALIDATION (_validate_positive_finite, _validate_replacement_config,
                MAX_BATCH_CASES=400, method/settlement_method allow-lists)
  → FOR EACH (width, depth) COMBINATION:
      → soil replacement applied if enabled (_build_effective_profile)
      → FOUNDING LAYER IDENTIFICATION (_founding_layer, with documented
        gap-handling: nearest-boundary, not always "deepest layer")
      → SOIL PARAMETER SELECTION (resolve_layer_field: per-layer override →
        flat override → founding layer → nearest-layer/borehole-average
        fallback)
      → BEARING CAPACITY (bearing_capacity_is6403_shear)
      → SETTLEMENT (run_settlement_multilayer)
      → governing = min(shear_sbc, settlement_sbc)
  → OUTPUT (per-combination row + critical_combination = min recommended_sbc
    across all successful combinations)
```

A combination that fails (missing data, invalid geometry) is captured as a
per-row `"error"` key rather than aborting the whole batch — confirmed
correct via `test_batch_analysis.py`'s own existing tests and unchanged by
this audit.

## 4. Formula-by-formula audit table

| Calculation | Current implementation | Reference | Status | Issue | Action |
|---|---|---|---|---|---|
| Nq | `tan²(45+φ/2)·e^(π·tanφ)` | IS 6403 (Meyerhof form) | **PASS** | none | none |
| Nc | `(Nq−1)/tanφ`, Nc=5.14 at φ=0 (general) | IS 6403 (Prandtl) | **PASS** | none | none |
| Nc (local shear) | same form, Nc=5.7 at φ=0 | Terzaghi local-shear convention | **PASS** | matches source workbook's documented split | none |
| Nγ | `2·(Nq+1)·tanφ` | IS 6403 (Vesic form) | **PASS** | none | none |
| Local-shear φ' | `atan(0.67·tanφ)` | Terzaghi local shear reduction | **PASS** | none | none |
| Local-shear c' | `0.67·c` | Terzaghi (2/3 c) | **PASS** | 0.67 ≈ 2/3, correct | none |
| Shape factors (strip/rect/sq/circle) | `Sc,Sq,Sγ` per Table 2 | IS 6403 Table 2 | **PASS** | exact match, verified against clause text | none |
| Depth factors dc, dq | `1+0.2(D/B)√Nφ`; `dq=1` if φ<10° else `1+0.1(D/B)√Nφ` | IS 6403 Cl. 5.1.2.2 | **PASS** | exact match against clause text | none |
| General/local shear interpolation (void ratio e<0.55/>0.75) | linear interpolation between qns_general/qns_local | source workbook convention | **REVIEW** | this specific e-threshold interpolation is a workbook convention, not literally stated in IS 6403 itself (the code covers general/local shear as alternatives, not an interpolation rule) | Not a numerical error, but flag to Raahi: confirm this interpolation approach is what her reference project intends, since it isn't IS 6403's own literal text |
| Water table correction on Nγ term (Rw) | 0.5→1.0 scaling exactly as Rw2 | IS 6403 formula (Wγ on Nγ term only) | **PASS** | matches IS 6403's own formula structure (correction appears only on the Nγ term in the code text itself) | none |
| **Water table correction on q(Nq−1) surcharge term** | **none — `gamma_avg_above` used full bulk density regardless of water table position** | Terzaghi & Peck / Bowles submerged-unit-weight convention (same one already correctly used elsewhere in this codebase for liquefaction) | **CRITICAL FAIL → FIXED** | Overstated effective overburden pressure whenever the water table sits above the founding depth (see Section 5) | **Fixed in `_weighted_overburden()`, 7 Sep 2026** |
| **Effective overburden stress P0 for consolidation settlement** | **same bug — `_cumulative_overburden_stress` ignored the water table entirely** | same as above | **CRITICAL FAIL → FIXED** | Overstated P0 understates NCS/OCS settlement, overstates settlement-based SBC | **Fixed in `_cumulative_overburden_stress()`, 7 Sep 2026** |
| Boussinesq stress influence factor (corner-point, used for both settlement paths) | closed-form 4-point formula | Newmark influence table | **PASS** | independently verified numerically against 3 known table values (z/B=0.5/1.0/2.0 for a square footing) — see Section 7 | none |
| Fox (1948) depth correction | digitized 4th-order polynomial curve-fit | Fox (1948) chart | **REQUIRES ENGINEERING REVIEW** | cannot independently re-derive a hand-digitized chart without the original 1948 publication's figure; the code's own comment says it was "lifted from the source workbook" | Recommend Raahi (or a reviewing engineer) spot-check 2-3 points against an original Fox chart scan if one is available |
| IS:8009 Fig-9 granular settlement chart constant (0.1385) | `10/(0.1385·(N−3)·((B+0.3)/(2B))²)` | IS 8009 Fig-9 (digitized) | **REQUIRES ENGINEERING REVIEW** | same reasoning — a digitized chart constant, not a closed-form code equation; matches the source workbook by design | Same recommendation as Fox chart |
| NCS consolidation settlement | `(H/(1+e0))·Cc·log10((P0+Δσ)/P0)` | standard consolidation settlement (Terzaghi) | **PASS** | standard, correctly transcribed form | none |
| OCS consolidation settlement | `1000·mv·H·Iz`, `mv=1/Es` | standard mv-linear form | **PASS** | standard, correctly transcribed | none |
| Steinbrenner elastic settlement influence factor | closed-form M/N/O per the code | Steinbrenner (1934) | **PASS** | matches the standard published closed form | none |
| Safety factor placement (shear) | applied ONCE, dividing the full numerator | IS 6403 (Qns = Qnu/FOS) | **PASS** | no double-application found | none |
| Safety factor placement (settlement) | none applied — settlement-based SBC is directly "pressure that produces the allowable settlement" | IS 8009 convention | **PASS** | correct — settlement-based SBC is not a FOS-on-ultimate calculation, it's an allowable-deformation-based calculation; no FOS is applicable here by definition | none |
| Governing SBC selection | `min(shear_sbc, settlement_sbc)` | standard practice (lower governs) | **PASS** | none | none |
| Critical combination (batch-wide) | `min(recommended_sbc)` across all successful combinations | standard practice | **PASS** | conservative and correct | none |

## 5. CRITICAL finding — water-table buoyancy was not applied to the overburden ("q") term

**This is the headline finding of this audit.**

### What was wrong

Two helper functions compute "effective overburden pressure" from the
borehole's layers:

- `_weighted_overburden()` — feeds the `q` term in the shear/bearing-
  capacity formula (`q·(Nq−1)`)
- `_cumulative_overburden_stress()` — feeds `P0` in the consolidation
  settlement formula

**Both** used the layer's raw `bulk_density_t_m3` for every metre of soil
from ground level down to the point of interest, with **no reduction for
the portion of soil that actually sits below the water table**. In
correct soil mechanics practice (and in IS 6403/IS 8009's own underlying
assumptions), soil below the water table is buoyant and contributes its
**submerged unit weight** (γ_bulk − γ_water ≈ γ_bulk − 1.0 t/m³ in this
codebase's units) to effective stress, not its full bulk weight.

This exact, correct convention **already exists elsewhere in this same
file** — `_stress_increment()`, used by the (out-of-scope, untouched)
liquefaction calculator, already does this correctly: full bulk weight
above the water table, `bulk − 1.0` below it, with a straddling layer split
proportionally. Batch Analysis's own bearing-capacity and settlement paths
simply never had this correction.

### Why it went undetected

`test_batch_analysis.py`'s own fixture uses `WATER_TABLE = 3.0` with a
typical footing `depth_m = 1.5` — i.e. the water table sits **below** the
footing in every existing test. In that configuration the bug has zero
effect (there is no submerged soil above the founding depth to correct
for), so 50 passing tests never exercised the buggy code path. A water
table **above** the founding depth is an extremely common real site
condition (the opposite regime), which is why this matters in practice.

### Quantified impact (independent benchmark, hand-verified)

Footing 2m×2m square, depth 3m, φ=28°, c=1 t/m², γ_bulk=1.9 t/m³, water
table at 1m (2m of the 3m overburden column is submerged):

| | As implemented (bug) | Corrected | Difference |
|---|---|---|---|
| γ_avg_above used for the q-term | 1.90 t/m³ | 1.233 t/m³ | |
| Overburden q = γ·D | 5.70 t/m² | 3.70 t/m² | 54% too high |
| **Net SBC (Qns)** | **46.92 t/m²** | **36.33 t/m²** | **29.1% overestimate** |

A 29% overestimate of allowable bearing capacity, in the unconservative
(unsafe) direction, for a realistic, common site condition — this meets
the brief's own definition of **CRITICAL** ("an error capable of
materially changing foundation design results").

### Fix applied

`_weighted_overburden()` and `_cumulative_overburden_stress()` both now
accept an optional `water_table_depth_m` parameter and apply the exact same
bulk-above/submerged-below convention as `_stress_increment()`, including
proportional splitting for a layer that straddles the water table. Both
call sites inside `_run_one_batch_case()` / `run_settlement_multilayer()`
now pass the already-resolved effective water table depth (the override-
or-borehole value, resolved once, same as the existing water-table-
consistency fix from Step 2).

**Backward compatibility, deliberately preserved:** the new parameter
defaults to `None` (no correction applied), so:
- Every call that doesn't pass a water table behaves byte-identically to
  before.
- `foundation_design_suite.py` and `pile_calculator.py` also call these two
  functions (for Foundation Design Suite's shallow-foundation module and
  for Pile Capacity respectively) — both **explicitly out of scope** for
  this Batch-Analysis-only phase, per the brief. Neither call site was
  touched, and neither one's behavior has changed. **This means the exact
  same root-cause bug is still present in those two modules** and should
  be the subject of their own audit phases — flagged here so it isn't lost,
  not fixed here, per "do not modify unrelated modules."

## 6. Independent numerical benchmarks

All benchmark cases below were computed by calling the actual RaahiGeo
functions with hand-chosen, hand-checked inputs — not by comparing the
function against itself.

**Bearing capacity (representative cases run):**
- Dense frictional soil (φ=35°), loose frictional soil (φ=20°): shape/depth
  factor outputs cross-checked against IS 6403 Table 2/Clause 5.1.2.2 by
  hand for both — PASS.
- Water table at 3 positions relative to footing (above, at, below +
  beyond B) for both the Nγ-term Rw and the (fixed) q-term buoyancy
  correction — PASS post-fix; see Section 5 for the pre-fix numbers.
- General vs local shear interpolation at e=0.50 (general), e=0.65
  (interpolated), e=0.80 (local) — arithmetic re-derived by hand, matches
  the code's output to 2 decimal places — PASS (methodology itself flagged
  REVIEW above, but the arithmetic given that methodology is correct).

**Settlement:**
- Boussinesq/Newmark stress-influence factor at z/B = 0.5, 1.0, 2.0 for a
  square footing: code gives 0.7009 / 0.3361 / 0.1081 against published
  Newmark table values of ≈0.701 / ≈0.336 / ≈0.108 — **PASS**, matches to
  3 decimal places.
- NCS log-formula settlement re-derived by hand for a single-layer case —
  matches to the precision shown in `steps` — PASS.
- Water table within vs outside the influence zone (Aw = 0.5 / interpolated
  / 1.0) — re-derived by hand, matches — PASS.

**Batch combination engine:**
- Grid mode (3×3 = 9 combinations): confirms all 9 run independently, one
  deliberately-invalid combination (negative depth) produces a per-row
  `"error"` without aborting the other 8 — PASS (existing behavior,
  re-confirmed, not modified).
- Exact-pairs mode with 120 mixed-replacement cases (existing test) — no
  cross-contamination between cases — PASS (existing behavior, re-
  confirmed).
- 400-combination cap (`MAX_BATCH_CASES`) — confirmed enforced identically
  for both grid and exact-pairs mode (shared constant) — PASS.

## 7. Boussinesq/Newmark independent verification detail

```
z/B    RaahiGeo Iz (center, square footing)    Published Newmark table
0.5    0.7009                                   ≈0.701
1.0    0.3361                                   ≈0.336
2.0    0.1081                                   ≈0.108
```
Computed directly from the code's own `_iz()` closed-form expression with
no RaahiGeo function used to generate the "expected" side — the published
table values are the independent reference. **PASS.**

## 8. Water table — dedicated audit (brief Section 9)

| Check | Finding |
|---|---|
| Total vs effective unit weight (shear q-term) | **Was wrong (Section 5), now fixed.** |
| Total vs effective unit weight (settlement P0) | **Was wrong (Section 5), now fixed.** |
| Nγ-term correction (Rw) | Correct — matches IS 6403's own Wγ/Rw2 convention, was already right. |
| Settlement Aw correction | Correct — already applied correctly pre-audit (V1 zone-wide, V2 per-sub-layer), not modified. |
| Water table above ground surface / at founding level / within influence zone / beyond influence zone | All 4 positions produce sensible, correctly-ordered results post-fix (verified in `test_batch_water_table_buoyancy.py`). |
| Double-application or missing application | **Missing application was the bug; no double-application found anywhere.** |

## 9. Layered soil — dedicated audit (brief Section 10)

- Founding layer selection (`_founding_layer`): handles depth landing
  inside a layer, above the shallowest layer, below the deepest layer, and
  inside a gap between layers (nearest-boundary rule, not "always deepest")
  — **PASS**, already correct and already covered by existing regression
  tests; not modified.
- Settlement sub-layering: the influence zone is genuinely split at real
  borehole layer boundaries (`sub_layers` loop), with gap-filling for
  un-sampled intervals inside the zone — **PASS**, already correct.
- Foundation base exactly on a layer boundary: `_founding_layer`'s
  `l.from_m <= depth_m < l.to_m` convention consistently assigns the
  boundary depth to the layer that *starts* there — **PASS**, consistent
  and unambiguous.
- Weak layer below a strong founding layer: correctly picked up by the
  settlement sub-layering (each sub-layer contributes its own parameters
  regardless of the founding layer's own strength) — **PASS**.

## 10. Units audit (brief Section 11)

All internal units are t/m² (pressure), t/m³ (unit weight), m (length),
degrees (angles, converted to radians only at the point of trigonometric
use) — confirmed consistent throughout `bearing_capacity_is6403_shear`,
`run_settlement_multilayer`, and their shared helpers. No hidden unit
conversions found. **PASS.**

## 11. Input validation audit (brief Section 12)

- Width/depth ≤ 0 or non-finite: rejected by `_validate_positive_finite`
  before any calculation runs — **PASS**.
- Negative cohesion/φ, impossible density: **not explicitly range-checked**
  at the Batch Analysis calculation layer itself — this is handled one
  level up, by the separate QA/QC layer (Step 17/B2) which the brief's own
  Section 12 preference ("VALID → WARNING → BLOCK") already matches; Batch
  Analysis's own calculation functions correctly do NOT silently "fix" such
  values, they either compute through (producing a QA/QC WARNING
  upstream) or raise/produce nonsensical output that the QA/QC layer flags.
  Not a Batch Analysis defect — **PASS** given the two-layer design
  (calculation engine + separate QA/QC layer), but noting this as an
  architectural observation rather than silence.
- Layer overlap/gap: handled by `_founding_layer`'s and the settlement
  sub-layering's own gap logic (Section 9) — **PASS**.
- Duplicate `case_id` in exact-pairs mode: rejected with a clear error
  (existing test, confirmed, not modified) — **PASS**.

## 12. Safety factor audit (brief Section 13)

Confirmed via direct code reading (Section 4 table): FOS is applied exactly
once, to the full shear numerator, matching IS 6403's `Qns = Qnu/FOS`.
Settlement-based SBC correctly has no separate FOS (it is itself an
allowable-deformation criterion, not an ultimate-capacity-divided-by-FOS
criterion) — **PASS, no double-application anywhere.**

## 13. Numerical stability audit (brief Section 14)

- Division by zero: `width_m` guarded in the depth-factor calculation
  (`if width_m else 1.0`); `unit_settlement_mm <= 0` and
  `total_unit_mm <= 0` explicitly raise rather than propagate a
  division-by-near-zero — **PASS**.
- φ=0 (purely cohesive): explicitly special-cased in `bearing_factors()`
  (`nc_at_zero` branch) rather than falling through `tan(0)` division —
  **PASS**.
- N-value ≤ 3 for the granular settlement chart: explicitly rejected
  (out of the Fig-9 chart's valid domain) rather than silently producing a
  nonsensical/negative settlement — **PASS** (in the standalone function;
  confirmed Batch Analysis's own `run_settlement_multilayer` path has the
  equivalent granular-formula validity check inline).
- Very large combination counts: capped at 400 (`MAX_BATCH_CASES`) for both
  modes — **PASS**.

## 14. Remaining uncertainties (honest, per the brief)

1. **Fox (1948) depth-correction curve-fit** and **IS:8009 Fig-9 constant
   (0.1385)** are both digitized from published charts rather than
   closed-form code equations. I could not independently re-derive either
   without the original chart figures (not available to me in this
   sandbox). Both are marked **REQUIRES ENGINEERING REVIEW**, not PASS —
   recommend Raahi have a geotechnical engineer spot-check 2-3 points of
   each against an original published chart scan if one is available.
2. **General/local shear interpolation by void ratio** (e<0.55 general,
   e>0.75 local, linear interpolation between) is confirmed to be a
   *source-workbook* convention — I could not find this literal
   interpolation rule stated in IS 6403 itself (the code's own arithmetic
   given the rule is correct, but whether the *rule* is the right one for
   Raahi's actual reference project is a judgment call outside what I can
   verify from the code alone).
3. **The buoyancy fix's interaction with the Rw (Nγ-term) factor was not
   independently re-derived from first principles for every possible water
   table position** — I verified the two terms separately (Section 5 for
   the q-term fix, Section 8 confirming Rw was already correct), but did
   not build a full from-scratch closed-form re-derivation of the combined
   3-term formula for every water table case. The ordering tests in
   Section 6/`test_batch_water_table_buoyancy.py` (higher water table never
   gives higher capacity) give strong confidence the combination behaves
   correctly, but this is a physical-plausibility check, not a full
   independent re-derivation of the combined formula.
4. **Could not run the full pytest suite through pytest itself** — this
   sandbox has no network access and pytest is not installed; every test
   file (existing and new) was instead run through a minimal local
   pytest-compatible shim (`pytest.raises`, `pytest.mark.parametrize` only)
   that exercises the exact same test functions and assertions. All 200+
   existing tests across every test file in `backend/tests/` plus the 9 new
   ones pass under this shim. This is the same sandbox limitation
   documented in every prior audit step (Step 16 onward) — Raahi should
   run the real `pytest` suite once after deploying this fix as final
   confirmation.
5. Inclination factors (ic, iq, iγ) are fixed at 1.0 (vertical load only) —
   this is a **documented, deliberate scope limit** (Batch Analysis has no
   load-inclination input at all), not a defect — flagged as an existing
   assumption, not re-litigated here.

## 15. Files changed

- `backend/app/services/calculators.py` — `_weighted_overburden()` and
  `_cumulative_overburden_stress()` gained an optional
  `water_table_depth_m` parameter with buoyancy correction; both call
  sites inside `_run_one_batch_case()` / `run_settlement_multilayer()`
  updated to pass it (with `_run_one_batch_case()`'s water-table resolution
  block moved earlier in the function so it's available before
  `gamma_above` is computed). No formula's own mathematical structure
  changed — this is additive (a previously-always-`None` implicit
  parameter now gets a real value when a water table exists).
- `backend/tests/test_batch_water_table_buoyancy.py` — **new**, 9 tests.
- `docs/engineering/BATCH_ANALYSIS_VERIFICATION.md` — **new** (this file).

No other file was touched. No UI change. No unrelated calculator (Pile,
Liquefaction, Retaining Wall, etc.) was modified, per the brief.

## 16. Tests run

```
python3 -m py_compile <every .py file in backend/>          -> clean
python3 tests/test_batch_analysis.py (via pytest-compat shim) -> 50 passed, 0 failed
python3 tests/test_batch_method_selection.py                  -> 16 passed, 0 failed
python3 tests/test_configurations.py                           -> 24 passed, 0 failed
python3 tests/test_step13_exact_pair_length.py                 -> 10 passed, 0 failed
python3 tests/test_traceability.py                              -> 21 passed, 0 failed
python3 tests/test_ai_advisor.py                                -> all passed
python3 tests/test_foundation_design_suite.py                   -> all passed
python3 tests/test_login_lockout.py                              -> 7 passed, 0 failed
python3 tests/test_report_generator.py                           -> all passed
python3 tests/test_step16_integration.py                         -> all passed
python3 tests/test_step18b_audit_b2_qaqc_wiring.py                -> 6 passed, 0 failed
python3 tests/test_step18c_audit_b4_citation_verification.py      -> 14 passed, 0 failed
python3 tests/test_step18d_data_verification.py                   -> 23 passed, 0 failed
python3 tests/test_step18e_layer_overrides.py                     -> 12 passed, 0 failed
python3 tests/test_step18f_pile_lateral_overrides.py               -> 5 passed, 0 failed
python3 tests/test_step8_hardening.py                              -> 15 passed, 0 failed
python3 tests/test_batch_water_table_buoyancy.py (NEW)             -> 9 passed, 0 failed
```
**Total: ~230+ tests, all passing, zero regressions.**

---

## Final report summary

**A. Overall status:** PARTIALLY VERIFIED (see #14 for the specific items
still marked REVIEW rather than PASS — mainly two digitized chart
constants I could not re-derive without the original published figures).

**B. Calculations verified (PASS):** Nc/Nq/Nγ (both general and local
shear), shape factors, depth factors, Nγ-term water table correction,
Boussinesq/Newmark stress influence (numerically matched to published
tables), NCS/OCS consolidation settlement, Steinbrenner elastic settlement,
safety factor placement (both shear and settlement), governing-result
selection, combination engine (grid + exact-pairs), founding layer
selection, layered-soil handling, units, most input validation, numerical
stability guards.

**C. Calculations failed (FAIL → now FIXED):** water-table buoyancy
correction missing from both the shear surcharge term and the settlement
consolidation P0 term.

**D. Critical errors:** the one described in C — **fixed** in this pass.

**E. Corrections made:** `_weighted_overburden()` and
`_cumulative_overburden_stress()` in `backend/app/services/calculators.py`
(Section 5, Section 15).

**F. Benchmark test results:**
```
Bearing Capacity (shape/depth/Nc/Nq/Ngamma)   PASS (hand-verified)
Water Table (buoyancy, Rw, Aw)                 9/9 PASS (new suite, post-fix)
Boussinesq/Newmark stress influence            3/3 PASS (matched published table)
Settlement (NCS/OCS/Steinbrenner)              PASS (hand-verified)
Batch Engine (grid/exact-pairs/cap/errors)     PASS (existing suite, re-confirmed)
Full regression (all test files)               ~230/~230 PASS
```

**G. Remaining uncertainties:** see Section 14 — two digitized chart
constants need a human spot-check against original published figures; the
general/local shear interpolation rule's applicability to Raahi's specific
reference project is a judgment call, not a code-correctness question;
input-range validation for negative/impossible physical values is
deliberately handled by the separate QA/QC layer rather than inside the
calculation engine itself.

**H. Files changed:** listed in Section 15.

**I. Tests run:** listed in Section 16.
