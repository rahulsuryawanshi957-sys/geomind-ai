"""
Audit-B4 fix (31 Aug 2026 full-codebase audit finding B4): a structural
(code-level) backstop for the one hallucination-risk class the AI
Advisor's own design (Step 10) structurally can't have but the general
Chat/Clause Finder path still can. See app/services/llm.py's own module
docstring and SYSTEM_PROMPT rule 3 ("NEVER invent a clause number...") --
that rule is an INSTRUCTION to the model, not a code-enforced guarantee.
Everywhere else in this app that could invent a number is already
structurally safe (AI Advisor only narrates numbers already sitting in a
JSON dict it's handed, by construction -- it has no way to type a number
that wasn't already there; the Calculation Engine never calls the LLM for
a number at all). Free-text Chat and Clause Finder are the one place a
model genuinely composes prose from a prompt, so a prompt-only rule is
this app's only defense there today. This module checks that rule AFTER
the fact instead of only asking the model to follow it.

Given the model's finished answer text and the chunks actually retrieved
and shown to it, extract_cited_clauses() pulls out anything that looks
like a clause-number citation ("Clause 4.1.1", "Cl. 7.2", "clause 5.6"),
and verify_cited_clauses() checks whether each one is traceable to what
was actually retrieved -- either as a substring of a retrieved chunk's raw
text, or matching a chunk's own recorded clause_number metadata field.
Anything cited that matches neither is flagged.

Deliberately NOT a hard block: this module can prove a citation is
UNTRACEABLE to the retrieved context, but it can't know the RIGHT clause
number, and a false positive is possible (e.g. the model correctly quotes
a clause number that appears in the retrieved text with different
spacing/formatting than the raw match). So the result is a non-blocking
warning, surfaced alongside the answer -- the same pattern this project
already uses for calc_validation's implausible-value warnings (Step 9)
and every Suite's own missing-data/not-auto-sourced notes: flag it clearly
for the reader, don't silently hide or "fix" it, don't withhold the
answer either.

Deliberately not wired into AI Advisor's answer_as_ai_advisor() (see
app/services/llm.py) -- that path is already structurally safe by
construction, so running this text-pattern check there would only ever
produce false positives from AI Advisor's own summarizing phrasing, never
catch a real issue that couldn't happen there anyway.
"""
import re

# Matches "Clause 4.1", "clause 7.2.3", "Cl. 5.6", "Cl 12" -- case-
# insensitive, requires the word "clause" or "cl." immediately before the
# number so this doesn't false-positive on ordinary prose ("this clause of
# the design..." has no number, so never matches). The dotted-number
# pattern (up to 4 dots, e.g. 7.2.3.1) matches every clause_number example
# already used elsewhere in this codebase (see app/rag/retrieval.py and
# the Document/chunk clause_number field itself).
_CLAUSE_PATTERN = re.compile(
    r"\b(?:clause|cl\.?)\s+([0-9]+(?:\.[0-9]+){0,4})\b",
    re.IGNORECASE,
)


def extract_cited_clauses(answer_text: str) -> list[str]:
    """Every distinct clause number the answer text cites (as a bare
    number string, e.g. "7.2.3"), in first-seen order. Empty list if the
    answer cites none."""
    seen: list[str] = []
    for match in _CLAUSE_PATTERN.finditer(answer_text or ""):
        clause = match.group(1)
        if clause not in seen:
            seen.append(clause)
    return seen


def verify_cited_clauses(answer_text: str, chunks: list[dict]) -> list[str]:
    """
    Returns the subset of extract_cited_clauses(answer_text) that could NOT
    be traced to `chunks` -- neither as a substring of any chunk's raw text
    nor matching any chunk's own clause_number field. Empty list means
    every citation checked out (or the answer cited nothing to check).
    Never raises -- a chunk missing an expected key is simply treated as
    not matching, not an error.
    """
    cited = extract_cited_clauses(answer_text)
    if not cited:
        return []

    chunks = chunks or []
    chunk_texts = [str(c.get("text") or "") for c in chunks]
    chunk_clause_numbers = {
        str(c["clause_number"]).strip()
        for c in chunks
        if c.get("clause_number")
    }

    unverified = []
    for clause in cited:
        traceable = clause in chunk_clause_numbers or any(clause in text for text in chunk_texts)
        if not traceable:
            unverified.append(clause)
    return unverified
