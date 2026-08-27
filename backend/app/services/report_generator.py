"""
Automated Geotechnical Report Generator -- Step 14 (26 Aug 2026).

AUDIT PERFORMED FIRST (per the brief's "do not rebuild existing modules"):
  - Investigation/site/borehole/groundwater/lab-data-availability rollups
    already exist, per project, in app.services.investigation_dashboard
    (Step 7) -- REUSED UNCHANGED via build_investigation_dashboard().
  - Soil/rock engineering interpretation already exists in
    app.services.soil_rock_interpretation (Step 6) -- REUSED UNCHANGED via
    interpret_borehole().
  - Every calculator (batch, pile, pile group, liquefaction, lateral, rock
    bearing, retaining wall, rock-socketed pile, ground improvement,
    settlement) already writes a CalculationLog row with a code reference
    baked in (Step 9's _finalize_result) -- REUSED, never recomputed. This
    module only reads CalculationLog rows back; it never calls a calculator
    function itself.
  - DOCX rendering for a calculation entry (hand-built pile/pile-group/batch
    sections, generic auto-table fallback for everything else, warnings
    block, headline) already exists in app.services.combined_report_builder
    (added for the Combined Project Report) -- REUSED UNCHANGED via
    _SECTION_BUILDERS / _add_generic_section / _add_kv_table / _add_warnings
    / _headline / CALC_TYPE_TITLES. This module does not re-implement how a
    single calculation renders; it only adds the NEW sections a Combined
    Project Report doesn't have (project info, site/borehole/soil profile,
    groundwater, lab data, interpretation, code-reference roll-up, warnings
    roll-up, annexure) and reuses the calculation-rendering helpers as-is.
  - The AI-conclusion pattern (retrieve() + generate_report_section()) is
    the SAME one already used by /api/reports/combined-generate and
    /api/reports/auto-generate -- reused, not reinvented.

WHAT THIS MODULE GENUINELY ADDS:
  1. build_structured_report() -- reads a Project + its linked boreholes +
     every CalculationLog that can be tied back to that project, and
     assembles ONE JSON document covering every section the brief asked
     for, with each section explicitly marked available/unavailable rather
     than silently omitted or guessed at.
  2. A calculator-run -> Project linking rule (see _gather_project_calc_logs
     docstring below) -- this did not exist anywhere before Step 14; every
     other report feature either took a single borehole_id directly
     (auto-generate) or made the person hand-pick CalculationLog ids
     (combined-generate). Structured Report does the hand-off/auto-detect
     work FOR the person where a link can be honestly established, and
     still allows manually adding calculations that have no stored link
     (rock bearing capacity / retaining wall / ground improvement / rock-
     socketed pile -- see the linking rule docstring for exactly why those
     four cannot be auto-linked).
  3. render_project_report_docx() / render_project_report_pdf() -- turn the
     structured JSON into a downloadable file, calling straight through to
     combined_report_builder's per-calculation renderers for the
     calculation sections.

HARD RULES (per the Step 14 brief):
  - NEVER invents a missing project/calculation value. Every section is
    either real stored data or explicitly "insufficient_data"/"not
    available" -- there is no placeholder or estimated figure anywhere in
    this module.
  - NEVER recalculates. Every number in the Foundation/Advanced/Batch
    sections is `result_json` exactly as CalculationLog stored it back when
    the calculation was actually run in its own calculator page.
  - The ONLY generated (non-stored) text in the whole report is the
    optional "Engineering Conclusions" section, and that is an LLM summary
    of the OTHER sections' already-real numbers (same pattern already used
    by Combined Project Report) -- it is always clearly labelled as
    AI-generated and never treated as a source of new figures.

STEP 15 (27 Aug 2026) -- PRESENTATION / PRODUCTION-READINESS PASS.
Audited first: build_structured_report()'s section assembly and linking
rule (Step 14's own genuinely-new logic) are UNCHANGED by this pass --
zero edits to that function's data-gathering or linking behaviour, only one
additive `report_metadata` key on its returned dict (version/date/
disclaimer strings, for the cover page -- nothing that changes any existing
key or value). combined_report_builder.py is NOT touched at all (Combined
Project Report's existing behaviour is fully preserved, per the brief).
What changed is purely how the SAME structured data is laid out on the
page:
  - A real bug found and fixed during this audit: the PDF renderer was
    MISSING an entire section the DOCX renderer had -- "Borehole/Soil
    Profiles" (previously DOCX section 4) didn't exist in the PDF at all;
    PDF jumped straight from "3. Borehole Summary" to "5. Groundwater
    Information", silently skipping the per-layer soil/rock profile table.
    Fixed by adding the equivalent table to the PDF renderer -- both formats
    now cover the identical 14 sections in the identical order.
  - Cover page (both formats): report title, project name, client/location/
    project code, a report version + generated-date line, and a standing
    disclaimer that this is a system-compiled draft requiring engineer
    verification -- previously neither format had one at all.
  - Running header + footer with page numbers on every page (both formats)
    -- previously neither format had pagination at all, which is a real
    problem for a multi-page geotechnical report meant to be printed/
    referenced by page.
  - A single shared brand colour (the PDF's existing indigo, `#3730a3`) now
    also shades DOCX table header rows, replacing the generic default
    "Light Grid Accent 1" Word style, so the two formats read as the same
    document family instead of visibly different tools.
  - Every DOCX table now has its header row marked to repeat on each new
    page (`w:tblHeader`, previously not set anywhere) -- long tables (a
    borehole with many layers, a large Batch Analysis result set) no longer
    lose their column headings when they span pages. PDF tables already
    used `repeatRows=1`; unchanged, now confirmed to actually apply to
    every table including the newly-added soil-profile one.
  - Explicit page breaks before "Foundation Calculations" and "Annexure /
    Data References" in both formats, so those (often the longest)
    sections start cleanly rather than straddling whatever page the prior
    section happened to end on.
  - Every "not available" section now leads with a consistent, bolded
    "Not Available -- " marker ahead of the existing plain-language note
    (the note text itself is unchanged) -- scannable at a glance without
    losing the specific reason.
None of this touches a single calculation figure, code reference, or the
linking rule -- see backend/tests/test_report_generator.py's Step 15
additions for the explicit regression check that every stored number
appears byte-for-byte unchanged in both re-rendered formats.
"""
from __future__ import annotations

