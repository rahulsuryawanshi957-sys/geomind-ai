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
# module's docstring for units).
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
    "n_field": (0, 100, "field SPT N-value"),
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
