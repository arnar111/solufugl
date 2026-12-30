"""Small stateless MCP tools service. Owner actions aren't part of this protocol."""
import json
import sys

from . import __version__
from .assist import RULES, call, tool_definitions
from .locale_is import Problem
from .store import Store

LEGACY = ("2025-11-25","2025-06-18","2025-03-26","2024-11-05")
MODERN = "2026-07-28"
INFO = dict(name="solufugl", title="Sölufugl",version=__version__)
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
LIMIT = 128*1024


def error(req_id,code,message,**extra):
    body={"code":code,"message":message}
    if extra:
        body["data"]=extra
    return {"jsonrpc":"2.0","id":req_id,"error":body}


def decode(raw):
    if not raw or len(raw)>LIMIT:
        raise Problem("Ógild stærð skilaboða.")
    try:
        return json.loads(raw)
    except (ValueError,RecursionError):
        raise Problem("Ógild JSON-gögn.") from None


def dispatch(request,folder=None):
    if not isinstance(request,dict) or request.get("jsonrpc")!="2.0" or not isinstance(request.get("method"),str):
        return error(None,-32600,"Invalid Request")
    rid=request.get("id")
    method=request["method"]
    if rid is None:
        return None  # Notifications may never trigger an action.
    if type(rid) not in {str,int}:
        return error(None,-32600,"Invalid request id")
    params=request.get("params",{})
    if not isinstance(params,dict) or not isinstance(params.get("_meta",{}),dict):
        return error(rid,-32602,"Invalid params")
    version=params.get("_meta",{}).get(VERSION_KEY)
    if version and version not in (*LEGACY,MODERN):
        return error(rid,-32022,"Unsupported protocol version",supported=[MODERN],requested=version)
    if method=="initialize":
        selected=params.get("protocolVersion")
        result={"protocolVersion":selected if selected in LEGACY else LEGACY[0],"serverInfo":INFO,
                "capabilities":{"tools":{"listChanged":False}},"instructions":RULES}
    elif method=="server/discover":
        result={"supportedVersions":[MODERN],"capabilities":{"tools":{}},
                "_meta":{"io.modelcontextprotocol/serverInfo":INFO},"instructions":RULES}
    elif method=="ping":
        result={}
    elif method=="tools/list":
        result={"tools":tool_definitions()}
    elif method=="tools/call":
        name=params.get("name")
        if not isinstance(name,str) or not name.startswith("solufugl_"):
            return error(rid,-32602,"Unknown tool")
        try:
            with Store(folder,actor="agent") as st:
                data=call(st,name.removeprefix("solufugl_"),params.get("arguments",{}))
            result={"content":[{"type":"text","text":json.dumps(data,ensure_ascii=False)}],"isError":False}
            if version not in ("2025-03-26","2024-11-05"):
                result["structuredContent"]=data
        except Problem as ex:
            result={"content":[{"type":"text","text":str(ex)}],"isError":True}
        except Exception:
            return error(rid,-32603,"Aðgerð mistókst. Athugaðu staðbundna uppsetningu.")
    else:
        return error(rid,-32601,"Method not found")
    return {"jsonrpc":"2.0","id":rid,"result":result}


def stdio(folder=None):
    stream=sys.stdin.buffer
    while True:
        line=stream.readline(LIMIT+1)
        if not line:
            return
        if len(line)>LIMIT:
            while line and not line.endswith(b"\n"):
                line=stream.readline(LIMIT+1)
            response=error(None,-32600,"Request too large")
        else:
            try:
                response=dispatch(decode(line),folder)
            except Problem:
                response=error(None,-32700,"Parse error")
        if response is not None:
            sys.stdout.buffer.write((json.dumps(response,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf-8"))
            sys.stdout.buffer.flush()

