"""
Lab data import: generates the standardized Excel template, and parses a
filled-in copy back into structured BoreholeProfile + SoilLayer rows.

Template columns are denormalized (Borehole ID / Project / Water Table
repeated on every row) deliberately -- it keeps the sheet flat and simple
to fill in Excel, with no merged cells or multiple tabs to fight with.
"""
import io
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from app.config import logger

COLUMNS = [
    ("Borehole ID", "borehole_id", str),
    ("Project Name", "project_name", str),
    ("Water Table Depth (m)", "water_table_depth_m", float),
    ("From (m)", "from_m", float),
    ("To (m)", "to_m", float),
    ("Description", "description", str),
    ("Classification (USCS)", "classification", str),
    ("SPT N (field)", "n_value", float),
    ("Fines Content (%)", "fines_content_pct", float),
    ("Bulk Density (t/m3)", "bulk_density_t_m3", float),
    ("Specific Gravity", "specific_gravity", float),
    ("Moisture Content (%)", "moisture_content_pct", float),
    ("Cohesion C (t/m2)", "cohesion_t_m2", float),
    ("Friction Angle phi (deg)", "friction_angle_deg", float),
    ("Compression Index Cc", "compression_index_cc", float),
    ("Initial Void Ratio e0", "initial_void_ratio_e0", float),
    ("Rock Type", "rock_type", str),
    ("Weathering Grade", "weathering_grade", str),
    ("Core Recovery (%)", "core_recovery_pct", float),
    ("RQD (%)", "rqd_pct", float),
    ("UCS (kg/cm2)", "ucs_kg_cm2", float),
    ("Easting", "easting", float),
    ("Northing", "northing", float),
    ("R.L (m)", "rl_m", float),
    ("Date of Boring", "date_of_boring", str),
    ("Project Number", "project_number", str),
    ("Sample ID", "sample_id", str),
    ("Sample Type", "sample_type", str),
]

EXAMPLE_ROWS = [
    ["BH-01", "Sample Project", 3.5, 0, 1.5, "Filled up", "", "", "", 1.8, "", "", "", "", "", "", "", "", "", "", ""],
    ["BH-01", "Sample Project", 3.5, 1.5, 4.5, "Stiff silty clay", "CI", 8, 90, 1.9, 2.68, 22, 2.5, 0, 0.17, 0.75, "", "", "", "", ""],
    ["BH-01", "Sample Project", 3.5, 4.5, 10, "Medium dense sand", "SM", 18, 15, 1.85, 2.65, 15, 0, 30, "", "", "", "", "", "", ""],
    ["BH-02", "Sample Project", "", 0, 1.5, "Highly weathered fine-grained basalt", "", "", "", "", "", "", "", "", "", "", "Fine-Grained Basalt", "Grade IV", 30, 7, 120],
    ["BH-02", "Sample Project", "", 1.5, 3.0, "Fresh fine-grained basalt", "", "", "", "", "", "", "", "", "", "", "Fine-Grained Basalt", "Grade I", 95, 95, 850],
]


