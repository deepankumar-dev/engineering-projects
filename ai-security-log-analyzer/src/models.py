"""SQLAlchemy schema: raw auth events and the alerts detectors raise on them."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker


class Base(DeclarativeBase):
    pass


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    line_hash = Column(String(64), unique=True, nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    source_ip = Column(String(45), nullable=False, index=True)
    username = Column(String(255), nullable=True)
    action = Column(String(50), nullable=False)  # login_success | login_failure | invalid_user
    success = Column(Boolean, nullable=False)
    raw_line = Column(Text, nullable=False)


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    rule_name = Column(String(100), nullable=False, index=True)
    source_ip = Column(String(45), nullable=False, index=True)
    window_start = Column(DateTime, nullable=False)
    window_end = Column(DateTime, nullable=False)
    severity = Column(String(20), nullable=False, default="medium")
    score = Column(Float, nullable=True)
    evidence_event_ids = Column(Text, nullable=False)  # JSON list of Event.id
    summary = Column(Text, nullable=True)  # LLM-generated explanation
    recommended_action = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


def get_engine(db_path: str = "data/logs.db"):
    return create_engine(f"sqlite:///{db_path}", future=True)


def init_db(db_path: str = "data/logs.db"):
    engine = get_engine(db_path)
    Base.metadata.create_all(engine)
    return engine


def get_session(db_path: str = "data/logs.db"):
    engine = init_db(db_path)
    return sessionmaker(bind=engine, future=True)()
