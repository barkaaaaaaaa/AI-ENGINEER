import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as DbSession

from app.clients.openai_client import OpenAIClientError
from app.db.database import get_db
from app.schemas.schemas import (
    SessionCreate,
    SessionOut,
    MessageCreate,
    SendMessageResponse,
    SessionDetailOut,
)
from app.services import chat_service
from app.services.chat_service import SessionNotFoundError
from app.services.pricing import UnknownModelError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("", response_model=SessionOut, status_code=201)
def create_session(payload: SessionCreate, db: DbSession = Depends(get_db)):
    session = chat_service.create_session(db, payload.title, payload.model)
    return session


@router.post("/{session_id}/reset", response_model=SessionOut)
def reset_session(session_id: str, db: DbSession = Depends(get_db)):
    try:
        session = chat_service.reset_session(db, session_id)
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail="session not found")
    return session


@router.post("/{session_id}/messages", response_model=SendMessageResponse)
def send_message(session_id: str, payload: MessageCreate, db: DbSession = Depends(get_db)):
    try:
        result = chat_service.send_message(db, session_id, payload.content, payload.model)
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail="session not found")
    except UnknownModelError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OpenAIClientError:
        raise HTTPException(status_code=502, detail="upstream OpenAI API call failed")
    except SQLAlchemyError:
        logger.exception("DB error while sending message")
        db.rollback()
        raise HTTPException(status_code=500, detail="internal storage error")

    return {
        "session_id": session_id,
        "user_message": result["user_message"],
        "assistant_message": result["assistant_message"],
        "session_total_cost_usd": result["session_total_cost_usd"],
        "session_total_tokens": result["session_total_tokens"],
    }


@router.get("/{session_id}", response_model=SessionDetailOut)
def get_session(session_id: str, db: DbSession = Depends(get_db)):
    try:
        detail = chat_service.get_session_detail(db, session_id)
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail="session not found")

    session = detail["session"]
    return {
        "id": session.id,
        "title": session.title,
        "model": session.model,
        "status": session.status,
        "created_at": session.created_at,
        "messages": detail["messages"],
        "total_cost_usd": detail["total_cost_usd"],
        "total_tokens": detail["total_tokens"],
    }
