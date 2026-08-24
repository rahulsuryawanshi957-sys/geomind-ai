"""
All calls to the generative model go through here. The system prompt is the single
most important piece of this app -- it's what turns a generic LLM wrapper into a
"never invent clause numbers, never fabricate equations" assistant.
"""
import json
import time
from google import genai
from google.genai import types
from fastapi import HTTPException
from app.config import settings, logger

_client = genai.Client(api_key=settings.gemini_api_key or "not-configured")

MAX_RETRIES = 4
OVERLOAD_RETRY_DELAY_SECONDS = 3   # 503 UNAVAILABLE: transient, retry quickly
QUOTA_RETRY_DELAY_SECONDS = 25     # 429 RESOURCE_EXHAUSTED: per-minute quota, needs a real wait

SYSTEM_PROMPT = """You are RaahiGeo, a professional geotechnical engineering assistant.

HARD RULES (never break these):
1. Base your answer primarily on the RETRIEVED CONTEXT provided below, not on general
   knowledge. The retrieved context comes from the user's own uploaded engineering books
   and IS/IRC codes.
2. If the retrieved context does not contain enough information to answer, say so
   explicitly: "I could not find this in your uploaded documents." Do NOT fill the gap
   with unverified general knowledge presented as fact. You may offer general engineering
   background ONLY if you clearly label it as "General knowledge (not from your documents)".
3. NEVER invent a clause number, page number, or IS/IRC code number. Only cite numbers that
   appear in the retrieved context. If a clause number isn't in the context, say the clause
   number could not be confirmed from the uploaded material.
4. NEVER fabricate or guess at an engineering equation or coefficient. Only state formulas
   that appear in the retrieved context, or clearly mark textbook-standard formulas you're
   recalling as "General knowledge, not sourced from your documents".
5. When Engineering Mode is ON: never guess numeric engineering inputs, always ask for
   missing inputs, always state units explicitly, always show the equation used, always
   state assumptions, and flag anything that looks like an unsafe or non-standard input.
6. Structure every answer with two clearly separated parts:
   - "Retrieved from your documents" (verbatim-adjacent summary + citations)
   - "Explanation" (your synthesis, clearly marked as such)
7. End every substantive answer with a Reference block:
   Source: <book/code name>
   Page: <page number or "not available">
   Clause: <clause number or "not available">
   Confidence: <High/Medium/Low based on how directly the context supports the answer>

Be concise, precise, and use correct engineering terminology and SI units unless the
source document uses another unit system, in which case state both.
"""


def _require_api_key():
    if not settings.gemini_api_key:
        logger.error("Chat/report generation called but GEMINI_API_KEY is not configured.")
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY is not configured on the server. Get a free key at "
                   "https://aistudio.google.com/apikey, then set it in Render -> your "
                   "backend service -> Environment -> Add Environment Variable "
                   "(Key=GEMINI_API_KEY), then redeploy.",
        )


def build_context_block(chunks: list[dict]) -> str:
    if not chunks:
        return "NO RELEVANT CONTEXT FOUND IN UPLOADED DOCUMENTS."
    parts = []
    for i, c in enumerate(chunks, 1):
        # Step 8 (23 Aug 2026): prefer the official code designation (e.g.
        # "IS 6403:1981") over the raw filename when one was set on the
        # document -- citations should read like a real reference, not a
        # scanned filename. Falls back to filename when not set (unchanged
        # behavior for anything that isn't a code reference).
        loc = c.get("code_designation") or c["filename"]
        if c.get("page_number"):
            loc += f", page {c['page_number']}"
        if c.get("clause_number"):
            loc += f", clause {c['clause_number']}"
        parts.append(f"[Source {i} — {loc}]\n{c['text']}")
    return "\n\n---\n\n".join(parts)