def validate_layer_ranges(data: dict) -> list[str]:
    """
    Physically-plausible-range checks for one soil/rock layer (Step 5, 22 Aug
    2026 -- "Strengthen the Borehole + Lab Data Engine").

    Used in two places with two different severities:
    (a) per-row during Excel upload (routers/lab_data.py's upload endpoint)
        -- issues are appended as WARNINGS, not blocking, so one questionable
        row from a real-world file doesn't lose the rest of a genuinely fine
        borehole. Matches the existing skip/warn philosophy already used for
        missing From/To depth.
    (b) manually adding/editing a single layer (routers/lab_data.py's
        add_layer/update_layer) -- raised as a hard 400 error instead, since
        there's no "rest of the file" to still save in that case; a manual
        edit is one deliberate change, so it's caught before it's saved.

    Ranges are deliberately generous (a sanity net, not an engineering
    judgment call) -- real soils occasionally sit near an edge case, and
    this should catch data-entry mistakes (e.g. a misplaced decimal, RQD
    entered as a fraction instead of a percentage) without rejecting
    legitimate unusual values.
    """
    issues: list[str] = []

    def _check_range(key: str, label: str, low: float, high: float):
        v = data.get(key)
        if v is None:
            return
        if not isinstance(v, (int, float)):
            # Bug found 23 Aug 2026 while building Step 7 (Investigation
            # Dashboard): this used to do `low <= v <= high` unconditionally,
            # which crashes with a TypeError if v is a non-numeric string --
            # and real spreadsheets genuinely contain these (e.g. a cell
            # showing '-' for "not tested" or Excel's own '#VALUE!' error
            # text carried straight through by the parser). That crash was
            # already reachable from the real upload path (this function is
            # called per-row during upload, routers/lab_data.py) any time a
            # source file had such a cell in one of these fields -- not
            # something Step 7 introduced, just the first thing to actually
            # exercise it against real multi-borehole data. Reported as its
            # own issue now instead of raising, so the rest of a genuinely
            # fine row/file isn't lost over one unreadable cell.
            issues.append(f"{label} ({v!r}) is not a valid number -- could not check its range")
            return
        if not (low <= v <= high):
            issues.append(f"{label} ({v}) is outside the expected {low}-{high} range")

    from_m, to_m = data.get("from_m"), data.get("to_m")
    if from_m is not None and to_m is not None and from_m >= to_m:
        issues.append(f"From depth ({from_m}m) must be less than To depth ({to_m}m)")

    _check_range("n_value", "SPT N-value", 0, 500)
    _check_range("moisture_content_pct", "Moisture content (%)", 0, 100)
    _check_range("fines_content_pct", "Fines content (%)", 0, 100)
    _check_range("core_recovery_pct", "Core recovery (%)", 0, 100)
    _check_range("rqd_pct", "RQD (%)", 0, 100)
    _check_range("specific_gravity", "Specific gravity", 1.5, 3.2)
    _check_range("friction_angle_deg", "Friction angle (deg)", 0, 55)
    _check_range("bulk_density_t_m3", "Bulk density (t/m3)", 1.0, 3.2)
    # Added 4 Sep 2026 ("full trust in calculations" request) -- these four
    # were the biggest gap in this function: cohesion, void ratio,
    # compression index, and UCS are as consequential to a downstream
    # bearing-capacity/settlement calculation as any field already checked
    # above (arguably more so than, say, moisture content), but had no
    # range check at all before this -- a transcription slip here (e.g. a
    # cohesion of 250 instead of 2.5, a misplaced decimal) would previously
    # sail through upload silently and only surface once a calculation
    # produced a suspiciously wrong-looking result, if it was even noticed
    # then. Ranges are the same deliberately-generous "sanity net, not an
    # engineering judgment call" philosophy as every other check in this
    # function, and match the same fields' ranges in
    # app/services/calc_validation.py's EXACT_NAME_RANGES exactly, so a
    # value that passes here can't then surprise-fail (or vice versa) once
    # it reaches a calculator.
    _check_range("cohesion_t_m2", "Cohesion (t/m2)", 0, 25)
    _check_range("compression_index_cc", "Compression index Cc", 0, 3.0)
    _check_range("initial_void_ratio_e0", "Initial void ratio e0", 0.2, 5.0)
    _check_range("ucs_kg_cm2", "UCS (kg/cm2)", 0, 3000)
    return issues


def validate_borehole_ranges(data: dict) -> list[str]:
    """
    Same "sanity net, not an engineering judgment call" philosophy as
    validate_layer_ranges() above, but for the handful of fields that live
    on the BOREHOLE itself rather than on any one layer -- currently just
    water_table_depth_m. Added 4 Sep 2026 ("full trust in calculations"
    request) -- this field previously had NO range check anywhere on the
    upload path at all (validate_layer_ranges is called per-layer and never
    sees it), despite water table depth directly affecting every buoyancy/
    effective-stress correction across the whole calculation engine
    (bearing capacity's Rw factor, liquefaction's effective stress, pile
    capacity's submerged unit weight below the table). A wrong water table
    depth silently skews results with no warning anywhere before this.
    Same (0, 200) range already used for the same field name in
    app/services/calc_validation.py's EXACT_NAME_RANGES, so this is
    consistent with the calculation-time check for the same quantity.
    """
    issues: list[str] = []
    v = data.get("water_table_depth_m")
    if v is not None:
        if not isinstance(v, (int, float)):
            issues.append(f"Water table depth ({v!r}) is not a valid number -- could not check its range")
        elif not (0 <= v <= 200):
            issues.append(f"Water table depth ({v}m) is outside the expected 0-200m range")
    return issues