import io
import json
from datetime import datetime

from docx import Document as DocxDocument
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, PageBreak
from reportlab.pdfgen import canvas as _rl_canvas

from app.services.investigation_dashboard import build_investigation_dashboard
from app.services.soil_rock_interpretation import interpret_borehole, _is_rock_layer
from app.services.combined_report_builder import (
    CALC_TYPE_TITLES, _SECTION_BUILDERS, _add_generic_section, _add_kv_table,
    _add_warnings, _headline,
)

# ---------------------------------------------------------------------------
# Step 15 (27 Aug 2026) -- shared presentation constants/helpers. A single
# brand colour used to shade table header rows in BOTH formats (previously
# DOCX used Word's generic "Light Grid Accent 1" style and PDF used its own
# indigo -- unified here so the two exports read as one document family).
# Reuses the PDF's existing colour rather than inventing a new one.
# ---------------------------------------------------------------------------
BRAND_HEX = "3730a3"
REPORT_VERSION = "v1.0 (auto-generated)"
REPORT_DISCLAIMER = (
    "This is a system-compiled draft report, assembled from data already stored in RaahiGeo. "
    "It has not been reviewed or certified by a licensed geotechnical engineer. Every figure "
    "must be independently verified, and every section marked \"Not Available\" or flagged with "
    "a warning below must be resolved, before this report is used in a submitted design."
)


