"""
Clause Finder -- the user-facing entry point into the IS/IRC Code Knowledge
Base (Step 8, 23 Aug 2026). Deliberately thin: it reuses the exact same
retrieval pipeline (app/rag/retrieval.py) and answer-generation service
(app/services/llm.py) as Chat and Search, rather than a separate/parallel
system -- "IS Codes"/"IRC Codes" are just Document categories, and code
references live in the SAME documents/chunks tables and ChromaDB collection
as everything else. What's specific to Clause Finder is the framing of the
question (asking for an exact clause number) and being explicit about
"nothing found" rather than ever letting the model guess.
"""
from fastapi import APIRouter
from sqlalchemy import func
from app.database import SessionLocal
from app.models import Document
from app.schemas import ClauseFinderRequest
from app.rag.retrieval import retrieve
from app.services.llm import answer_question
from app.services.citation_verification import verify_cited_clauses
from app.config import logger

router = APIRouter(prefix="/api/clause-finder", tags=["clause-finder"])

CODE_CATEGORIES = ("IS Codes", "IRC Codes")


def _any_code_reference_indexed() -> bool:
    """
    Distinguishes "no IS/IRC documents uploaded at all" from "documents exist
    but this topic wasn't found in them" -- the two need very different
    messages so the person knows whether to upload a code or just try a
    different topic/clause wording.
    """
    db = SessionLocal()
    try:
        count = (
            db.query(func.count(Document.id))
            .filter(Document.category.in_(CODE_CATEGORIES), Document.status == "indexed")
            .scalar()
        )
        return bool(count)
    finally:
        db.close()


@router.post("")
def find_clause(req: ClauseFinderRequest):
    question = f"Find the clause in {req.code_name} that addresses: {req.topic}. State the exact clause number as written in the document, and quote the relevant text."
    logger.info(f"[clause-finder] code_name={req.code_name!r} topic={req.topic!r} document_id={req.document_id!r}")

    if req.document_id:
        # Step 8: scoped to ONE specific indexed code document -- e.g. the
        # person picked a specific code from a dropdown rather than typing a
        # code name and hoping category-wide search finds the right book.
        chunks = retrieve(question, document_id=req.document_id)
    else:
        # No specific document chosen -- try IS Codes, then IRC Codes, then
        # everything else, same fallback chain as before Step 8.
        chunks = retrieve(question, category="IS Codes") or retrieve(question, category="IRC Codes") or retrieve(question)

    if not chunks:
        if req.document_id:
            message = (
                f"No clause matching '{req.topic}' was found in the selected document. "
                f"Try a different phrasing of the topic, or search across all your IS/IRC codes instead."
            )
        elif _any_code_reference_indexed():
            message = (
                f"No clause matching '{req.topic}' was found in your uploaded IS/IRC codes. "
                f"It may be in a code you haven't uploaded yet, or worded differently than expected -- "
                f"try a different phrasing of the topic."
            )
        else:
            message = (
                f"No IS/IRC code documents have been uploaded and indexed yet, so '{req.topic}' "
                f"couldn't be searched. Upload the relevant code PDF under IS Codes or IRC Codes "
                f"in the Document Library first."
            )
        return {"found": False, "message": message}

    explanation = answer_question(question, chunks, engineering_mode=True)

    # Audit-B4 fix (31 Aug 2026 full-codebase audit finding B4) -- Clause
    # Finder is exactly the path where an unverifiable clause citation
    # would be most misleading (the whole point of this feature is finding
    # a trustworthy clause number), so this check matters here even more
    # than in general Chat. See app/services/citation_verification.py.
    unverified = verify_cited_clauses(explanation, chunks)
    if unverified:
        logger.warning(f"[clause-finder] Answer cites clause number(s) not found in retrieved context: {unverified}")

    return {
        "found": True,
        "explanation": explanation,
        "unverified_clause_citations": unverified,
        "sources": [
            {
                "filename": c["filename"],
                "code_designation": c.get("code_designation"),
                "page_number": c["page_number"],
                "clause_number": c["clause_number"],
                "score": c["score"],
            }
            for c in chunks
        ],
    }
