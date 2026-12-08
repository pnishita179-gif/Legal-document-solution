import json
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.runner import ai_mode
from app.core.database import SessionLocal, get_db
from app.core.errors import NotFound
from app.models import ChatMessage, ChatSession, User
from app.schemas.requests import ChatIn
from app.schemas.serializers import iso
from app.security.auth import get_agreement_for, get_current_user, require
from app.services.assistant import SUGGESTED, answer_stream
from app.services.common import audit

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.get("/sessions")
def sessions(db: Session = Depends(get_db), user: User = Depends(require("assistant.use"))):
    rows = db.scalars(select(ChatSession).where(ChatSession.user_id == user.id).order_by(ChatSession.updated_at.desc()).limit(50)).all()
    return [{"id": str(s.id), "title": s.title, "agreement_id": str(s.agreement_id) if s.agreement_id else None,
             "updated_at": iso(s.updated_at)} for s in rows]


@router.get("/sessions/{session_id}")
def session_messages(session_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("assistant.use"))):
    s = db.get(ChatSession, session_id)
    if not s or s.user_id != user.id:
        raise NotFound("Conversation")
    msgs = db.scalars(select(ChatMessage).where(ChatMessage.session_id == s.id).order_by(ChatMessage.created_at)).all()
    return {"id": str(s.id), "title": s.title, "agreement_id": str(s.agreement_id) if s.agreement_id else None,
            "messages": [{"id": str(m.id), "role": m.role, "content": m.content, "sources": m.sources, "mode": m.mode,
                          "verified": m.verified, "created_at": iso(m.created_at)} for m in msgs]}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("assistant.use"))):
    s = db.get(ChatSession, session_id)
    if not s or s.user_id != user.id:
        raise NotFound("Conversation")
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.get("/suggestions")
def suggestions(user: User = Depends(require("assistant.use"))):
    return {"suggestions": SUGGESTED, "mode": ai_mode()}


@router.post("/chat")
def chat(body: ChatIn, db: Session = Depends(get_db), user: User = Depends(require("assistant.use"))):
    """Server-sent events: meta (sources, mode) → token* → done."""
    agreement = get_agreement_for(db, user, body.agreement_id) if body.agreement_id else None
    if body.session_id:
        s = db.get(ChatSession, body.session_id)
        if not s or s.user_id != user.id:
            raise NotFound("Conversation")
        if agreement:
            s.agreement_id = agreement.id
    else:
        s = ChatSession(user_id=user.id, title=body.message[:80], agreement_id=agreement.id if agreement else None)
        db.add(s)
    db.flush()
    db.add(ChatMessage(session_id=s.id, role="user", content=body.message))
    audit(db, user, "assistant.question", "chat_session", s.id, {"agreement_id": str(agreement.id) if agreement else None})
    db.commit()
    session_id, user_id, agreement_id, question = s.id, user.id, agreement.id if agreement else None, body.message

    def gen():
        with SessionLocal() as sdb:
            u = sdb.get(User, user_id)
            ag = get_agreement_for(sdb, u, agreement_id) if agreement_id else None
            meta, final = {}, None
            yield f"data: {json.dumps({'type': 'session', 'session_id': str(session_id)})}\n\n"
            for ev in answer_stream(sdb, u, question, ag):
                if ev["type"] == "meta":
                    meta = ev
                if ev["type"] == "done":
                    final = ev
                yield f"data: {json.dumps(ev)}\n\n"
            if final:
                sdb.add(ChatMessage(session_id=session_id, role="assistant", content=final["content"], sources=meta.get("sources", []),
                                    mode=meta.get("mode"), intent=meta.get("intent"), verified=final.get("verified")))
                sess = sdb.get(ChatSession, session_id)
                sess.title = sess.title or question[:80]
                sdb.commit()

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
