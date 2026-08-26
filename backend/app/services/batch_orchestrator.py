"""
Multi-borehole Batch orchestration -- Step 13 Part B (23 Aug 2026).

AUDIT PERFORMED FIRST (per the brief's "do not rebuild from scratch"):
run_batch_cases() (exact-pairs mode) already has, per-case: multiple
foundation sizes (B/D/L), soil replacement scenarios, method comparison
(BatchCaseInput.method), automatic per-case governing (shear vs settlement,
already the `governing` key on every row), and full parameter/soil-profile
traceability (`parameter_trace`, `original_soil_profile`,
`effective_soil_profile`, `founding_layer`). The ONE thing genuinely
missing was running that same case set across MULTIPLE boreholes in one
request -- every existing batch endpoint takes exactly one `borehole_id`.
This module adds ONLY that, by calling run_batch_cases() unchanged once per
borehole and aggregating -- it does not recreate, wrap, or alter any of the
per-case engineering logic above.

What this module adds on top of run_batch_cases():
  1. Multiple boreholes/design locations -- the actual new capability.
  2. Cross-borehole governing/worst-case -- run_batch_cases already finds
     the governing case WITHIN one borehole (`critical_combination`); this
     finds the governing case across ALL selected boreholes together.
  3. Optional, honest pass/fail -- ONLY when the caller supplies
     `required_sbc_t_m2` (this codebase has no applied-load/demand concept
     anywhere else either, so a default threshold would be invented, not
     read); every row is tagged "pass"/"fail"/"not_evaluated" accordingly,
     never silently assumed.
  4. Full Project -> Borehole -> Case -> B/D/L -> Soil Scenario -> Method ->
     Code Reference -> Result traceability, by attaching project/borehole
     identity and a code reference to results run_batch_cases already
     produces per-case in full detail.
  5. A borehole with no soil layers is reported with a clear reason and
     produces NO result rows at all for it -- never a fabricated one.

Never invents a missing property, load, or threshold. Never mutates a
borehole's stored layers (run_batch_cases's own read-only guarantee is
untouched, since this module never constructs SoilLayer-like objects
itself -- it only ever passes through the real ORM objects the caller
already loaded).
"""
from __future__ import annotations


def run_project_batch(
    db, project_id: str, borehole_ids: list[str], cases: list[dict],
    shape: str = "square", length_m: float | None = None, fos: float = 2.5,
    allowable_settlement_mm: float = 25, consolidation_type: str = "NCS",
    rigidity_factor: float = 1.0, overrides: dict | None = None,
    default_method: str | None = None, default_settlement_method: str | None = None,
    configuration_id: str | None = None, required_sbc_t_m2: float | None = None,
) -> dict:
    from app.models import Project, BoreholeProfile
    from app.services.calculators import run_batch_cases
    from app.services.code_reference import build_code_reference

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ValueError(f"Project '{project_id}' not found.")

    query = db.query(BoreholeProfile).filter(BoreholeProfile.project_id == project_id)
    if borehole_ids:
        query = query.filter(BoreholeProfile.id.in_(borehole_ids))
    boreholes = query.all()
    if not boreholes:
        raise ValueError(
            "No boreholes found for this selection -- check the project has boreholes linked "
            "(Projects page -> Link Borehole) and, if borehole_ids was given, that those IDs "
            "actually belong to this project."
        )

    per_borehole = []
    all_valid_rows = []  # (borehole, row) pairs, for cross-borehole governing
    for bh in boreholes:
        if not bh.layers:
            per_borehole.append({
                "borehole_id": bh.id, "borehole_label": bh.borehole_id,
                "skipped": True,
                "reason": "This borehole has no soil layers recorded -- add Lab Data before "
                          "including it in a batch run. No result was calculated for it.",
                "combinations": [], "critical_combination": None,
            })
            continue

        result = run_batch_cases(
            layers=list(bh.layers), water_table_depth_m=bh.water_table_depth_m,
            cases=cases, shape=shape, length_m=length_m, fos=fos,
            allowable_settlement_mm=allowable_settlement_mm,
            consolidation_type=consolidation_type, rigidity_factor=rigidity_factor,
            overrides=overrides, default_method=default_method,
            configuration_id=configuration_id, default_settlement_method=default_settlement_method,
        )
        # Traceability: stamp which borehole each row came from, and an
        # honest pass/fail IF (and only if) a real threshold was given --
        # this is additive to what run_batch_cases already returned, never
        # a replacement of any of its fields.
        for row in result["combinations"]:
            row["borehole_id"] = bh.id
            row["borehole_label"] = bh.borehole_id
            if "error" in row:
                row["status"] = "error"
            elif required_sbc_t_m2 is not None:
                row["status"] = "pass" if row["recommended_sbc"] >= required_sbc_t_m2 else "fail"
                row["required_sbc_t_m2"] = required_sbc_t_m2
            else:
                row["status"] = "calculated_no_threshold_given"
            if "error" not in row:
                all_valid_rows.append((bh, row))

        per_borehole.append({
            "borehole_id": bh.id, "borehole_label": bh.borehole_id,
            "skipped": False, "reason": None,
            "combinations": result["combinations"],
            "critical_combination": result["critical_combination"],
            "total": result["total"], "successful": result["successful"],
        })

    overall_governing = None
    if all_valid_rows:
        gov_bh, gov_row = min(all_valid_rows, key=lambda pair: pair[1]["recommended_sbc"])
        overall_governing = {**gov_row, "borehole_id": gov_bh.id, "borehole_label": gov_bh.borehole_id}

    # Batch endpoints (run_batch_matrix/run_batch_cases) have never called
    # _finalize_result themselves (only the single-case calculators do), so
    # batch results have never carried a code_reference before this. Using
    # the IS:6403 shear key here (the same one every single shallow-
    # foundation calculator uses) as the representative reference for a
    # batch of shear+settlement checks -- each row's own `governing` key
    # already says whether shear or settlement controlled that specific
    # case, so this is a simplification for the batch-level summary, not a
    # claim that every row was governed by shear specifically.
    code_reference = build_code_reference("bearing_capacity_is6403_shear", {})

    warnings = [
        "Governing case/borehole is the LOWEST recommended_sbc across every successfully "
        "calculated (case x borehole) combination -- same 'lowest wins' convention as a "
        "single borehole's own critical_combination, just extended across boreholes.",
    ]
    skipped = [pb for pb in per_borehole if pb["skipped"]]
    if skipped:
        warnings.append(
            f"{len(skipped)} of {len(per_borehole)} selected borehole(s) had no layers and were "
            f"skipped entirely (see each one's own 'reason') -- they contribute NO rows to the "
            f"governing-case comparison above."
        )
    if required_sbc_t_m2 is None:
        warnings.append(
            "No required_sbc_t_m2 was given, so no pass/fail verdict is shown -- every row's "
            "status is 'calculated_no_threshold_given'. Provide a required bearing pressure to "
            "get an actual pass/fail per case."
        )

    return {
        "project_id": project.id,
        "project_name": project.name,
        "boreholes": per_borehole,
        "overall_governing": overall_governing,
        "code_reference": code_reference,
        "warnings": warnings,
    }
