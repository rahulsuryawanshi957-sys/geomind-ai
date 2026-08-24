"""
AI Geotechnical Engineer endpoint -- Step 10 (24 Aug 2026). See
app/services/ai_advisor.py's module docstring for the full architecture and
safety rules; this router is intentionally thin -- it only handles the
Conversation/Message history bookkeeping (reusing the exact same pattern
/api/chat already uses) around a single call to build_ai_advisor_response().
"""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Conversation, Message
from app.schemas import AIAdvisorRequest
from app.services.ai_advisor import build_ai_advisor_response
from app.config import logger

router = APIRouter(prefix="/api/ai-advisor", tags=["ai-advisor"])


@router.post("/ask")
def ask_ai_advisor(req: AIAdvisorRequest, db: Session = Depends(get_db)):
    logger.info(
        f"[ai-advisor] question={req.question!r} project_id={req.project_id} "
        f"borehole_id={req.borehole_id}"
    )

    if req.conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == req.conversation_id).first()
        if not conv:
            raise HTTPException(404, "Conversation not found")
    else:
        conv = Conversation(title=req.question[:60], engineering_mode=req.engineering_mode)
        db.add(conv)
        db.commit()
        db.refresh(conv)

    response = build_ai_advisor_response(
        db=db,
        question=req.question,
        project_id=req.project_id,
        borehole_id=req.borehole_id,
        engineering_mode=req.engineering_mode,
    )

    # Same history pattern as /api/chat -- the rendered answer text goes into
    # Message.content, and the structured facts (project data, calculation
    # result, code reference) ride along in citations_json's place so a past
    # AI Advisor exchange can be fully reconstructed from History later, not
    # just its prose answer.
    user_msg = Message(conversation_id=conv.id, role="user", content=req.question)
    assistant_msg = Message(
        conversation_id=conv.id, role="assistant",
        content=(response.get("answer") or {}).get("text") or "",
        citations_json=json.dumps({
            "ai_advisor_structured_response": response,
        }, default=str),
    )
    db.add_all([user_msg, assistant_msg])
    db.commit()

    response["conversation_id"] = conv.id
    return response
