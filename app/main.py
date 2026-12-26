import os

from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()

app = FastAPI(title="Dellivery NDR Rescue")


@app.get("/healthz")
def healthz():
    # Render sets RENDER_GIT_COMMIT. It shows which version is really live.
    commit = os.getenv("RENDER_GIT_COMMIT", "")
    return {"ok": True, "commit": commit[:7] or "local"}
