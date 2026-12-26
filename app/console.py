"""Pages: login, the ops console, and the customer chat."""
import hmac
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func, select

from app import agent, config, replies, report, writes
from app.demo_tms import DEMO, DEMO_KEY, client_for
from app.masking import mask_phone
from app.models import Conversation, Event, Message, Ndr, Session, TmsWrite, save_ndr, save_tenant
from app.tms_client import TmsError

router = APIRouter()
pages = Jinja2Templates(directory=Path(__file__).parent / "templates")  # escapes all text in .html files
IST = report.IST
COOKIE, LOGIN_SECONDS = "ops_login", 12 * 3600
STATES = ["collecting", "awaiting_confirm", "resolved", "handed_to_ops", "opted_out", "closed"]

pages.env.filters["ist"] = lambda t: t.astimezone(IST).strftime("%d %b %H:%M") if t else ""
NAMES = {"en": "English", "hi": "Hindi", "ta": "Tamil", "rto": "Return to seller", "COD_NOT_READY": "COD not ready",
         "reattempt": "Re-attempt", "tms_attempt": "TMS attempt", "tms_confirmed": "TMS confirmed", "tms_rejected": "TMS rejected",
         "tms_uncertain": "TMS uncertain", "TMS write uncertain": "TMS write uncertain", "TMS refused the write": "TMS refused the write"}


def nice(value):
    """Plain words for a code. Mixed-case text, such as the brand boAt, is already a name."""
    value = str(value or "")
    if value in NAMES:
        return NAMES[value]
    return value.replace("_", " ").capitalize() if value.islower() or value.isupper() else value


pages.env.filters["nice"] = nice


pages.env.globals["demo_on"] = config.demo_on


def our_key():
    return DEMO_KEY if config.demo_on() else config.TMS_API_KEY


def tms_client():
    return client_for(our_key())


def shown_sources(include_eval):
    """Demo chats are shown only in demo mode, and test-hook chats only when asked for."""
    return (["demo"] if config.demo_on() else ["console", "poller"]) + (["eval"] if include_eval else [])


# ---------- login ----------

def signer():
    if not config.SECRET_KEY:
        raise HTTPException(503, "SECRET_KEY is not set on the server")
    return URLSafeTimedSerializer(config.SECRET_KEY, salt="ops-login")


def logged_in(request):
    try:
        return signer().loads(request.cookies.get(COOKIE, ""), max_age=LOGIN_SECONDS) == config.CONSOLE_USER
    except BadSignature:
        return False


def require_login(request):
    if not logged_in(request):
        raise HTTPException(303, headers={"Location": "/login"})


@router.get("/")
def home():
    return RedirectResponse("/console", 303)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return pages.TemplateResponse(request, "login.html", {"error": ""})


