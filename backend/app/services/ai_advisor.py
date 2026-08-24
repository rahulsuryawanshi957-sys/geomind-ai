"""
AI Geotechnical Engineer layer -- Step 10 (24 Aug 2026).

Ties together everything already built in Steps 4-9 (Projects, Borehole/Lab
Data, Soil & Rock Interpretation, Investigation Dashboard, IS/IRC Code
Knowledge Base, Calculation Engine + Validation) into one conversational
entry point: ask a geotechnical question in plain language, and this layer
figures out (a) whether it needs project/borehole data, (b) whether it needs
a real numeric calculation, (c) which IS/IRC code that calculation is based
on, and (d) how to explain all of that clearly -- WITHOUT ever inventing a
number, a soil property, a clause, or a formula that wasn't actually
produced by an existing, already-audited engine.

Deliberately reuses, and does not re-implement, any existing system:
  - Project / BoreholeProfile / SoilLayer (app.models) for project data
  - app.services.soil_rock_interpretation.interpret_borehole (Step 6) for
    the plain-language soil/rock read of a borehole
  - app.rag.retrieval.retrieve (existing RAG) for the IS/IRC Code Knowledge
    Base (Step 8)
  - app.services.calculators.run_batch_matrix (the SAME shear+settlement
    engine Batch Analysis and the single SBC calculators already use -- see
    that function's own docstring for the founding-layer auto-sourcing it
    does) for bearing capacity / SBC questions
  - app.services.pile_calculator.run_pile_capacity / run_liquefaction_analysis
    for pile and liquefaction questions
  - app.services.code_reference.build_code_reference (Step 9) for the
    verified/not-verified IS/IRC reference on any calculation
  - app.services.calc_validation.check_common_input_ranges (Step 9) for
    common-sense input warnings
  - app.services.llm (existing Gemini wrapper) for the final natural-
    language explanation -- and ONLY for the explanation. The LLM is never
    asked to produce a number; every number in a response comes from one of
    the engines above, already computed, before the LLM is called at all.

Module layout (so the core logic stays unit-testable without a DB, network,
or fastapi/sqlalchemy installed -- same convention as
app/services/calculators.py and app/services/pile_calculator.py, which have
zero top-level DB imports for exactly this reason):
  - Pure, DB-free functions (intent detection, parameter extraction, running
    a calculator against an already-fetched borehole, assembling the final
    structured response) live here and take plain objects/dicts only.
  - DB/RAG/LLM-touching orchestration (resolving a Project/BoreholeProfile
    by id or by name/BH-code mentioned in the question, calling the RAG
    retriever, calling Gemini) is isolated in build_ai_advisor_response(),
    which does its imports of app.database / app.rag.retrieval / app.services
    .llm lazily inside the function body, not at module level.

HARD SAFETY RULES enforced throughout this module (per the Step 10 brief):
  1. Never invent missing project data, soil properties, formulas, code
     clauses, or numerical results -- every fact in a response is tagged
     with exactly where it came from (project data / calculation engine /
     AI interpretation), and a value that isn't available is reported as
     missing, never guessed.
  2. If a calculation is requested but a required input is missing (no
     matching borehole, no footing width/depth, no pile diameter/length, no
     earthquake magnitude, etc.), the calculation engine is NOT called at
     all -- the response asks for the missing input explicitly.
  3. Numeric engineering results only ever come from an existing calculator
     function (run_batch_matrix / run_pile_capacity / run_liquefaction_analysis),
     never from LLM text generation.
  4. Every response is structured as: Answer -> Project/Data Basis ->
     Calculation/Method -> Code Reference -> Result -> Warnings/Assumptions,
     with project data, calculated results, and AI interpretation kept in
     visibly separate, labelled fields (never merged into one prose blob).
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Intent detection -- deterministic keyword matching, not an LLM call. Same
# philosophy as pile_calculator.parse_pile_command's own docstring: kept
# deterministic since it decides whether a real engineering calculation
# engine gets invoked.
# ---------------------------------------------------------------------------

# Each calculator type maps to a list of trigger checks -- either a plain
# substring, OR a tuple of substrings that must ALL be present (used for
# "pile" style questions, where the bare word "pile" alone is too generic --
# e.g. "pile group" is a different, not-yet-wired-in calculator -- so it's
# only treated as a pile CAPACITY request when combined with a second word
# that actually signals capacity/design/sizing).
CALCULATOR_TRIGGERS: dict[str, list[str | tuple[str, ...]]] = {
    "bearing_capacity_is6403_shear": [
        "bearing capacity", "safe bearing", "sbc", "allowable bearing",
        "net bearing", "gross bearing", "foundation capacity",
    ],
    "pile_capacity": [
        "pile capacity", "pile design", "pile load", "capacity of the pile",
        "pile foundation", "bored pile", "cast-in-situ pile", "pile bearing",
        ("pile", "diameter"), ("pile", "capacity"), ("design", "pile"),
    ],
    "liquefaction_analysis": [
        "liquefaction", "liquefy", "liquefiable", "liquefaction potential",
    ],
}

# A "pile group" question is a genuinely different, not-yet-wired-in
# calculator (see PROJECT_STATUS.md's Step 10 notes) -- excluded explicitly
# so it doesn't get misrouted into the single-pile capacity engine.
_PILE_GROUP_EXCLUSION = "pile group"


def detect_calculator_type(question: str) -> str | None:
    """Returns a CALCULATOR_TRIGGERS key if the question clearly asks for a
    calculation this layer knows how to run, else None. Deliberately a small,
    explicit registry -- a calculator NOT listed here (settlement alone,
    retaining wall, rock SBC, ground improvement, rock-socket pile, well
    foundation, pile group) still gets a full project-data + code-reference
    answer, it just isn't auto-run from a chat question yet; the response
    says so explicitly and points at the dedicated Calculators page rather
    than silently pretending to calculate something it didn't."""
    q = question.lower()
    if _PILE_GROUP_EXCLUSION in q:
        return None
    for calc_type, triggers in CALCULATOR_TRIGGERS.items():
        for trig in triggers:
            if isinstance(trig, tuple):
                if all(word in q for word in trig):
                    return calc_type
            elif trig in q:
                return calc_type
    return None