def check_clay_silt_missing_void_ratio(layer_data: dict) -> str | None:
    """
    Returns a warning string if `layer_data` is classified as clay/silt
    (USCS group symbol starting with C or M) but has no initial_void_ratio_e0
    recorded, else None. Added 4 Sep 2026 ("full trust in calculations" +
    "report weird lab data" request) -- extracted as its own small, pure,
    directly-testable function rather than left inline in
    routers/lab_data.py's upload loop (see tests/
    test_step18d_data_verification.py for why this mattered: the router
    itself needs a real SQLAlchemy session to test end-to-end, but this
    specific piece of logic doesn't).

    This exact insight already existed as a frontend-only hover tooltip in
    LabReports.tsx's table (amber text + a title attribute), which meant it
    was only ever visible to someone who happened to open that specific
    page and look closely at that specific column -- never surfaced in the
    upload response itself, so it could be (and evidently was) missed
    entirely. Not wrong on its own -- e0 is estimated from Gs/moisture/
    density downstream (calculators.py's _resolve_field chain) when it's
    missing -- but worth flagging: an estimate is a step further from a
    real lab-measured value than a silently-skipped field would suggest.
    Same classification check as the frontend's own (USCS clay/silt group
    symbols start with C or M).
    """
    classification = (layer_data.get("classification") or "").strip().upper()
    if classification[:1] in ("C", "M") and layer_data.get("initial_void_ratio_e0") is None:
        return (
            f"classified as \"{layer_data.get('classification')}\" (clay/silt) but has no initial "
            f"void ratio (e0) recorded -- settlement calculations will estimate this from "
            f"Gs/moisture/density if available, which is less reliable than a lab-measured value. "
            f"Consider getting e0 tested for this layer if settlement is critical here."
        )
    return None


def check_layer_continuity(layers: list[dict], tolerance_m: float = 0.05) -> list[str]:
    """
    Flags gaps/overlaps between consecutive layers of the SAME borehole once
    sorted by depth (Step 5, 22 Aug 2026) -- e.g. layer 1 ends at 3.0m but
    layer 2 starts at 3.5m (an undocumented 0.5m gap) or starts at 2.8m (a
    0.2m overlap). Both are common real transcription mistakes in a borehole
    log. Always a warning, never blocking -- some real sites genuinely do
    have undocumented/unsampled intervals, so this flags for a human to
    check rather than assuming it's wrong.
    """
    warnings = []
    ordered = sorted((l for l in layers if l.get("from_m") is not None and l.get("to_m") is not None), key=lambda l: l["from_m"])
    for prev, cur in zip(ordered, ordered[1:]):
        gap = cur["from_m"] - prev["to_m"]
        if gap > tolerance_m:
            warnings.append(f"Gap of {gap:.2f}m between {prev['from_m']}-{prev['to_m']}m and {cur['from_m']}-{cur['to_m']}m -- check for a missing layer/interval.")
        elif gap < -tolerance_m:
            warnings.append(f"Overlap of {-gap:.2f}m between {prev['from_m']}-{prev['to_m']}m and {cur['from_m']}-{cur['to_m']}m -- check the depths.")
    return warnings