def _shade_cell(cell, hex_color: str = BRAND_HEX):
    """Sets a table cell's background fill colour via raw OOXML (python-docx
    has no public API for cell shading)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _style_header_row(table, hex_color: str = BRAND_HEX):
    """Shades a table's first row with the brand colour and makes its text
    white/bold, matching the PDF header row style. Purely cosmetic -- never
    touches cell text/content."""
    for cell in table.rows[0].cells:
        _shade_cell(cell, hex_color)
        for p in cell.paragraphs:
            for run in p.runs or [p.add_run("")]:
                run.font.bold = True
                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def _repeat_header_row(table):
    """Marks a table's first row to repeat on every page it spans (`w:tblHeader`)
    -- Word does not do this by default, so a long borehole/batch table
    previously lost its column headings on page 2+."""
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def _new_docx_table(doc, headers: list[str]):
    """Every new table in this module goes through here so header shading +
    repeat-on-page-break are applied uniformly, instead of being set (or
    forgotten) ad hoc at each call site."""
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        table.rows[0].cells[i].text = h
    _style_header_row(table)
    _repeat_header_row(table)
    return table


def _not_available_docx(doc, note: str):
    p = doc.add_paragraph()
    p.add_run("Not Available -- ").bold = True
    p.add_run(note or "No data recorded for this section.")


def _add_page_number_field(paragraph):
    """Inserts a live Word PAGE field (updates automatically, incl. after
    edits) rather than a static number -- e.g. 'Page ' + <PAGE field> +
    ' of ' + <NUMPAGES field>."""
    def _field(code: str):
        run = paragraph.add_run()
        fld_begin = OxmlElement("w:fldChar"); fld_begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = code
        fld_end = OxmlElement("w:fldChar"); fld_end.set(qn("w:fldCharType"), "end")
        run._r.append(fld_begin); run._r.append(instr); run._r.append(fld_end)

    paragraph.add_run("Page ")
    _field("PAGE")
    paragraph.add_run(" of ")
    _field("NUMPAGES")


def _setup_header_footer_docx(doc, project_name: str):
    """Running header (report title + project name) and footer (page
    number + confidentiality line) on every page. Word sections default to
    'link to previous', so setting this on the first section covers the
    whole single-section document this module produces."""
    section = doc.sections[0]
    header_p = section.header.paragraphs[0]
    header_p.text = f"Geotechnical Investigation & Design Report -- {project_name}"
    header_p.runs[0].font.size = Pt(8)
    header_p.runs[0].font.italic = True
    header_p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    footer_p = section.footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer_p.add_run(f"RaahiGeo -- {REPORT_VERSION}  |  ")
    run.font.size = Pt(8)
    _add_page_number_field(footer_p)
    for run in footer_p.runs:
        run.font.size = Pt(8)


def _add_cover_page_docx(doc, structured: dict):
    p = structured["sections"]["project_information"]["data"]
    meta = structured.get("report_metadata", {})

    for _ in range(4):
        doc.add_paragraph()
    title = doc.add_heading("Geotechnical Investigation & Design Report", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    name_p = doc.add_paragraph()
    name_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_run = name_p.add_run(structured["project_name"])
    name_run.font.size = Pt(20)
    name_run.font.bold = True
    name_run.font.color.rgb = RGBColor.from_string(BRAND_HEX)

    doc.add_paragraph()
    _add_kv_table(doc, [
        ("Client", p.get("client")), ("Location", p.get("location")),
        ("Project code", p.get("project_code")),
    ])
    # (deliberately left as a plain 2-col key/value table, no header row --
    # this is a label/value pair block, not a data table with a header to shade.)

    doc.add_paragraph()
    for _ in range(3):
        doc.add_paragraph()
    version_p = doc.add_paragraph(f"Report version: {meta.get('report_version', REPORT_VERSION)}")
    version_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    date_p = doc.add_paragraph(f"Generated: {structured['generated_at']}")
    date_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()
    disclaimer_p = doc.add_paragraph(meta.get("disclaimer", REPORT_DISCLAIMER))
    disclaimer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in disclaimer_p.runs:
        run.font.size = Pt(8)
        run.font.italic = True

    doc.add_page_break()

# ---------------------------------------------------------------------------
# Calculator-type buckets -- "Foundation calculations", "Advanced analysis",
# and "Batch analysis" are three separate sections in the brief. This is a
# reporting-layer grouping only (does not touch calculators.py); any
# calculator_type not listed here still gets included, filed under
# Foundation Calculations with a generic auto-table (same honest fallback
# combined_report_builder already uses for unrecognized types).
# ---------------------------------------------------------------------------
ADVANCED_ANALYSIS_TYPES = {"liquefaction_analysis", "lateral_capacity"}
BATCH_TYPES = {"batch_matrix", "batch_multi_borehole"}

# Calculator types whose request schema carries NO borehole_id and NO
# project_id at all (see schemas.py: RockBearingCapacityRequest,
# RetainingWallRequest, GroundImprovementRequest, RockSocketPileRequest --
# each takes a standalone set of soil/rock/wall parameters, not a layered
# borehole profile, per their own docstrings). A run of one of these can
# genuinely not be traced back to a Project automatically -- there is no
# stored field to trace. Listed here so the report can say so honestly
# (see "auto_linkable" note below) instead of silently never finding them.
NOT_AUTO_LINKABLE_TYPES = {
    "rock_bearing_capacity", "retaining_wall_stability", "ground_improvement", "rock_socket_pile",
}


def _bucket_for(calculator_type: str) -> str:
    if calculator_type in BATCH_TYPES:
        return "batch_analysis"
    if calculator_type in ADVANCED_ANALYSIS_TYPES:
        return "advanced_analysis"
    return "foundation_calculations"


def _safe_json(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}


def _gather_project_calc_logs(db, project_id: str, borehole_ids: set[str]) -> tuple[list[dict], list[str]]:
    """
    Every CalculationLog that can be HONESTLY tied back to this project, plus
    a list of plain-language notes about calculator types that could not be
    auto-linked (so the report says so instead of just having empty sections
    with no explanation).

    Linking rule (the one genuinely new piece of logic in this whole
    module):
      - calculator_type == "batch_multi_borehole": inputs_json carries
        `project_id` directly (MultiBoreholeBatchRequest.project_id) --
        exact match.
      - Every other borehole-aware calculator (batch_matrix, pile_capacity,
        pile_group_analysis, liquefaction_analysis, lateral_capacity,
        settlement_multilayer): inputs_json carries `borehole_id`, which is
        the BoreholeProfile.id (internal uuid) the calculator queried
        against (see routers/calculators.py, every /run-style endpoint) --
        linked if that id is one of this project's linked boreholes.
      - rock_bearing_capacity / retaining_wall_stability /
        ground_improvement / rock_socket_pile: NOT borehole-aware at all
        (see NOT_AUTO_LINKABLE_TYPES docstring) -- never auto-linked. Their
        runs can still be added to a report manually via
        `extra_calc_log_ids` on the export request; that is a deliberate
        person-driven choice, not a guess by this module.

    This does one full-table scan of CalculationLog and parses each row's
    JSON in Python (same approach /api/calculators/history already uses),
    which is fine at this app's single-user scale; it does not add any new
    index or migration.
    """
    from app.models import CalculationLog

    all_logs = db.query(CalculationLog).order_by(CalculationLog.created_at.desc()).all()
    linked = []
    for log in all_logs:
        inputs = _safe_json(log.inputs_json)
        result = _safe_json(log.result_json)
        if log.calculator_type == "batch_multi_borehole":
            is_linked = inputs.get("project_id") == project_id
        elif log.calculator_type in NOT_AUTO_LINKABLE_TYPES:
            is_linked = False
        else:
            is_linked = inputs.get("borehole_id") in borehole_ids
        if is_linked:
            linked.append({
                "id": log.id, "calculator_type": log.calculator_type,
                "created_at": log.created_at.isoformat() if log.created_at else None,
                "inputs": inputs, "result": result, "linked_via": "auto",
            })

    notes = [
        f"{CALC_TYPE_TITLES.get(t, t)} runs have no stored Project/Borehole link (this calculator "
        f"takes standalone parameters, not a linked borehole) -- add specific runs manually via "
        f"'Add calculations manually' if any belong in this report."
        for t in sorted(NOT_AUTO_LINKABLE_TYPES)
    ]
    return linked, notes


def _add_extra_logs(db, entries: list[dict], extra_calc_log_ids: list[str]) -> None:
    """Appends manually-selected CalculationLog rows (by id) to `entries`,
    e.g. a rock bearing capacity or retaining wall run that has no stored
    project link -- see NOT_AUTO_LINKABLE_TYPES. Skips ids already present
    (from auto-linking) and ids that don't exist rather than failing the
    whole report."""
    from app.models import CalculationLog

    if not extra_calc_log_ids:
        return
    already = {e["id"] for e in entries}
    wanted = [i for i in extra_calc_log_ids if i not in already]
    if not wanted:
        return
    for log in db.query(CalculationLog).filter(CalculationLog.id.in_(wanted)).all():
        entries.append({
            "id": log.id, "calculator_type": log.calculator_type,
            "created_at": log.created_at.isoformat() if log.created_at else None,
            "inputs": _safe_json(log.inputs_json), "result": _safe_json(log.result_json),
            "linked_via": "manual",
        })


def _layer_profile_row(layer) -> dict:
    return {
        "from_m": layer.from_m, "to_m": layer.to_m, "description": layer.description,
        "classification": layer.classification, "sample_id": layer.sample_id,
        "sample_type": layer.sample_type, "n_value": layer.n_value,
        "bulk_density_t_m3": layer.bulk_density_t_m3, "specific_gravity": layer.specific_gravity,
        "moisture_content_pct": layer.moisture_content_pct, "cohesion_t_m2": layer.cohesion_t_m2,
        "friction_angle_deg": layer.friction_angle_deg, "compression_index_cc": layer.compression_index_cc,
        "initial_void_ratio_e0": layer.initial_void_ratio_e0, "fines_content_pct": layer.fines_content_pct,
        "rock_type": layer.rock_type, "weathering_grade": layer.weathering_grade,
        "core_recovery_pct": layer.core_recovery_pct, "rqd_pct": layer.rqd_pct, "ucs_kg_cm2": layer.ucs_kg_cm2,
        "is_rock": _is_rock_layer(layer),
    }


def _code_references_for(entries: list[dict]) -> list[dict]:
    """De-duplicated list of every code_reference already attached to an
    included calculation's result (Step 9's _finalize_result puts this on
    every calculator response) -- never re-derives or looks anything up
    itself, purely collects what's already stored."""
    seen: dict[str, dict] = {}
    for e in entries:
        ref = (e.get("result") or {}).get("code_reference")
        if not ref or not ref.get("code_name"):
            continue
        key = ref["code_name"]
        if key not in seen:
            seen[key] = {**ref, "used_by": []}
        seen[key]["used_by"].append(CALC_TYPE_TITLES.get(e["calculator_type"], e["calculator_type"]))
    return list(seen.values())


