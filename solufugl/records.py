"""Input boundaries for owner data, agent proposals and human-managed contact evidence."""
import csv
import io
import re
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

from .locale_is import (Problem, clean, company_id, domain, email, host_of, number, phone,
                        postal_code, role_address, shared_site, website, words)
from .research import now

STAGES = {
    "new":"Nýtt", "research":"Í skoðun", "draft":"Drög", "contacted":"Haft samband",
    "replied":"Svar barst", "meeting":"Fundur", "won":"Unnið", "lost":"Lokað", "blocked":"Afskráð"
}
CLOSED = {"meeting", "won", "lost", "blocked"}
SETTINGS = {
    "company":"", "sender":"", "address":"", "from_email":"", "site":"", "product":"",
    "pitch":"", "cta":"Má ég senda ykkur stutt dæmi um hvernig þetta virkar?",
    "target":"", "terms":"", "daily":10, "paused":True, "agent":True, "follow_days":5,
}
PROFILE_LIMITS = {"company":90, "sender":90, "address":160, "product":80, "pitch":540,
                  "cta":180, "target":220, "terms":220}
FIELDS = {"name":130,"address":150,"cat":100,"region":80,"town":80,
          "campaign":75,"contact":90,"title":80,"isat":50,"next":240,"notes":3000}
CSV_FIELDS = {
    "name":"nafn,nafn fyrirtaekis,fyrirtaeki,heiti,heiti fyrirtaekis,company,company name,business",
    "kt":"kt,kennitala,kt fyrirtaekis,kennitala fyrirtaekis,business id",
    "site":"vefur,vefsida,vefslod,heimasida,veffang,website,url,domain",
    "town":"baer,stadur,sveitarfelag,borg,sveitarfelagsheiti,poststod,city,locality",
    "region":"landshluti,svaedi", "zip":"postnr,postnumer,post code,postal code,postcode,pnr",
    "cat":"flokkur,atvinnugrein,starfsemi,category,industry",
    "email":"tolvupostur,netfang,e mail,almennt netfang", "phone":"simi,simanumer,sima nr,phone number",
    "address":"heimilisfang,logheimili,gata,gotuheiti,street",
    "campaign":"atak,herferd,listi", "isat":"isat numer,isat kodi,atvinnugreinakodi",
    "contact":"tengilidur,contact name", "title":"starfsheiti,role", "notes":"athugasemdir,athugasemd",
    "source":"heimild,source url,heimildarslod", "next":"naesta skref", "value":"virdi,upphaed",
}
ALIASES = {words(k):f for f,names in CSV_FIELDS.items() for k in [f,*names.split(",")]}


def boolean(v):
    if type(v) is not bool:
        raise Problem("Veldu já eða nei.")
    return v


def settings(data, prev):
    s = prev.copy()
    for k, cap in PROFILE_LIMITS.items():
        if k in data:
            s[k] = clean(data[k], cap)
    for k, fn in (("site",website),("from_email",email),("paused",boolean),("agent",boolean)):
        if k in data:
            s[k] = fn(data[k])
    for k, hi in (("daily",100),("follow_days",45)):
        if k in data:
            s[k] = number(data[k],1,hi)
    if len(terms(s)) > 10:
        raise Problem("Veldu mest tíu leitarorð fyrir vefgreiningu.")
    return s


def terms(s):
    return [v.strip() for v in s["terms"].split(",") if len(v.strip()) >= 2]


def record(data, current=None):
    if not isinstance(data,dict):
        raise Problem("Færslan er á röngu sniði.")
    row = (current or {}).copy()
    for k,cap in FIELDS.items():
        if k in data or not current:
            row[k] = clean(data.get(k),cap,lines=k=="notes")
    if not row["name"]:
        raise Problem("Nafn fyrirtækis vantar.")
    for key,func in (("kt",company_id),("site",website),("source",website),("zip",postal_code),
                     ("email",email),("phone",phone)):
        if key in data or not current:
            row[key] = func(data.get(key))
    if "value" in data or not current:
        row["value"] = number(str(data.get("value") or "0").replace(".","").replace(" ",""),0,999999999999)
    if data.get("due"):
        try:
            row["due"] = date.fromisoformat(str(data["due"])).isoformat()
        except ValueError:
            raise Problem("Dagsetning þarf að vera á sniðinu ÁÁÁÁ-MM-DD.") from None
    elif "due" in data or not current:
        row["due"] = ""
    if current:
        if any(row.get(k) != current.get(k) for k in ("email","site","name","kt")):
            row.pop("proof",None)
        if current.get("email") != row["email"]:
            row.pop("mx",None)
        if current.get("site") != row["site"]:
            row.pop("research",None)
    return row


