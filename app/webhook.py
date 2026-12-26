"""ndr.created events from the TMS. Some are dropped, so the poller stays the safety net."""
import hmac

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from app import agent, config
from app.console import full_ndr, tms_client
from app.models import add_event, save_ndr, save_tenant

router = APIRouter()


@router.post("/webhooks/tms/{secret}")
async def tms_webhook(secret: str, request: Request):
    if not config.WEBHOOK_SECRET or not hmac.compare_digest(secret.encode(), config.WEBHOOK_SECRET.encode()):
        raise HTTPException(404, "Not found")
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "Body is not JSON")
    return await run_in_threadpool(receive, body)


def receive(body):
    """Safe to receive twice: the NDR and its conversation are both unique in the database."""
    raw = full_ndr(body, tms_client()) if isinstance(body, dict) and config.TMS_API_KEY else None
    if raw is None:
        add_event("webhook_not_understood", {"fields": sorted(body)[:20] if isinstance(body, dict) else []})
        return {"ok": True, "stored": False}
    ndr = save_ndr(save_tenant(config.TMS_API_KEY).id, raw)
    conversation, texts = agent.start_conversation(ndr, "poller")
    add_event("webhook_received", {"new": bool(texts)}, ndr.id, conversation.id)
    return {"ok": True, "stored": True}
