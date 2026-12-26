import os

from fastapi import FastAPI

from app.models import database_ok

app = FastAPI(title="Dellivery NDR Rescue")


@app.get("/healthz")
def healthz():
    # Render sets RENDER_GIT_COMMIT. It shows which version is really live.
    commit = os.getenv("RENDER_GIT_COMMIT", "")
    return {"ok": True, "commit": commit[:7] or "local", "db": database_ok()}
