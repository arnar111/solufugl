"""Single state machine shared by dashboard, CLI and MCP."""
import imaplib
import json
import re
import smtplib
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from . import mail
from .directory import META, directory
from .drafting import (INTENTS, classify, copy_fields, fingerprint, fit, local_hours, problems,
                       signature, strip_quotes, suggest)
from .locale_is import Problem, clean, email, host_of, number, words
from .records import (CLOSED, STAGES, block_key, blocked, evidence, parse_csv, record,
                      settings, spreadsheet, terms)
from .research import check_mx, now, profile
from .store import version

OPEN = {"draft","approved"}
IMMUTABLE = {"sending","unknown"}


def require_owner(store):
    if store.actor != "owner":
        raise Problem("Aðeins eigandi má framkvæma þetta í stjórnborðinu.")


def utc():
    return datetime.now(timezone.utc)


def load_catalogue(ids,campaign=""):
    if not isinstance(ids,list) or not 1 <= len(ids) <= 100:
        raise Problem("Veldu á milli einnar og hundrað færslna.")
    campaign = clean(campaign,75)
    rows = []
    for rid in ids:
        raw = directory().get(clean(rid,100))
        row = record({**raw,"campaign":campaign})
        row.update({k:raw[k] for k in ("ref","source_label","dataset","gers","x","y","municipality")})
        rows.append(row)
    return rows


def save_manual(st,data):
    require_owner(st)
    row = record(data)
    row["source_label"] = "Eigin skráning"
    return st.save([row])


def import_list(st,args):
    require_owner(st)
    preview = args.get("commit") is not True
    rows,errors = parse_csv(args.get("text"),args.get("campaign"))
    for r in rows:
        r["source_label"] = "Eigin CSV-skrá"
    if errors and not preview:
        raise Problem("Leiðréttu villur í skránni fyrir innflutning.")
    stats = st.save(rows,preview)
    return dict(**stats, preview=preview, sample=rows[:5], errors=errors[:20], invalid=len(errors))


def save_settings(st,args):
    require_owner(st)
    with st.write():
        old = st.settings()
        s = settings(args,old)
        if any(s[k] != old[k] for k in s if k not in {"daily","paused","agent","follow_days"}):
            st.invalidate()
        st.put_settings(s)
        st.event("Uppfærði stillingar")
        return s


def train(url):
    data = profile(url)
    return {k:data[k] for k in ("title","description","signals","pages","warnings")}


def enrich(st,lid,only_mx=False):
    """No database write locks while waiting for a remote site or DNS."""
    row = st.lead(lid)
    config = st.settings()
    if row["stage"]=="blocked" or blocked(row,st.blocks()):
        raise Problem("Viðtakandi er á bannlista.")
    if only_mx:
        addr = email(row["email"],required=True)
        data = None
    else:
        if not row.get("site"):
            raise Problem("Vefslóð vantar. Skráðu vef fyrirtækisins fyrst.")
        data = profile(row["site"],terms(config))
        addr = row.get("email") or next((v["email"] for v in data["contacts"]),"")
    mx = check_mx(addr) if addr else None
    with st.write():
        current = st.lead(lid)
        version(current,row["rev"])
        if current["stage"]=="blocked" or blocked(current,st.blocks()):
            raise Problem("Viðtakandi er á bannlista.")
        if data:
            current["research"] = data
            if current["stage"]=="new":
                current["stage"]="research"
        if mx:
            current["email"] = addr
            current["mx"] = mx
        if blocked(current,st.blocks()):
            current["stage"] = "blocked"
            st.deactivate(lid)
        st.event("Kannaði póstþjón" if only_mx else "Las fyrirtækjavef",lid)
        return st.update(current)


def lock_delivery(st,lid):
    if any(d["status"] in IMMUTABLE for d in st.active(lid)):
        raise Problem("Óvíst er um sendingu eða hún stendur yfir. Athugaðu úthólfið fyrst.")