def build_structured_report(db, project_id: str, extra_calc_log_ids: list[str] | None = None) -> dict:
    """Top-level entry point -- see module docstring. Returns one JSON
    document covering every section in the brief, each explicitly marked
    available/unavailable. Never writes to the database."""
    from app.models import Project, BoreholeProfile

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise ValueError(f"Project '{project_id}' not found.")

    boreholes = (
        db.query(BoreholeProfile)
        .filter(BoreholeProfile.project_id == project_id)
        .order_by(BoreholeProfile.created_at.asc())
        .all()
    )
    borehole_ids = {bh.id for bh in boreholes}

    dashboard = build_investigation_dashboard(project, boreholes) if boreholes else None

    entries, unlinkable_notes = _gather_project_calc_logs(db, project_id, borehole_ids)
    _add_extra_logs(db, entries, extra_calc_log_ids or [])
    entries.sort(key=lambda e: e["created_at"] or "", reverse=True)

    by_bucket: dict[str, list[dict]] = {"foundation_calculations": [], "advanced_analysis": [], "batch_analysis": []}
    for e in entries:
        by_bucket[_bucket_for(e["calculator_type"])].append(e)

    # Soil/rock engineering interpretation -- Step 6, reused per borehole.
    interpretation = {}
    for bh in boreholes:
        result = interpret_borehole(bh.layers)
        interpretation[bh.borehole_id] = {
            "total_layers": result["total_layers"],
            "layers_with_insufficient_data": result["layers_with_insufficient_data"],
            "layer_summaries": [r["summary"] for r in result["layers"]],
        }

    # Borehole / soil profiles -- raw stored layer data, per borehole.
    profiles = {
        bh.borehole_id: {
            "borehole_id": bh.borehole_id, "water_table_depth_m": bh.water_table_depth_m,
            "source_filename": bh.source_filename, "date_of_boring": bh.date_of_boring,
            "layers": [_layer_profile_row(l) for l in sorted(bh.layers, key=lambda l: (l.from_m or 0))],
        }
        for bh in boreholes
    }

    code_references = _code_references_for(entries)

    # Warnings & limitations -- real stored warnings only, from three
    # sources that already exist independently: Step 7's data-quality
    # checks, each calculation's own `warnings` list, and Step 6's
    # insufficient-data flags -- plus the honest not-auto-linkable note.
    calc_warnings = [
        {"calculator": CALC_TYPE_TITLES.get(e["calculator_type"], e["calculator_type"]),
         "calc_log_id": e["id"], "warning": w}
        for e in entries for w in (e.get("result") or {}).get("warnings") or []
    ]
    total_flagged_layers = sum(v["layers_with_insufficient_data"] for v in interpretation.values())

    sections = {
        "project_information": {
            "available": True,
            "data": {
                "project_id": project.id, "name": project.name, "client": project.client,
                "location": project.location, "project_code": project.project_code,
                "description": project.description,
                "created_at": project.created_at.isoformat() if project.created_at else None,
            },
        },
        "site_investigation_details": {
            "available": bool(boreholes),
            "data": {
                "total_boreholes": dashboard["total_boreholes"],
                "layer_summary": dashboard["layer_summary"],
            } if dashboard else None,
            "note": None if boreholes else "No boreholes are linked to this project yet.",
        },
        "borehole_summary": {
            "available": bool(boreholes),
            "data": dashboard["borehole_locations"] if dashboard else [],
            "note": None if boreholes else "No boreholes are linked to this project yet.",
        },
        "borehole_soil_profiles": {
            "available": bool(boreholes),
            "data": profiles,
            "note": None if boreholes else "No boreholes are linked to this project yet.",
        },
        "groundwater": {
            "available": bool(boreholes),
            "data": dashboard["groundwater"] if dashboard else None,
            "note": None if boreholes else "No boreholes are linked to this project yet.",
        },
        "lab_test_summary": {
            "available": bool(boreholes),
            "data": dashboard["lab_data_availability"] if dashboard else None,
            "note": None if boreholes else "No boreholes are linked to this project yet.",
        },
        "engineering_interpretation": {
            "available": bool(interpretation),
            "data": interpretation,
            "note": None if interpretation else "No boreholes with soil/rock layers to interpret.",
        },
        "foundation_calculations": {
            "available": bool(by_bucket["foundation_calculations"]),
            "items": by_bucket["foundation_calculations"],
            "note": None if by_bucket["foundation_calculations"] else "No foundation-design calculations linked to this project yet.",
        },
        "advanced_analysis": {
            "available": bool(by_bucket["advanced_analysis"]),
            "items": by_bucket["advanced_analysis"],
            "note": None if by_bucket["advanced_analysis"] else "No liquefaction/lateral-capacity analysis linked to this project yet.",
        },
        "batch_analysis_summary": {
            "available": bool(by_bucket["batch_analysis"]),
            "items": by_bucket["batch_analysis"],
            "note": None if by_bucket["batch_analysis"] else "No batch analysis runs linked to this project yet.",
        },
        "code_references": {
            "available": bool(code_references),
            "data": code_references,
            "note": None if code_references else "No code-referenced calculations included yet.",
        },
        "engineering_conclusions": {
            "available": False,
            "data": None,
            "note": "AI-generated engineering conclusion is written at export time if requested -- it is a summary of the sections above, never a source of new figures.",
        },
        "warnings_and_limitations": {
            "available": bool(calc_warnings or total_flagged_layers or unlinkable_notes),
            "data": {
                "data_quality_warnings": dashboard["data_quality_warnings"] if dashboard else [],
                "calculation_warnings": calc_warnings,
                "layers_with_insufficient_interpretation_data": total_flagged_layers,
                "calculator_types_not_auto_linkable": unlinkable_notes,
            },
        },
        "annexure": {
            "available": True,
            "data": {
                "boreholes": [
                    {"borehole_id": bh.borehole_id, "source_filename": bh.source_filename,
                     "source_file_hash": bh.source_file_hash, "date_of_boring": bh.date_of_boring}
                    for bh in boreholes
                ],
                "calculation_log_ids_included": [e["id"] for e in entries],
                "documents_referenced": [
                    {"code_name": r["code_name"], "document_id": r.get("document_id"), "matched_document": r.get("matched_document")}
                    for r in code_references if r.get("verified_in_knowledge_base")
                ],
            },
        },
    }

    return {
        "project_id": project.id,
        "project_name": project.name,
        "generated_at": datetime.utcnow().isoformat(),
        # Step 15 (27 Aug 2026) -- additive only; does not change any
        # existing key/value above. Used for the cover page + footer in
        # both export formats, and available in the preview response too
        # so the frontend can show the same version/disclaimer before export.
        "report_metadata": {
            "report_version": REPORT_VERSION,
            "disclaimer": REPORT_DISCLAIMER,
        },
        "sections": sections,
    }