def build_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Soil Data"

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="7C3AED", end_color="7C3AED", fill_type="solid")

    for col_idx, (label, _, _) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=label)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[cell.column_letter].width = max(14, len(label) // 1.3)

    for row_idx, row_data in enumerate(EXAMPLE_ROWS, start=2):
        for col_idx, value in enumerate(row_data, start=1):
            ws.cell(row=row_idx, column=col_idx, value=value if value != "" else None)

    notes_ws = wb.create_sheet("Instructions")
    notes = [
        "How to fill this sheet:",
        "- One row per soil layer (depth interval) for each borehole.",
        "- Repeat Borehole ID, Project Name, and Water Table Depth on every row for that borehole -- this is intentional.",
        "- Leave a cell blank if that value doesn't apply to the layer (e.g. Cohesion for a sandy layer).",
        "- Classification should be the USCS group symbol (CI, CL, SM, GW, etc.) where known.",
        "- Add as many boreholes as you like -- just continue adding rows with a new Borehole ID.",
        "- Do not rename or reorder the header columns in row 1 of the 'Soil Data' sheet.",
    ]
    for i, line in enumerate(notes, start=1):
        notes_ws.cell(row=i, column=1, value=line)
    notes_ws.column_dimensions["A"].width = 100

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def parse_uploaded_workbook(file_bytes: bytes, _preloaded_wb=None) -> dict:
    """
    Returns {"boreholes": {borehole_id: {project_name, water_table_depth_m, layers: [...]}}, "warnings": [...]}
    Skips/warns on bad rows instead of failing the whole upload.

    _preloaded_wb: an already-`load_workbook()`-ed openpyxl Workbook, if the
    caller (parse_uploaded_workbook_auto) already parsed these same bytes --
    avoids re-parsing the file from scratch. Internal use; external callers
    should just pass file_bytes as before.
    """
    wb = _preloaded_wb if _preloaded_wb is not None else load_workbook(io.BytesIO(file_bytes), data_only=True)
    if "Soil Data" not in wb.sheetnames:
        raise ValueError("Expected a sheet named 'Soil Data' -- did you use the downloaded template?")
    ws = wb["Soil Data"]

    header_row = [cell.value for cell in ws[1]]
    expected_headers = [c[0] for c in COLUMNS]

    # Match columns BY NAME, not by strict position/full-set equality. An
    # older or externally-built sheet (e.g. Raahi's own BH_Log_Converter tool,
    # built before "Fines Content (%)" was added for Liquefaction Analysis)
    # would otherwise hard-fail on EVERY row just because one non-essential
    # column is missing or the columns are in a different order. Only the
    # columns actually needed to build a soil layer at all are required;
    # anything else missing is filled blank with a warning, same as an
    # individual blank cell already was.
    REQUIRED_HEADERS = {"Borehole ID", "Project Name", "Water Table Depth (m)", "From (m)", "To (m)"}
    header_to_col = {h: i for i, h in enumerate(header_row) if h}
    missing_headers = [h for h in expected_headers if h not in header_to_col]
    missing_required = [h for h in missing_headers if h in REQUIRED_HEADERS]
    if missing_required:
        raise ValueError(
            "Missing required column(s): " + ", ".join(missing_required) + ". "
            "Please use the downloaded template, or keep these exact column names if using your own sheet."
        )

    boreholes: dict = {}
    warnings = []
    if missing_headers:
        warnings.append(
            "This sheet is missing column(s) not present in the current template ("
            + ", ".join(missing_headers) + ") -- treated as blank for every row. "
            "Re-download the template if you want these filled in."
        )

    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if row is None or all(v is None for v in row):
            continue
        row_dict = {}
        for label, key, cast in COLUMNS:
            col_idx = header_to_col.get(label)
            raw_value = row[col_idx] if col_idx is not None and col_idx < len(row) else None
            if raw_value is None or raw_value == "":
                row_dict[key] = None
                continue
            try:
                row_dict[key] = cast(raw_value)
            except (ValueError, TypeError):
                warnings.append(f"Row {row_num}: could not read '{label}' value {raw_value!r} -- left blank.")
                row_dict[key] = None

        bh_id = row_dict.get("borehole_id")
        if not bh_id:
            warnings.append(f"Row {row_num}: skipped -- missing Borehole ID.")
            continue
        if row_dict.get("from_m") is None or row_dict.get("to_m") is None:
            warnings.append(f"Row {row_num} (borehole {bh_id}): skipped -- missing From/To depth.")
            continue

        if bh_id not in boreholes:
            boreholes[bh_id] = {
                "project_name": row_dict.get("project_name"),
                "water_table_depth_m": row_dict.get("water_table_depth_m"),
                "easting": row_dict.get("easting"),
                "northing": row_dict.get("northing"),
                "rl_m": row_dict.get("rl_m"),
                "date_of_boring": row_dict.get("date_of_boring"),
                "project_number": row_dict.get("project_number"),
                "layers": [],
            }
        boreholes[bh_id]["layers"].append({
            "from_m": row_dict["from_m"],
            "to_m": row_dict["to_m"],
            "description": row_dict.get("description"),
            "classification": row_dict.get("classification"),
            "n_value": row_dict.get("n_value"),
            "fines_content_pct": row_dict.get("fines_content_pct"),
            "bulk_density_t_m3": row_dict.get("bulk_density_t_m3"),
            "specific_gravity": row_dict.get("specific_gravity"),
            "moisture_content_pct": row_dict.get("moisture_content_pct"),
            "cohesion_t_m2": row_dict.get("cohesion_t_m2"),
            "friction_angle_deg": row_dict.get("friction_angle_deg"),
            "compression_index_cc": row_dict.get("compression_index_cc"),
            "initial_void_ratio_e0": row_dict.get("initial_void_ratio_e0"),
            "rock_type": row_dict.get("rock_type"),
            "weathering_grade": row_dict.get("weathering_grade"),
            "core_recovery_pct": row_dict.get("core_recovery_pct"),
            "rqd_pct": row_dict.get("rqd_pct"),
            "ucs_kg_cm2": row_dict.get("ucs_kg_cm2"),
            "sample_id": row_dict.get("sample_id"),
            "sample_type": row_dict.get("sample_type"),
        })

    if not boreholes:
        raise ValueError("No valid rows found in the sheet.")

    logger.info(f"[lab_data] Parsed {len(boreholes)} borehole(s) from uploaded sheet, {len(warnings)} warning(s).")
    return {"boreholes": boreholes, "warnings": warnings}


def parse_uploaded_workbook_auto(file_bytes: bytes) -> dict:
    """
    Three-tier fallback so RaahiGeo accepts soil-investigation sheets from
    ANY source, not just its own template:
      1. RaahiGeo's own flat "Soil Data" template (exact match, fastest).
      2. The office-style borehole-log .xlsm format (bh_log_parser.py) --
         RaahiGeo's own report-style template with fixed cell positions.
      3. universal_soil_parser.py -- a THIRD PARTY consultant/lab's sheet
         with unknown column names/order/units, matched via a synonym
         dictionary + fuzzy matching. Only tried if 1 and 2 both fail, since
         it's the least certain of the three.
    All three paths return the SAME dict shape:
    {"boreholes": {borehole_id: {project_name, water_table_depth_m, ..., layers:[...]}}, "warnings":[...]}

    PERFORMANCE (fixed 4 Aug 2026): the workbook is now loaded with
    `openpyxl.load_workbook()` exactly ONCE here and the same Workbook object
    is passed into every tier via `_preloaded_wb`. Before this fix, tier 2
    called `parse_borehole_log_workbook()` once per sheet and EACH call
    re-parsed the full file from raw bytes from scratch -- so a real-world
    10-sheet consultant report that didn't match tiers 1/2 triggered ~12
    redundant full openpyxl parses of the identical bytes (1 here + 10 in
    the tier-2 loop + 1 in tier 3). This was the dominant cause of "upload is
    slow / sometimes fails (times out)" -- see the benchmark in this
    feature's playbook entry for measured before/after numbers.
    """
    from openpyxl import load_workbook
    import io
    from app.services.bh_log_parser import parse_borehole_log_workbook, to_lab_data_format

    wb = load_workbook(io.BytesIO(file_bytes), data_only=True)
    if "Soil Data" in wb.sheetnames:
        return parse_uploaded_workbook(file_bytes, _preloaded_wb=wb)

    logger.info("[lab_data] 'Soil Data' sheet not found -- trying office borehole-log format (all sheets).")
    report_boreholes = {}
    report_warnings = []
    for sheet_name in wb.sheetnames:
        try:
            parsed = parse_borehole_log_workbook(file_bytes, sheet_name=sheet_name, _preloaded_wb=wb)
            converted = to_lab_data_format(parsed)
            report_boreholes.update(converted["boreholes"])
            report_warnings.extend(converted["warnings"])
        except Exception as e:
            logger.info(f"[lab_data] Office borehole-log parser: sheet '{sheet_name}' did not match ({e}).")
    if report_boreholes:
        return {"boreholes": report_boreholes, "warnings": report_warnings}
    logger.info("[lab_data] Office borehole-log parser matched no sheet -- trying universal parser.")

    from app.services.universal_soil_parser import parse_workbook as parse_universal

    universal_result = parse_universal(file_bytes, _preloaded_wb=wb)
    if universal_result.get("low_confidence_overall") or not universal_result.get("boreholes"):
        raise ValueError(
            "Could not automatically recognize this file's layout. "
            + " ".join(universal_result.get("warnings", []))
            or "Could not automatically recognize this file's layout -- try RaahiGeo's "
               "downloadable template, or contact support to add manual column mapping."
        )

    logger.info(f"[lab_data] Universal parser matched {len(universal_result['boreholes'])} "
                f"borehole(s); {len(universal_result.get('unmapped_columns', []))} column(s) unmapped.")

    boreholes_out: dict = {}
    for bh_id, bh in universal_result["boreholes"].items():
        boreholes_out[bh_id] = {
            "project_name": bh.get("project_name"),
            "water_table_depth_m": bh.get("water_table_depth_m"),
            "easting": bh.get("easting"),
            "northing": bh.get("northing"),
            "rl_m": bh.get("rl_m"),
            "date_of_boring": bh.get("date_of_boring"),
            "project_number": bh.get("project_number"),
            "layers": bh["layers"],
        }
    return {"boreholes": boreholes_out, "warnings": universal_result.get("warnings", [])}
