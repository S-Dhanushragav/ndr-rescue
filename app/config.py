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