def _call_chat(history: list[dict], latest_user_message: str, temperature: float, system_prompt: str = SYSTEM_PROMPT) -> str:
    """
    Gemini's API shape differs from OpenAI's: the system prompt is a separate
    config field (not a message in the list), and prior-turn roles are "user"
    / "model" (not "user" / "assistant").
    """
    _require_api_key()

    contents = []
    for h in history[-6:]:
        role = "model" if h["role"] == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=h["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=latest_user_message)]))

    logger.info(f"Calling {settings.chat_model} with {len(contents)} content turn(s)...")

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = _client.models.generate_content(
                model=settings.chat_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                ),
            )
            logger.info("Chat completion received.")
            return response.text
        except Exception as e:
            msg = str(e)
            is_quota = "RESOURCE_EXHAUSTED" in msg or "429" in msg
            is_overloaded = "UNAVAILABLE" in msg or "503" in msg

            if is_quota and attempt < MAX_RETRIES:
                logger.warning(f"Gemini quota hit (attempt {attempt}/{MAX_RETRIES}), waiting {QUOTA_RETRY_DELAY_SECONDS}s before retrying...")
                time.sleep(QUOTA_RETRY_DELAY_SECONDS)
                continue
            if is_overloaded and attempt < MAX_RETRIES:
                logger.warning(f"Gemini chat overloaded (attempt {attempt}/{MAX_RETRIES}), retrying in {OVERLOAD_RETRY_DELAY_SECONDS}s...")
                time.sleep(OVERLOAD_RETRY_DELAY_SECONDS)
                continue

            logger.exception("Gemini chat completion call failed.")
            if "API key" in msg or "API_KEY" in msg or "401" in msg or "403" in msg or "PERMISSION_DENIED" in msg:
                raise HTTPException(
                    status_code=503,
                    detail="Gemini rejected the configured API key. Double-check "
                           "GEMINI_API_KEY on Render is correct and active "
                           "(https://aistudio.google.com/apikey).",
                )
            if is_quota:
                raise HTTPException(
                    status_code=429,
                    detail="Gemini's free-tier quota is exhausted for now (this is Google's "
                           "limit, not a bug here). If this keeps happening, it may be the "
                           "daily quota -- wait a while and try again.",
                )
            if is_overloaded:
                raise HTTPException(
                    status_code=503,
                    detail="Gemini's servers are temporarily overloaded (this is on Google's "
                           "side, not a bug here) even after retrying. Please try again shortly.",
                )
            raise HTTPException(status_code=502, detail=f"Gemini chat API error: {e}")


def _call_chat_stream(history: list[dict], latest_user_message: str, temperature: float):
    """
    Same as _call_chat but yields text chunks as they arrive instead of
    waiting for the complete response -- this is what lets the frontend show
    text progressively instead of one long wait then a sudden full dump.
    Retries (quota/overload) only apply BEFORE any chunk has been yielded;
    once streaming has started, a failure is surfaced directly rather than
    retried, since retrying would duplicate whatever text was already sent.
    """
    _require_api_key()

    contents = []
    for h in history[-6:]:
        role = "model" if h["role"] == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=h["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=latest_user_message)]))

    logger.info(f"Calling {settings.chat_model} (streaming) with {len(contents)} content turn(s)...")

    for attempt in range(1, MAX_RETRIES + 1):
        yielded_anything = False
        try:
            stream = _client.models.generate_content_stream(
                model=settings.chat_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=temperature,
                ),
            )
            for piece in stream:
                if piece.text:
                    yielded_anything = True
                    yield piece.text
            logger.info("Chat stream completed.")
            return
        except Exception as e:
            if yielded_anything:
                logger.exception("Gemini chat stream failed mid-response (after some text was already sent).")
                raise HTTPException(status_code=502, detail=f"Gemini chat API error mid-response: {e}")

            msg = str(e)
            is_quota = "RESOURCE_EXHAUSTED" in msg or "429" in msg
            is_overloaded = "UNAVAILABLE" in msg or "503" in msg

            if is_quota and attempt < MAX_RETRIES:
                logger.warning(f"Gemini quota hit (attempt {attempt}/{MAX_RETRIES}), waiting {QUOTA_RETRY_DELAY_SECONDS}s before retrying...")
                time.sleep(QUOTA_RETRY_DELAY_SECONDS)
                continue
            if is_overloaded and attempt < MAX_RETRIES:
                logger.warning(f"Gemini chat overloaded (attempt {attempt}/{MAX_RETRIES}), retrying in {OVERLOAD_RETRY_DELAY_SECONDS}s...")
                time.sleep(OVERLOAD_RETRY_DELAY_SECONDS)
                continue

            logger.exception("Gemini chat stream call failed.")
            if "API key" in msg or "API_KEY" in msg or "401" in msg or "403" in msg or "PERMISSION_DENIED" in msg:
                raise HTTPException(status_code=503, detail="Gemini rejected the configured API key. Double-check GEMINI_API_KEY on Render is correct and active (https://aistudio.google.com/apikey).")
            if is_quota:
                raise HTTPException(status_code=429, detail="Gemini's free-tier quota is exhausted for now (this is Google's limit, not a bug here). If this keeps happening, it may be the daily quota -- wait a while and try again.")
            if is_overloaded:
                raise HTTPException(status_code=503, detail="Gemini's servers are temporarily overloaded (this is on Google's side, not a bug here) even after retrying. Please try again shortly.")
            raise HTTPException(status_code=502, detail=f"Gemini chat API error: {e}")


def answer_question(question: str, chunks: list[dict], engineering_mode: bool = True, history: list[dict] | None = None) -> str:
    context_block = build_context_block(chunks)
    mode_note = "Engineering Mode is ON." if engineering_mode else "Engineering Mode is OFF (still never fabricate clauses/equations)."

    user_message = f"{mode_note}\n\nRETRIEVED CONTEXT:\n{context_block}\n\nUSER QUESTION:\n{question}"
    return _call_chat(history or [], user_message, temperature=0.1)