@router.post("/login")
def login(request: Request, username: str = Form(""), password: str = Form("")):
    right_user = hmac.compare_digest(username.encode(), config.CONSOLE_USER.encode())
    right_password = hmac.compare_digest(password.encode(), config.CONSOLE_PASSWORD.encode())
    if not (config.CONSOLE_PASSWORD and right_user and right_password):
        return pages.TemplateResponse(request, "login.html", {"error": "Wrong user name or password."}, status_code=401)
    response = RedirectResponse("/console", 303)
    # samesite=lax also stops other websites from sending our forms for a logged-in person.
    response.set_cookie(COOKIE, signer().dumps(config.CONSOLE_USER), max_age=LOGIN_SECONDS, httponly=True,
                        samesite="lax", secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https")
    return response


@router.post("/logout")
def logout():
    response = RedirectResponse("/login", 303)
    response.delete_cookie(COOKIE)
    return response


# ---------- metrics ----------

def metrics(include_eval=False):
    """The cards on top of the list, for all days together."""
    sources = shown_sources(include_eval)
    with Session() as session:
        rows = session.scalars(select(Conversation).where(Conversation.source.in_(sources))).all()
        total = report.summarise(rows, report.messages_sent(session, sources))
    per_rescue, percent, minutes = total["cost_per_rescue"], total["rescued_percent"], total["minutes"]
    return {
        "Contacted": total["contacted"],
        "Resolved": total["resolved"],
        "Rescued": total["rescued"],
        "Rescued %": "-" if percent is None else f"{percent}%",
        "Median time to resolve": "-" if minutes is None else f"{minutes} min",
        "Cost per rescue (estimate)": "-" if per_rescue is None else f"₹{per_rescue:.2f}",
    }


# ---------- daily report ----------

def report_day(day):
    today = datetime.now(IST).date()
    try:
        return min(date.fromisoformat(day), today) if day else today
    except ValueError:
        return today


@router.get("/console/report", response_class=HTMLResponse)
def report_page(request: Request, day: str = ""):
    require_login(request)
    chosen = report_day(day)
    return pages.TemplateResponse(request, "report.html", {
        "r": report.daily_report(chosen, shown_sources(False)), "limit": report.COST_LIMIT_INR, "today": report_day(""),
        "before": chosen - timedelta(days=1), "after": chosen + timedelta(days=1)})


@router.get("/console/report.csv")
def report_csv(request: Request, day: str = ""):
    require_login(request)
    chosen = report_day(day)
    text = report.as_csv(report.daily_report(chosen, shown_sources(False)), pages.env.filters["nice"])
    # Someone may forward the file without the page, so the file name says when it is a demo.
    name = f"{'DEMO-' if config.demo_on() else ''}ndr-report-{chosen}.csv"
    return Response(text, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- list ----------

def list_data(state, reason, brand, language, search, include_eval):
    query = select(Conversation, Ndr).join(Ndr, Ndr.id == Conversation.ndr_pk) \
        .where(Conversation.source.in_(shown_sources(include_eval)))
    if state:
        query = query.where(Conversation.state == state)
    if reason:
        query = query.where(Ndr.reason_code == reason)
    if brand:
        query = query.where(Ndr.brand == brand)
    if language:
        query = query.where(Conversation.language == language)
    if search:
        query = query.where(Ndr.awb.icontains(search.strip(), autoescape=True))
    # "Needs a human" first, then the newest.
    query = query.order_by((Conversation.state == "handed_to_ops").desc(), Conversation.created_at.desc()).limit(200)
    with Session() as session:
        return session.execute(query).all()


@router.get("/console", response_class=HTMLResponse)
def console(request: Request, state: str = "", reason: str = "", brand: str = "", language: str = "", q: str = "",
            include_eval: bool = False, part: bool = False, error: str = ""):
    require_login(request)
    with Session() as session:
        brands = session.scalars(select(Ndr.brand).distinct().order_by(Ndr.brand)).all()
        waiting = session.scalar(select(func.count(Ndr.id)).where(~select(Conversation.id).where(Conversation.ndr_pk == Ndr.id).exists()))
    return pages.TemplateResponse(request, "list_part.html" if part else "list.html", {
        "rows": list_data(state, reason, brand, language, q, include_eval), "metrics": metrics(include_eval),
        "states": STATES, "reasons": list(replies.REASONS), "brands": brands, "waiting": waiting, "error": error[:200],
        "chosen": {"state": state, "reason": reason, "brand": brand, "language": language, "q": q, "include_eval": include_eval},
    })


@router.post("/console/test-ndr")
def create_test_ndr(request: Request, reason: str = Form(...), language: str = Form("en"), lose_answer: bool = Form(False)):
    """Make a fresh NDR in the sandbox and start the conversation."""
    require_login(request)
    if reason not in replies.REASONS or language not in ("en", "hi", "ta"):
        raise HTTPException(422, "Unknown reason or language")
    client = tms_client()
    deadline = client.clock.now().timestamp() + 30
    for attempt in range(4):
        reply = client.send_once("POST", "/v1/sandbox/ndr", deadline,
                                 body={"reason_code": reason, "language": language, "customer_name": "Test Customer"})
        if reply.status is None or reply.status >= 500:
            client.clock.sleep(0.5 * (attempt + 1))
            continue
        break
    raw = full_ndr(reply.body, client) if reply.status in (200, 201) else None
    if raw is None:
        problem = "TMS_API_KEY is not set or not accepted" if reply.status == 401 or not our_key() else "The TMS sandbox is not answering"
        return RedirectResponse(f"/console?error={problem.replace(' ', '+')}", 303)
    if config.demo_on() and lose_answer:
        DEMO.lose_answer.add(raw["awb"])
    source = "demo" if config.demo_on() else "console"
    conversation, _ = agent.start_conversation(save_ndr(save_tenant(our_key()).id, raw), source)
    return RedirectResponse(f"/console/c/{conversation.id}", 303)


def full_ndr(body, client):
    """The complete NDR record from any answer that has one, or only an AWB, inside it."""
    options = [body] + [value for value in body.values() if isinstance(value, dict)]
    for option in options:
        if all(field in option for field in ("ndr_id", "awb", "brand", "reason_code", "customer", "address")):
            return option
    awb = next((option["awb"] for option in options if isinstance(option.get("awb"), str)), None)
    try:
        return client.find_ndr(awb) if awb else None
    except TmsError:
        return None


# ---------- one conversation ----------

@router.get("/console/c/{conversation_id}", response_class=HTMLResponse)
def conversation_page(request: Request, conversation_id: str, part: bool = False, note: str = ""):
    require_login(request)
    with Session() as session:
        conversation = session.get(Conversation, conversation_id)
        if conversation is None:
            raise HTTPException(404, "Unknown conversation")
        ndr = session.get_one(Ndr, conversation.ndr_pk)
        context = {
            "c": conversation, "ndr": ndr, "note": note[:200],
            "phone": mask_phone(ndr.raw["customer"].get("phone")), "item": replies.item_text(ndr),
            "messages": session.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)).all(),
            "events": session.scalars(select(Event).where(Event.ndr_pk == ndr.id).order_by(Event.id)).all(),
            "writes": session.scalars(select(TmsWrite).where(TmsWrite.ndr_pk == ndr.id).order_by(TmsWrite.id)).all(),
            "details": {k: conversation.data[k] for k in ("date", "slot", "line1", "landmark", "pincode", "ops_reason") if conversation.data.get(k)},
            "days": agent.allowed_days(datetime.now(IST)), "show_json": lambda value: json.dumps(value, ensure_ascii=False),
        }
    return pages.TemplateResponse(request, "conversation_part.html" if part else "conversation.html", context)


