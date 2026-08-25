"""
Maps each calculator to the IS/IRC code its main formula is actually based
on (per that calculator module's own docstring/formula string -- nothing
here is invented; it's a structured mirror of what's already documented in
the code), and checks the Step 8 Code Knowledge Base (the Document table)
for whether that code is ACTUALLY uploaded and indexed -- so a calculation
result can say plainly whether its code reference is verified-present or
just a name, rather than asserting a clause exists. This module never
fetches or invents clause TEXT -- for the actual clause, Clause Finder /
Chat (Step 8) already do that, and already refuse to invent one.
"""
from sqlalchemy import or_
from app.database import SessionLocal
from app.models import Document

# Hand-maintained -- deliberately only the ONE primary code each
# calculator's main formula is based on (matching what that module's own
# docstring already states), not every code mentioned anywhere in a
# comment. `None` means the method is general engineering theory or a
# published correlation rather than a specific IS/IRC code -- that is
# stated explicitly rather than left blank/ambiguous.
CALCULATOR_CODE_REFERENCE: dict[str, str | None] = {
    "bearing_capacity_terzaghi": None,        # Terzaghi (1943) -- classical theory, not an IS/IRC code
    "bearing_capacity_is6403_shear": "IS 6403",
    "settlement_sbc_is8009_noncohesive": "IS 8009",
    "settlement_sbc_is8009_cohesive": "IS 8009",
    "settlement_multilayer": "IS 8009",       # Step 12 -- run_settlement_multilayer, same per-sublayer IS:8009 formulas as the two single-layer functions above, just applied across real borehole sub-layers instead of one representative layer
    "immediate_settlement": None,             # general elastic theory
    "consolidation_settlement": None,         # Terzaghi consolidation theory
    "spt_correction": None,                   # composite of several published correlations, not one single code
    "earth_pressure_rankine": None,           # Rankine (1857) -- classical theory
    "liquefaction_analysis": "IS 1893",
    "well_foundation": "IS 3955",
    "pile_capacity": None,                    # code chosen per-request -- see _code_from_request()
    "pile_group_analysis": None,              # same as pile_capacity
    "lateral_capacity": "IS 2911",
    "retaining_wall_stability": "IS 14458",   # the module's named primary reference; also touches IS 6403 (bearing) internally -- see retaining_wall_calculator.py's docstring for the full code list
    "rock_bearing_capacity": "IS 12070",
    "rock_socket_pile": "IRC 78",
    "ground_improvement": "IS 15284",
}


def _code_from_request(calculator_type: str, inputs: dict) -> str | None:
    """A few calculators pick their own code AT REQUEST TIME (pile capacity:
    IS_2911 vs IRC_78) rather than having one fixed code baked into the
    calculator -- handled as a special case instead of forcing
    CALCULATOR_CODE_REFERENCE to guess which one applies."""
    if calculator_type in ("pile_capacity", "pile_group_analysis"):
        raw = (inputs or {}).get("code") or "IS_2911"
        return raw.replace("_", " ")
    return CALCULATOR_CODE_REFERENCE.get(calculator_type)


def build_code_reference(calculator_type: str, inputs: dict) -> dict:
    """
    Returns {code_name, verified_in_knowledge_base, document_id?,
    matched_document?, note} -- `note` is always a plain-language
    explanation, never a fabricated clause or page number.
    """
    code_name = _code_from_request(calculator_type, inputs)
    if not code_name:
        return {
            "code_name": None,
            "verified_in_knowledge_base": False,
            "note": (
                "This calculation is based on general engineering theory or a "
                "published correlation, not a specific IS/IRC code -- no code "
                "reference applies."
            ),
        }

    db = SessionLocal()
    try:
        # Matches loosely on code_designation OR filename containing the
        # code's number (e.g. "IS 6403" matches a designation of
        # "IS 6403:1981" or a filename like "is6403_1981.pdf") -- this only
        # CONFIRMS a document that's actually indexed; it never invents one.
        like_pattern = f"%{code_name.replace(' ', '%')}%"
        match = (
            db.query(Document)
            .filter(
                Document.category.in_(("IS Codes", "IRC Codes")),
                Document.status == "indexed",
                or_(Document.code_designation.ilike(like_pattern), Document.filename.ilike(like_pattern)),
            )
            .first()
        )
    finally:
        db.close()

    if match:
        return {
            "code_name": code_name,
            "verified_in_knowledge_base": True,
            "document_id": match.id,
            "matched_document": match.code_designation or match.filename,
            "note": (
                f"This calculation is based on {code_name}. A matching indexed copy "
                f"was found in your Code Knowledge Base -- use Clause Finder to look "
                f"up the exact clause."
            ),
        }
    return {
        "code_name": code_name,
        "verified_in_knowledge_base": False,
        "note": (
            f"This calculation is based on {code_name}, but no indexed copy of it "
            f"was found in your Code Knowledge Base -- upload it under IS Codes/IRC "
            f"Codes to enable clause lookup for this result."
        ),
    }
