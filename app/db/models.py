import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Text, Integer, Numeric, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.db.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Session(Base):
    __tablename__ = "sessions"

    id = Column(String, primary_key=True, default=_uuid)
    title = Column(String, nullable=True)
    model = Column(String, nullable=False)  # default model for messages that don't override it
    status = Column(String, nullable=False, default="active")  # active | closed

    # Incremented on reset. Messages are tagged with the generation they were
    # created in, so "active history" = messages where generation == current_generation.
    # Old generations are kept in the DB (soft reset), not deleted — see README.
    current_generation = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)

    messages = relationship(
        "Message", back_populates="session", cascade="all, delete-orphan", order_by="Message.created_at"
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=_uuid)
    session_id = Column(String, ForeignKey("sessions.id"), nullable=False, index=True)
    role = Column(String, nullable=False)  # system | user | assistant
    content = Column(Text, nullable=False)

    # Which generation (pre/post-reset "epoch") this message belongs to.
    generation = Column(Integer, nullable=False, default=0, index=True)

    # Which model was actually used for this turn — cost must reflect the model
    # that was actually used, which can differ message-to-message.
    model = Column(String, nullable=True)

    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    cost_usd = Column(Numeric(10, 6), nullable=True)

    created_at = Column(DateTime, default=_now)

    session = relationship("Session", back_populates="messages")
