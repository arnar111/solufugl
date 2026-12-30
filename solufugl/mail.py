"""Optional mailbox adapter. Only the local owner's UI can call delivery functions."""
from email import policy
import imaplib
import os
import re
import smtplib
import ssl
import tomllib
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formataddr, formatdate, make_msgid, parseaddr
from html.parser import HTMLParser

from .drafting import strip_quotes
from .locale_is import Problem, domain, email, number

MAX_MAIL = 2_300_000
MID = re.compile(r"<[^\s<>]{1,250}@[^\s<>]{1,250}>")


def config(folder):
    path = folder / "postur.toml"
    if not path.is_file():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError,ValueError):
        raise Problem("Ekki tókst að lesa postur.toml. Athugaðu snið skráarinnar.") from None


def connection(spec, kind):
    section = spec.get(kind,{})
    if not isinstance(section,dict):
        raise Problem("Athugaðu póststillingar.")
    host = domain(section.get("host",""))
    port = number(section.get("port",465 if kind=="smtp" else 993),1,65535)
    user = str(section.get("username") or "")
    password = os.environ.get(f"SOLUFUGL_{kind.upper()}_PASSWORD") or section.get("password","")
    token = os.environ.get(f"SOLUFUGL_{kind.upper()}_TOKEN")
    if not host or not user or not (password or token):
        raise Problem(f"Fylltu út {kind.upper()}-stillingar í gogn/postur.toml og auðkenni.")
    return host,port,user,password,token


def status(folder):
    try:
        cfg = config(folder)
    except Problem:
        return {"smtp":False,"imap":False,"error":"postur.toml er ekki á réttu sniði."}
    result = {}
    for kind in ("smtp","imap"):
        try:
            connection(cfg,kind)
            result[kind] = True
        except Problem:
            result[kind] = False
    return result


def build_message(draft,sender,recipient,content,previous="",unsent=False):
    addr = email(sender["from_email"],True)
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = formataddr((sender["sender"],addr))
    message["To"] = email(recipient,True)
    message["Subject"] = draft["subject"]
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain=addr.split("@")[-1])
    if previous and MID.fullmatch(previous):
        message["In-Reply-To"] = previous
        message["References"] = previous
    if unsent:
        message["X-Unsent"] = "1"
    message.set_content(content,charset="utf-8",cte="quoted-printable")
    return message


def xoauth(username,token):
    return f"user={username}\x01auth=Bearer {token}\x01\x01"


def send(folder,message):
    spec = config(folder)
    host,port,user,password,token = connection(spec,"smtp")
    expected = email(spec["smtp"].get("from_email") or user,True)
    if parseaddr(str(message["From"]))[1].lower() != expected:
        raise Problem("Netfang sendanda og from_email í póststillingum passa ekki saman.")
    context = ssl.create_default_context()
    if port == 465:
        server = smtplib.SMTP_SSL(host,port,timeout=18,context=context)
    else:
        server = smtplib.SMTP(host,port,timeout=18)
    try:
        if port != 465:
            server.starttls(context=context)
        if token:
            server.ehlo()
            server.auth("XOAUTH2", lambda challenge=None: xoauth(user,token) if challenge is None else "")
        else:
            server.login(user,password)
        rejected = server.send_message(message)
        if rejected:
            raise Problem("Póstþjónn hafnaði viðtakanda.")
    finally:
        try:
            server.quit()
        except (OSError,smtplib.SMTPException):
            server.close()


class TextOfHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip, self.text = 0,[]
    def handle_starttag(self,tag,attrs):
        if tag in {"blockquote","script","style","head"}:
            self.skip += 1
        if tag in {"div","p","br","li","tr"}:
            self.text.append("\n")
    def handle_endtag(self,tag):
        if tag in {"blockquote","script","style","head"} and self.skip:
            self.skip -= 1
    def handle_data(self,data):
        if not self.skip:
            self.text.append(data)