def back_to(conversation_id, note=""):
    return RedirectResponse(f"/console/c/{conversation_id}" + (f"?note={note.replace(' ', '+')}" if note else ""), 303)


@router.post("/console/c/{conversation_id}/takeover")
def takeover(request: Request, conversation_id: str):
    require_login(request)
    return back_to(conversation_id, agent.set_takeover(conversation_id, True))


@router.post("/console/c/{conversation_id}/release")
def release(request: Request, conversation_id: str):
    require_login(request)
    return back_to(conversation_id, agent.set_takeover(conversation_id, False))


@router.post("/console/c/{conversation_id}/send")
def send_as_ops(request: Request, conversation_id: str, text: str = Form("")):
    require_login(request)
    return back_to(conversation_id, agent.send_as_ops(conversation_id, text))


@router.post("/console/c/{conversation_id}/finish")
def finish_by_hand(request: Request, conversation_id: str, action: str = Form(...), day: str = Form(""), slot: str = Form(""),
                   line1: str = Form(""), landmark: str = Form(""), pincode: str = Form("")):
    require_login(request)
    fields = {"date": day, "slot": slot, "line1": line1.strip(), "landmark": landmark.strip(), "pincode": pincode.strip()}
    with Session() as session:
        tenant_id = session.get_one(Conversation, conversation_id).tenant_id
    return back_to(conversation_id, agent.finish_as_ops(conversation_id, action, fields, writes.client_for_tenant(tenant_id)))


# ---------- customer chat, opened by its secret link ----------

def find_chat(token):
    with Session() as session:
        conversation = session.scalar(select(Conversation).where(Conversation.chat_token == token))
        if conversation is None:
            raise HTTPException(404, "This chat link is not valid")
        ndr = session.get_one(Ndr, conversation.ndr_pk)
        messages = session.scalars(select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)).all()
        return conversation, ndr, messages


@router.get("/chat/{token}", response_class=HTMLResponse)
def chat_page(request: Request, token: str, part: bool = False):
    conversation, ndr, messages = find_chat(token)
    return pages.TemplateResponse(request, "chat_part.html" if part else "chat.html",
                                  {"messages": messages, "demo": conversation.source == "demo", "brand": ndr.brand, "token": token, "language": conversation.language})


@router.post("/chat/{token}")
def chat_send(token: str, text: str = Form("")):
    conversation, _, _ = find_chat(token)
    if text.strip():
        agent.handle_message(conversation.id, text, writes.client_for_tenant(conversation.tenant_id))
    return RedirectResponse(f"/chat/{token}", 303)
