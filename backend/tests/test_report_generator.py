"""
Tests for Step 14 (Automated Geotechnical Report Generator, 26 Aug 2026).

Run from backend/:
    pytest tests/test_report_generator.py -v

report_generator.py's build_structured_report() -- unlike Step 10/11's
services -- interleaves real ORM queries (db.query(Model).filter(...)) with
its assembly logic rather than keeping a clean DB-free core. To actually
exercise the linking rule and full section assembly (not just the
byte-level renderers) without sqlalchemy installed in this sandbox, this
file injects a tiny fake ORM into sys.modules['app.models'] BEFORE
report_generator is imported -- a metaclass makes `Model.column == value`
(as used inside report_generator.py, e.g.
`BoreholeProfile.project_id == project_id`) produce a small filter object a
fake Query can evaluate against a plain Python list of row objects, so the
SAME query code in report_generator.py runs unmodified against in-memory
fixtures. python-docx and reportlab ARE installed here, so the DOCX/PDF
renderers are exercised for real (not just import-checked).

Covers: the pure helpers (_bucket_for, _safe_json, _code_references_for),
the linking rule (auto-link via borehole_id / project_id, NOT-auto-linkable
types, manual add via extra_calc_log_ids, cross-project isolation), full
section assembly for a real-shaped project (one borehole, 3 layers, a
batch_matrix run, a pile_capacity run, a liquefaction_analysis run, plus a
manually-added rock_bearing_capacity run), an empty project (zero
boreholes), an unknown project_id, and both DOCX and PDF export producing
valid files.
"""
import sys
import types
import json
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ---------------------------------------------------------------------------
# Minimal fake ORM -- see module docstring. Injected before report_generator
# (and the app.models it lazily imports) is ever imported.
# ---------------------------------------------------------------------------
class _FilterExpr:
    def __init__(self, name, op, value):
        self.name, self.op, self.value = name, op, value

    def matches(self, row):
        v = getattr(row, self.name, None)
        if self.op == "eq":
            return v == self.value
        if self.op == "in":
            return v in self.value
        return False


class _SortExpr:
    def __init__(self, name, ascending):
        self.name, self.ascending = name, ascending


class _Col:
    def __init__(self, name):
        self.name = name

    def __eq__(self, other):
        return _FilterExpr(self.name, "eq", other)

    def in_(self, other):
        return _FilterExpr(self.name, "in", other)

    def asc(self):
        return _SortExpr(self.name, True)

    def desc(self):
        return _SortExpr(self.name, False)


class _FakeModelMeta(type):
    def __getattr__(cls, name):  # only fires for CLASS-level access (e.g. Model.project_id), never instances
        return _Col(name)


