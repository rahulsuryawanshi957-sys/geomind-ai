"""
Common input sanity-range checks shared across calculators (Step 9, 23 Aug
2026 -- "Strengthen the Geotechnical Calculation Engine and Validation
framework").

Deliberately separate from each calculator's own hard validation (which
still raises ValueError/HTTPException for missing or structurally invalid
inputs, e.g. from_m >= to_m, N-value <= 3 for SPT correction -- none of that
existing logic is touched). This module is for values that are numerically
fine but physically implausible (e.g. a friction angle of 80 degrees) --
those should produce a clear WARNING rather than either silently computing
a nonsense result or blocking a genuinely unusual-but-real input. Same
philosophy as validate_layer_ranges() in app/services/lab_data.py (Step 5).

Coverage is necessarily partial and says so explicitly rather than
pretending otherwise: most calculator inputs already follow a consistent
suffix-based naming convention (phi_deg, cohesion_t_m2, water_table_depth_m,
fos_compression, etc.) that SUFFIX_RANGES below checks generically. A few
modules -- retaining_wall_calculator.py chief among them -- use short,
un-suffixed field names matching their own source reference workbook
exactly (phi, cohesion, gamma, delta, beta, kh, kv, mu) instead; those
specific known fields are covered by EXACT_NAME_RANGES. Any input name not
matched by either table is silently skipped -- this never guesses a range
for a field it doesn't recognize, which would risk a false, misleading
warning (arguably worse than no warning at all).
"""

# (prefix_or_suffix, low, high, label, match_kind) -- checked via startswith
# ("prefix") or endswith ("suffix").
SUFFIX_RANGES: list[tuple[str, float, float, str, str]] = [
    ("_deg", -5, 55, "an angle in degrees", "suffix"),
    ("_pct", 0, 100, "a percentage", "suffix"),
    ("percent", 0, 100, "a percentage", "suffix"),
    ("fos", 1.0, 5.0, "a factor of safety", "prefix"),
]

