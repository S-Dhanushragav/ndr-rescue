import base64
import hashlib
import hmac
import logging
import uuid
from datetime import datetime, timezone

from cryptography.fernet import Fernet
from sqlalchemy import (
    JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, create_engine, event, select, text,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.config import DATABASE_URL, SECRET_KEY

log = logging.getLogger(__name__)


# ---------- connection ----------

def make_engine(url):
    if url.startswith("sqlite"):
        engine = create_engine(url)
        event.listen(engine, "connect", set_sqlite_options)
        return engine
    # pool_pre_ping replaces connections that Neon dropped while it was asleep.
    return create_engine(
        url, pool_pre_ping=True, pool_size=5, connect_args={"connect_timeout": 4}
    )


def set_sqlite_options(connection, _record):
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA foreign_keys=ON")


engine = make_engine(DATABASE_URL)
Session = sessionmaker(engine, expire_on_commit=False)


def database_ok():
    try:
        with engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar() == 1
    except SQLAlchemyError as error:
        # Only the error type: the full message can contain connection details.
        log.error("Database check failed: %s", type(error).__name__)
        return False


# ---------- secrets ----------

def _secret_bytes():
    if not SECRET_KEY:
        raise RuntimeError("SECRET_KEY is not set")
    return hashlib.sha256(SECRET_KEY.encode()).digest()


def encrypt(value):
    return Fernet(base64.urlsafe_b64encode(_secret_bytes())).encrypt(value.encode()).decode()


def decrypt(value):
    return Fernet(base64.urlsafe_b64encode(_secret_bytes())).decrypt(value.encode()).decode()


def private_hash(value):
    """Same input gives the same hash, but nobody can guess it without SECRET_KEY."""
    return hmac.new(_secret_bytes(), value.encode(), hashlib.sha256).hexdigest()


# ---------- tables ----------

def utc_now():
    return datetime.now(timezone.utc)


class UtcDateTime(TypeDecorator):
    """Always UTC in the database, always timezone-aware in Python.
    SQLite drops the timezone, so we put it back when reading."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(timezone.utc) if value else None

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    pass


class Tenant(Base):
    """One TMS API key: ours, or one supplied by a test hook."""
    __tablename__ = "tenants"
    id: Mapped[int] = mapped_column(primary_key=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    key_encrypted: Mapped[str] = mapped_column(Text)
    is_eval: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


class Ndr(Base):
    __tablename__ = "ndrs"
    __table_args__ = (UniqueConstraint("tenant_id", "ndr_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    ndr_id: Mapped[str] = mapped_column(String(64))
    awb: Mapped[str] = mapped_column(String(64), index=True)
    brand: Mapped[str] = mapped_column(String(120))
    reason_code: Mapped[str] = mapped_column(String(40))
    phone_hash: Mapped[str] = mapped_column(String(64), index=True)
    raw: Mapped[dict] = mapped_column(JSON)  # the full NDR as the TMS sent it
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


# Conversations in these states are finished. Any other state counts as open.
STILL_OPEN = "state NOT IN ('resolved', 'opted_out', 'closed')"


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        # The database itself refuses a second open conversation for one NDR.
        Index("one_open_conversation", "ndr_pk", unique=True,
              sqlite_where=text(STILL_OPEN), postgresql_where=text(STILL_OPEN)),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    ndr_pk: Mapped[int] = mapped_column(ForeignKey("ndrs.id"))
    chat_token: Mapped[str] = mapped_column(String(32), unique=True, default=lambda: uuid.uuid4().hex)
    source: Mapped[str] = mapped_column(String(20))  # eval, console or poller
    state: Mapped[str] = mapped_column(String(20), default="collecting")
    language: Mapped[str] = mapped_column(String(10), default="en")
    data: Mapped[dict] = mapped_column(JSON, default=dict)  # details collected so far
    misunderstood: Mapped[int] = mapped_column(Integer, default=0)
    human_takeover: Mapped[bool] = mapped_column(Boolean, default=False)
    outcome: Mapped[str | None] = mapped_column(String(20))
    llm_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    last_customer_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender: Mapped[str] = mapped_column(String(10))  # customer, agent or ops
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


# A rejected re-attempt was refused by the TMS, so it does not count as booked.
ACTIVE_REATTEMPT = "action = 'reattempt' AND status <> 'rejected'"


class TmsWrite(Base):
    """One intended TMS write. The row is saved before the first HTTP call."""
    __tablename__ = "tms_writes"
    __table_args__ = (
        # The database itself refuses a second re-attempt for one NDR.
        Index("one_reattempt_per_ndr", "ndr_pk", unique=True,
              sqlite_where=text(ACTIVE_REATTEMPT), postgresql_where=text(ACTIVE_REATTEMPT)),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    ndr_pk: Mapped[int] = mapped_column(ForeignKey("ndrs.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id"))
    awb: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSON)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, confirmed, uncertain, rejected
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(300))
    next_attempt_at: Mapped[datetime] = mapped_column(UtcDateTime)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class Event(Base):
    """The timeline: everything that happened, including each TMS attempt."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ndr_pk: Mapped[int | None] = mapped_column(ForeignKey("ndrs.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


class OptOut(Base):
    """Per tenant: every sandbox key is seeded with the same customers, so one
    tester's STOP must not silence the same phone number for another tester."""
    __tablename__ = "opt_outs"
    __table_args__ = (UniqueConstraint("tenant_id", "phone_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
    phone_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)


# ---------- small helpers ----------

def create_tables():
    Base.metadata.create_all(engine)


def insert_or_find(row, query):
    """Insert row. If a unique rule says it is already there, return the saved one."""
    with Session() as session:
        found = session.scalar(query)
        if found:
            return found
        session.add(row)
        try:
            session.commit()
            return row
        except IntegrityError:  # someone else inserted it a moment ago
            session.rollback()
            found = session.scalar(query)
            if found is None:
                raise
            return found


def save_tenant(api_key, is_eval=False):
    key_hash = private_hash(api_key)
    row = Tenant(key_hash=key_hash, key_encrypted=encrypt(api_key), is_eval=is_eval)
    return insert_or_find(row, select(Tenant).where(Tenant.key_hash == key_hash))


def opt_out_hash(raw):
    """Who a STOP belongs to: the phone number, so it covers all of a customer's shipments.
    Test NDRs from POST /v1/sandbox/ndr (AWB "DLVS...") all share ONE phone number, although
    they stand for different customers. For them STOP covers only that shipment."""
    phone, awb = raw["customer"]["phone"], raw["awb"]
    return private_hash(f"{phone}|{awb}" if awb.startswith("DLVS") else phone)


def save_ndr(tenant_id, raw):
    row = Ndr(
        tenant_id=tenant_id, ndr_id=raw["ndr_id"], awb=raw["awb"], brand=raw["brand"],
        reason_code=raw["reason_code"], phone_hash=opt_out_hash(raw), raw=raw,
    )
    query = select(Ndr).where(Ndr.tenant_id == tenant_id, Ndr.ndr_id == raw["ndr_id"])
    return insert_or_find(row, query)


def add_event(kind, detail=None, ndr_pk=None, conversation_id=None):
    with Session() as session:
        session.add(Event(kind=kind, detail=detail or {}, ndr_pk=ndr_pk, conversation_id=conversation_id))
        session.commit()
