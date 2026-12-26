import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import agent, eval_api
from app.models import add_event, create_tables, database_ok
from app.writes import resume_writes

log = logging.getLogger(__name__)


def short_commit():
    # Render sets RENDER_GIT_COMMIT. It shows which version is really live.
    return os.getenv("RENDER_GIT_COMMIT", "")[:7] or "local"


def resume_after_restart():
    try:
        resume_writes(only_due=False, on_done=agent.after_late_write)
    except Exception as error:  # the site must stay up even if this fails
        log.error("Resume after restart failed: %s", type(error).__name__)


@asynccontextmanager
async def lifespan(app):
    create_tables()
    add_event("app_started", {"commit": short_commit()})
    # In the background, so /healthz answers at once.
    threading.Thread(target=resume_after_restart, daemon=True).start()
    yield


app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)
app.include_router(eval_api.router)


@app.get("/healthz")
def healthz():
    return {"ok": True, "commit": short_commit(), "db": database_ok()}