def edit(st,args):
    require_owner(st)
    with st.write():
        row = st.lead(args.get("id"))
        version(row,args.get("rev"))
        lid = row["id"]
        lock_delivery(st,lid)
        if row["stage"] == "blocked":
            raise Problem("Fyrirtækið er afskráð.")
        new = record(args,row)
        if args.get("stage"):
            stage = args["stage"]
            if stage not in STAGES or stage=="blocked":
                raise Problem("Veldu gilt sölustig. Notaðu afskráningu til að loka á erindi.")
            new["stage"] = stage
        if row.get("email") != new["email"] and st.count(
                "SELECT count(*) FROM drafts WHERE lead_id=? AND status='sent'",lid):
            raise Problem("Ekki má færa send erindi á annað netfang.")
        if blocked(new,st.blocks()):
            raise Problem("Viðtakandi er á bannlista.")
        if new["stage"] in CLOSED:
            st.deactivate(lid)
        elif any(new[k]!=row[k] for k in ("name","kt","site","email")):
            st.invalidate(lid)
        st.event("Breytti fyrirtæki",lid,STAGES[new["stage"]])
        return st.update(new)


def confirm_contact(st,args):
    require_owner(st)
    with st.write():
        row = st.lead(args.get("id"))
        version(row,args.get("rev"))
        lid = row["id"]
        lock_delivery(st,lid)
        if blocked(row,st.blocks()) or row["stage"]=="blocked":
            raise Problem("Viðtakandi er á bannlista.")
        if args.get("basis") == "revoke":
            row.pop("proof",None)
            st.event("Afturkallaði staðfestingu",lid)
        else:
            row["proof"] = evidence(row,args)
            st.event("Staðfesti netfang og grundvöll",lid,row["proof"]["basis"])
        st.invalidate(lid)
        return st.update(row)


def delete(st,args):
    require_owner(st)
    with st.write():
        row = st.lead(args.get("id"))
        version(row,args.get("rev"))
        lock_delivery(st,row["id"])
        if args.get("confirm") is not True:
            raise Problem("Staðfestu eyðingu færslunnar.")
        st.db.execute("DELETE FROM events WHERE lead_id=?",(row["id"],))
        st.db.execute("DELETE FROM leads WHERE id=?",(row["id"],))
        st.event("Eyddi fyrirtæki og samskiptum")
        return {"deleted":True}


def suppress(st,value,reason="Handvirk afskráning"):
    key = block_key(value)
    with st.write():
        st.db.execute("INSERT OR IGNORE INTO blocks VALUES (?,?,?)",(key,now(),reason))
        count=0
        for row in st.leads():
            if blocked(row,{key}):
                st.deactivate(row["id"])
                st.update(row,stage="blocked")
                count+=1
        st.event("Bætti á bannlista",None,reason)
    return {"blocked":count}


def export_list(st,mode="research",campaign=""):
    require_owner(st)
    blocks = st.blocks()
    if mode not in ("research","contacts"):
        raise Problem("Óþekkt snið.")
    cols = {"name":"Fyrirtæki","kt":"Kennitala","cat":"Atvinnugrein","isat":"ÍSAT","town":"Staður",
            "zip":"Póstnúmer","region":"Landshluti","site":"Vefur","campaign":"Herferð",
            "status":"Staða","source":"Heimild","ref":"Auðkenni","license":"Gagnaleyfi"}
    if mode=="contacts":
        cols.update(email="Netfang",basis="Skráð heimild",proof_url="Vefheimild")
    rows = []
    config = st.settings()
    for row in st.leads():
        if row["stage"] in CLOSED or blocked(row,blocks) or (campaign and campaign != row["campaign"]):
            continue
        if mode=="contacts":
            dummy = {"status":"draft","subject":"Yfirferð","body":"Yfirferð"}
            if problems(dummy,row,config,False):
                continue
            row.update(basis=row["proof"]["basis"],proof_url=row["proof"]["url"])
        rows.append({**row,"status":STAGES[row["stage"]],"license":META["licence"] if row.get("ref") else ""})
    return {"text":spreadsheet(rows,cols),"count":len(rows)}


