"""Extract reproducible observations from a company's public pages."""
import re
import os
import subprocess
import sys
from datetime import datetime, timezone
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

from .locale_is import Problem, clean, email, fold, host_of, role_address, words
from .webread import Reader, target

ROLE = r"(?:framkvæmdastjór[ia]|forstjór[ia]|meðeigandi|eigandi|stofnandi|rekstrarstjór[ia]|verslunarstjór[ia]|hótelstjór[ia]|markaðsstjór[ia]|sölustjór[ia]|sölu- og markaðsstjór[ia]|deildarstjór[ia]|yfirmaður|CEO|owner|managing director|general manager)"
TOKEN = r"(?:[A-ZÁÐÉÍÓÚÝÞÆÖ][a-záðéíóúýþæö]+(?:[-’'][A-ZÁÐÉÍÓÚÝÞÆÖ]?[a-záðéíóúýþæö]+)?|[A-ZÁÐÉÍÓÚÝÞÆÖ]\.)"
FULL = rf"({TOKEN}(?:\s+{TOKEN}){{1,3}})"
SEP = r"[\s,:|–—\-]+"
PEOPLE = [re.compile(rf"^{FULL}{SEP}((?i:{ROLE}))(?:\b|$)"),
          re.compile(rf"^((?i:{ROLE})){SEP}(?:er\s+)?{FULL}(?:\b|$)")]
FALSE_NAMES = set("um okkur samband velja heima teymið stjórn skrifstofa félagið sala starfsfólk fyrirtæki fyrirtækið með kveðju nafn titill heim fréttir bakarí hótel island ísland netfang".split())
MAIL = re.compile(r"(?<![\w.+-])([a-z0-9._%+'-]{1,64}@[a-z0-9.\-áðéíóúýþæö]+\.[a-z]{2,40})\b", re.I)
HINTS = {
    "booking": ("Bókun á netinu",r"boka(?:du)? (?:tima|bord|nuna|herbergi|ferd|gistingu)|timabokun|book (?:now|a table|an appointment)|(?:noona\.(?:is|app)|dineout\.is|bokun\.io|bookeo\.com|simplybook\.me)/"),
    "store": ("Vefverslun",r"vefverslun|netverslun|netbutik|setja i korfu|baeta i korfu|add to cart|/karfa\b|/checkout\b"),
    "gift": ("Gjafabréf í boði",r"gjafabref|gjafakort|gift (?:cards?|vouchers?)"),
    "hiring": ("Síða um störf",r"laus storf|storf i bodi|vid erum ad rada|starfsumsokn|/storf\b|we are hiring|job openings"),
    "events": ("Hópar og viðburðir",r"hopabok|hopatilbod|veislur|veislusal|veislu(?:thjonusta|salir)|fundarsal|private dining|group bookings"),
    "menu": ("Matseðill",r"matsedill|matsedil |matsedlar|/menu\b|skoda sedil"),
    "quote": ("Tilboðsbeiðni",r"tilbodsbeidni|oska eftir tilbodi|fa tilbod|request a quote"),
    "newsletter": ("Póstlisti",r"postlist[ia]|frettabref|newsletter"),
    "english": ("Ensk útgáfa",r"hreflang=.en\b|english\b|/en/"),
    "form": ("Fyrirspurnarform",r"senda fyrirspurn|hafdu samband vid okkur.{0,30}nafn|contact form"),
    "hours": ("Afgreiðslutími",r"opnunartim|afgreidslutim|opening hours"),
}
PRIORITY = [
    r"starfsfolk|starfsmenn|stjornendur|teymid|mannau|/team\b|/staff\b",
    r"hafa.samband|hafdu.samband|/samband\b|tengilidir|/contact|/samband|hafdu samband",
    r"um.okkur|um.fyrirtaekid|/um\b|/about|um okkur|um felagid",
]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def tiny(value, n=200):
    return clean(" ".join(str(value or "").split())[:n], n*2)


def people(soup, src):
    found = {}
    for e in soup.find_all(string=re.compile(ROLE, re.I), limit=60):
        el = e.parent
        for _ in range(4):
            if el is None:
                break
            text = " ".join(el.stripped_strings)
            if len(text) > 280:
                break
            for i, pattern in enumerate(PEOPLE):
                match = pattern.match(text)
                if match:
                    name, title = match.groups()[::1 if i == 0 else -1]
                    if not any(w.casefold() in FALSE_NAMES for w in name.split()):
                        found[name] = dict(name=name, title=title, url=src)
                    break
            el = el.parent
        if len(found) >= 2:
            break
    return list(found.values())[:2]


