"""Limited public HTTPS reads. No browser, credentials, cookies, proxies or model tools."""
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
import urllib.robotparser
from urllib.parse import quote, unquote, urljoin, urlsplit

from .locale_is import Problem, host_of, shared_site, website

BOT = "Solufugl"
HEADERS = {"User-Agent":"Solufugl/1.0 (Icelandic public company information; manual lookup)",
           "Accept":"text/html,application/xhtml+xml,text/plain", "Accept-Encoding":"identity",
           "Connection":"close"}
TIMEOUT = 6
MAX_BYTES = 1_500_000
LOCK = threading.Lock()
LAST = {}


def public_ips(host):
    addresses = socket.getaddrinfo(host + ".", 443, type=socket.SOCK_STREAM)
    ips = []
    for _,_,_,_,addr in addresses:
        ip = ipaddress.ip_address(addr[0])
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local
            or getattr(ip, "ipv4_mapped", None) or getattr(ip, "sixtofour", None)
            or getattr(ip, "teredo", None) or (ip.version == 6 and
                (ip in ipaddress.ip_network("64:ff9b::/96") or ip in ipaddress.ip_network("64:ff9b:1::/48")))):
            raise Problem("Einungis má lesa opinbera vefi.")
        if str(ip) not in ips:
            ips.append(str(ip))
    if not ips:
        raise Problem("Engin opinber IP-tala fannst.")
    return sorted(ips, key=lambda x: ":" in x)


class PinnedConnection(http.client.HTTPSConnection):
    def __init__(self, host, ip, timeout):
        super().__init__(host, timeout=timeout, context=ssl.create_default_context())
        self.ip = ip

    def connect(self):
        raw = socket.create_connection((self.ip, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def target(url, root=None):
    validated = website(url)
    p = urlsplit(validated)
    if not p.hostname or shared_site(validated) or p.hostname.endswith((".local",".internal",".lan",".home",".localhost",".onion")):
        raise Problem("Sláðu inn vef fyrirtækisins sjálfs.")
    if root and host_of(validated) != root:
        raise Problem("Vefurinn vísaði á annað lén. Staðfestu nýja vefslóð.")
    if re.search(r"[\x00-\x1f\x7f\\]", unquote(p.path+p.query)):
        raise Problem("Ógild vefslóð.")
    return p._replace(scheme="https", netloc=p.hostname, fragment="").geturl()


def _throttle(host):
    with LOCK:
        now = time.monotonic()
        wait = max(0, LAST.get(host, 0) + 0.6 - now)
        if wait > 2:
            raise Problem("Beðið eftir eldri beiðni á sama vef. Reyndu aftur síðar.")
        LAST[host] = now + wait
        if len(LAST) > 400:
            for k,v in list(LAST.items()):
                if v < now - 30:
                    del LAST[k]
    if wait:
        time.sleep(wait)


def fetch(url, deadline, robots=False):
    p = urlsplit(url)
    path = quote(p.path or "/", safe="/:@!$&'()*+,;=-._~%")
    if p.query:
        path += "?" + quote(p.query, safe="?:@!$&'()*+,;=-._~%/")
    _throttle(p.hostname)
    try:
        ips = public_ips(p.hostname)
        for ip in ips[:2]:
            remain = deadline - time.monotonic()
            if remain <= 0:
                raise Problem("Tími til að kanna vefinn rann út.")
            con = PinnedConnection(p.hostname, ip, min(TIMEOUT, remain))
            try:
                con.request("GET", path, headers=HEADERS)
                r = con.getresponse()
                if r.status in (301,302,303,307,308):
                    return r.status, r.getheader("Location") or "", ""
                if r.status != 200:
                    return r.status, "", ""
                typ = r.headers.get_content_type()
                if not robots and typ not in ("text/html","application/xhtml+xml","text/plain"):
                    raise Problem("Vefslóð skilaði ekki textasíðu.")
                if r.getheader("Content-Encoding", "identity").lower() != "identity":
                    raise Problem("Vefurinn krefst þjöppunar.")
                n = 512_000 if robots else MAX_BYTES
                chunks = []
                while n > 0:
                    if time.monotonic() > deadline:
                        raise Problem("Tími til að kanna vefinn rann út.")
                    chunk = r.read1(min(n, 32768))
                    if not chunk:
                        break
                    n -= len(chunk)
                    chunks.append(chunk)
                data = b"".join(chunks)
                charset = str(r.headers.get_content_charset() or "").lower()
                if not charset:
                    match = re.search(rb'charset\s*=\s*["\x27]?([\w-]+)', data[:4000], re.I)
                    charset = match[1].decode("ascii","ignore").lower() if match else "utf-8"
                if charset not in {"iso-8859-1","iso-8859-15","latin-1","windows-1252","cp1252","utf-8"}:
                    charset = "utf-8"
                return 200, "", data.decode(charset,"replace")
            except ssl.SSLCertVerificationError:
                raise Problem("Ekki tókst að staðfesta öryggisskilríki vefsins.") from None
            except (OSError, http.client.HTTPException):
                if ip == ips[:2][-1]:
                    raise
            finally:
                con.close()
    except (OSError, http.client.HTTPException, UnicodeError):
        raise Problem("Náði ekki öruggri tengingu við vefinn. Athugaðu slóð og nettengingu.") from None


class Reader:
    def __init__(self, url):
        self.start = target(url)
        self.root = host_of(self.start)
        self.deadline = time.monotonic() + 25
        self.robots = {}

    def allowed(self, url):
        host = urlsplit(url).hostname
        if host not in self.robots:
            path = f"https://{host}/robots.txt"
            for _ in range(4):
                code, redirect, text = fetch(path, self.deadline, robots=True)
                if redirect:
                    path = target(urljoin(path, redirect), self.root)
                    continue
                if code in (404,410):
                    text = ""
                elif code != 200:
                    raise Problem(f"Ekki náðist í lestrarreglur vefsins (HTTP {code}).")
                parser = urllib.robotparser.RobotFileParser()
                parser.parse(text.splitlines())
                self.robots[host] = parser
                break
            else:
                raise Problem("Of margar áframsendingar í lestrarreglum vefsins.")
        rules = self.robots[host]
        if not rules.can_fetch(BOT,url):
            raise Problem("Vefurinn leyfir ekki þennan lestur samkvæmt robots.txt.")
        delay = rules.crawl_delay(BOT) or 0
        if delay > 5:
            raise Problem("Vefurinn óskar eftir lengra bili milli lestra. Skoðaðu hann handvirkt.")
        if delay:
            time.sleep(delay)

    def read(self, url):
        for _ in range(5):
            url = target(url, self.root)
            self.allowed(url)
            code, redirect, text = fetch(url, self.deadline)
            if redirect:
                url = urljoin(url,redirect)
                continue
            if code != 200:
                raise Problem(f"Vefurinn skilaði stöðukóða {code}.")
            if not text or re.search(r"cf-chl-|<title>\s*(just a moment|access denied|captcha|attention required)", text, re.I):
                raise Problem("Ekki tókst að lesa efni vefsins án aðgerðar í vafra.")
            return url,text
        raise Problem("Of margar áframsendingar á vefnum.")