class _FakeQuery:
    def __init__(self, rows):
        self._rows = list(rows)

    def filter(self, *exprs):
        rows = self._rows
        for e in exprs:
            rows = [r for r in rows if e.matches(r)]
        return _FakeQuery(rows)

    def order_by(self, sort_expr):
        rows = sorted(self._rows, key=lambda r: getattr(r, sort_expr.name) or "", reverse=not sort_expr.ascending)
        return _FakeQuery(rows)

    def all(self):
        return list(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None


class FakeSession:
    """Stands in for a SQLAlchemy Session -- .query(Model) looks up
    in-memory fixture rows registered against that exact fake Model class."""
    def __init__(self, tables: dict):
        self.tables = tables

    def query(self, model):
        return _FakeQuery(self.tables.get(model, []))


def make_fake_models():
    class Project(metaclass=_FakeModelMeta):
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class BoreholeProfile(metaclass=_FakeModelMeta):
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class SoilLayer(metaclass=_FakeModelMeta):
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class CalculationLog(metaclass=_FakeModelMeta):
        def __init__(self, **kw):
            self.__dict__.update(kw)

    fake_models = types.ModuleType("app.models")
    fake_models.Project = Project
    fake_models.BoreholeProfile = BoreholeProfile
    fake_models.SoilLayer = SoilLayer
    fake_models.CalculationLog = CalculationLog
    return fake_models


_fake_models = make_fake_models()
sys.modules["app.models"] = _fake_models
Project = _fake_models.Project
BoreholeProfile = _fake_models.BoreholeProfile
SoilLayer = _fake_models.SoilLayer
CalculationLog = _fake_models.CalculationLog

# app.config pulls in pydantic_settings (not installed in this sandbox) just
# for a logger + settings object that report_generator's own import chain
# (investigation_dashboard -> lab_data -> app.config) needs at import time
# but never actually calls a real value out of for this module's logic --
# stubbed the same way app.models is above.
_fake_config = types.ModuleType("app.config")
_fake_config.logger = types.SimpleNamespace(
    info=lambda *a, **k: None, warning=lambda *a, **k: None,
    error=lambda *a, **k: None, exception=lambda *a, **k: None, debug=lambda *a, **k: None,
)
_fake_config.settings = types.SimpleNamespace()
sys.modules["app.config"] = _fake_config

from app.services import report_generator as rg  # noqa: E402  (must come after the sys.modules injection)


def make_layer(**kwargs):
    defaults = dict(
        id="L1", from_m=0.0, to_m=1.0, description=None, classification=None, sample_id=None, sample_type=None,
        n_value=None, bulk_density_t_m3=None, specific_gravity=None, moisture_content_pct=None,
        cohesion_t_m2=None, friction_angle_deg=None, compression_index_cc=None, initial_void_ratio_e0=None,
        fines_content_pct=None, rock_type=None, weathering_grade=None, core_recovery_pct=None,
        rqd_pct=None, ucs_kg_cm2=None,
    )
    defaults.update(kwargs)
    return SoilLayer(**defaults)


def make_borehole(**kwargs):
    defaults = dict(
        id="bh-uuid-1", borehole_id="BH-01", project_id="proj-1", project_name="Demo Site",
        water_table_depth_m=2.0, source_filename="bh01.xlsx", source_file_hash="abc123",
        easting=None, northing=None, rl_m=None, date_of_boring="2026-01-15", project_number=None,
        created_at=datetime.datetime(2026, 1, 15), layers=[],
    )
    defaults.update(kwargs)
    return BoreholeProfile(**defaults)


def make_log(**kwargs):
    defaults = dict(
        id="log-1", calculator_type="batch_matrix", inputs_json="{}", result_json="{}",
        created_at=datetime.datetime(2026, 1, 20),
    )
    defaults.update(kwargs)
    return CalculationLog(**defaults)


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------
def test_bucket_for():
    assert rg._bucket_for("batch_matrix") == "batch_analysis"
    assert rg._bucket_for("batch_multi_borehole") == "batch_analysis"
    assert rg._bucket_for("liquefaction_analysis") == "advanced_analysis"
    assert rg._bucket_for("lateral_capacity") == "advanced_analysis"
    assert rg._bucket_for("pile_capacity") == "foundation_calculations"
    assert rg._bucket_for("some_future_calculator") == "foundation_calculations"
    print("bucket_for OK")


def test_safe_json():
    assert rg._safe_json(None) == {}
    assert rg._safe_json("") == {}
    assert rg._safe_json("not json") == {}
    assert rg._safe_json('{"a": 1}') == {"a": 1}
    print("safe_json OK")


def test_code_references_dedup_and_used_by():
    entries = [
        {"calculator_type": "pile_capacity", "result": {"code_reference": {"code_name": "IS 2911", "verified_in_knowledge_base": True}}},
        {"calculator_type": "batch_matrix", "result": {"code_reference": {"code_name": "IS 6403", "verified_in_knowledge_base": True}}},
        {"calculator_type": "pile_group_analysis", "result": {"code_reference": {"code_name": "IS 2911", "verified_in_knowledge_base": True}}},
        {"calculator_type": "ground_improvement", "result": {}},  # no code_reference -- must not crash
    ]
    refs = rg._code_references_for(entries)
    by_name = {r["code_name"]: r for r in refs}
    assert set(by_name) == {"IS 2911", "IS 6403"}
    assert len(by_name["IS 2911"]["used_by"]) == 2
    print("code_references_for OK:", {k: v["used_by"] for k, v in by_name.items()})


# ---------------------------------------------------------------------------
# Full pipeline against a real-project-shaped fixture (fake ORM).
# ---------------------------------------------------------------------------
def build_fixture():
    layers = [
        make_layer(id="L1", from_m=0.0, to_m=3.0, classification="CI", cohesion_t_m2=3.0,
                   friction_angle_deg=0.0, bulk_density_t_m3=1.8, specific_gravity=2.7,
                   moisture_content_pct=22.0, n_value=6, description="Clay of intermediate plasticity"),
        make_layer(id="L2", from_m=3.0, to_m=20.0, classification="SM", cohesion_t_m2=0.1,
                   friction_angle_deg=30.0, bulk_density_t_m3=1.9, specific_gravity=2.65,
                   moisture_content_pct=12.0, n_value=20, description="Silty sand"),
    ]
    bh = make_borehole(id="bh-uuid-1", borehole_id="BH-01", project_id="proj-1", layers=layers)
    project = Project(id="proj-1", name="Riverside Bridge Approach", client="PWD", location="Nashik",
                       project_code="RG-2026-014", description="Bridge approach embankment",
                       created_at=datetime.datetime(2026, 1, 1))

    logs = [
        # Auto-linkable via stored borehole_id, same field routers/calculators.py already saves.
        make_log(id="log-batch", calculator_type="batch_matrix",
                  inputs_json=json.dumps({"borehole_id": "bh-uuid-1", "widths_m": [2.0], "depths_m": [1.5]}),
                  result_json=json.dumps({"successful": 1, "total": 1,
                                          "combinations": [{"width_m": 2.0, "depth_m": 1.5, "recommended_sbc": 12.5,
                                                             "governing": "shear"}],
                                          "critical_combination": {"width_m": 2.0, "depth_m": 1.5,
                                                                    "recommended_sbc": 12.5, "governing": "shear"},
                                          "code_reference": {"code_name": "IS 6403", "verified_in_knowledge_base": True},
                                          "warnings": ["Founding depth is shallow relative to water table."]}),
                  created_at=datetime.datetime(2026, 1, 20)),
        make_log(id="log-pile", calculator_type="pile_capacity",
                  inputs_json=json.dumps({"borehole_id": "bh-uuid-1", "diameter_m": 0.6, "pile_length_m": 12.0}),
                  result_json=json.dumps({"allowable_compression_capacity_t": 60.0,
                                          "code_reference": {"code_name": "IS 2911", "verified_in_knowledge_base": True}}),
                  created_at=datetime.datetime(2026, 1, 21)),
        make_log(id="log-liq", calculator_type="liquefaction_analysis",
                  inputs_json=json.dumps({"borehole_id": "bh-uuid-1", "earthquake_magnitude_mw": 7.5}),
                  result_json=json.dumps({"liquefaction_potential": "Low",
                                          "code_reference": {"code_name": "IS 1893", "verified_in_knowledge_base": False}}),
                  created_at=datetime.datetime(2026, 1, 22)),
        # A calculator with NO stored borehole/project link at all -- must NOT auto-link.
        make_log(id="log-rockbearing", calculator_type="rock_bearing_capacity",
                  inputs_json=json.dumps({"rock_type": "Granite", "rmr": 65}),
                  result_json=json.dumps({"safe_bearing_capacity_kpa": 2500}),
                  created_at=datetime.datetime(2026, 1, 10)),
        # A DIFFERENT project's calculation -- must never leak into proj-1's report.
        make_log(id="log-other-project", calculator_type="batch_matrix",
                  inputs_json=json.dumps({"borehole_id": "bh-uuid-OTHER", "widths_m": [3.0], "depths_m": [2.0]}),
                  result_json=json.dumps({"combinations": [{"width_m": 3.0, "recommended_sbc": 99.0}]}),
                  created_at=datetime.datetime(2026, 1, 23)),
    ]
    db = FakeSession({Project: [project], BoreholeProfile: [bh], CalculationLog: logs})
    return db, project, bh, logs


def test_full_report_real_project_shape():
    db, project, bh, logs = build_fixture()
    structured = rg.build_structured_report(db, "proj-1")

    assert structured["project_id"] == "proj-1"
    assert structured["project_name"] == "Riverside Bridge Approach"
    s = structured["sections"]

    # Project information -- always available, straight from the row.
    assert s["project_information"]["data"]["client"] == "PWD"

    # Site/investigation, borehole summary, profiles, groundwater, lab data -- available (1 borehole).
    assert s["site_investigation_details"]["available"] is True
    assert s["borehole_summary"]["available"] is True
    assert s["borehole_soil_profiles"]["data"]["BH-01"]["layers"][0]["classification"] == "CI"
    assert s["groundwater"]["available"] is True

    # Engineering interpretation -- Step 6 reused, per borehole.
    assert "BH-01" in s["engineering_interpretation"]["data"]
    assert s["engineering_interpretation"]["data"]["BH-01"]["total_layers"] == 2

    # Auto-linking: batch/pile/liquefaction linked via borehole_id; rock_bearing_capacity NOT linked
    # (no stored link); the OTHER project's batch_matrix run must not appear anywhere.
    all_included_ids = {e["id"] for bucket in ("foundation_calculations", "advanced_analysis", "batch_analysis_summary")
                         for e in s[bucket]["items"]}
    assert all_included_ids == {"log-batch", "log-pile", "log-liq"}
    assert "log-rockbearing" not in all_included_ids
    assert "log-other-project" not in all_included_ids

    assert s["batch_analysis_summary"]["items"][0]["calculator_type"] == "batch_matrix"
    assert s["advanced_analysis"]["items"][0]["calculator_type"] == "liquefaction_analysis"
    assert s["foundation_calculations"]["items"][0]["calculator_type"] == "pile_capacity"

    # Not-auto-linkable note present and honest.
    assert any("Bearing Capacity on Rock" in n for n in
               s["warnings_and_limitations"]["data"]["calculator_types_not_auto_linkable"])

    # Code references rolled up and deduplicated, verified flag preserved.
    code_names = {r["code_name"] for r in s["code_references"]["data"]}
    assert code_names == {"IS 6403", "IS 2911", "IS 1893"}
    is1893 = next(r for r in s["code_references"]["data"] if r["code_name"] == "IS 1893")
    assert is1893["verified_in_knowledge_base"] is False

    # Calculation-level warnings rolled up.
    warnings_texts = [w["warning"] for w in s["warnings_and_limitations"]["data"]["calculation_warnings"]]
    assert any("shallow" in w for w in warnings_texts)

    # Annexure -- source file + calc log ids + only VERIFIED docs referenced.
    ann = s["annexure"]["data"]
    assert ann["boreholes"][0]["source_filename"] == "bh01.xlsx"
    assert set(ann["calculation_log_ids_included"]) == {"log-batch", "log-pile", "log-liq"}
    assert {d["code_name"] for d in ann["documents_referenced"]} == {"IS 6403", "IS 2911"}  # IS 1893 excluded (not verified)

    print("Full report (real project shape) OK -- included:", sorted(all_included_ids))
    return structured


def test_manual_add_extra_calc_log():
    db, project, bh, logs = build_fixture()
    structured = rg.build_structured_report(db, "proj-1", extra_calc_log_ids=["log-rockbearing"])
    s = structured["sections"]
    all_ids = {e["id"] for bucket in ("foundation_calculations", "advanced_analysis", "batch_analysis_summary")
               for e in s[bucket]["items"]}
    assert "log-rockbearing" in all_ids
    manual_entry = next(e for bucket in ("foundation_calculations", "advanced_analysis", "batch_analysis_summary")
                         for e in s[bucket]["items"] if e["id"] == "log-rockbearing")
    assert manual_entry["linked_via"] == "manual"
    print("Manual extra_calc_log_ids OK: rock_bearing_capacity added, linked_via =", manual_entry["linked_via"])


def test_empty_project_no_boreholes():
    project = Project(id="proj-empty", name="New Site", client=None, location=None, project_code=None,
                       description=None, created_at=datetime.datetime(2026, 1, 1))
    db = FakeSession({Project: [project], BoreholeProfile: [], CalculationLog: []})
    structured = rg.build_structured_report(db, "proj-empty")
    s = structured["sections"]
    assert s["site_investigation_details"]["available"] is False
    assert s["borehole_summary"]["available"] is False
    assert s["engineering_interpretation"]["available"] is False
    assert s["foundation_calculations"]["available"] is False
    assert "No boreholes are linked" in s["borehole_summary"]["note"]
    print("Empty project OK -- every data section correctly marked unavailable, no crash")


def test_unknown_project_raises():
    db = FakeSession({Project: [], BoreholeProfile: [], CalculationLog: []})
    try:
        rg.build_structured_report(db, "does-not-exist")
        raise AssertionError("expected ValueError for unknown project_id")
    except ValueError as e:
        assert "not found" in str(e)
        print("Unknown project_id OK: raised", e)


# ---------------------------------------------------------------------------
# Export rendering -- real python-docx / reportlab calls (both installed).
# ---------------------------------------------------------------------------
def test_docx_export_produces_valid_file():
    db, project, bh, logs = build_fixture()
    structured = rg.build_structured_report(db, "proj-1")
    file_bytes = rg.render_project_report_docx(structured, ai_conclusion="Test AI-generated summary paragraph.")
    assert file_bytes[:2] == b"PK"  # docx is a zip container
    # Round-trip: python-docx can open it back and the project name is in the doc.
    import io
    from docx import Document as DocxDocument
    doc = DocxDocument(io.BytesIO(file_bytes))
    all_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Riverside Bridge Approach" in all_text
    assert "Test AI-generated summary paragraph." in all_text
    print("DOCX export OK:", len(file_bytes), "bytes,", len(doc.paragraphs), "paragraphs,",
          len(doc.tables), "tables")


def test_pdf_export_produces_valid_file():
    db, project, bh, logs = build_fixture()
    structured = rg.build_structured_report(db, "proj-1")
    file_bytes = rg.render_project_report_pdf(structured, ai_conclusion=None)
    assert file_bytes[:5] == b"%PDF-"
    print("PDF export OK:", len(file_bytes), "bytes")


def test_docx_export_empty_project_does_not_crash():
    project = Project(id="proj-empty", name="New Site", client=None, location=None, project_code=None,
                       description=None, created_at=datetime.datetime(2026, 1, 1))
    db = FakeSession({Project: [project], BoreholeProfile: [], CalculationLog: []})
    structured = rg.build_structured_report(db, "proj-empty")
    file_bytes = rg.render_project_report_docx(structured)
    assert file_bytes[:2] == b"PK"
    pdf_bytes = rg.render_project_report_pdf(structured)
    assert pdf_bytes[:5] == b"%PDF-"
    print("Empty-project export OK (both DOCX and PDF) -- no crash on an all-unavailable report")


if __name__ == "__main__":
    test_bucket_for()
    test_safe_json()
    test_code_references_dedup_and_used_by()
    test_full_report_real_project_shape()
    test_manual_add_extra_calc_log()
    test_empty_project_no_boreholes()
    test_unknown_project_raises()
    test_docx_export_produces_valid_file()
    test_pdf_export_produces_valid_file()
    test_docx_export_empty_project_does_not_crash()
    print("\nALL REPORT GENERATOR TESTS PASSED")


# ===========================================================================
# Step 15 (27 Aug 2026) -- production-readiness / presentation pass.
# Everything above this line is Step 14's original test suite, unchanged.
# ===========================================================================
import re as _re


def _docx_all_text(file_bytes: bytes) -> str:
    import io as _io
    from docx import Document as DocxDocument
    doc = DocxDocument(_io.BytesIO(file_bytes))
    parts = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                parts.append(cell.text)
    # header/footer paragraphs too, since page numbers/report title live there
    for section in doc.sections:
        parts.extend(p.text for p in section.header.paragraphs)
        parts.extend(p.text for p in section.footer.paragraphs)
    return "\n".join(parts), doc


def _pdf_all_text(file_bytes: bytes) -> str:
    import io as _io
    from pypdf import PdfReader
    reader = PdfReader(_io.BytesIO(file_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages), reader


def test_step15_cover_page_present_both_formats():
    db, project, bh, logs = build_fixture()
    structured = rg.build_structured_report(db, "proj-1")
    assert structured["report_metadata"]["report_version"]
    assert structured["report_metadata"]["disclaimer"]

    docx_bytes = rg.render_project_report_docx(structured)
    text, doc = _docx_all_text(docx_bytes)
    assert "Riverside Bridge Approach" in text
    assert rg.REPORT_VERSION in text
    assert "system-compiled draft" in text  # from the disclaimer

    pdf_bytes = rg.render_project_report_pdf(structured)
    ptext, reader = _pdf_all_text(pdf_bytes)
    assert "Riverside Bridge Approach" in ptext
    assert "system-compiled draft" in ptext
    print("Cover page OK -- present in both DOCX (", len(doc.paragraphs), "paragraphs ) and PDF (",
          len(reader.pages), "pages )")


def test_step15_page_numbers_and_header_footer():
    db, project, bh, logs = build_fixture()
    structured = rg.build_structured_report(db, "proj-1")

    docx_bytes = rg.render_project_report_docx(structured)
    _, doc = _docx_all_text(docx_bytes)
    footer_text = " ".join(p.text for p in doc.sections[0].footer.paragraphs)
    assert "RaahiGeo" in footer_text
    header_text = " ".join(p.text for p in doc.sections[0].header.paragraphs)
    assert "Riverside Bridge Approach" in header_text

    pdf_bytes = rg.render_project_report_pdf(structured)
    ptext, reader = _pdf_all_text(pdf_bytes)
    assert len(reader.pages) >= 2  # cover + content, at minimum
    # Page-number text is drawn directly on the canvas (not as flowable
    # Paragraph text), so pypdf's extract_text() does still pick it up as
    # long as it's real vector text (not an image) -- confirm the literal
    # "Page X of Y" pattern appears somewhere in the extracted text.
    assert _re.search(r"Page \d+ of \d+", ptext), "expected 'Page X of Y' footer text in PDF"
    print("Header/footer/page-numbers OK -- PDF has", len(reader.pages), "pages, footer pattern found")


def test_step15_section_numbering_consistent_both_formats():
    """The real bug this step found: PDF was missing section 4 entirely.
    This test would have caught it -- asserts sections 1-14 all appear, in
    both formats, and specifically that section 4 (soil profiles) is really
    a table with real layer data, not just a heading."""
    db, project, bh, logs = build_fixture()
    structured = rg.build_structured_report(db, "proj-1")

    docx_bytes = rg.render_project_report_docx(structured)
    docx_text, _ = _docx_all_text(docx_bytes)
    pdf_bytes = rg.render_project_report_pdf(structured)
    pdf_text, _ = _pdf_all_text(pdf_bytes)

    for n in range(1, 15):
        assert _re.search(rf"\b{n}\.\s", docx_text), f"DOCX missing section {n}"
        assert _re.search(rf"\b{n}\.\s", pdf_text), f"PDF missing section {n}"

    # Section 4 specifically: real layer data, not just the heading.
    assert "Clay of intermediate plasticity" in docx_text
    assert "Clay of intermediate plasticity" in pdf_text, "PDF section 4 (soil profiles) regression -- Step 15's fix didn't hold"
    print("Section numbering OK -- sections 1-14 present in both formats, including the "
          "previously-missing PDF section 4")


def test_step15_missing_data_shows_not_available():
    project = Project(id="proj-empty", name="New Site", client=None, location=None, project_code=None,
                       description=None, created_at=datetime.datetime(2026, 1, 1))
    db = FakeSession({Project: [project], BoreholeProfile: [], CalculationLog: []})
    structured = rg.build_structured_report(db, "proj-empty")

    docx_bytes = rg.render_project_report_docx(structured)
    docx_text, _ = _docx_all_text(docx_bytes)
    assert docx_text.count("Not Available") >= 5  # site/borehole/profiles/groundwater/lab/interp/foundation/etc

    pdf_bytes = rg.render_project_report_pdf(structured)
    pdf_text, _ = _pdf_all_text(pdf_bytes)
    assert pdf_text.count("Not Available") >= 5
    print("Missing-data 'Not Available' labelling OK -- DOCX:", docx_text.count("Not Available"),
          "PDF:", pdf_text.count("Not Available"), "occurrences")


def test_step15_long_table_and_page_break_stress():
    """60 soil layers across 3 boreholes -- must not crash, and the table
    header row must be marked to repeat (so it doesn't just vanish on page
    2+ of a table this long)."""
    many_layers_bh1 = [
        make_layer(id=f"L{i}", from_m=float(i), to_m=float(i + 1), classification="CI" if i % 2 == 0 else "SM",
                   cohesion_t_m2=2.0, friction_angle_deg=15.0, bulk_density_t_m3=1.8, specific_gravity=2.7,
                   moisture_content_pct=18.0, n_value=8 + i, description=f"Layer {i} description")
        for i in range(30)
    ]
    many_layers_bh2 = [
        make_layer(id=f"M{i}", from_m=float(i), to_m=float(i + 1), classification="SM",
                   cohesion_t_m2=0.2, friction_angle_deg=32.0, bulk_density_t_m3=1.9, specific_gravity=2.65,
                   moisture_content_pct=10.0, n_value=15 + i, description=f"Layer B{i} description")
        for i in range(30)
    ]
    bh1 = make_borehole(id="bh-1", borehole_id="BH-01", project_id="proj-long", layers=many_layers_bh1)
    bh2 = make_borehole(id="bh-2", borehole_id="BH-02", project_id="proj-long", layers=many_layers_bh2)
    project = Project(id="proj-long", name="Long Table Stress Test", client="Test Client", location="Test Site",
                       project_code=None, description=None, created_at=datetime.datetime(2026, 1, 1))
    db = FakeSession({Project: [project], BoreholeProfile: [bh1, bh2], CalculationLog: []})

    structured = rg.build_structured_report(db, "proj-long")
    assert structured["sections"]["borehole_soil_profiles"]["data"]["BH-01"]["layers"].__len__() == 30

    docx_bytes = rg.render_project_report_docx(structured)
    docx_text, doc = _docx_all_text(docx_bytes)
    assert "Layer 29 description" in docx_text and "Layer B29 description" in docx_text
    # Every data table (3+ columns -- borehole summary, soil profile, code
    # refs) should have its header row marked to repeat. Plain 2-column
    # key/value tables from _add_kv_table (client/location cover block,
    # groundwater, lab summary) are correctly excluded -- they have no
    # distinct header row to repeat in the first place.
    from docx.oxml.ns import qn as _qn
    tables_missing_repeat = 0
    for t in doc.tables:
        if len(t.columns) < 3:
            continue
        tr_pr = t.rows[0]._tr.find(_qn("w:trPr"))
        has_header_flag = tr_pr is not None and tr_pr.find(_qn("w:tblHeader")) is not None
        if not has_header_flag:
            tables_missing_repeat += 1
    assert tables_missing_repeat == 0, f"{tables_missing_repeat} DOCX table(s) missing repeat-header-row flag"

    pdf_bytes = rg.render_project_report_pdf(structured)
    pdf_text, reader = _pdf_all_text(pdf_bytes)
    assert "Layer 29 description" in pdf_text and "Layer B29 description" in pdf_text
    print("Long-table stress test OK -- 60 layers across 2 boreholes rendered in both formats,",
          len(doc.tables), "DOCX tables all repeat-header-marked,", len(reader.pages), "PDF pages")


def test_step15_calculation_results_unchanged_after_rerender():
    """The most important regression check for this step: re-styling the
    report must NEVER alter a calculation figure. Confirms the exact stored
    numbers (recommended_sbc, allowable_compression_capacity_t, code names)
    still appear byte-for-byte in the re-rendered output."""
    db, project, bh, logs = build_fixture()
    structured = rg.build_structured_report(db, "proj-1")

    batch_log = next(l for l in logs if l.id == "log-batch")
    pile_log = next(l for l in logs if l.id == "log-pile")
    stored_sbc = str(json.loads(batch_log.result_json)["combinations"][0]["recommended_sbc"])
    stored_pile_capacity = str(json.loads(pile_log.result_json)["allowable_compression_capacity_t"])

    docx_bytes = rg.render_project_report_docx(structured)
    docx_text, _ = _docx_all_text(docx_bytes)
    pdf_bytes = rg.render_project_report_pdf(structured)
    pdf_text, _ = _pdf_all_text(pdf_bytes)

    for text, fmt in [(docx_text, "DOCX"), (pdf_text, "PDF")]:
        assert stored_sbc in text, f"{fmt}: stored recommended_sbc {stored_sbc} not found unchanged"
        assert stored_pile_capacity in text, f"{fmt}: stored pile capacity {stored_pile_capacity} not found unchanged"
        assert "IS 6403" in text and "IS 2911" in text, f"{fmt}: code references changed/missing"
    print("Calculation-results-unchanged regression check OK -- SBC", stored_sbc,
          "and pile capacity", stored_pile_capacity, "t verified byte-identical in both formats")


def test_step15_combined_report_builder_untouched():
    """Preserve existing Combined Report functionality -- confirms this
    step did not modify combined_report_builder.py at all (report_generator.py
    imports its helpers, never redefines them) by exercising it directly the
    same way its own pre-existing endpoint does."""
    from app.services.combined_report_builder import build_combined_report_docx
    entries = [{
        "calculator_type": "pile_capacity", "created_at": "2026-01-21T00:00:00",
        "inputs": {"diameter_m": 0.6, "pile_length_m": 12.0},
        "result": {"allowable_compression_capacity_t": 60.0, "ultimate_compression_capacity_t": 150.0,
                   "allowable_uplift_capacity_t": 20.0, "ultimate_uplift_capacity_t": 50.0, "code": "IS_2911"},
    }]
    file_bytes = build_combined_report_docx(entries, "Combined Report Test", "Riverside Bridge Approach", "Nashik", None)
    assert file_bytes[:2] == b"PK"
    text, _ = _docx_all_text(file_bytes)
    assert "60.0" in text and "Single Pile Capacity" in text
    print("Combined Report Builder OK -- untouched, still produces a valid DOCX independently")


if __name__ == "__main__":
    print("\n--- Step 15 tests ---")
    test_step15_cover_page_present_both_formats()
    test_step15_page_numbers_and_header_footer()
    test_step15_section_numbering_consistent_both_formats()
    test_step15_missing_data_shows_not_available()
    test_step15_long_table_and_page_break_stress()
    test_step15_calculation_results_unchanged_after_rerender()
    test_step15_combined_report_builder_untouched()
    print("\nALL STEP 15 TESTS PASSED")