def context_for(st,row,kind):
    lid = row["id"]
    sent = st.all("SELECT * FROM drafts WHERE lead_id=? AND status='sent' ORDER BY id DESC",lid)
    replies = st.all("SELECT * FROM replies WHERE lead_id=? ORDER BY id DESC",lid)
    if row["stage"] in CLOSED or blocked(row,st.blocks()):
        raise Problem("Erindi stöðvað. Athugaðu sölustig og bannlista.")
    if kind=="initial":
        if sent or replies or row["stage"] in {"contacted","replied"}:
            raise Problem("Samskipti eru hafin. Veldu svar eða eftirfylgni.")
        return None
    if kind=="followup":
        if replies or len(sent)!=1 or sent[0]["kind"]!="initial":
            raise Problem("Ein eftirfylgni er möguleg eftir fyrstu sendingu án svars.")
        due = datetime.fromisoformat(sent[0]["sent_at"]) + timedelta(days=st.settings()["follow_days"])
        if due > utc():
            raise Problem(f"Fylgja má eftir frá {due:%d.%m.%Y kl. %H:%M}.")
        return sent[0]
    if kind=="response":
        if not replies or replies[0]["handled"] or replies[0]["intent"] not in {"interested","question","meeting","review"}:
            raise Problem("Ekkert óafgreitt svar sem þarfnast draga.")
        return replies[0]
    raise Problem("Óþekkt tegund draga.")


def new_draft(st,args):
    with st.write():
        row = st.lead(args.get("id"))
        lid = row["id"]
        if st.active(lid):
            raise Problem("Það bíða þegar drög eða sending fyrir þetta fyrirtæki.")
        config = st.settings()
        kind = args.get("kind","initial")
        ctx = context_for(st,row,kind)
        if args.get("body") or args.get("subject"):
            choice = args
        else:
            choice = suggest(row,config,kind,ctx)
        subject,body = copy_fields(choice.get("subject"),choice.get("body"))
        why = clean(choice.get("why") or "Handskrifuð drög",800)
        stamp = now()
        author = st.actor
        if st.actor=="owner" and args.get("author") in {"Dots","Muse","Grok Bot","Aðstoðarmaður"}:
            author = args["author"]
        if choice is not args:
            author = "Sölufugl"
        did = st.db.execute("""INSERT INTO drafts(lead_id,kind,subject,body,why,author,reply_to,created,updated)
                            VALUES (?,?,?,?,?,?,?,?,?)""",
                            (lid,kind,subject,body,why,author,ctx["id"] if kind=="response" else None,stamp,stamp)).lastrowid
        if kind=="initial":
            st.update(row,stage="draft")
        st.event("Útbjó drög",lid,kind)
        return st.draft(did)


def validate(st,draft,row,config):
    reasons = problems(draft,row,config,blocked(row,st.blocks()))
    if draft["status"] in OPEN:
        try:
            ctx = context_for(st,row,draft["kind"])
            if draft["kind"] == "response" and ctx["id"] != draft["reply_to"]:
                reasons.append("Nýrra svar hefur borist.")
        except Problem as e:
            reasons.append(str(e))
    return reasons


def decide(st,args):
    require_owner(st)
    with st.write():
        d = st.draft(args.get("id"))
        version(d,args.get("rev"))
        row = st.lead(d["lead_id"])
        config = st.settings()
        action = args.get("decision")
        if d["status"] not in OPEN:
            raise Problem("Drögin eru ekki lengur til yfirferðar.")
        if action=="approve":
            reasons = validate(st,d,row,config)
            if reasons:
                raise Problem(" ".join(reasons))
            if args.get("fingerprint") != fingerprint(d,row,config):
                raise Problem("Forsendur breyttust. Skoðaðu póstinn aftur.")
            st.db.execute("""UPDATE drafts SET status='approved',approval=?,approved_at=?,rev=rev+1,updated=? WHERE id=?""",
                          (fingerprint(d,row,config),now(),now(),d["id"]))
            st.event("Samþykkti drög",row["id"])
        elif action in {"edit","reject"}:
            subject,body = copy_fields(args.get("subject",d["subject"]),args.get("body",d["body"]))
            rejected = action=="reject"
            st.db.execute("""UPDATE drafts SET status=?,subject=?,body=?,approval=NULL,approved_at=NULL,rev=rev+1,
                             updated=? WHERE id=?""",("rejected" if rejected else "draft",subject,body,now(),d["id"]))
            if rejected and row["stage"]=="draft":
                st.update(row,stage="research")
            st.event("Hafnaði drögum" if rejected else "Vistaði drög",row["id"])
        else:
            raise Problem("Óþekkt ákvörðun.")
        return st.draft(d["id"])


