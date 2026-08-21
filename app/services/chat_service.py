from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session as DbSession

from app.clients.openai_client import openai_client, OpenAIClientError
from app.core.config import settings
from app.db.models import Session as SessionModel, Message as MessageModel
from app.services.pricing import calculate_cost, MODEL_PRICING, UnknownModelError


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


def _active_messages(db: DbSession, session: SessionModel) -> list[MessageModel]:
    """Only messages from the session's current generation - i.e. since the last
    reset (or since creation, if never reset). Older generations stay in the DB
    (soft reset) but are excluded from active context/history/cost."""
    return (
        db.query(MessageModel)
        .filter(
            MessageModel.session_id == session.id,
            MessageModel.generation == session.current_generation,
        )
        .order_by(MessageModel.created_at)
        .all()
    )


def _session_totals(db: DbSession, session: SessionModel) -> tuple[Decimal, int]:
    """Aggregate cost/tokens via SUM at read time, scoped to the current generation
    only - a reset must bring total cost back to 0 without touching archived rows."""
    row = (
        db.query(
            func.coalesce(func.sum(MessageModel.cost_usd), 0),
            func.coalesce(func.sum(MessageModel.total_tokens), 0),
        )
        .filter(
            MessageModel.session_id == session.id,
            MessageModel.generation == session.current_generation,
        )
        .one()
    )
    total_cost, total_tokens = row
    return Decimal(total_cost), int(total_tokens)


def get_session_detail(db: DbSession, session_id: str) -> dict:
    session = _get_session_or_raise(db, session_id)
    total_cost, total_tokens = _session_totals(db, session)
    return {
        "session": session,
        "messages": _active_messages(db, session),
        "total_cost_usd": total_cost,
        "total_tokens": total_tokens,
    }


def reset_session(db: DbSession, session_id: str) -> SessionModel:
    """Soft reset: bump current_generation so a fresh, empty active history starts,
    without deleting anything and without changing the session id."""
    session = _get_session_or_raise(db, session_id)
    session.current_generation += 1
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def send_message(db: DbSession, session_id: str, content: str, model: Optional[str] = None) -> dict:
    session = _get_session_or_raise(db, session_id)

    effective_model = model or session.model
    if effective_model not in MODEL_PRICING:
        # Fail fast, before spending a real OpenAI call on a model we can't price.
        raise UnknownModelError(
            f"Model '{effective_model}' is not supported. Supported models: {list(MODEL_PRICING)}"
        )

    # Build context from the session's active (post-reset) history only, not just the last message.
    history = [{"role": m.role, "content": m.content} for m in _active_messages(db, session)]
    outgoing_messages = history + [{"role": "user", "content": content}]

    user_message = MessageModel(
        session_id=session.id,
        role="user",
        content=content,
        generation=session.current_generation,
        model=effective_model,
        prompt_tokens=None,
        completion_tokens=None,
        total_tokens=None,
        cost_usd=None,
    )
    db.add(user_message)

    try:
        result = openai_client.chat_completion(model=effective_model, messages=outgoing_messages)
    except OpenAIClientError:
        db.rollback()
        raise

    cost = calculate_cost(effective_model, result.prompt_tokens, result.completion_tokens)

    assistant_message = MessageModel(
        session_id=session.id,
        role="assistant",
        content=result.content,
        generation=session.current_generation,
        model=effective_model,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.total_tokens,
        cost_usd=cost,
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)

    total_cost, total_tokens = _session_totals(db, session)

    return {
        "user_message": user_message,
        "assistant_message": assistant_message,
        "session_total_cost_usd": total_cost,
        "session_total_tokens": total_tokens,
    }
