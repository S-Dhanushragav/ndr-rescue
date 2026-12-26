"""The two test hooks. No login. They use the TMS key from the request, never ours."""
import os

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import agent, writes
from app.models import Conversation, Message, Ndr, Session, Tenant, private_hash, save_ndr, save_tenant
from app.tms_client import TmsClient, TmsError

router = APIRouter()


class StartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=64)
    tms_api_key: str = Field(min_length=1, max_length=500)


class MessageRequest(BaseModel):
    text: str = Field(max_length=10000)


def check_enabled():
    if os.getenv("EVAL_HOOKS_ENABLED", "").lower() != "true":
        raise HTTPException(404, "Not found")


def make_client(api_key):
    return TmsClient(api_key)


def as_messages(texts):
    return [{"text": text} for text in texts]


def find_open_conversation(api_key, awb):
    with Session() as session:
        ndr = session.scalar(select(Ndr).join(Tenant, Tenant.id == Ndr.tenant_id)
                             .where(Tenant.key_hash == private_hash(api_key), Ndr.awb == awb)
                             .order_by(Ndr.id.desc()).limit(1))
        conversation = agent.latest_conversation(session, ndr.id) if ndr else None
        if not conversation or conversation.state in ("closed", "opted_out"):
            return None
        first = session.scalar(select(Message).where(Message.conversation_id == conversation.id, Message.sender == "agent")
                               .order_by(Message.id).limit(1))
        return {"conversation_id": conversation.id, "messages": as_messages([first.text] if first else [])}


@router.post("/api/eval/conversations")
def start(request: StartRequest):
    check_enabled()
    existing = find_open_conversation(request.tms_api_key, request.awb)
    if existing:
        return existing
    try:
        raw = make_client(request.tms_api_key).find_ndr(request.awb)
    except TmsError as error:
        if error.status in (401, 403):
            raise HTTPException(401, "The TMS did not accept this tms_api_key")
        if error.status in (400, 404):
            raise HTTPException(404, "No NDR found for this AWB")
        raise HTTPException(503, "The TMS is not answering. Please try again.")
    if raw is None:
        raise HTTPException(404, "No NDR found for this AWB")
    tenant = save_tenant(request.tms_api_key, is_eval=True)  # saved only once the TMS accepted it
    conversation, texts = agent.start_conversation(save_ndr(tenant.id, raw), "eval")
    if not texts and conversation.state not in ("closed", "opted_out"):
        return find_open_conversation(request.tms_api_key, request.awb)  # two requests at once
    return {"conversation_id": conversation.id, "messages": as_messages(texts)}


@router.post("/api/eval/conversations/{conversation_id}/messages")
def message(conversation_id: str, request: MessageRequest):
    check_enabled()
    with Session() as session:
        conversation = session.get(Conversation, conversation_id)
        if conversation is None:
            raise HTTPException(404, "Unknown conversation")
        tenant_id = conversation.tenant_id
    client = make_client(writes.tenant_key(tenant_id))
    return {"messages": as_messages(agent.handle_message(conversation_id, request.text, client))}