# Exact field names -- specifically for retaining_wall_calculator.py's
# RetainingWallRequest, whose fields intentionally match its source
# workbook's own short names rather than the suffixed convention (see that
# module's docstring for units), PLUS every real geotechnical parameter
# name used across the rest of the app's calculator schemas that doesn't
# happen to end in one of SUFFIX_RANGES' generic suffixes (Audit
# follow-up, 4 Sep 2026 -- "full trust in calculations" request: read
# every calculator schema field name in app/schemas.py end-to-end and
# found cohesion_t_m2, bulk_density_t_m3, specific_gravity,
# compression_index_cc, initial_void_ratio_e0, and ucs_kg_cm2/ucs_t_m2 --
# arguably the most consequential inputs to bearing-capacity/settlement
# accuracy of all -- had ZERO range checking here, despite this function
# already being wired into every calculator via B2's fix. A wildly wrong
# cohesion or void ratio changes a calculated SBC or settlement far more
# than an out-of-range angle does, so this was the biggest real gap in
# "can I trust what this calculator computed" terms).
#
# Same lab_data.py ranges reused verbatim where the SAME physical
# quantity is checked in both places (bulk_density_t_m3, specific_gravity)
# -- so a value that passes the upload-time check can't then silently fail
# (or vice-versa) the calculation-time check for no reason other than two
# people having picked different numbers for the same thing.
#
# Deliberately NOT added: elastic_modulus_t_m2, pile_material_modulus_t_m2,
# limit_pressure_t_m2, plate_load_field_value_t_m2, required_sbc_t_m2 --
# each legitimately spans multiple orders of magnitude depending on
# material (soft clay vs. dense rock, or an arbitrary design target for
# required_sbc_t_m2), so any single range wide enough to never false-flag
# a real value would be too wide to ever catch a real mistake either --
# exactly the "false, misleading warning" this module's own docstring
# already says to avoid, so these stay silently un-checked rather than
# checked badly.
EXACT_NAME_RANGES: dict[str, tuple[float, float, str]] = {
    "phi": (0, 50, "friction angle (deg)"),
    "delta": (0, 50, "wall friction angle (deg)"),
    "beta": (-30, 45, "backfill slope angle (deg)"),
    "cohesion": (0, 500, "cohesion (kPa)"),
    "gamma": (10, 25, "unit weight (kN/m3)"),
    "gamma_sat": (10, 25, "saturated unit weight (kN/m3)"),
    "gamma_c": (20, 26, "concrete unit weight (kN/m3)"),
    "kh": (0, 0.5, "horizontal seismic coefficient"),
    "kv": (0, 0.35, "vertical seismic coefficient"),
    "mu": (0.1, 0.9, "base friction coefficient"),
    "rmr": (0, 100, "Rock Mass Rating"),
    "water_table_depth_m": (0, 200, "water table depth (m)"),
    # Bug found 4 Sep 2026: this entry was "n_field", which is not, and
    # never has been, an actual input field name anywhere in this app --
    # it coincidentally matches an unrelated internal parameter name in
    # app/services/calculators.py's spt_correction() function, a plain
    # Python argument that never passes through this dict-based checker at
    # all. The real field name used everywhere N-value is an input is
    # "n_value" (see SoilLayer's own model field and every calculator
    # schema's `overrides` dict). This means the SPT N-value check has
    # NEVER actually fired, on any calculator, since Step 9 first added it
    # -- looked like protection that silently wasn't there. Renamed to the
    # real field name, and the range widened from (0, 100) to (0, 500) to
    # match validate_layer_ranges' own already-generous N-value range in
    # app/services/lab_data.py, so the two independent N-value checks in
    # this app (upload-time and calculation-time) agree with each other.
    "n_value": (0, 500, "SPT N-value"),
    "cohesion_t_m2": (0, 25, "cohesion (t/m2)"),
    "bulk_density_t_m3": (1.0, 3.2, "bulk density (t/m3)"),
    "gamma_avg_above_t_m3": (1.0, 3.2, "average unit weight above foundation level (t/m3)"),
    "gamma_t_m3": (1.0, 3.2, "unit weight (t/m3)"),
    "specific_gravity": (1.5, 3.2, "specific gravity"),
    "compression_index_cc": (0, 3.0, "compression index Cc"),
    "initial_void_ratio_e0": (0.2, 5.0, "initial void ratio e0"),
    "ucs_kg_cm2": (0, 3000, "UCS (kg/cm2)"),
    "ucs_t_m2": (0, 30000, "UCS (t/m2)"),  # same physical quantity as ucs_kg_cm2, just 10x in these units (1 kg/cm2 = 10 t/m2)
}


def _lookup_range(key: str) -> tuple[float, float, str] | None:
    if key in EXACT_NAME_RANGES:
        return EXACT_NAME_RANGES[key]
    for prefix_or_suffix, low, high, label, kind in SUFFIX_RANGES:
        if kind == "prefix" and key.startswith(prefix_or_suffix):
            return (low, high, label)
        if kind == "suffix" and key.endswith(prefix_or_suffix):
            return (low, high, label)
    return None


def check_common_input_ranges(inputs: dict) -> list[str]:
    """
    Returns a list of human-readable warning strings -- empty if nothing
    looked out of range (or nothing was recognized). Never raises; a
    field this doesn't understand is simply not checked, not flagged.
    """
    warnings: list[str] = []
    for key, value in (inputs or {}).items():
        if value is None or isinstance(value, (bool, str, dict, list)):
            continue
        try:
            v = float(value)
        except (TypeError, ValueError):
            continue

        rng = _lookup_range(key)
        if rng is None:
            continue
        low, high, label = rng
        if not (low <= v <= high):
            warnings.append(
                f"'{key}' ({v}) looks outside the expected range for {label} "
                f"({low}-{high}) -- please double-check this input."
            )
    return warnings