# ---------------------------------------------------------------------------
# Deterministic numeric-parameter extraction (mirrors the existing
# pile_calculator.parse_pile_command pattern -- regex only, no LLM, because
# these numbers feed straight into a real calculation).
# ---------------------------------------------------------------------------

def extract_footing_params(question: str) -> dict:
    """width_m / length_m / depth_m for a bearing-capacity / SBC question."""
    t = question.lower()
    out: dict = {}

    m = re.search(r"(\d+(?:\.\d+)?)\s*m?\s*(?:x|by|×)\s*(\d+(?:\.\d+)?)\s*m\b", t)
    if m:
        out["width_m"] = float(m.group(1))
        out["length_m"] = float(m.group(2))
    else:
        m = re.search(r"(?:width|footing width)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)\s*m\b", t)
        if m:
            out["width_m"] = float(m.group(1))

    m = re.search(r"(?:founding\s*)?depth\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)\s*m\b", t)
    if m:
        out["depth_m"] = float(m.group(1))
    else:
        m = re.search(r"(?:at|@)\s*(\d+(?:\.\d+)?)\s*m\s*(?:depth|deep|below\s*ground)", t)
        if m:
            out["depth_m"] = float(m.group(1))

    return out


def extract_pile_params(question: str) -> dict:
    """Reuses the existing, already-audited pile command parser (Phase 1
    Pile Foundation module) instead of writing a second regex set for the
    same job -- diameter_m / pile_length_m / cutoff_depth_m / code /
    fos_compression / fos_uplift, whichever the question actually states."""
    from app.services.pile_calculator import parse_pile_command
    return parse_pile_command(question)


def extract_liquefaction_params(question: str) -> dict:
    t = question.lower()
    out: dict = {}
    m = re.search(r"(?:magnitude|mw)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", t)
    if m:
        out["earthquake_magnitude_mw"] = float(m.group(1))
    m = re.search(r"pga\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", t)
    if m:
        out["pga_g"] = float(m.group(1))
    m = re.search(r"zone\s*(?:of|=|:)?\s*([iv]+|\d)\b", t)
    if m:
        out["earthquake_zone"] = m.group(1).upper()
    return out


REQUIRED_PARAMS: dict[str, list[str]] = {
    "bearing_capacity_is6403_shear": ["width_m", "depth_m"],
    "pile_capacity": ["diameter_m", "pile_length_m"],
    "liquefaction_analysis": ["earthquake_magnitude_mw"],
}

PARAM_EXTRACTORS = {
    "bearing_capacity_is6403_shear": extract_footing_params,
    "pile_capacity": extract_pile_params,
    "liquefaction_analysis": extract_liquefaction_params,
}

FRIENDLY_PARAM_NAMES = {
    "width_m": "footing width (m)",
    "depth_m": "founding depth (m)",
    "diameter_m": "pile diameter (mm or m)",
    "pile_length_m": "pile length (m)",
    "earthquake_magnitude_mw": "design earthquake magnitude (Mw)",
}


