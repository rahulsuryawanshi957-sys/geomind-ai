"""
Regression test for Audit finding B4 (31 Aug 2026 full-codebase audit --
"General chat's anti-hallucination controls are prompt-based, not
structural"), fixed the same day.

Tests app/services/citation_verification.py -- a pure, dependency-free
module (no sqlalchemy, no fastapi, no network -- confirmed importable
standalone in this sandbox unlike almost everything else in this
project's backend), so this file, unusually for this project's newer
tests, has NO honest-limitation caveat about what couldn't be exercised:
every public function this module exposes is directly tested here.

Run from backend/:
    pytest tests/test_step18c_audit_b4_citation_verification.py -v
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.citation_verification import extract_cited_clauses, verify_cited_clauses


# ---------------------------------------------------------------------------
# extract_cited_clauses
# ---------------------------------------------------------------------------

def test_extracts_simple_clause_citation():
    assert extract_cited_clauses("As stated in Clause 7.2.1, the factor of safety...") == ["7.2.1"]


def test_extracts_abbreviated_cl_citation():
    assert extract_cited_clauses("See Cl. 4.1 for the formula.") == ["4.1"]
    assert extract_cited_clauses("See Cl 12 for the formula.") == ["12"]


def test_case_insensitive():
    assert extract_cited_clauses("per clause 5.6.3 of the code") == ["5.6.3"]
    assert extract_cited_clauses("per CLAUSE 5.6.3 of the code") == ["5.6.3"]


def test_no_citation_returns_empty_list():
    assert extract_cited_clauses("This is a general explanation with no specific reference.") == []


def test_does_not_false_positive_on_ordinary_prose_mentioning_the_word_clause():
    """'this clause of the contract' etc has no number right after it --
    must not match anything, or every mention of the word 'clause' in
    ordinary engineering prose would falsely trigger a citation check."""
    assert extract_cited_clauses("This clause of the design is important but unnumbered here.") == []


def test_multiple_distinct_clauses_in_first_seen_order():
    text = "Clause 4.1 gives the formula, and Clause 7.2 gives the factor of safety, referencing Clause 4.1 again."
    assert extract_cited_clauses(text) == ["4.1", "7.2"]


def test_empty_string_and_none_safe():
    assert extract_cited_clauses("") == []
    assert extract_cited_clauses(None) == []


# ---------------------------------------------------------------------------
# verify_cited_clauses
# ---------------------------------------------------------------------------

def test_clause_present_in_chunk_text_is_verified():
    chunks = [{"text": "Per Clause 7.2.1 of IS 6403, the recommended factor of safety is 2.5.", "clause_number": None}]
    answer = "According to Clause 7.2.1, the recommended FOS is 2.5."
    assert verify_cited_clauses(answer, chunks) == []


def test_clause_matching_chunk_metadata_field_is_verified():
    """Even if the raw chunk text doesn't spell out 'Clause 4.1' verbatim,
    a chunk whose own recorded clause_number metadata matches should still
    count as verified -- this is how app/rag/retrieval.py's chunks
    actually carry their clause number in practice."""
    chunks = [{"text": "The bearing capacity factors are tabulated below.", "clause_number": "4.1"}]
    answer = "See Clause 4.1 for the bearing capacity factors."
    assert verify_cited_clauses(answer, chunks) == []


def test_clause_not_in_any_chunk_is_flagged():
    chunks = [{"text": "Per Clause 7.2.1, the FOS is 2.5.", "clause_number": None}]
    answer = "According to Clause 9.9.9, a different rule applies."
    assert verify_cited_clauses(answer, chunks) == ["9.9.9"]


def test_mixed_verified_and_unverified_clauses():
    chunks = [{"text": "Clause 7.2.1 gives the FOS.", "clause_number": None}]
    answer = "Clause 7.2.1 gives the FOS, and Clause 3.3.3 gives the depth factor."
    assert verify_cited_clauses(answer, chunks) == ["3.3.3"]


def test_no_citation_in_answer_returns_empty_regardless_of_chunks():
    chunks = [{"text": "Some retrieved content.", "clause_number": None}]
    answer = "This is a general explanation with no clause reference."
    assert verify_cited_clauses(answer, chunks) == []


def test_no_chunks_at_all_flags_any_citation():
    """If nothing was retrieved, any clause the model still cites is by
    definition untraceable -- this is the case that matters most (the
    model answering from general knowledge/hallucination despite empty
    retrieved context, which llm.py's SYSTEM_PROMPT rule 3 says should
    never happen but this module verifies rather than trusts)."""
    answer = "Per Clause 5.1, the value is 2.0."
    assert verify_cited_clauses(answer, []) == ["5.1"]
    assert verify_cited_clauses(answer, None) == ["5.1"]


def test_never_raises_on_malformed_chunk_dicts():
    """A chunk missing the 'text' or 'clause_number' key entirely must be
    treated as simply not matching, never crash the check."""
    chunks = [{}, {"clause_number": "4.1"}, {"text": "some text"}]
    answer = "Clause 9.9 is cited here."
    result = verify_cited_clauses(answer, chunks)
    assert result == ["9.9"]


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
