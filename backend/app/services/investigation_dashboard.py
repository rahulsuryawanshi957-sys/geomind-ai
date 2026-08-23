"""
Investigation Dashboard aggregation -- Step 7 (23 Aug 2026).

Read-only rollup of everything already stored/derived for a Project's linked
boreholes: location/detail summary, groundwater, soil/rock layer summary,
SPT profile, lab-data-availability overview, Step 6 interpretation status,
and Step 5 data-quality warnings.

Per the brief: REUSES Step 5 (app.services.lab_data's validate_layer_ranges
/ check_layer_continuity) and Step 6 (app.services.soil_rock_interpretation's
interpret_borehole) exactly as they are -- nothing here re-implements or
duplicates that logic, and nothing here is a design/engineering calculation
(no bearing capacity, no settlement, no calculators.py involvement at all).
This module only counts, groups, and passes through what those two layers
already produce, for one project's boreholes at once.

Never writes to the database.
"""
from __future__ import annotations

from app.services.lab_data import validate_layer_ranges, check_layer_continuity
from app.services.soil_rock_interpretation import interpret_borehole, _is_rock_layer


def _layer_to_dict(layer) -> dict:
    """Plain-dict view of a SoilLayer ORM object, with exactly the keys
    validate_layer_ranges()/check_layer_continuity() (Step 5) read. Those
    functions were written for the upload path's parsed dicts -- this is the
    same adapter idea, just going the other way (ORM object -> dict) so they
    can be reused unchanged here instead of being reimplemented."""
    fields = (
        "from_m", "to_m", "n_value", "moisture_content_pct", "fines_content_pct",
        "core_recovery_pct", "rqd_pct", "specific_gravity", "friction_angle_deg",
        "bulk_density_t_m3",
    )
    return {f: getattr(layer, f, None) for f in fields}


# Lab-data fields surfaced in the "available laboratory data" overview --
# deliberately the same set of physical/index/strength properties SoilLayer
# already stores (Step 5); this just counts how many layers in the project
# have each one, it does not add any new field.
_LAB_DATA_FIELDS = [
    ("bulk_density_t_m3", "Bulk density"),
    ("specific_gravity", "Specific gravity"),
    ("moisture_content_pct", "Moisture content"),
    ("cohesion_t_m2", "Cohesion"),
    ("friction_angle_deg", "Friction angle"),
    ("compression_index_cc", "Compression index (Cc)"),
    ("initial_void_ratio_e0", "Initial void ratio (e0)"),
    ("fines_content_pct", "Fines content"),
]

_ROCK_DATA_FIELDS = [
    ("core_recovery_pct", "Core recovery"),
    ("rqd_pct", "RQD"),
    ("ucs_kg_cm2", "UCS"),
]


def _borehole_location_summary(bh) -> dict:
    depths = [l.to_m for l in bh.layers if l.to_m is not None]
    return {
        "id": bh.id,
        "borehole_id": bh.borehole_id,
        "easting": bh.easting,
        "northing": bh.northing,
        "rl_m": bh.rl_m,
        "date_of_boring": bh.date_of_boring,
        "water_table_depth_m": bh.water_table_depth_m,
        "layer_count": len(bh.layers),
        "max_depth_m": max(depths) if depths else None,
    }


def _spt_profile(bh) -> dict:
    """Depth vs N for every layer of this borehole that has an SPT N-value --
    plain pass-through of stored data (no correlation/interpretation here;
    that's Step 6's job and is reported separately)."""
    points = [
        {"from_m": l.from_m, "to_m": l.to_m, "n_value": l.n_value}
        for l in sorted(bh.layers, key=lambda l: (l.from_m or 0))
        if l.n_value is not None
    ]
    if not points:
        return {"points": [], "min_n": None, "max_n": None, "count": 0}
    values = [p["n_value"] for p in points]
    return {"points": points, "min_n": min(values), "max_n": max(values), "count": len(points)}