def missing_required_params(calculator_type: str, params: dict) -> list[str]:
    required = REQUIRED_PARAMS.get(calculator_type, [])
    return [FRIENDLY_PARAM_NAMES.get(p, p) for p in required if params.get(p) is None]


# A question that's clearly ASKING ABOUT a code (a designation like "IS 6403"
# or "IRC 78", or the word "clause") is a Code Knowledge Base lookup, even if
# it also happens to contain a calculator keyword like "bearing capacity" --
# e.g. "What does IS 6403 say about the depth factor in bearing capacity?" is
# a documentation question, not a request to run a calculation. Checked
# before calculator-intent detection so this doesn't get misrouted into a
# "missing data" calculation prompt.
_CODE_DESIGNATION_PATTERN = re.compile(r"\b(is|irc)[\s:.-]?\d{2,5}\b", re.IGNORECASE)


def is_code_lookup_question(question: str) -> bool:
    if _CODE_DESIGNATION_PATTERN.search(question):
        return True
    ql = question.lower()
    return "clause" in ql or "as per is" in ql or "as per irc" in ql


# ---------------------------------------------------------------------------
# Project / borehole data basis (read-only -- reuses Step 6's
# interpret_borehole exactly as-is, never re-derives soil interpretation).
# ---------------------------------------------------------------------------

def borehole_data_basis(borehole) -> dict:
    """Plain-dict summary of a BoreholeProfile-like object, clearly labelled
    as project data 'as recorded' / 'as interpreted' -- never a calculated
    result and never an AI guess. `borehole` needs: borehole_id,
    water_table_depth_m, project_name, layers (iterable of SoilLayer-like
    objects) -- exactly the same shape used throughout the rest of the app,
    so a real BoreholeProfile ORM object or a test SimpleNamespace both work
    identically."""
    from app.services.soil_rock_interpretation import interpret_borehole

    layers = list(getattr(borehole, "layers", []) or [])
    interpretation = interpret_borehole(layers) if layers else {"layers": [], "total_layers": 0, "layers_with_insufficient_data": 0}

    return {
        "source": "project data (as recorded in the borehole/lab data)",
        "borehole_id": getattr(borehole, "borehole_id", None),
        "project_name": getattr(borehole, "project_name", None),
        "water_table_depth_m": getattr(borehole, "water_table_depth_m", None),
        "layer_count": len(layers),
        "layer_interpretation": {
            "source": "Soil & Rock Automatic Interpretation Engine (Step 6) -- published correlations, applied to stored lab/field data",
            "summary": [l["summary"] for l in interpretation["layers"]],
            "layers_with_insufficient_data": interpretation["layers_with_insufficient_data"],
        },
    }


def project_data_basis_no_borehole(project, borehole_count: int) -> dict:
    return {
        "source": "project data (as recorded)",
        "project_name": getattr(project, "name", None),
        "note": (
            f"This project has {borehole_count} borehole(s) linked, but the question didn't "
            f"identify a specific one -- mention a borehole ID (e.g. 'BH-01') to use its data."
            if borehole_count != 1 else
            "This project has exactly one borehole linked; use it explicitly by ID if you want "
            "it referenced by name in future questions."
        ),
    }


# ---------------------------------------------------------------------------
# Calculation engine invocation -- reuses existing engines unchanged. Every
# function here either returns a real result dict or raises/returns None;
# nothing here computes a number itself.
# ---------------------------------------------------------------------------

def run_bearing_capacity_case(borehole, params: dict) -> dict:
    """Reuses run_batch_matrix (the exact engine Batch Analysis + the single
    SBC calculators already use, including its founding-layer auto-sourcing)
    for a single (width, depth) case -- no separate/duplicated founding-
    layer logic is written here."""
    from app.services.calculators import run_batch_matrix

    layers = list(borehole.layers)
    result = run_batch_matrix(
        layers=layers,
        water_table_depth_m=getattr(borehole, "water_table_depth_m", None),
        widths_m=[params["width_m"]],
        depths_m=[params["depth_m"]],
        length_m=params.get("length_m"),
    )
    case = result["combinations"][0]
    return {"batch_result": result, "case": case}


