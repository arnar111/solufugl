"""Private dashboard and optional, separate agent-only Streamable HTTP listener."""
import hmac
import json
import logging
import os
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from . import __version__, assist, mcp, views, workflow as flow
from .directory import DATA, directory
from .locale_is import Problem
from .store import Store, home

OWNER = {
    "home":lambda st,p:views.dashboard(st),
    "options":lambda st,p:directory().options(),
    "search":lambda st,p:directory().search(p,st.saved()),
    "save":lambda st,p:st.save(flow.load_catalogue(p.get("ids"),p.get("campaign"))),
    "add":flow.save_manual, "edit":flow.edit, "delete":flow.delete, "csv":flow.import_list,
    "settings":flow.save_settings,"train":lambda st,p:flow.train(p.get("site")),
    "leads":lambda st,p:views.companies(st), "lead":lambda st,p:views.detail(st,p.get("id")),
    "research":lambda st,p:flow.enrich(st,p.get("id")),
    "mx":lambda st,p:flow.enrich(st,p.get("id"),only_mx=True),
    "proof":flow.confirm_contact,"draft":flow.new_draft,"decide":flow.decide,"deliver":flow.deliver,
    "reconcile":flow.reconcile,"outbox":lambda st,p:views.outbox(st),
    "inbox":lambda st,p:views.inbox(st),"reply":lambda st,p:flow.add_reply(st,p.get("id"),p),
    "handled":lambda st,p:flow.mark_reply(st,p.get("id")),
    "sync":lambda st,p:flow.sync_imap(st),
    "block":lambda st,p:flow.suppress(st,p.get("value")),
    "blocks":lambda st,p:st.all("SELECT * FROM blocks ORDER BY at DESC"),
    "csv_out":lambda st,p:flow.export_list(st,p.get("mode","research"),p.get("campaign","")),
    "packet":assist.packet, "proposals":assist.receive,
}
WEB = files("solufugl").joinpath("web")
TYPES = {"html":"text/html; charset=utf-8","js":"text/javascript; charset=utf-8",
         "css":"text/css; charset=utf-8","svg":"image/svg+xml","woff2":"font/woff2","json":"application/json"}
ASSETS = {"index.html","app.js","style.css","bird.svg","icons.svg","inter.woff2","inter-ext.woff2",
          "regions.json","forms.js","actions.js","screens.js","ui.js","market.js"}
LOG = logging.getLogger("solufugl")


class LocalServer(ThreadingHTTPServer):
    daemon_threads=False
    allow_reuse_address=False

    def __init__(self,folder,port=0,agent=False,bearer=""):
        if agent and (len(bearer)<32 or not bearer.isascii() or not bearer.isprintable() or " " in bearer):
            raise Problem("Stilltu SOLUFUGL_MCP_TOKEN með að minnsta kosti 32 handahófsstöfum.")
        super().__init__(("127.0.0.1",port),Handler)
        self.folder=folder
        self.agent=agent
        self.secret=bearer if agent else secrets.token_urlsafe(32)
        self.ticket=secrets.token_urlsafe(32) if not agent else ""
        self.born=time.monotonic()
        self.lock=threading.Lock()
        self.workers=threading.BoundedSemaphore(8)
        self.base=f"http://127.0.0.1:{self.server_port}"

    def url(self):
        if self.agent:
            return self.base+"/mcp"
        return self.base+"/#"+self.ticket

    def authenticate(self,request):
        if not self.agent and time.monotonic() - self.born > 12*3600:
            return False
        got=request.headers.get("Authorization","")
        return got.isascii() and hmac.compare_digest(got,"Bearer "+self.secret)


