from collections import Counter,defaultdict
from datetime import timedelta

from . import mail
from .directory import directory
from .drafting import INTENTS, fingerprint, fit, local_hours, signature
from .records import STAGES, CLOSED, blocked
from .workflow import daily_usage, utc, validate


def summary(st):
    leads = st.leads()
    cfg = st.settings()
    drafts = st.all("SELECT id,lead_id,status,kind,sent_at FROM drafts")
    replies = st.all("SELECT id,lead_id,intent,handled FROM replies")
    activity = st.all("SELECT * FROM events ORDER BY id DESC LIMIT 25")
    stages = Counter(row["stage"] for row in leads)
    states = Counter(d["status"] for d in drafts)
    replied = {r["lead_id"] for r in replies}
    received = {r["lead_id"] for r in replies if r["intent"] not in {"auto","bounce"}}
    sent = {d["lead_id"] for d in drafts if d["status"]=="sent"}
    pending = {d["lead_id"] for d in drafts if d["status"] not in {"sent","rejected"}}
    followed = {d["lead_id"] for d in drafts if d["status"]=="sent" and d["kind"]=="followup"}
    cutoff = (utc()-timedelta(days=cfg["follow_days"])).isoformat()
    eligible = {d["lead_id"] for d in drafts if d["kind"]=="initial" and d["sent_at"] and d["sent_at"] <= cutoff}
    due = eligible - replied - pending - followed
    blocks = st.blocks()
    followers,reminders = [],[]
    groups = defaultdict(Counter)
    for row in leads:
        lid = row["id"]
        group = groups[row["campaign"] or "Án herferðar"]
        group["total"]+=1
        group["sent"]+=int(lid in sent)
        group["replied"]+=int(lid in received & sent)
        group["pending"]+=int(lid in pending)
        group["meeting"]+=int(row["stage"]=="meeting")
        group["won"]+=int(row["stage"]=="won")
        group["value"]+=row["value"] if row["stage"]=="won" else 0
        if row["stage"] in CLOSED or blocked(row,blocks):
            continue
        if lid in due:
            followers.append(lid)
        if row.get("due") and row["due"] <= utc().date().isoformat():
            reminders.append(lid)
    return dict(leads=len(leads),stages=dict(stages),drafts=states["draft"],approved=states["approved"],
                unresolved=states["unknown"]+states["sending"], sent=states["sent"],sent_to=len(sent),
                replies=len(replies),responded=len(sent & received),unread=sum(not r["handled"] for r in replies),
                meetings=stages["meeting"],blocked=len(blocks),pending=len(pending),due=followers,reminders=reminders,
                used=daily_usage(st),daily=cfg["daily"],paused=cfg["paused"],window=local_hours(utc()),
                campaigns=dict(groups),recent=activity)


def dashboard(st):
    cfg = st.settings()
    return dict(stats=summary(st),settings=cfg,signature=signature(cfg),stages=STAGES,
                mailbox=mail.status(st.folder),intents=INTENTS)


def outbox(st):
    cfg = st.settings()
    out = []
    for draft in st.all("SELECT * FROM drafts WHERE status!='rejected' ORDER BY id DESC"):
        row = st.lead(draft["lead_id"])
        active = draft["status"] in {"draft","approved"}
        out.append({**draft,"name":row["name"],"campaign":row["campaign"],"to":draft["recipient"] if not active else row["email"],
                    "issues":validate(st,draft,row,cfg) if active else [],
                    "fingerprint":fingerprint(draft,row,cfg),"stage":row["stage"],"site":row["site"]})
    return out


def companies(st):
    cfg = st.settings()
    active = {d["lead_id"]:d["id"] for d in st.all(
        "SELECT id,lead_id FROM drafts WHERE status IN ('draft','approved','unknown','sending')")}
    return [{**row,"reasons":fit(row,cfg),"active":active.get(row["id"])} for row in st.leads()]


def detail(st,lid):
    row = st.lead(lid)
    cfg = st.settings()
    return {**row,"reasons":fit(row,cfg),"active":st.active(row["id"]),
            "drafts":st.all("SELECT * FROM drafts WHERE lead_id=? AND status='sent' ORDER BY id DESC",lid),
            "replies":st.all("SELECT * FROM replies WHERE lead_id=? ORDER BY id DESC",lid),
            "events":st.all("SELECT * FROM events WHERE lead_id=? ORDER BY id DESC LIMIT 30",lid)}


def inbox(st):
    names = {row["id"]: row["name"] for row in st.leads()}
    return [{**r,"name":names[r["lead_id"]],"label":INTENTS[r["intent"]]}
            for r in st.all("SELECT * FROM replies ORDER BY handled ASC,id DESC")]

