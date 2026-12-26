import os

from dotenv import load_dotenv

load_dotenv()


def fix_database_url(url):
    # Hosts give postgres:// or postgresql://. SQLAlchemy needs the driver name too.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = fix_database_url(os.getenv("DATABASE_URL") or "sqlite:///./app.db")
SECRET_KEY = os.getenv("SECRET_KEY", "")
TMS_BASE_URL = os.getenv("TMS_BASE_URL", "").rstrip("/")
TMS_API_KEY = os.getenv("TMS_API_KEY", "").strip()
CONSOLE_USER = os.getenv("CONSOLE_USER", "ops")
CONSOLE_PASSWORD = os.getenv("CONSOLE_PASSWORD", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")
POLLER_ENABLED = os.getenv("POLLER_ENABLED", "").lower() == "true"
POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS") or 300)
AUTO_CONTACT_LIMIT = int(os.getenv("AUTO_CONTACT_LIMIT") or 25)
REMINDER_AFTER_SECONDS = int(os.getenv("REMINDER_AFTER_SECONDS") or 7200)
HANDOFF_AFTER_SECONDS = int(os.getenv("HANDOFF_AFTER_SECONDS") or 7200)


def missing_settings():
    """Names only, never values."""
    needed = ("SECRET_KEY", "TMS_BASE_URL", "TMS_API_KEY", "CONSOLE_PASSWORD", "WEBHOOK_SECRET")
    return [name for name in needed if not os.getenv(name)]