class Handler(BaseHTTPRequestHandler):
    server_version="Solufugl/"+__version__
    sys_version=""
    timeout=15

    def log_message(self,*_):
        pass

    def allowed(self):
        s=self.server
        hosts=self.headers.get_all("Host") or []
        allowed={f"127.0.0.1:{s.server_port}",f"localhost:{s.server_port}"}
        if len(hosts)!=1 or hosts[0].lower() not in allowed:
            return False
        origin=self.headers.get("Origin")
        if origin is not None and origin != "http://"+hosts[0].lower():
            return False
        return self.headers.get("Sec-Fetch-Site","none") in {"none","same-origin"}

    def send_body(self,code,raw=b"",kind="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type",kind)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; "
            "script-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'")
        if code==401 and self.server.agent:
            self.send_header("WWW-Authenticate",'Bearer realm="solufugl"')
        if code==405:
            self.send_header("Allow","POST")
        self.end_headers()
        if self.command!="HEAD":
            self.wfile.write(raw)

    def output(self,code,data):
        self.send_body(code,json.dumps(data,ensure_ascii=False,allow_nan=False).encode("utf-8"))

    def do_GET(self):
        if not self.allowed():
            return self.send_body(403)
        if self.server.agent:
            return self.send_body(405 if self.path=="/mcp" else 404)
        name="index.html" if self.path=="/" else self.path[1:]
        if name not in ASSETS or self.path not in {"/","/"+name}:
            return self.send_body(404)
        resource=(DATA if name=="regions.json" else WEB).joinpath(name)
        if not resource.is_file():
            return self.send_body(404)
        self.send_body(200,resource.read_bytes(),TYPES[name.rsplit(".",1)[1]])

    do_HEAD=do_GET

    def do_DELETE(self):
        self.send_body(405)

    def do_POST(self):
        try:
            self.post()
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            pass
        except Problem as e:
            self.output(400,{"error":str(e)})
        except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
            self.output(400,{"error":"Athugaðu gögnin og reyndu aftur."})
        except Exception as ex:
            LOG.error("Villa við aðgerð (%s).",type(ex).__name__)
            self.output(500,{"error":"Aðgerð mistókst. Endurhlaðið og athugið gögnin."})

    def post(self):
        s=self.server
        if not self.allowed():
            return self.send_body(403)
        signing_in=not s.agent and self.path=="/api/connect"
        if not signing_in and not s.authenticate(self):
            return self.output(401,{"error":"Opnaðu Sölufugl aftur úr verkefnismöppunni."})
        if self.headers.get_content_type()!="application/json":
            return self.send_body(415)
        if len(self.headers.get_all("Content-Length") or [])!=1 or self.headers.get("Transfer-Encoding"):
            return self.send_body(400)
        size=int(self.headers["Content-Length"])
        if size<=0 or size>(mcp.LIMIT if s.agent else 4_000_000):
            return self.send_body(413)
        raw=self.rfile.read(size)
        if len(raw)!=size:
            return self.send_body(400)
        if signing_in:
            with s.lock:
                ticket=json.loads(raw).get("ticket","")
                if not s.ticket or time.monotonic()-s.born>600 or not isinstance(ticket,str) or not ticket.isascii() or not hmac.compare_digest(ticket,s.ticket):
                    return self.output(401,{"error":"Tengillinn er útrunninn eða notaður. Opnaðu Sölufugl aftur."})
                s.ticket=""
                return self.output(200,{"token":s.secret})
        if not s.workers.acquire(blocking=False):
            return self.output(429,{"error":"Of margar beiðnir. Reyndu aftur eftir smástund."})
        try:
            if s.agent:
                if self.path!="/mcp":
                    return self.send_body(404)
                try:
                    req=mcp.decode(raw)
                except Problem:
                    return self.output(400,mcp.error(None,-32700,"Parse error"))
                if isinstance(req,dict):
                    params=req.get("params",{})
                    meta=params.get("_meta",{}) if isinstance(params,dict) else {}
                    ver=meta.get(mcp.VERSION_KEY) if isinstance(meta,dict) else None
                    header=self.headers.get("MCP-Protocol-Version")
                    if (ver and header!=ver or header==mcp.MODERN and not ver or
                        header and header not in (*mcp.LEGACY,mcp.MODERN) or
                        self.headers.get("Mcp-Method",req.get("method"))!=req.get("method") or
                        self.headers.get("Mcp-Name") and self.headers["Mcp-Name"]!=params.get("name")):
                        return self.output(400,mcp.error(req.get("id"),-32602,"Protocol headers do not match request"))
                result=mcp.dispatch(req,s.folder)
                if result is None:
                    return self.send_body(202)
                return self.output(200,result)
            if not self.path.startswith("/api/") or self.path[5:] not in OWNER:
                return self.send_body(404)
            args=json.loads(raw)
            if not isinstance(args,dict):
                return self.send_body(400)
            with Store(s.folder) as st:
                self.output(200,OWNER[self.path[5:]](st,args))
        finally:
            s.workers.release()


def run(folder=None,port=0,browser=False,agent=False):
    folder=folder or home()
    with Store(folder) as st:
        if agent and not st.settings()["agent"]:
            raise Problem("Opnaðu aðgang aðstoðarmanna í Stillingum.")
    with LocalServer(folder,port,agent,os.environ.get("SOLUFUGL_MCP_TOKEN","")) as s:
        print("Sölufugl · "+("MCP" if agent else "Einkatengill, gildir einu sinni í 10 mínútur"),flush=True)
        print(s.url(),flush=True)
        print("Haltu þessum glugga opnum. Stöðvaðu með Ctrl+C.",flush=True)
        if browser and not agent:
            webbrowser.open(s.url())
        try:
            s.serve_forever()
        except KeyboardInterrupt:
            pass