def add_reply(st,lid,data,mailbox=False):
    require_owner(st)
    with st.write():
        row = st.lead(lid)
        mid = data.get("message_id") if mailbox else None
        if mid and st.count("SELECT count(*) FROM replies WHERE message_id=?",mid):
            return {"duplicate":True}
        subject = clean(data.get("subject"),200)
        body = clean(data.get("body"),9000,True)
        bounced = mailbox and data.get("bounce")
        if not body and not bounced:
            raise Problem("Texta svars vantar.")
        intent = classify(subject+"\n"+body,auto=mailbox and data.get("auto"),bounce=bounced)
        if data.get("intent")=="unsubscribe":
            intent="unsubscribe"
        st.db.execute("UPDATE replies SET handled=1 WHERE lead_id=?",(lid,))
        rid = st.db.execute("""INSERT INTO replies(lead_id,subject,body,intent,message_id,received,handled)
                             VALUES (?,?,?,?,?,?,?)""",
                       (lid,subject,body,intent,mid,now(),intent in {"unsubscribe","bounce","no","auto"})).lastrowid
        st.deactivate(lid)
        if intent in {"unsubscribe","bounce"}:
            if row["email"]:
                suppress(st,row["email"],INTENTS[intent])
            else:
                st.update(row,stage="blocked")
        elif row["stage"] not in CLOSED:
            st.update(row,stage="lost" if intent=="no" else "replied")
        st.event("Skráði svar",lid,INTENTS[intent])
        return {"id":rid,"intent":intent,"label":INTENTS[intent]}


def mark_reply(st,rid):
    require_owner(st)
    with st.write():
        r = st.one("SELECT * FROM replies WHERE id=?",number(rid,1,999999999))
        lock_delivery(st,r["lead_id"])
        if st.active(r["lead_id"]) and st.active(r["lead_id"])[0]["reply_to"]==r["id"]:
            raise Problem("Afgreiddu fyrst drögin að svari.")
        st.db.execute("UPDATE replies SET handled=1 WHERE id=?",(r["id"],))
        st.event("Afgreiddi svar",r["lead_id"])
        return {"handled":True}


def sync_imap(st):
    require_owner(st)
    sent = st.all("SELECT * FROM drafts WHERE status='sent' ORDER BY id")
    try:
        matches,skipped = mail.fetch_known(st.folder,sent)
    except (imaplib.IMAP4.error,OSError,UnicodeError):
        raise Problem("Ekki tókst að sækja póst. Athugaðu IMAP-stillingar og tengingu.") from None
    added=0
    for lid,item in matches:
        if not add_reply(st,lid,item,mailbox=True).get("duplicate"):
            added+=1
    st.event("Kannaði pósthólf",None,str(added))
    return {"new":added,"skipped":skipped}


def daily_usage(st):
    return st.count("SELECT count(*) FROM attempts WHERE at>=? AND state<>'failed'",utc().date().isoformat())


def assemble(st,args):
    d = st.draft(args.get("id"))
    version(d,args.get("rev"))
    row = st.lead(d["lead_id"])
    config = st.settings()
    if d["status"]!="approved":
        raise Problem("Samþykkja þarf nákvæmlega þessi drög fyrst.")
    reasons = validate(st,d,row,config)
    if config["paused"]:
        reasons.append("Sendingar eru í bið í Stillingum.")
    if daily_usage(st)>=config["daily"]:
        reasons.append("Dagshámarki er náð.")
    if d["kind"]!="response" and not local_hours(utc()):
        reasons.append("Sölupóstur er afgreiddur á virkum dögum kl. 9–16 að íslenskum tíma.")
    if d["kind"]=="followup" and args.get("checked_inbox") is not True:
        reasons.append("Athugaðu fyrst hvort viðtakandi hafi svarað.")
    if reasons:
        raise Problem(" ".join(reasons))
    previous = None
    if d["kind"]=="response":
        previous = st.one("SELECT message_id FROM replies WHERE id=?",d["reply_to"])["message_id"]
    elif d["kind"]=="followup":
        previous = st.one("SELECT message_id FROM drafts WHERE lead_id=? AND status='sent'",d["lead_id"])["message_id"]
    return d,row,config,previous