# ---------------------------------------------------------------------------
# DOCX rendering. Calculation-entry sections reuse combined_report_builder's
# renderers UNCHANGED (see module docstring) -- this only adds the sections
# that renderer never had to build before.
# ---------------------------------------------------------------------------
def _add_calc_entries_docx(doc, entries: list[dict]):
    for e in entries:
        calc_type = e["calculator_type"]
        title_label = CALC_TYPE_TITLES.get(calc_type, calc_type)
        doc.add_heading(title_label, level=2)
        meta = doc.add_paragraph(f"Calculation ID: {e['id']}  |  Run on: {e.get('created_at') or 'unknown'}  |  Included via: {e.get('linked_via', 'auto')}")
        meta.runs[0].font.size = Pt(8)
        meta.runs[0].font.italic = True
        builder = _SECTION_BUILDERS.get(calc_type)
        if builder:
            builder(doc, e["inputs"], e["result"])
        else:
            _add_generic_section(doc, calc_type, e["inputs"], e["result"])


def render_project_report_docx(structured: dict, ai_conclusion: str | None = None) -> bytes:
    doc = DocxDocument()
    s = structured["sections"]

    _setup_header_footer_docx(doc, structured["project_name"])
    _add_cover_page_docx(doc, structured)

    # 1. Project information
    doc.add_heading("1. Project Information", level=1)
    p = s["project_information"]["data"]
    _add_kv_table(doc, [
        ("Client", p.get("client")), ("Location", p.get("location")),
        ("Project code", p.get("project_code")), ("Description", p.get("description")),
        ("Created", p.get("created_at")),
    ])

    # 2. Site / investigation details
    doc.add_heading("2. Site / Investigation Details", level=1)
    si = s["site_investigation_details"]
    if si["available"]:
        _add_kv_table(doc, [
            ("Total boreholes", si["data"]["total_boreholes"]),
            ("Total layers logged", si["data"]["layer_summary"]["total_layers"]),
            ("Soil layers", si["data"]["layer_summary"]["soil_layers"]),
            ("Rock layers", si["data"]["layer_summary"]["rock_layers"]),
        ])
    else:
        _not_available_docx(doc, si["note"])

    # 3. Borehole summary
    doc.add_heading("3. Borehole Summary", level=1)
    bs = s["borehole_summary"]
    if bs["available"]:
        table = _new_docx_table(doc, ["Borehole", "Easting", "Northing", "RL (m)", "Date of boring", "Water table (m)", "Max depth (m)"])
        for b in bs["data"]:
            row = table.add_row().cells
            row[0].text = str(b["borehole_id"])
            row[1].text = str(b["easting"] if b["easting"] is not None else "-")
            row[2].text = str(b["northing"] if b["northing"] is not None else "-")
            row[3].text = str(b["rl_m"] if b["rl_m"] is not None else "-")
            row[4].text = str(b["date_of_boring"] or "-")
            row[5].text = str(b["water_table_depth_m"] if b["water_table_depth_m"] is not None else "not recorded")
            row[6].text = str(b["max_depth_m"] if b["max_depth_m"] is not None else "-")
    else:
        _not_available_docx(doc, bs["note"])

    # 4. Borehole / soil profiles
    doc.add_heading("4. Borehole / Soil Profiles", level=1)
    bp = s["borehole_soil_profiles"]
    if bp["available"]:
        for bh_id, prof in bp["data"].items():
            doc.add_heading(f"Borehole {bh_id}", level=2)
            if not prof["layers"]:
                doc.add_paragraph("No layers recorded for this borehole.")
                continue
            table = _new_docx_table(doc, ["Depth (m)", "Description", "Classification", "N-value", "Sample", "Rock/UCS/RQD"])
            for l in prof["layers"]:
                row = table.add_row().cells
                row[0].text = f"{l['from_m']}-{l['to_m']}"
                row[1].text = str(l["description"] or "-")
                row[2].text = str(l["classification"] or "-")
                row[3].text = str(l["n_value"] if l["n_value"] is not None else "-")
                row[4].text = str(l["sample_id"] or "-")
                if l["is_rock"]:
                    row[5].text = f"{l['rock_type'] or ''} RQD={l['rqd_pct'] or '-'}% UCS={l['ucs_kg_cm2'] or '-'}kg/cm2"
                else:
                    row[5].text = "-"
    else:
        _not_available_docx(doc, bp["note"])

    # 5. Groundwater
    doc.add_heading("5. Groundwater Information", level=1)
    gw = s["groundwater"]
    if gw["available"]:
        missing = gw["data"]["boreholes_missing_water_table"]
        _add_kv_table(doc, [(row["borehole_id"], f"{row['water_table_depth_m']}m" if row["water_table_depth_m"] is not None else "not recorded") for row in gw["data"]["per_borehole"]])
        if missing:
            doc.add_paragraph(f"Water table depth not recorded for: {', '.join(missing)}").runs[0].italic = True
    else:
        _not_available_docx(doc, gw["note"])

    # 6. Laboratory test summary
    doc.add_heading("6. Laboratory Test Summary", level=1)
    lab = s["lab_test_summary"]
    if lab["available"]:
        _add_kv_table(doc, [(v["label"], f"{v['layers_with_data']}/{v['total_layers']} layers") for v in lab["data"].values()])
    else:
        _not_available_docx(doc, lab["note"])

    # 7. Soil / rock engineering interpretation
    doc.add_heading("7. Soil / Rock Engineering Interpretation", level=1)
    interp = s["engineering_interpretation"]
    if interp["available"]:
        for bh_id, data in interp["data"].items():
            doc.add_heading(f"Borehole {bh_id}", level=2)
            for line in data["layer_summaries"]:
                doc.add_paragraph(line, style="List Bullet")
            if data["layers_with_insufficient_data"]:
                doc.add_paragraph(
                    f"{data['layers_with_insufficient_data']} of {data['total_layers']} layer(s) had insufficient "
                    f"stored data for a full interpretation (see Warnings & Limitations)."
                ).runs[0].italic = True
    else:
        _not_available_docx(doc, interp["note"])

    # 8. Foundation calculations and results -- own page: usually the
    # longest section, shouldn't start mid-page after Interpretation.
    doc.add_page_break()
    doc.add_heading("8. Foundation Calculations and Results", level=1)
    fc = s["foundation_calculations"]
    if fc["available"]:
        _add_calc_entries_docx(doc, fc["items"])
    else:
        _not_available_docx(doc, fc["note"])

    # 9. Advanced analysis results
    doc.add_heading("9. Advanced Analysis Results", level=1)
    aa = s["advanced_analysis"]
    if aa["available"]:
        _add_calc_entries_docx(doc, aa["items"])
    else:
        _not_available_docx(doc, aa["note"])

    # 10. Batch analysis summary
    doc.add_heading("10. Batch Analysis Summary", level=1)
    ba = s["batch_analysis_summary"]
    if ba["available"]:
        for e in ba["items"]:
            doc.add_heading(f"{CALC_TYPE_TITLES.get(e['calculator_type'], e['calculator_type'])} -- {e.get('created_at') or ''}", level=2)
            doc.add_paragraph(_headline(e["calculator_type"], e["result"]))
        _add_calc_entries_docx(doc, ba["items"])
    else:
        _not_available_docx(doc, ba["note"])

    # 11. Code / reference citations
    doc.add_heading("11. Code / Reference Citations", level=1)
    cr = s["code_references"]
    if cr["available"]:
        table = _new_docx_table(doc, ["Code", "Verified in Knowledge Base", "Used by"])
        for r in cr["data"]:
            row = table.add_row().cells
            row[0].text = str(r["code_name"])
            row[1].text = "Yes" + (f" ({r.get('matched_document')})" if r.get("matched_document") else "") if r["verified_in_knowledge_base"] else "No -- not found in Code Knowledge Base"
            row[2].text = ", ".join(sorted(set(r["used_by"])))
    else:
        _not_available_docx(doc, cr["note"])

    # 12. Engineering conclusions
    doc.add_heading("12. Engineering Conclusions", level=1)
    if ai_conclusion:
        note = doc.add_paragraph("AI-generated summary of the sections above -- verify before use.")
        note.runs[0].italic = True
        note.runs[0].font.size = Pt(8)
        for para in ai_conclusion.split("\n"):
            if para.strip():
                doc.add_paragraph(para)
    else:
        doc.add_paragraph("Not generated for this export.")

    # 13. Warnings and limitations
    doc.add_heading("13. Warnings and Limitations", level=1)
    w = s["warnings_and_limitations"]["data"]
    if w["data_quality_warnings"]:
        doc.add_paragraph("Data-quality warnings:").runs[0].bold = True
        for item in w["data_quality_warnings"]:
            depth_suffix = f" ({item['layer_depth']})" if item["layer_depth"] else ""
            doc.add_paragraph(f"{item['borehole_id']}{depth_suffix}: {item['issue']}", style="List Bullet")
    if w["calculation_warnings"]:
        doc.add_paragraph("Calculation warnings:").runs[0].bold = True
        for item in w["calculation_warnings"][:30]:
            doc.add_paragraph(f"{item['calculator']}: {item['warning']}", style="List Bullet")
    if w["layers_with_insufficient_interpretation_data"]:
        doc.add_paragraph(f"{w['layers_with_insufficient_interpretation_data']} soil/rock layer(s) across this project had insufficient stored data for a full engineering interpretation.")
    if w["calculator_types_not_auto_linkable"]:
        doc.add_paragraph("Not automatically linked to this project (add manually if relevant):").runs[0].bold = True
        for n in w["calculator_types_not_auto_linkable"]:
            doc.add_paragraph(n, style="List Bullet")
    if not any([w["data_quality_warnings"], w["calculation_warnings"], w["layers_with_insufficient_interpretation_data"], w["calculator_types_not_auto_linkable"]]):
        doc.add_paragraph("No warnings recorded for the data included in this report.")

    # 14. Annexure / data references -- own page, same reasoning as section 8.
    doc.add_page_break()
    doc.add_heading("14. Annexure / Data References", level=1)
    ann = s["annexure"]["data"]
    if ann["boreholes"]:
        doc.add_paragraph("Source borehole/lab-data files:").runs[0].bold = True
        for b in ann["boreholes"]:
            doc.add_paragraph(f"{b['borehole_id']}: {b['source_filename'] or 'filename not recorded'}", style="List Bullet")
    doc.add_paragraph(f"Calculation log IDs included ({len(ann['calculation_log_ids_included'])}): " + (", ".join(ann["calculation_log_ids_included"]) or "none"))
    if ann["documents_referenced"]:
        doc.add_paragraph("Code Knowledge Base documents referenced:").runs[0].bold = True
        for d in ann["documents_referenced"]:
            doc.add_paragraph(f"{d['code_name']}: {d['matched_document']}", style="List Bullet")

    doc.add_paragraph()
    footer = doc.add_paragraph(
        "Generated by RaahiGeo from data already stored in-app -- every calculation figure above is the "
        "unmodified result from when it was originally run. Verify all figures and sections marked as "
        "unavailable/insufficient data before use in a submitted design."
    )
    footer.runs[0].font.size = Pt(8)
    footer.runs[0].font.italic = True

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()


