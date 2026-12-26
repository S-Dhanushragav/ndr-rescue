"""The numbers: metric cards on the console, and the daily report for Ritu."""
import csv
import io
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.models import Conversation, Event, Message, Ndr, Session

IST = ZoneInfo("Asia/Kolkata")
MESSAGE_COST_INR = 0.115
TOKEN_COST_INR = 0.00005  # rough: about 50 rupees per million tokens
COST_LIMIT_INR = 10       # above this Ritu "needs a story for finance"
RETURN_COST_INR = (150, 200)  # two-way freight for one return, from the client brief
RESCUED = ("reattempt", "address", "prepaid")  # a return is resolved, but not rescued


def summarise(conversations, sent):
    """The metric definitions from CLAUDE.md. sent: conversation id -> messages we sent."""
    contacted = [c for c in conversations if sent.get(c.id)]
    resolved = [c for c in contacted if c.outcome]
    rescued = [c for c in resolved if c.outcome in RESCUED]
    minutes = [(c.resolved_at - c.created_at).total_seconds() / 60 for c in resolved if c.resolved_at]
    cost = sum(sent.get(c.id, 0) * MESSAGE_COST_INR + c.llm_tokens * TOKEN_COST_INR for c in conversations)
    return {
        "contacted": len(contacted), "resolved": len(resolved), "rescued": len(rescued),
        "returned": sum(c.outcome == "rto" for c in resolved),
        "waiting": sum(c.state == "handed_to_ops" for c in contacted),
        "rescued_percent": round(100 * len(rescued) / len(contacted)) if contacted else None,
        "minutes": round(median(minutes)) if minutes else None,
        "cost": cost, "cost_per_rescue": cost / len(rescued) if rescued else None,
    }


def messages_sent(session, sources):
    return dict(session.execute(
        select(Message.conversation_id, func.count(Message.id))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Message.sender != "customer", Conversation.source.in_(sources))
        .group_by(Message.conversation_id)).all())


def day_start(day):
    return datetime.combine(day, time(), IST)


def daily_report(day, sources):
    """Conversations that STARTED on this day in India, with their result so far."""
    week_start = day - timedelta(days=6)
    with Session() as session:
        rows = session.execute(
            select(Conversation, Ndr).join(Ndr, Ndr.id == Conversation.ndr_pk).where(
                Conversation.source.in_(sources), Conversation.created_at >= day_start(week_start),
                Conversation.created_at < day_start(day + timedelta(days=1)))).all()
        sent = messages_sent(session, sources)
        today = [(c, ndr) for c, ndr in rows if c.created_at.astimezone(IST).date() == day]
        handed = session.execute(select(Event.conversation_id, Event.detail).where(
            Event.kind == "handed_to_ops", Event.conversation_id.in_([c.id for c, _ in today]))).all()

    by_brand, by_reason, by_day = defaultdict(list), defaultdict(list), defaultdict(list)
    for conversation, ndr in today:
        by_brand[ndr.brand].append(conversation)
        by_reason[ndr.reason_code].append(conversation)
    for conversation, _ in rows:
        by_day[conversation.created_at.astimezone(IST).date()].append(conversation)

    # One chat counts once for each reason, even if it was handed over twice.
    handovers = Counter(reason for _, reason in {(chat, detail.get("reason", "unknown")) for chat, detail in handed})
    total = summarise([c for c, _ in today], sent)
    return {
        "day": day, "total": total, "saving": [total["rescued"] * cost for cost in RETURN_COST_INR],
        "over_limit": total["cost_per_rescue"] is not None and total["cost_per_rescue"] > COST_LIMIT_INR,
        "brands": table(by_brand, sent), "reasons": table(by_reason, sent), "handovers": handovers.most_common(),
        "week": [(week_start + timedelta(days=n), summarise(by_day[week_start + timedelta(days=n)], sent)) for n in range(6, -1, -1)],
    }


def table(groups, sent):
    """Largest group first."""
    rows = [(name, summarise(conversations, sent)) for name, conversations in groups.items()]
    return sorted(rows, key=lambda row: (-row[1]["contacted"], row[0]))


def as_csv(report, names):
    """names: turns a code such as COD_NOT_READY into plain words."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Day", "Group", "Name", "Contacted", "Resolved", "Rescued", "Returned", "Needs a human now", "Cost INR", "Cost per rescue INR"])
    groups = [("All", [("All", report["total"])]), ("Brand", report["brands"]), ("Reason", report["reasons"])]
    for group, rows in groups:
        for name, s in rows:
            per_rescue = "" if s["cost_per_rescue"] is None else f"{s['cost_per_rescue']:.2f}"
            writer.writerow([report["day"], group, plain_cell(names(name)), s["contacted"], s["resolved"], s["rescued"],
                             s["returned"], s["waiting"], f"{s['cost']:.2f}", per_rescue])
    return "\ufeff" + output.getvalue()  # the first character tells Excel that this is UTF-8


def plain_cell(text):
    """Excel runs a cell that starts with one of these as a formula."""
    return "'" + text if text[:1] in "=+-@" and text else text