def deliver(st,args,transport=None):
    """Reserve one send before network I/O. No retries on an uncertain result."""
    require_owner(st)
    via = args.get("via")
    if via not in {"smtp","eml","manual"} or args.get("confirm") is not True:
        raise Problem("Staðfestingu aðgerðar vantar.")
    if via=="smtp" and transport is None and not mail.status(st.folder)["smtp"]:
        raise Problem("SMTP-pósthólf er ekki tengt.")
    with st.write():
        d,row,cfg,previous = assemble(st,args)
        if args.get("recipient") != row["email"] or args.get("fingerprint") != d["approval"]:
            raise Problem("Viðtakandi eða efni hefur breyst. Lestu drögin aftur.")
        content = d["body"] + "\n\n" + signature(cfg)
        message = mail.build_message(d,cfg,row["email"],content,previous,unsent=via=="eml")
        if via=="eml":
            st.event("Sótti póstskrá til handvirkrar sendingar",row["id"])
            return {"eml":message.as_bytes().decode("ascii"),"sent":False}
        attempt = st.db.execute("INSERT INTO attempts(at,draft_id,state,via) VALUES (?,?,?,?)",
                                 (now(),d["id"],"sending",via)).lastrowid
        st.db.execute("""UPDATE drafts SET status='sending',updated=?,recipient=?,rendered=?,message_id=?,via=?,
                         rev=rev+1 WHERE id=?""",
                      (now(),row["email"],content,str(message["Message-ID"]) if via=="smtp" else None,via,d["id"]))
        st.event("Hóf afgreiðslu",row["id"],via)
    outcome,reason = "sent",""
    if via=="smtp":
        try:
            (transport or mail.send)(st.folder,message)
        except (Problem,smtplib.SMTPAuthenticationError,smtplib.SMTPSenderRefused,
                smtplib.SMTPRecipientsRefused,smtplib.SMTPNotSupportedError,
                smtplib.SMTPConnectError,smtplib.SMTPDataError,ConnectionRefusedError):
            outcome,reason="failed","Póstþjónn tók ekki við bréfinu. Athugaðu póststillingar og viðtakanda."
        except Exception:
            outcome,reason="unknown","Ekki tókst að staðfesta sendingu. Athugaðu sendan póst áður en þú heldur áfram."
    with st.write():
        st.db.execute("UPDATE attempts SET state=? WHERE id=?",(outcome,attempt))
        st.db.execute("UPDATE drafts SET status=?,sent_at=?,updated=?,rev=rev+1 WHERE id=?",
                      ("draft" if outcome=="failed" else outcome,now() if outcome=="sent" else None,now(),d["id"]))
        if outcome=="sent":
            finish_send(st,d)
        else:
            st.event("Óstaðfest sending" if outcome=="unknown" else "Sending mistókst",row["id"])
    if reason:
        raise Problem(reason)
    return {"sent":True,"via":via}


def finish_send(st,d):
    fresh = st.lead(d["lead_id"])
    if fresh["stage"] not in CLOSED | {"replied"}:
        st.update(fresh,stage="contacted")
    if d["reply_to"]:
        st.db.execute("UPDATE replies SET handled=1 WHERE id=?",(d["reply_to"],))
    st.event("Skráði sendingu",d["lead_id"])


def reconcile(st,args):
    require_owner(st)
    with st.write():
        d=st.draft(args.get("id"))
        version(d,args.get("rev"))
        if d["status"] not in IMMUTABLE or args.get("confirm") is not True:
            raise Problem("Þessi sending bíður ekki handvirkrar úrlausnar.")
        if d["status"]=="sending" and utc()-datetime.fromisoformat(d["updated"]) < timedelta(minutes=10):
            raise Problem("Bíddu í tíu mínútur eftir að sending hófst.")
        if type(args.get("sent")) is not bool:
            raise Problem("Staðfestu hvort bréfið fór út.")
        sent=args["sent"]
        st.db.execute("UPDATE attempts SET state=? WHERE draft_id=? AND state IN ('sending','unknown')",
                      ("sent" if sent else "failed",d["id"]))
        st.db.execute("UPDATE drafts SET status=?,sent_at=?,updated=?,rev=rev+1 WHERE id=?",
                      ("sent" if sent else "rejected",d["updated"] if sent else None,now(),d["id"]))
        if sent:
            finish_send(st,d)
        st.event("Leysti óvissu um sendingu",d["lead_id"],"Sent" if sent else "Ósent")
        return {"sent":sent}


