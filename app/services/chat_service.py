from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session as DbSession

from app.clients.openai_client import openai_client, OpenAIClientError
from app.core.config import settings
from app.db.models import Session as SessionModel, Message as MessageModel
from app.services.pricing import calculate_cost, UnknownModelError


class SessionNotFoundError(Exception):
    pass


def create_session(db: DbSession, title: Optional[str], model: Optional[str]) -> SessionModel:
    session = SessionModel(title=title, model=model or settings.default_model)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def _get_session_or_raise(db: DbSession, session_id: str) -> SessionModel:
    session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if session is None:
        raise SessionNotFoundError(session_id)
    return session


def _session_totals(db: DbSession, session_id: str) -> tuple[Decimal, int]:
    """Aggregate cost/tokens via SUM at read time, rather than a running counter on
    the Session row — avoids a whole class of bugs from counters drifting out of
    sync with the underlying messages (see technical plan, step 1)."""
    row = (
        db.query(
            func.coalesce(func.sum(MessageModel.cost_usd), 0),
            func.coalesce(func.sum(MessageModel.total_tokens), 0),
        )
        .filter(MessageModel.session_id == session_id)
        .one()
    )
    total_cost, total_tokens = row
    return Decimal(total_cost), int(total_tokens)


def get_session_detail(db: DbSession, session_id: str) -> dict:
    session = _get_session_or_raise(db, session_id)
    total_cost, total_tokens = _session_totals(db, session_id)
    return {
        "session": session,
        "messages": session.messages,
        "total_cost_usd": total_cost,
        "total_tokens": total_tokens,
    }


def send_message(db: DbSession, session_id: str, content: str) -> dict:
    session = _get_session_or_raise(db, session_id)

    # Build context from the session's full prior history, not just the last message.
    history = [{"role": m.role, "content": m.content} for m in session.messages]
    outgoing_messages = history + [{"role": "user", "content": content}]

    user_message = MessageModel(
        session_id=session.id,
        role="user",
        content=content,
        prompt_tokens=None,
        completion_tokens=None,
        total_tokens=None,
        cost_usd=None,
    )
    db.add(user_message)

    try:
        result = openai_client.chat_completion(model=session.model, messages=outgoing_messages)
    except OpenAIClientError:
        db.rollback()
        raise

    try:
        cost = calculate_cost(session.model, result.prompt_tokens, result.completion_tokens)
    except UnknownModelError:
        db.rollback()
        raise

    assistant_message = MessageModel(
        session_id=session.id,
        role="assistant",
        content=result.content,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.total_tokens,
        cost_usd=cost,
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)

    total_cost, total_tokens = _session_totals(db, session_id)

    return {
        "user_message": user_message,
        "assistant_message": assistant_message,
        "session_total_cost_usd": total_cost,
        "session_total_tokens": total_tokens,
    }