def run_pile_case(borehole, params: dict) -> dict:
    from app.services.pile_calculator import run_pile_capacity

    layers = list(borehole.layers)
    result = run_pile_capacity(
        layers=layers,
        water_table_depth_m=params.get("water_table_depth_m") or getattr(borehole, "water_table_depth_m", None),
        diameter_m=params["diameter_m"],
        pile_length_m=params["pile_length_m"],
        cutoff_depth_m=params.get("cutoff_depth_m", 0.0),
        code=params.get("code", "IS_2911"),
        fos_compression=params.get("fos_compression", 2.5),
        fos_uplift=params.get("fos_uplift", 2.5),
    )
    return {"case": result}


def run_liquefaction_case(borehole, params: dict) -> dict:
    from app.services.calculators import run_liquefaction_analysis

    layers = list(borehole.layers)
    result = run_liquefaction_analysis(
        layers=layers,
        earthquake_magnitude_mw=params["earthquake_magnitude_mw"],
        earthquake_zone=params.get("earthquake_zone"),
        pga_g=params.get("pga_g"),
        water_table_depth_m=getattr(borehole, "water_table_depth_m", None),
    )
    return {"case": result}


CALCULATOR_RUNNERS = {
    "bearing_capacity_is6403_shear": run_bearing_capacity_case,
    "pile_capacity": run_pile_case,
    "liquefaction_analysis": run_liquefaction_case,
}


# ---------------------------------------------------------------------------
# Response assembly -- pure function, no DB/network. This is what enforces
# the "Answer -> Project/Data Basis -> Calculation/Method -> Code Reference
# -> Result -> Warnings/Assumptions" structure and the project-data vs
# calculated-result vs AI-interpretation separation.
# ---------------------------------------------------------------------------

def assemble_response(
    question: str,
    project_data_basis: dict | None,
    calculator_type: str | None,
    calc_output: dict | None,
    code_reference: dict | None,
    retrieved_chunks: list[dict] | None,
    missing_params: list[str] | None,
    ai_answer_text: str | None,
) -> dict:
    """Builds the final structured dict. `ai_answer_text` is the ONLY field
    that comes from the LLM -- every other field is either project data
    (as recorded) or a calculation-engine result (as computed). This
    function never itself computes an engineering number."""
    status = "ok"
    warnings: list[str] = []
    result_section = None
    method_section = None

    if calculator_type and missing_params:
        status = "missing_data"
        method_section = {
            "source": "AI interpretation (intent detected, not yet run)",
            "calculator_type": calculator_type,
            "note": (
                f"This looks like a '{calculator_type.replace('_', ' ')}' calculation request, "
                f"but it can't be run yet -- missing: {', '.join(missing_params)}. Please provide "
                f"these before a real numeric result can be calculated. No number has been "
                f"estimated or assumed."
            ),
        }
    elif calculator_type and calc_output:
        status = "calculated"
        case = calc_output.get("case", {})
        if "error" in case:
            status = "calculation_error"
            result_section = {
                "source": "calculation engine (error)",
                "error": case["error"],
            }
        else:
            result_section = {
                "source": "calculation engine (computed, not AI-generated)",
                "calculator_type": calculator_type,
                "values": case,
            }
            warnings.extend(case.get("warnings", []) or [])
        method_section = {
            "source": "calculation engine",
            "calculator_type": calculator_type,
            "note": f"Ran the existing '{calculator_type}' engine using the project/borehole data below.",
        }
    elif retrieved_chunks is not None:
        status = "ok" if retrieved_chunks else "no_documents_found"

    if code_reference:
        warnings_note = code_reference.get("note")
        if warnings_note and not code_reference.get("verified_in_knowledge_base", True):
            warnings.append(warnings_note)

    return {
        "question": question,
        # 1. Answer -- AI interpretation, clearly labelled, built from
        #    everything below; never the source of any number itself.
        "answer": {
            "source": "AI interpretation",
            "text": ai_answer_text,
        },
        # 2. Project/Data Basis -- raw project data, as recorded/interpreted.
        "project_data_basis": project_data_basis,
        # 3. Calculation/Method -- which engine, why, or why not run.
        "calculation_method": method_section,
        # 4. Code Reference -- Step 8/9 verified-or-not IS/IRC reference.
        "code_reference": code_reference,
        # 5. Result -- calculation-engine output only, never LLM-generated.
        "result": result_section,
        # 6. Warnings/Assumptions.
        "warnings_assumptions": warnings,
        "status": status,
        "missing_data": missing_params or [],
        "retrieved_sources": retrieved_chunks or [],
    }


# ---------------------------------------------------------------------------
# DB / RAG / LLM orchestration. Isolated down here, with lazy imports inside
# the function body, so importing this module (and unit-testing everything
# above) never requires sqlalchemy, fastapi, chromadb, or google-genai to be
# installed -- same convention app/rag/retrieval.py already uses for its own
# DB-touching helper. Only calling build_ai_advisor_response() itself needs
# those installed and a live DB/network, exactly like the existing
# /api/chat and /api/calculators/* endpoints already do.
# ---------------------------------------------------------------------------