# ---------------------------------------------------------------------------
# PDF rendering -- same reportlab stack already used by /api/reports/export/
# pdf, extended with Tables (that endpoint only had Paragraphs). Deliberately
# a more compact layout than the DOCX (no per-calculation hand-built
# sections -- those stay headline-only here); see PROJECT_STATUS.md #114 for
# exactly what this trades off and why DOCX is the recommended export for
# full detail.
# ---------------------------------------------------------------------------
def _pdf_table(rows: list[list[str]], col_widths=None) -> Table:
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{BRAND_HEX}")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


class _NumberedCanvas(_rl_canvas.Canvas):
    """Standard reportlab pattern for a 'Page X of Y' footer -- the total
    page count isn't known until the whole document has been laid out, so
    each page's drawing is deferred (saved) and only actually written once
    save() is called with the final count. Also draws the running header."""
    def __init__(self, *args, **kwargs):
        self._report_title = kwargs.pop("report_title", "")
        _rl_canvas.Canvas.__init__(self, *args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_header_footer(total)
            _rl_canvas.Canvas.showPage(self)
        _rl_canvas.Canvas.save(self)

    def _draw_header_footer(self, total_pages):
        width, height = A4
        self.setFont("Helvetica-Oblique", 7.5)
        self.setFillColor(colors.HexColor("#6b7280"))
        self.drawCentredString(width / 2, height - 20, self._report_title)
        self.setFont("Helvetica", 7.5)
        self.drawString(40, 20, f"RaahiGeo -- {REPORT_VERSION}")
        self.drawRightString(width - 40, 20, f"Page {self._pageNumber} of {total_pages}")


def _pdf_not_available(body_fn, note: str):
    body_fn(f"<b>Not Available --</b> {note or 'No data recorded for this section.'}")


def ParagraphStyle_CoverProjectName(styles) -> ParagraphStyle:
    """Large, centred, brand-coloured project name for the PDF cover page --
    named to read clearly at its one call site rather than a bare inline
    ParagraphStyle(...)."""
    return ParagraphStyle(
        "CoverProjectName", parent=styles["Title"], fontSize=20,
        textColor=colors.HexColor(f"#{BRAND_HEX}"), alignment=TA_CENTER, spaceAfter=6,
    )


def render_project_report_pdf(structured: dict, ai_conclusion: str | None = None) -> bytes:
    s = structured["sections"]
    meta = structured.get("report_metadata", {})
    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    report_title = f"Geotechnical Investigation & Design Report -- {structured['project_name']}"
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=48, bottomMargin=40)

    def heading(text):
        story.append(Paragraph(text, styles["Heading2"]))

    def body(text):
        story.append(Paragraph(text, styles["BodyText"]))

    # --- Cover page ---
    p = s["project_information"]["data"]
    story = [
        Spacer(1, 120),
        Paragraph("Geotechnical Investigation & Design Report", styles["Title"]),
        Spacer(1, 20),
        Paragraph(structured["project_name"], ParagraphStyle_CoverProjectName(styles)),
        Spacer(1, 16),
    ]
    for label, val in [("Client", p.get("client")), ("Location", p.get("location")), ("Project code", p.get("project_code"))]:
        if val:
            story.append(Paragraph(f"<b>{label}:</b> {val}", styles["Normal"]))
    story.append(Spacer(1, 40))
    story.append(Paragraph(f"Report version: {meta.get('report_version', REPORT_VERSION)}", styles["Normal"]))
    story.append(Paragraph(f"Generated: {structured['generated_at']}", styles["Normal"]))
    story.append(Spacer(1, 30))
    story.append(Paragraph(meta.get("disclaimer", REPORT_DISCLAIMER), styles["Italic"]))
    story.append(PageBreak())

    # 1. Project information
    heading("1. Project Information")
    for label, val in [("Client", p.get("client")), ("Location", p.get("location")), ("Project code", p.get("project_code")), ("Description", p.get("description"))]:
        if val:
            body(f"<b>{label}:</b> {val}")

    heading("2. Site / Investigation Details")
    si = s["site_investigation_details"]
    if si["available"]:
        body(f"Total boreholes: {si['data']['total_boreholes']}, total layers: {si['data']['layer_summary']['total_layers']} "
             f"({si['data']['layer_summary']['soil_layers']} soil, {si['data']['layer_summary']['rock_layers']} rock)")
    else:
        _pdf_not_available(body, si["note"])

    heading("3. Borehole Summary")
    bs = s["borehole_summary"]
    if bs["available"]:
        rows = [["Borehole", "Easting", "Northing", "RL", "Water table (m)", "Max depth (m)"]]
        for b in bs["data"]:
            rows.append([b["borehole_id"], str(b["easting"] or "-"), str(b["northing"] or "-"), str(b["rl_m"] or "-"),
                         str(b["water_table_depth_m"] if b["water_table_depth_m"] is not None else "not recorded"),
                         str(b["max_depth_m"] or "-")])
        story.append(_pdf_table(rows))
    else:
        _pdf_not_available(body, bs["note"])

    # 4. Borehole / soil profiles -- Step 15: this entire section was
    # previously MISSING from the PDF export (present in DOCX only). Added
    # here so both formats cover the same 14 sections.
    heading("4. Borehole / Soil Profiles")
    bp = s["borehole_soil_profiles"]
    if bp["available"]:
        for bh_id, prof in bp["data"].items():
            story.append(Paragraph(f"Borehole {bh_id}", styles["Heading3"]))
            if not prof["layers"]:
                body("No layers recorded for this borehole.")
                continue
            rows = [["Depth (m)", "Description", "Classification", "N-value", "Sample", "Rock/UCS/RQD"]]
            for l in prof["layers"]:
                if l["is_rock"]:
                    rock_col = f"{l['rock_type'] or ''} RQD={l['rqd_pct'] or '-'}% UCS={l['ucs_kg_cm2'] or '-'}kg/cm2"
                else:
                    rock_col = "-"
                rows.append([
                    f"{l['from_m']}-{l['to_m']}", str(l["description"] or "-"), str(l["classification"] or "-"),
                    str(l["n_value"] if l["n_value"] is not None else "-"), str(l["sample_id"] or "-"), rock_col,
                ])
            story.append(_pdf_table(rows))
    else:
        _pdf_not_available(body, bp["note"])

    heading("5. Groundwater Information")
    gw = s["groundwater"]
    if gw["available"]:
        body(", ".join(f"{r['borehole_id']}: {r['water_table_depth_m']}m" if r["water_table_depth_m"] is not None else f"{r['borehole_id']}: not recorded" for r in gw["data"]["per_borehole"]))
    else:
        _pdf_not_available(body, gw["note"])

    heading("6. Laboratory Test Summary")
    lab = s["lab_test_summary"]
    if lab["available"]:
        body(", ".join(f"{v['label']}: {v['layers_with_data']}/{v['total_layers']}" for v in lab["data"].values()))
    else:
        _pdf_not_available(body, lab["note"])

    heading("7. Soil / Rock Engineering Interpretation")
    interp = s["engineering_interpretation"]
    if interp["available"]:
        for bh_id, data in interp["data"].items():
            body(f"<b>Borehole {bh_id}:</b>")
            for line in data["layer_summaries"]:
                body(f"- {line}")
    else:
        _pdf_not_available(body, interp["note"])

    # 8. Foundation Calculations -- own page, same reasoning as the DOCX
    # renderer (usually the longest section).
    story.append(PageBreak())
    for title, key in [("8. Foundation Calculations and Results", "foundation_calculations"),
                        ("9. Advanced Analysis Results", "advanced_analysis"),
                        ("10. Batch Analysis Summary", "batch_analysis_summary")]:
        heading(title)
        sec = s[key]
        if sec["available"]:
            for e in sec["items"]:
                body(f"<b>{CALC_TYPE_TITLES.get(e['calculator_type'], e['calculator_type'])}</b> ({e.get('created_at') or 'unknown'}, id {e['id']}): {_headline(e['calculator_type'], e['result'])}")
        else:
            _pdf_not_available(body, sec["note"])

    heading("11. Code / Reference Citations")
    cr = s["code_references"]
    if cr["available"]:
        for r in cr["data"]:
            status = "verified in Knowledge Base" if r["verified_in_knowledge_base"] else "NOT found in Knowledge Base"
            body(f"{r['code_name']} -- {status} -- used by: {', '.join(sorted(set(r['used_by'])))}")
    else:
        _pdf_not_available(body, cr["note"])

    heading("12. Engineering Conclusions")
    if ai_conclusion:
        body("<i>AI-generated summary of the sections above -- verify before use.</i>")
        for para in ai_conclusion.split("\n"):
            if para.strip():
                body(para)
    else:
        body("Not generated for this export.")

    heading("13. Warnings and Limitations")
    w = s["warnings_and_limitations"]["data"]
    any_warning = False
    for item in w["data_quality_warnings"]:
        any_warning = True
        body(f"- {item['borehole_id']}: {item['issue']}")
    for item in w["calculation_warnings"][:30]:
        any_warning = True
        body(f"- {item['calculator']}: {item['warning']}")
    if w["calculator_types_not_auto_linkable"]:
        any_warning = True
        for n in w["calculator_types_not_auto_linkable"]:
            body(f"- {n}")
    if not any_warning:
        body("No warnings recorded for the data included in this report.")

    # 14. Annexure -- own page, same reasoning as section 8.
    story.append(PageBreak())
    heading("14. Annexure / Data References")
    ann = s["annexure"]["data"]
    for b in ann["boreholes"]:
        body(f"{b['borehole_id']}: {b['source_filename'] or 'filename not recorded'}")
    body(f"Calculation log IDs included ({len(ann['calculation_log_ids_included'])}): " + (", ".join(ann["calculation_log_ids_included"]) or "none"))
    if ann["documents_referenced"]:
        body("<b>Code Knowledge Base documents referenced:</b>")
        for d in ann["documents_referenced"]:
            body(f"- {d['code_name']}: {d['matched_document']}")

    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "Generated by RaahiGeo from data already stored in-app -- verify all figures before use in a submitted design.",
        styles["Italic"],
    ))

    doc.build(
        story,
        canvasmaker=lambda *a, **kw: _NumberedCanvas(*a, report_title=report_title, **kw),
    )
    buf.seek(0)
    return buf.read()