def parse_incoming(raw):
    if len(raw) > MAX_MAIL:
        raise Problem("Svarið er stærra en 2,3 MB.")
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    sender = parseaddr(str(msg.get("From","")))[1].lower()
    body = msg.get_body(preferencelist=("plain","html"))
    try:
        text = body.get_content() if body else ""
    except (LookupError,ValueError,UnicodeError):
        text = ""
    if body and body.get_content_type()=="text/html":
        parser = TextOfHTML()
        parser.feed(text)
        text = "".join(parser.text)
    auto = str(msg.get("Auto-Submitted","no")).casefold() not in ("no","")
    bounce = (msg.get_content_type()=="multipart/report" and msg.get_param("report-type")=="delivery-status"
              or sender.split("@")[0].casefold() in {"mailer-daemon","postmaster"})
    refs = MID.findall(str(msg.get("In-Reply-To",""))+" "+str(msg.get("References","")))
    if bounce:
        for part in msg.walk():
            if part is not msg and part.get("Message-ID"):
                refs.extend(MID.findall(str(part.get("Message-ID"))))
    mid = MID.search(str(msg.get("Message-ID","")))
    return dict(sender=sender, subject=str(msg.get("Subject",""))[:200], body=strip_quotes(text)[:8500],
                message_id=mid[0] if mid else None, auto=auto,bounce=bounce,refs=refs)


def fetch_known(folder,sent):
    """Read only headers first, then fetch bodies of matched replies with PEEK."""
    if not sent:
        return [],0
    cfg = config(folder)
    host,port,user,password,token = connection(cfg,"imap")
    client = imaplib.IMAP4_SSL(host,port,ssl_context=ssl.create_default_context(),timeout=18)
    matches = []
    skipped = 0
    try:
        if token:
            client.authenticate("XOAUTH2",lambda _:xoauth(user,token).encode())
        else:
            client.login(user,password)
        if client.select("INBOX",readonly=True)[0] != "OK":
            raise Problem("Ekki tókst að opna INBOX.")
        ok, data = client.uid("search",None,"ALL")
        if ok != "OK":
            raise Problem("Ekki tókst að leita í pósthólfinu.")
        ids = data[0].split()[-150:]
        if not ids:
            return [],0
        ok,headers = client.uid("fetch",b",".join(ids),"(UID RFC822.SIZE BODY.PEEK[HEADER.FIELDS (FROM MESSAGE-ID IN-REPLY-TO REFERENCES)])")
        if ok != "OK":
            raise Problem("Ekki tókst að sækja bréfhausa.")
        refs = {s["message_id"]:s for s in sent if s["message_id"]}
        addresses = {s["recipient"].casefold():s for s in sent if s["recipient"]}
        for item in headers:
            if not isinstance(item,tuple):
                continue
            meta,head = item
            if not head:
                continue
            parsed = parse_incoming(head)
            match = next((refs[m] for m in reversed(parsed["refs"]) if m in refs),None)
            match = match or addresses.get(parsed["sender"])
            if not match:
                continue
            uid = re.search(rb"\bUID (\d+)",meta)
            size = re.search(rb"RFC822.SIZE (\d+)",meta)
            if not uid or not size or int(size[1])>MAX_MAIL:
                skipped += 1
                continue
            ok,bodies = client.uid("fetch",uid[1],"(BODY.PEEK[])")
            raw = next((v[1] for v in (bodies or []) if isinstance(v,tuple)),None)
            if ok != "OK" or not raw:
                skipped += 1
                continue
            incoming = parse_incoming(raw)
            if not incoming["message_id"] or (not incoming["body"] and not incoming["bounce"]):
                skipped += 1
                continue
            if incoming["sender"] != match["recipient"].lower() and not incoming["bounce"]:
                skipped += 1
                continue
            matches.append((match["lead_id"],incoming))
    finally:
        try:
            client.logout()
        except (imaplib.IMAP4.error,OSError):
            pass
    return matches,skipped