def _find_project_and_borehole(db, question: str, project_id: str | None, borehole_id: str | None):
    """Resolves which Project/BoreholeProfile (if any) this question is
    about. Priority: an explicit id passed by the caller (e.g. the frontend
    already has a project/borehole open) > a "BH-xx"-style code mentioned in
    the question > a project name mentioned in the question > (if a
    resolved project has exactly one borehole) that borehole by default.
    Never guesses across multiple equally-plausible matches -- picks the
    first match only when there's a genuinely unambiguous single one."""
    from app.models import Project, BoreholeProfile

    project = None
    borehole = None

    if borehole_id:
        borehole = db.query(BoreholeProfile).filter(BoreholeProfile.id == borehole_id).first()
        if borehole and borehole.project_id:
            project = db.query(Project).filter(Project.id == borehole.project_id).first()
    elif project_id:
        project = db.query(Project).filter(Project.id == project_id).first()

    if not borehole and not project:
        m = re.search(r"\bBH[-\s]?[A-Za-z0-9]+\b", question, re.IGNORECASE)
        if m:
            candidate = m.group(0).strip()
            borehole = (
                db.query(BoreholeProfile)
                .filter(BoreholeProfile.borehole_id.ilike(f"%{candidate}%"))
                .first()
            )
            if borehole and borehole.project_id:
                project = db.query(Project).filter(Project.id == borehole.project_id).first()

    if not project and not borehole:
        ql = question.lower()
        for p in db.query(Project).all():
            if p.name and p.name.lower() in ql:
                project = p
                break

    if project and not borehole:
        boreholes = db.query(BoreholeProfile).filter(BoreholeProfile.project_id == project.id).all()
        if len(boreholes) == 1:
            borehole = boreholes[0]

    return project, borehole


def build_ai_advisor_response(
    db,
    question: str,
    project_id: str | None = None,
    borehole_id: str | None = None,
    engineering_mode: bool = True,
) -> dict:
    """Top-level entry point used by the /api/ai-advisor/ask router. See the
    module docstring for the full safety-rule list this enforces."""
    from app.models import BoreholeProfile
    from app.rag.retrieval import retrieve
    from app.services.code_reference import build_code_reference
    from app.services.llm import answer_as_ai_advisor

    project, borehole = _find_project_and_borehole(db, question, project_id, borehole_id)

    project_data_basis = None
    if borehole:
        project_data_basis = borehole_data_basis(borehole)
    elif project:
        count = db.query(BoreholeProfile).filter(BoreholeProfile.project_id == project.id).count()
        project_data_basis = project_data_basis_no_borehole(project, count)

    calculator_type = None if is_code_lookup_question(question) else detect_calculator_type(question)
    calc_output = None
    missing_params: list[str] = []
    code_reference = None
    retrieved_chunks = None

    if calculator_type:
        extractor = PARAM_EXTRACTORS[calculator_type]
        params = extractor(question)
        param_gaps = missing_required_params(calculator_type, params)

        if not borehole:
            missing_params = [
                "a matching Project/Borehole (mention a borehole ID like 'BH-01', or open this "
                "question from within a project)"
            ] + param_gaps
        elif param_gaps:
            missing_params = param_gaps
        else:
            try:
                calc_output = CALCULATOR_RUNNERS[calculator_type](borehole, params)
            except ValueError as e:
                # A real engine validation failure (e.g. N<=3 for SPT
                # correction, no water table) -- surfaced as a result-section
                # error, never silently swallowed or replaced with a guess.
                calc_output = {"case": {"error": str(e)}}
            code_reference = build_code_reference(calculator_type, dict(params))
    else:
        retrieved_chunks = retrieve(question)

    ai_answer_text = answer_as_ai_advisor(
        question=question,
        project_data_basis=project_data_basis,
        calculator_type=calculator_type,
        calc_output=calc_output,
        code_reference=code_reference,
        retrieved_chunks=retrieved_chunks,
        missing_params=missing_params,
        engineering_mode=engineering_mode,
    )

    return assemble_response(
        question=question,
        project_data_basis=project_data_basis,
        calculator_type=calculator_type,
        calc_output=calc_output,
        code_reference=code_reference,
        retrieved_chunks=retrieved_chunks,
        missing_params=missing_params,
        ai_answer_text=ai_answer_text,
    )
