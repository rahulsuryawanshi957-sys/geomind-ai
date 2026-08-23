"""
Soil & Rock Automatic Interpretation Engine -- Step 6 (23 Aug 2026).

Turns the RAW lab/field data already stored on a SoilLayer (Step 5's
Borehole/Lab Data Engine -- see app/models.py) into a structured,
human-readable engineering interpretation: USCS classification, soil
consistency/density, SPT-based notes, and rock weathering/RQD/UCS quality.

Hard rules this module follows (per the Step 6 brief):
  - NEVER invents a missing property. If a required input isn't on the
    layer, the corresponding interpretation is explicitly "insufficient
    data" -- never guessed or defaulted.
  - NEVER writes to the database or mutates the layer it's given. This is a
    read-only, derive-on-request layer -- raw test data is never touched.
  - Every interpretation carries its `basis` (exactly which stored fields
    were used) so an engineer can see why a conclusion was reached, and
    which published correlation/standard produced it.
  - Does not touch app/services/calculators.py or any existing formula --
    this is a new, separate, additive module.

IMPORTANT LIMITATION (see basis/insufficient_data fields on every result,
and RaahiGeo-Status-Summary.md for the full writeup): SoilLayer has no
Atterberg limits (liquid limit / plastic limit / plasticity index) and no
grain-size split (gravel% / sand% / fines% breakdown) columns -- only
`fines_content_pct` (% passing the 75-micron sieve). A full USCS group
symbol (per ASTM D2487 / IS:1498) cannot be *derived* from what's stored;
this engine can only (a) use a classification symbol that's already on the
layer as entered from the source lab report, or (b) report a partial
coarse-grained/fine-grained split from fines_content_pct alone. Both are
clearly labelled as to which case applies -- this is a data-availability
gap, not a bug, and is not silently worked around.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Reference tables. All are standard published correlations/classifications
# used in Indian geotechnical practice -- none of these numbers are invented
# for this project; they are cited inline so the source can be checked.
# ---------------------------------------------------------------------------

# USCS group symbol -> plain-language meaning (ASTM D2487 / IS:1498).
# Only symbols that can plausibly appear in real lab reports are listed;
# an unrecognized symbol is reported as-is rather than guessed at.
_USCS_SYMBOL_MEANINGS: dict[str, str] = {
    "GW": "Well-graded gravel",
    "GP": "Poorly-graded gravel",
    "GM": "Silty gravel",
    "GC": "Clayey gravel",
    "SW": "Well-graded sand",
    "SP": "Poorly-graded sand",
    "SM": "Silty sand",
    "SC": "Clayey sand",
    "ML": "Silt of low plasticity",
    "MI": "Silt of intermediate plasticity",
    "MH": "Silt of high plasticity",
    "CL": "Clay of low plasticity",
    "CI": "Clay of intermediate plasticity",
    "CH": "Clay of high plasticity",
    "OL": "Organic silt/clay of low plasticity",
    "OI": "Organic silt/clay of intermediate plasticity",
    "OH": "Organic silt/clay of high plasticity",
    "PT": "Peat and other highly organic soils",
}

# First letter of a USCS symbol -> broad soil behaviour class, used to pick
# which SPT-N correlation table applies (cohesive vs cohesionless).
_COHESIVE_PREFIXES = ("C", "M", "O")     # clay, silt, organic
_COHESIONLESS_PREFIXES = ("G", "S")      # gravel, sand

# SPT N -> consistency, cohesive soils (Terzaghi & Peck, widely reproduced
# in Indian practice e.g. IS:2131 commentary). Upper bound of each band is
# exclusive.
_COHESIVE_CONSISTENCY = [
    (2, "Very soft"),
    (4, "Soft"),
    (8, "Medium stiff"),
    (15, "Stiff"),
    (30, "Very stiff"),
    (float("inf"), "Hard"),
]

# SPT N -> relative density, cohesionless soils (Terzaghi & Peck).
_COHESIONLESS_DENSITY = [
    (4, "Very loose"),
    (10, "Loose"),
    (30, "Medium dense"),
    (50, "Dense"),
    (float("inf"), "Very dense"),
]

# RQD% -> rock quality (Deere, 1964) -- the standard, universally cited scale.
_RQD_QUALITY = [
    (25, "Very poor"),
    (50, "Poor"),
    (75, "Fair"),
    (90, "Good"),
    (100.0001, "Excellent"),
]

# UCS (MPa) -> rock strength class (ISRM, 1978).
_UCS_STRENGTH = [
    (1, "Extremely weak"),
    (5, "Very weak"),
    (25, "Weak"),
    (50, "Medium strong"),
    (100, "Strong"),
    (250, "Very strong"),
    (float("inf"), "Extremely strong"),
]

# Weathering grade descriptors this engine recognizes verbatim (case-
# insensitive, common ways labs write "Grade II" etc) -- mapped to the
# standard 6-grade weathering classification. Anything not matching one of
# these keys is passed through UNCHANGED (never guessed).
_WEATHERING_GRADE_MEANINGS: dict[str, str] = {
    "GRADE I": "Fresh rock, no visible weathering",
    "GRADE 1": "Fresh rock, no visible weathering",
    "FRESH": "Fresh rock, no visible weathering",
    "GRADE II": "Slightly weathered",
    "GRADE 2": "Slightly weathered",
    "GRADE III": "Moderately weathered",
    "GRADE 3": "Moderately weathered",
    "GRADE IV": "Highly weathered",
    "GRADE 4": "Highly weathered",
    "GRADE V": "Completely weathered",
    "GRADE 5": "Completely weathered",
    "GRADE VI": "Residual soil",
    "GRADE 6": "Residual soil",
}

KG_CM2_TO_MPA = 0.0980665


def _band_lookup(value: float, bands: list[tuple[float, str]]) -> str:
    for upper, label in bands:
        if value < upper:
            return label
    return bands[-1][1]


def _is_rock_layer(layer) -> bool:
    """A layer is treated as rock if ANY rock-specific field is present --
    never inferred from soil fields alone."""
    return any(
        getattr(layer, f, None) not in (None, "")
        for f in ("rock_type", "weathering_grade", "core_recovery_pct", "rqd_pct", "ucs_kg_cm2")
    )


def _soil_behaviour_class(layer) -> tuple[str | None, str | None]:
    """Returns (behaviour, basis) where behaviour is 'cohesive',
    'cohesionless', or None if it can't be determined from what's stored."""
    classification = (getattr(layer, "classification", None) or "").strip().upper()
    if classification:
        prefix = classification[0]
        if prefix in _COHESIVE_PREFIXES:
            return "cohesive", f"classification symbol '{classification}' (lab-assigned)"
        if prefix in _COHESIONLESS_PREFIXES:
            return "cohesionless", f"classification symbol '{classification}' (lab-assigned)"
        # PT (peat) or an unrecognized symbol -- don't force it into either bucket.
        return None, None

    fines = getattr(layer, "fines_content_pct", None)
    if fines is not None:
        if fines >= 50:
            return "cohesive", f"fines_content_pct={fines}% (>=50% passing 75-micron sieve, IS:1498)"
        return "cohesionless", f"fines_content_pct={fines}% (<50% passing 75-micron sieve, IS:1498)"

    return None, None


def classify_soil(layer) -> dict:
    """USCS classification -- uses a lab-assigned symbol if present,
    otherwise a partial coarse/fine split from fines_content_pct, otherwise
    reports insufficient data. Never derives a full USCS symbol from
    scratch (that needs grain-size distribution + Atterberg limits, which
    aren't stored -- see module docstring)."""
    classification = (getattr(layer, "classification", None) or "").strip().upper()

    if classification:
        # Handle dual symbols like "SC-SM" by describing each half if known.
        parts = [p for p in classification.replace("/", "-").split("-") if p]
        meanings = [_USCS_SYMBOL_MEANINGS.get(p) for p in parts]
        if all(meanings):
            description = " / ".join(meanings)
        else:
            description = "USCS symbol on file (not in this engine's reference table -- shown as recorded)"
        return {
            "symbol": classification,
            "description": description,
            "confidence": "full (symbol as recorded in lab data)",
            "basis": [f"classification: {classification}"],
            "insufficient_data": [],
        }

    fines = getattr(layer, "fines_content_pct", None)
    if fines is not None:
        broad = "Fine-grained soil" if fines >= 50 else "Coarse-grained soil"
        return {
            "symbol": None,
            "description": f"{broad} (partial classification only)",
            "confidence": "partial (broad category from fines content only)",
            "basis": [f"fines_content_pct: {fines}%"],
            "insufficient_data": [
                "No lab-assigned USCS symbol on file.",
                "Full USCS group symbol requires grain-size distribution (gravel/sand split) "
                "and, for fine-grained soils, Atterberg limits (LL, PI) -- neither is stored "
                "for this layer, so only the broad coarse/fine split above could be determined.",
            ],
        }

    return {
        "symbol": None,
        "description": None,
        "confidence": None,
        "basis": [],
        "insufficient_data": [
            "No USCS classification symbol and no fines_content_pct on file -- cannot classify this layer at all.",
        ],
    }


def soil_consistency_or_density(layer) -> dict:
    """SPT-N based consistency (cohesive) or relative density (cohesionless)."""
    n_value = getattr(layer, "n_value", None)
    behaviour, behaviour_basis = _soil_behaviour_class(layer)

    if n_value is None:
        return {
            "term": None,
            "basis": [],
            "insufficient_data": ["No SPT N-value on file for this layer."],
        }

    if behaviour is None:
        return {
            "term": None,
            "basis": [f"n_value: {n_value}"],
            "insufficient_data": [
                "SPT N-value is on file, but this layer's cohesive/cohesionless behaviour "
                "could not be determined (no USCS symbol and no fines_content_pct on file) -- "
                "no consistency/density term assigned to avoid guessing which correlation table applies.",
            ],
        }

    if behaviour == "cohesive":
        term = _band_lookup(n_value, _COHESIVE_CONSISTENCY)
        table = "Terzaghi & Peck SPT-N vs consistency correlation (cohesive soils)"
    else:
        term = _band_lookup(n_value, _COHESIONLESS_DENSITY)
        table = "Terzaghi & Peck SPT-N vs relative density correlation (cohesionless soils)"

    return {
        "term": term,
        "basis": [f"n_value: {n_value}", behaviour_basis, table],
        "insufficient_data": [],
    }


def rock_quality(layer) -> dict:
    """Weathering grade (pass-through/standardized), RQD-based quality
    (Deere 1964), and UCS-based strength class (ISRM 1978)."""
    weathering_raw = getattr(layer, "weathering_grade", None)
    rqd = getattr(layer, "rqd_pct", None)
    core_recovery = getattr(layer, "core_recovery_pct", None)
    ucs = getattr(layer, "ucs_kg_cm2", None)
    rock_type = getattr(layer, "rock_type", None)

    result: dict = {
        "rock_type": rock_type,
        "weathering": None,
        "rqd_quality": None,
        "strength_class": None,
        "basis": [],
        "insufficient_data": [],
    }

    if weathering_raw:
        key = str(weathering_raw).strip().upper()
        standardized = _WEATHERING_GRADE_MEANINGS.get(key)
        result["weathering"] = f"{weathering_raw} -- {standardized}" if standardized else str(weathering_raw)
        result["basis"].append(f"weathering_grade: {weathering_raw}" + (" (standardized)" if standardized else " (as recorded, not a recognized grade label)"))
    else:
        result["insufficient_data"].append("No weathering grade on file.")

    if rqd is not None:
        result["rqd_quality"] = f"{rqd}% -> {_band_lookup(rqd, _RQD_QUALITY)} (Deere 1964 RQD classification)"
        result["basis"].append(f"rqd_pct: {rqd}%")
    else:
        result["insufficient_data"].append("No RQD% on file.")

    if core_recovery is not None:
        # Reported alongside RQD as supporting raw data -- core recovery
        # alone has no single universally standard quality-band table the
        # way RQD does, so it is NOT separately classified here (would be
        # inventing a scale). It's shown so the engineer has it next to RQD.
        result["basis"].append(f"core_recovery_pct: {core_recovery}% (reported as-is, not separately classified)")

    if ucs is not None:
        ucs_mpa = round(ucs * KG_CM2_TO_MPA, 2)
        result["strength_class"] = f"{ucs} kg/cm2 (~{ucs_mpa} MPa) -> {_band_lookup(ucs_mpa, _UCS_STRENGTH)} (ISRM 1978 strength classification)"
        result["basis"].append(f"ucs_kg_cm2: {ucs}")
    else:
        result["insufficient_data"].append("No UCS on file.")

    return result


def interpret_layer(layer) -> dict:
    """Top-level entry point: returns the full structured interpretation for
    one SoilLayer (soil OR rock), plus a compact one-line engineering
    summary. Never mutates `layer`; purely derives from its current values."""
    is_rock = _is_rock_layer(layer)
    depth = f"{getattr(layer, 'from_m', '?')}-{getattr(layer, 'to_m', '?')}m"

    if is_rock:
        rq = rock_quality(layer)
        summary_bits = []
        if rq["rock_type"]:
            summary_bits.append(str(rq["rock_type"]))
        if rq["weathering"]:
            summary_bits.append(f"Weathering: {rq['weathering']}")
        if rq["rqd_quality"]:
            summary_bits.append(f"RQD: {rq['rqd_quality']}")
        if rq["strength_class"]:
            summary_bits.append(f"Strength: {rq['strength_class']}")
        summary = f"[{depth}] " + ("; ".join(summary_bits) if summary_bits else "Rock layer -- insufficient data for any rock-quality interpretation.")
        return {
            "layer_id": getattr(layer, "id", None),
            "depth": depth,
            "layer_kind": "rock",
            "rock": rq,
            "soil": None,
            "summary": summary,
            "insufficient_data": rq["insufficient_data"],
        }

    classification = classify_soil(layer)
    consistency = soil_consistency_or_density(layer)
    summary_bits = []
    if classification["description"]:
        summary_bits.append(classification["description"] + (f" ({classification['symbol']})" if classification["symbol"] else ""))
    if consistency["term"]:
        summary_bits.append(f"SPT N={getattr(layer, 'n_value', None)} -> {consistency['term']}")
    description = getattr(layer, "description", None)
    if description:
        summary_bits.append(f"Field description (as recorded): {description}")
    summary = f"[{depth}] " + ("; ".join(summary_bits) if summary_bits else "Soil layer -- insufficient data for classification or consistency/density interpretation.")

    return {
        "layer_id": getattr(layer, "id", None),
        "depth": depth,
        "layer_kind": "soil",
        "rock": None,
        "soil": {"classification": classification, "consistency_or_density": consistency},
        "summary": summary,
        "insufficient_data": classification["insufficient_data"] + consistency["insufficient_data"],
    }


def interpret_borehole(layers: list) -> dict:
    """Interprets every layer of a borehole (sorted by depth) and rolls up a
    borehole-level summary count of how many layers had any insufficient-data
    flag, so an engineer can see data completeness at a glance."""
    sorted_layers = sorted(layers, key=lambda l: (getattr(l, "from_m", 0) or 0))
    per_layer = [interpret_layer(l) for l in sorted_layers]
    flagged = sum(1 for r in per_layer if r["insufficient_data"])
    return {
        "layers": per_layer,
        "total_layers": len(per_layer),
        "layers_with_insufficient_data": flagged,
    }
