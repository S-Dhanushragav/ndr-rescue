from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()

app = FastAPI(title="Dellivery NDR Rescue")


@app.get("/healthz")
def healthz():
    return {"ok": True}
