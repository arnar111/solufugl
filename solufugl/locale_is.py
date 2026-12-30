"""Sameiginlegar reglur við innlestur, leit og vistaðar færslur."""
import re
import unicodedata
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit


class Problem(ValueError):
    """An actionable error that is safe to show in the interface."""


def clean(value, limit=200, lines=False):
    s = unicodedata.normalize("NFC", str(value or "")).replace("\r\n", "\n")
    s = "".join(c for c in s if (lines and c == "\n") or c == "\t" or unicodedata.category(c)[0] != "C")
    s = s.strip() if lines else " ".join(s.split())
    if len(s) > limit:
        raise Problem(f"Texti er of langur. Hámarkið er {limit} stafir.")
    return s


def number(value, lo=1, hi=100):
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,12}", str(value)) or not lo <= int(value) <= hi:
        raise Problem(f"Veldu heila tölu á bilinu {lo}–{hi}.")
    return int(value)


def fold(value):
    s = str(value or "").casefold().translate(str.maketrans({"ð": "d", "þ": "th", "æ": "ae", "ø": "o"}))
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def words(value):
    return re.sub(r"[^a-z0-9]+", " ", fold(value)).strip()


def company_key(value):
    return re.sub(r"(?:^| )(?:ehf|hf|slf|sf|ses|ohf|svf|hses)$", "", words(value)).strip()


def company_id(value):
    """Only accept company-format kennitölur. Never treat this as a registry check."""
    s = re.sub(r"[-\s]", "", str(value or ""))
    if not s:
        return ""
    try:
        if not re.fullmatch(r"[0-9]{10}", s) or s[9] not in "089":
            raise ValueError
        year = {"0": 2000, "9": 1900, "8": 1800}[s[9]] + int(s[4:6])
        datetime(year, int(s[2:4]), int(s[:2]) - 40)
    except ValueError:
        raise Problem("Notaðu kennitölu lögaðila, tíu tölustafi. Sleppa má kennitölu.") from None
    return s


def phone(value, strict=True):
    s = clean(value, 80)
    if not s:
        return ""
    raw = re.sub(r"[\s.()\-]", "", s)
    raw = re.sub(r"^(?:\+354|00354|354(?=[0-9]{7}$))", "", raw)
    if not re.fullmatch(r"[2-9][0-9]{6}", raw):
        if strict:
            raise Problem("Íslenskt símanúmer þarf sjö tölustafi, með eða án +354.")
        return ""
    return "+354 " + raw[:3] + " " + raw[3:]


def domain(value):
    try:
        host = str(value).strip().rstrip(".").lower().encode("idna").decode("ascii")
    except UnicodeError:
        return ""
    if len(host) > 253 or not re.fullmatch(
        r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})", host
    ):
        return ""
    return host


def website(value):
    s = clean(value, 900)
    if not s:
        return ""
    if s.startswith("//"):
        s = "https:" + s
    if "://" not in s:
        s = "https://" + s
    try:
        p = urlsplit(s)
        host = domain(p.hostname or "")
        if (not host or p.scheme not in {"http", "https"} or p.username is not None or
                p.password is not None or p.port not in (None, 443 if p.scheme == "https" else 80)
                or re.search(r"[\s\\]", s)):
            raise ValueError
    except ValueError:
        raise Problem("Skráðu almennt vefslóðarheiti, t.d. https://fyrirtaeki.is.") from None
    return urlunsplit((p.scheme, host, p.path or "", p.query, ""))


def host_of(url):
    return domain(urlsplit(url).hostname or "").removeprefix("www.") if url else ""


SHARED = frozenset("""
    booking.com facebook.com instagram.com airbnb.com tripadvisor.com google.com google.is ja.is
    noona.is noona.app noona.com dineout.is dineout.app tix.is island.is hostel.is south.is
    east.is northiceland.is west.is visiticeland.com visitreykjavik.is visitakureyri.is
    visitreykjanes.is westfjords.is tripadvisor.co.uk ferdalag.is ferdamalastofa.is linkedin.com
    wixsite.com linktr.ee sites.google.com bokun.io simplybook.me svenni.is blogspot.com
    facebook.is tinyurl.com bit.ly shorturl.at rb.gy healtservices.is maps.app.goo.gl
""".split())


def shared_site(url):
    h = host_of(url)
    return not h or any(h == s or h.endswith("." + s) for s in SHARED)


def email(value, required=False):
    s = str(value or "").strip().lower()
    if not s and not required:
        return ""
    local, _, host = s.partition("@")
    host = domain(host)
    if (not host or len(local) + len(host) > 253 or not re.fullmatch(r"[a-z0-9._%'+\-]{1,64}", local)
            or local.startswith(".") or local.endswith(".") or ".." in local):
        raise Problem("Netfangið er ekki á gildu sniði.")
    return local + "@" + host


# A suggestion for review, never proof of who uses an address.
ROLE_NAMES = frozenset("""
    info hallo hello ha hae fyrirspurnir almennt almennar afgreidsla afgreidslan skrifstofa
    postur post mail netfang samband contact reception frontdesk sala soludeild solur sales
    markadur markadsmal markadsdeild marketing midasala mottaka bokanir bokun booking bookings
    reservations reservation support adstod thjonusta customer customerservice office team
    verslun vefverslun pontun pantanir orders shop hotel kaffihus veitingar
    general inquiries enquiries service export administration posthus forsida
""".split())


def role_address(addr, site=""):
    try:
        local, host = email(addr, required=True).split("@")
    except Problem:
        return False
    h = host_of(site)
    return (local in ROLE_NAMES and host not in {"gmail.com", "hotmail.com", "outlook.com", "yahoo.com",
            "icloud.com", "simnet.is", "internet.is", "visir.is", "live.com", "mail.is", "proton.me"}
            and (not h or host == h or h.endswith("." + host) or host.endswith("." + h)))


def postal_code(value):
    s = re.sub(r"^IS[- ]?", "", str(value or "").upper().strip())
    if s and not re.fullmatch(r"[1-9][0-9]{2}", s):
        raise Problem("Póstnúmer á að vera þriggja stafa tala.")
    return s