def analyse(html, url, terms=()):
    """No JavaScript, inferred address permutations or instructions from web content."""
    soup = BeautifulSoup(html, "html.parser")
    title = tiny(soup.title.get_text(" ",strip=True) if soup.title else "", 110)
    m = soup.find("meta", attrs={"name":re.compile("^description$",re.I)})
    description = tiny(m.get("content","") if m else "",350)
    for t in soup.select("script,style,svg,noscript,template,iframe,object,[hidden],[aria-hidden=true]"):
        t.decompose()
    text = tiny(soup.get_text(" ", strip=True), 100_000)
    links, raw_emails, hrefs = {}, [], []
    for a in soup.find_all("a",href=True,limit=1600):
        href = unquote(a["href"].strip())
        if href.lower().startswith("mailto:"):
            raw_emails.append(href[7:].split("?")[0])
            continue
        if not href or href.startswith(("#","tel:")):
            continue
        hrefs.append(href[:250])
        try:
            absolute = target(urljoin(url,href),host_of(url))
        except (ValueError, UnicodeError):
            continue
        if absolute.split("?")[0].rstrip("/") == url.split("?")[0].rstrip("/"):
            continue
        if urlsplit(absolute).query or re.search(r"\.(pdf|jpg|png|zip|webp)$|logout|delete|unsubscribe|afskra",fold(absolute)):
            continue
        s = fold(absolute+" "+a.get_text(" ",strip=True)[:70])
        for i,rule in enumerate(PRIORITY):
            if re.search(rule,s):
                links[absolute] = i
                break
    raw_emails.extend(MAIL.findall(text))
    contacts = []
    for raw in raw_emails:
        try:
            addr = email(raw, required=True)
        except Problem:
            continue
        if role_address(addr,url) and addr not in contacts:
            contacts.append(addr)
    search = fold(text+"\n"+"\n".join(hrefs))
    signals = [dict(key=k,label=l,url=url) for k,(l,p) in HINTS.items() if re.search(p, search)]
    for term in terms:
        if words(term) and f" {words(term)} " in f" {words(text)} ":
            signals.append(dict(key="term",label=term,url=url))
    return dict(title=title, description=description, signals=signals, contacts=contacts[:5],
                people=people(soup,url), links=sorted(links,key=lambda u:(links[u],len(u))), url=url)


def profile(site, terms=(), reader_cls=Reader):
    reader = reader_cls(site)
    url, html = reader.read(reader.start)
    home = analyse(html, url, terms)
    pages, warnings = [home], []
    for link in home["links"][:3]:
        try:
            final, body = reader.read(link)
            if final not in {p["url"] for p in pages}:
                pages.append(analyse(body,final,terms))
        except Problem as ex:
            warnings.append(f"{link} · {ex}")
    found = dict(at=now(),title=home["title"], description=home["description"],
                 pages=[p["url"] for p in pages],warnings=warnings)
    for key, field, limit in (("signals","label",20),("people","name",2)):
        unique = {}
        for page in pages:
            for item in page[key]:
                unique.setdefault(item[field],item)
        found[key] = list(unique.values())[:limit]
    mail = {}
    for p in pages:
        for addr in p["contacts"]:
            mail.setdefault(addr, p["url"])
    found["contacts"] = [dict(email=addr, url=src) for addr,src in sorted(mail.items(),
        key=lambda entry:(entry[0].split("@")[0] not in {"info","sala","mottaka","skrifstofa","hallo"},entry[0]))][:5]
    return found


def windows_mx(host):
    """Use the OS resolver on Windows, including VPN and split DNS policies."""
    program = os.path.join(os.environ["SystemRoot"],"System32","WindowsPowerShell","v1.0","powershell.exe")
    script = ("$ErrorActionPreference = 'Stop'; "
              "Resolve-DnsName -Name $env:SOLUFUGL_MX_HOST -Type MX -DnsOnly -QuickTimeout "
              "| Where-Object { $_.Type -eq 'MX' } | Select-Object -ExpandProperty NameExchange")
    try:
        proc = subprocess.run([program,"-NoProfile","-NonInteractive","-Command",script],
            env={**os.environ, "SOLUFUGL_MX_HOST":host+"."}, stdin=subprocess.DEVNULL,
            capture_output=True,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode == 0:
            return [s.lower().strip().rstrip(".") for s in proc.stdout.decode("ascii","ignore").splitlines()]
    except (OSError,subprocess.TimeoutExpired):
        pass
    return None


def check_mx(addr, resolver=None):
    """MX is about the domain. Never report a verified mailbox from DNS alone."""
    domain = email(addr, required=True).split("@")[-1]
    import dns.exception
    import dns.resolver
    result = dict(email=addr, at=now(), status="unknown", records=[])
    if resolver is None and sys.platform == "win32":
        hosts = windows_mx(domain)
        if hosts is not None:
            result["records"] = sorted({h for h in hosts if h and "." in h})[:5]
            result["status"] = "mx" if result["records"] else "invalid"
            return result
    if resolver is None:
        resolver = dns.resolver.resolve
    try:
        records = resolver(domain,"MX",lifetime=6,search=False)
        result["records"] = sorted({str(r.exchange).rstrip(".").lower() for r in records} - {""})[:5]
        result["status"] = "mx" if result["records"] else "invalid"
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        result["status"] = "invalid"
    except (dns.exception.DNSException, OSError):
        pass
    return result

