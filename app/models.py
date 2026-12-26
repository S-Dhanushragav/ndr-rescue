import logging

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import DATABASE_URL

log = logging.getLogger(__name__)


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


def database_ok():
    try:
        with engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar() == 1
    except SQLAlchemyError as error:
        # Only the error type: the full message can contain connection details.
        log.error("Database check failed: %s", type(error).__name__)
        return False