def _lab_data_availability(all_layers: list) -> dict:
    total = len(all_layers)
    result = {}
    for field, label in _LAB_DATA_FIELDS + _ROCK_DATA_FIELDS:
        # Only count genuinely numeric values as "data present" -- some real
        # source spreadsheets carry a placeholder like '-' or Excel's own
        # '#VALUE!' error text straight through into an otherwise-numeric
        # cell (see the 23 Aug 2026 fix note on validate_layer_ranges in
        # app/services/lab_data.py); such a cell is not usable lab data and
        # shouldn't be counted as if it were.
        have = sum(1 for l in all_layers if isinstance(getattr(l, field, None), (int, float)))
        result[field] = {"label": label, "layers_with_data": have, "total_layers": total}
    return result


def _data_quality_warnings(bh) -> list[dict]:
    """Reuses Step 5's validate_layer_ranges (per layer) and
    check_layer_continuity (whole borehole) UNCHANGED -- see module
    docstring. Each warning is tagged with which borehole/layer it's about,
    since this runs across an entire project's boreholes at once (the
    original functions are per-borehole/per-layer and don't need to know
    that)."""
    warnings = []
    layer_dicts = [_layer_to_dict(l) for l in bh.layers]
    for layer, ld in zip(bh.layers, layer_dicts):
        for issue in validate_layer_ranges(ld):
            warnings.append({"borehole_id": bh.borehole_id, "layer_depth": f"{layer.from_m}-{layer.to_m}m", "issue": issue})
    for issue in check_layer_continuity(layer_dicts):
        warnings.append({"borehole_id": bh.borehole_id, "layer_depth": None, "issue": issue})
    return warnings


def build_investigation_dashboard(project, boreholes: list) -> dict:
    """Top-level entry point. `boreholes` must already have `.layers` loaded
    (the caller passes the same ORM objects the existing project/borehole
    endpoints use -- no new query pattern introduced)."""
    all_layers = [l for bh in boreholes for l in bh.layers]
    rock_layers = [l for l in all_layers if _is_rock_layer(l)]
    soil_layers = [l for l in all_layers if not _is_rock_layer(l)]

    groundwater = [
        {"borehole_id": bh.borehole_id, "water_table_depth_m": bh.water_table_depth_m}
        for bh in boreholes
    ]
    boreholes_missing_water_table = [g["borehole_id"] for g in groundwater if g["water_table_depth_m"] is None]

    # Step 6 interpretation, reused as-is, once per borehole.
    interpretation_by_borehole = {bh.id: interpret_borehole(bh.layers) for bh in boreholes}
    total_layers_interpreted = sum(
        r["total_layers"] - r["layers_with_insufficient_data"] for r in interpretation_by_borehole.values()
    )
    total_layers_flagged = sum(r["layers_with_insufficient_data"] for r in interpretation_by_borehole.values())

    quality_warnings = [w for bh in boreholes for w in _data_quality_warnings(bh)]

    return {
        "project_id": project.id,
        "project_name": project.name,
        "total_boreholes": len(boreholes),
        "borehole_locations": [_borehole_location_summary(bh) for bh in boreholes],
        "groundwater": {
            "per_borehole": groundwater,
            "boreholes_missing_water_table": boreholes_missing_water_table,
        },
        "layer_summary": {
            "total_layers": len(all_layers),
            "soil_layers": len(soil_layers),
            "rock_layers": len(rock_layers),
        },
        "spt_profile": {bh.borehole_id: _spt_profile(bh) for bh in boreholes},
        "lab_data_availability": _lab_data_availability(all_layers),
        "interpretation_status": {
            "total_layers": len(all_layers),
            "layers_interpreted": total_layers_interpreted,
            "layers_flagged_insufficient_data": total_layers_flagged,
            "per_borehole": {
                bh.borehole_id: {
                    "total_layers": interpretation_by_borehole[bh.id]["total_layers"],
                    "layers_with_insufficient_data": interpretation_by_borehole[bh.id]["layers_with_insufficient_data"],
                }
                for bh in boreholes
            },
        },
        "data_quality_warnings": quality_warnings,
    }
