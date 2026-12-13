"""Persistence for the API, scheduler and result processor. Times are UTC epoch seconds."""

import hashlib
import os
import time
from contextlib import contextmanager

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Float,
    Index,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import declarative_base, sessionmaker

url = os.getenv("DATABASE_URL", "sqlite:///ficuspulse.db")
engine = create_engine(
    url,
    pool_pre_ping=True,
    **(
        {"connect_args": {"check_same_thread": False, "timeout": 15}}
        if url.startswith("sqlite")
        else {}
    ),
)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def sqlite_config(conn, _):
        conn.execute("PRAGMA journal_mode=WAL")


Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()


def now():
    return int(time.time())


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


@contextmanager
def tx():
    with Session.begin() as s:
        yield s


class Config(Base):
    __tablename__ = "config"
    key = Column(String, primary_key=True)
    data = Column(JSON, nullable=False)


def read(s, k, default=None):
    row = s.get(Config, k)
    return row.data if row else default


def put(s, k, v):
    s.merge(Config(key=k, data=v))


class Monitor(Base):
    __tablename__ = "monitors"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    url = Column(String, nullable=False)
    settings = Column(JSON, nullable=False)
    active = Column(Boolean, default=True)
    due = Column(Integer, default=now, index=True)
    created = Column(Integer, default=now)
    state = Column(String, default="unknown")
    streaks = Column(JSON, default=dict)
    archived = Column(Boolean, default=False)


class Agent(Base):
    __tablename__ = "agents"
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True)
    key = Column(String, unique=True)
    lat = Column(Float)
    lng = Column(Float)
    seen = Column(Integer, default=0)


class Slot(Base):
    __tablename__ = "slots"
    id = Column(Integer, primary_key=True)
    mid = Column(Integer, nullable=False)
    ts = Column(Integer, nullable=False)
    seconds = Column(Integer, nullable=False)
    policy = Column(JSON, nullable=False)
    complete = Column(Boolean, default=False, index=True)
    state = Column(String, default="unknown")
    ms = Column(Float)
    reason = Column(String)
    anomalous = Column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("mid", "ts"), Index("slot_time", "ts", "mid"))


class Job(Base):
    __tablename__ = "jobs"
    id = Column(Integer, primary_key=True)
    slot = Column(Integer, nullable=False)
    region = Column(String, nullable=False)
    payload = Column(JSON)
    lease = Column(Integer, default=0)
    deadline = Column(Integer)
    result = Column(JSON)
    __table_args__ = (
        UniqueConstraint("slot", "region"),
        Index("due_jobs", "region", "deadline", "lease"),
    )


class Incident(Base):
    __tablename__ = "incidents"
    id = Column(Integer, primary_key=True)
    mid = Column(Integer, index=True)
    kind = Column(String)
    opened = Column(Integer)
    closed = Column(Integer)
    detail = Column(String)
    history = Column(JSON, default=list)


class Delivery(Base):
    __tablename__ = "deliveries"
    id = Column(Integer, primary_key=True)
    channel = Column(String)
    incident = Column(Integer)
    event = Column(String)
    body = Column(JSON)
    due = Column(Integer, index=True)
    attempts = Column(Integer, default=0)
    status = Column(String, default="queued")
    error = Column(String)
    __table_args__ = (UniqueConstraint("incident", "event", "channel"),)


class Site(Base):
    __tablename__ = "sites"
    id = Column(Integer, primary_key=True)
    origin = Column(String, unique=True)
    token = Column(String, unique=True)
    sitemap = Column(String)
    next_sync = Column(Integer, default=0)
    last_sync = Column(Integer)
    error = Column(String)


class Route(Base):
    __tablename__ = "routes"
    id = Column(Integer, primary_key=True)
    site = Column(Integer)
    path = Column(String)
    sources = Column(JSON)
    mode = Column(String, default="pending")
    __table_args__ = (UniqueConstraint("site", "path"),)


class Vital(Base):
    __tablename__ = "vitals"
    id = Column(Integer, primary_key=True)
    site = Column(Integer)
    route = Column(Integer)
    path = Column(String)
    device = Column(String)
    metric = Column(String)
    value = Column(Float)
    measurement = Column(String)
    ts = Column(Integer, default=now, index=True)
    __table_args__ = (UniqueConstraint("site", "measurement", "metric"),)


class Board(Base):
    __tablename__ = "boards"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    widgets = Column(JSON)
    version = Column(Integer, default=1)