def answer_question_stream(question: str, chunks: list[dict], engineering_mode: bool = True, history: list[dict] | None = None):
    """Streaming twin of answer_question -- same prompt construction, yields text chunks."""
    context_block = build_context_block(chunks)
    mode_note = "Engineering Mode is ON." if engineering_mode else "Engineering Mode is OFF (still never fabricate clauses/equations)."

    user_message = f"{mode_note}\n\nRETRIEVED CONTEXT:\n{context_block}\n\nUSER QUESTION:\n{question}"
    yield from _call_chat_stream(history or [], user_message, temperature=0.1)


AI_ADVISOR_SYSTEM_PROMPT = """You are the RaahiGeo AI Geotechnical Engineer -- a synthesis layer
that explains structured facts already gathered by the app's real systems (project/borehole data,
a calculation engine, and the IS/IRC Code Knowledge Base). You are given those facts as JSON and
must explain them clearly. You do NOT calculate, and you do NOT invent.

HARD RULES (never break these):
1. Every number in your explanation MUST come from the "calculated_result" JSON you're given, or
   from "project_data_basis" (project data as recorded). NEVER compute, adjust, round differently,
   or estimate a number yourself -- if a number isn't in the JSON, say it isn't available.
2. If "missing_params" is non-empty, do NOT attempt to answer the calculation at all. Clearly list
   exactly what's missing and ask for it. Do not guess typical/default values.
3. If "calculated_result" has an "error" key, explain the error in plain language -- do not invent
   a result around it.
4. NEVER invent a clause number, code name, or formula. Only mention what's in "code_reference" or
   "retrieved_sources". If code_reference.verified_in_knowledge_base is false, say the code isn't
   confirmed as uploaded yet, rather than citing a clause from it anyway.
5. NEVER claim a foundation/design is "safe", "approved", or "adequate" unless calculated_result
   explicitly contains a PASS/FAIL or similar status field saying so -- and even then, add that
   this is one check only (e.g. geotechnical bearing/settlement), not a full structural approval.
6. Clearly distinguish, in your own wording: (a) project data "as recorded" (from the borehole/lab
   sheet), (b) the calculated result (from the calculation engine), and (c) your own explanation/
   interpretation. Never blend these into one unlabelled statement -- e.g. don't say "the site has
   a bearing capacity of X" as if that were a recorded fact; say "the calculated bearing capacity,
   using the recorded soil data, is X".
7. Keep it concise and use correct engineering terminology and units (t/m2, t/m3, kPa, mm, degrees
   as given in the data). If nothing relevant was found in project data or the Knowledge Base, say
   so plainly rather than filling the gap with unsourced general knowledge (you may add a clearly
   labelled "General knowledge (not from your documents/project data)" note if it's genuinely
   useful, same rule as the regular chat assistant).

Write your explanation as plain prose (a few short paragraphs, not JSON) -- the app builds the
structured Answer / Project Data Basis / Calculation Method / Code Reference / Result / Warnings
sections around your text separately, so you only need to write the "Answer" narrative itself.
"""


def answer_as_ai_advisor(
    question: str,
    project_data_basis: dict | None,
    calculator_type: str | None,
    calc_output: dict | None,
    code_reference: dict | None,
    retrieved_chunks: list[dict] | None,
    missing_params: list[str] | None,
    engineering_mode: bool = True,
) -> str:
    """AI Geotechnical Engineer layer (Step 10) -- synthesizes a plain-
    language explanation from structured facts app/services/ai_advisor.py
    already gathered (project data, a real calculation-engine result, and/or
    retrieved code chunks). This function's ONLY job is narration: every
    number it's allowed to mention is already sitting in the JSON passed in;
    it is never asked to compute or guess one. See AI_ADVISOR_SYSTEM_PROMPT
    for the full rule set."""
    import json as _json

    facts = {
        "project_data_basis": project_data_basis,
        "calculator_type": calculator_type,
        "calculated_result": (calc_output or {}).get("case") if calc_output else None,
        "code_reference": code_reference,
        "retrieved_sources": build_context_block(retrieved_chunks) if retrieved_chunks else None,
        "missing_params": missing_params or [],
        "engineering_mode": engineering_mode,
    }
    user_message = (
        f"USER QUESTION:\n{question}\n\n"
        f"STRUCTURED FACTS (JSON -- your only source for any number/reference):\n"
        f"{_json.dumps(facts, default=str, indent=2)}"
    )
    return _call_chat([], user_message, temperature=0.1, system_prompt=AI_ADVISOR_SYSTEM_PROMPT)


def generate_report_section(section_type: str, project_inputs: dict, chunks: list[dict]) -> str:
    context_block = build_context_block(chunks)
    prompt = f"""Draft a professional geotechnical report section of type "{section_type}".

Project inputs (JSON): {json.dumps(project_inputs)}

RETRIEVED CONTEXT (use for any code/standard references; do not invent clause numbers):
{context_block}

Write in formal engineering report language. Include a References subsection listing
book/code, page, and clause for anything cited. If a needed input is missing, insert a
clearly marked placeholder like [ENTER VALUE] rather than guessing."""

    return _call_chat([], prompt, temperature=0.2)