def evidence(lead, args):
    addr = email(lead.get("email"),required=True)
    kind = args.get("basis")
    note = clean(args.get("note"),450)
    source = website(args.get("url"))
    if args.get("confirmed") is not True:
        raise Problem("Staðfestu netfangið og grundvöll samskipta sjálf/ur.")
    if kind == "general":
        if (not source or shared_site(source) or not role_address(addr, source)
                or (lead.get("site") and host_of(source) != host_of(lead["site"]))):
            raise Problem("Tilgreindu síðu fyrirtækisins sem birtir almenna netfangið á sama léni. Persónunetfang þarf annan grundvöll.")
    elif kind in {"consent","customer"}:
        if len(note) < 12:
            raise Problem("Skráðu hvenær og hvernig samþykki eða viðskiptasamband varð til.")
        if kind == "customer" and args.get("customer_terms") is not True:
            raise Problem("Staðfestu að skilyrði um eigin vörur og andmælarétt við skráningu séu uppfyllt.")
    else:
        raise Problem("Veldu grundvöll samskipta.")
    return dict(basis=kind, url=source, note=note, at=now(), email=addr,
                customer_terms=kind=="customer")


def block_key(value):
    s = clean(value,300).lower().removeprefix("mailto:").removeprefix("*@").removeprefix("@").removeprefix("*.")
    if "@" in s:
        return email(s,required=True)
    d = host_of(website(s)) if s else ""
    if not d or not domain(d):
        raise Problem("Skráðu gilt netfang eða lén.")
    return d


def blocked(row, blocks):
    addr = row.get("email","")
    if addr and addr in blocks:
        return True
    for h in (addr.partition("@")[-1],host_of(row.get("site",""))):
        if not h:
            continue
        pieces = h.split(".")
        if any(".".join(pieces[i:]) in blocks for i in range(len(pieces)-1)):
            return True
    return False


def parse_csv(text, campaign=""):
    if not isinstance(text,str) or len(text) > 2_500_000:
        raise Problem("Hámarksstærð á innflutningi er 2,5 MB.")
    raw = text.lstrip("\ufeff").strip()
    if not raw:
        raise Problem("Skráin er tóm.")
    sep = max((",",";","\t"), key=raw.splitlines()[0].count)
    reader = csv.reader(io.StringIO(raw,newline=""),delimiter=sep,strict=True)
    try:
        headings = [ALIASES.get(words(v)) for v in next(reader)]
        known = [k for k in headings if k]
        if "name" not in known:
            raise Problem("Dálkinn Fyrirtæki eða Nafn vantar.")
        if len(set(known)) != len(known):
            raise Problem("Tveir dálkar virðast geyma sama gildi. Hafðu eitt nafn á hverjum dálki.")
        rows,errors = [],[]
        for line in reader:
            if not any(t.strip() for t in line):
                continue
            if len(rows) + len(errors) >= 2000:
                raise Problem("Flytja má inn allt að 2.000 línur í einu.")
            try:
                if len(line) != len(headings):
                    raise Problem("Fjöldi dálka passar ekki við fyrirsögn.")
                raw_row = {k:v for k,v in zip(headings,line) if k}
                if campaign:
                    raw_row["campaign"] = campaign
                rows.append(record(raw_row))
            except Problem as ex:
                errors.append({"line":reader.line_num,"error":str(ex)})
    except (csv.Error,StopIteration):
        raise Problem("CSV-skráin er á röngu sniði. Athugaðu gæsalappir og skilmerki.") from None
    if not rows and not errors:
        raise Problem("Skráin hefur fyrirsagnir en engar færslur.")
    return rows,errors


def spreadsheet(rows, columns):
    def safe(value):
        text = str(value if value is not None else "")
        if text.lstrip(" \r\n\t\ufeff").startswith(("=", "+", "-", "@")):
            return "'"+text
        return text
    f = io.StringIO(newline="")
    writer = csv.writer(f,delimiter=";",quoting=csv.QUOTE_ALL)
    writer.writerow(list(columns.values()))
    for row in rows:
        writer.writerow([safe(row.get(k,"")) for k in columns])
    return "\ufeff"+f.getvalue()

