import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import console, eval_api, webhook, worker
from app.config import demo_on, missing_settings
from app.models import add_event, create_tables, database_ok


def short_commit():
    # Render sets RENDER_GIT_COMMIT. It shows which version is really live.
    return os.getenv("RENDER_GIT_COMMIT", "")[:7] or "local"


@asynccontextmanager
async def lifespan(app):
    create_tables()
    add_event("app_started", {"commit": short_commit()})
    stop = threading.Event()
    worker.start(stop)  # in the background, so /healthz answers at once
    yield
    stop.set()


app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)


@app.middleware("http")
async def note_use(request, call_next):
    worker.note_use(request.url.path)
    return await call_next(request)


app.include_router(eval_api.router)
app.include_router(console.router)
app.include_router(webhook.router)


@app.api_route("/ping", methods=["GET", "HEAD"])
def ping():
    # For the pinger and Render's health check. No database, so Neon can sleep.
    return {"ok": True}


@app.get("/healthz")
def healthz():
    return {"ok": True, "commit": short_commit(), "db": database_ok(), "demo": demo_on(),
            "missing_settings": missing_settings()}
