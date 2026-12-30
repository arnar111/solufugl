"""Run with python -m solufugl."""
import argparse
import json
import sys

from . import __version__, mcp
from .assist import call
from .locale_is import Problem
from .store import Store


def main():
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser=argparse.ArgumentParser(prog="solufugl",description="Íslensk fyrirtækjaleit og sölusamskipti")
    parser.add_argument("--version",action="version",version=__version__)
    parser.add_argument("--home",help="Gagnamappa. Sjálfgefið gogn.")
    sub=parser.add_subparsers(dest="action")
    web=sub.add_parser("dashboard",help="Opna staðbundið stjórnborð")
    web.add_argument("--port",type=int,default=0)
    web.add_argument("--no-browser",action="store_true")
    http=sub.add_parser("bridge",help="MCP HTTP fyrir aðstoðarmann, krefst SOLUFUGL_MCP_TOKEN")
    http.add_argument("--port",type=int,default=8866)
    sub.add_parser("mcp",help="MCP um staðalinntak og -úttak")
    p=sub.add_parser("search",help="Finna íslensk fyrirtæki")
    p.add_argument("q",nargs="?",default="")
    for name in ("place","region","cat","has"):
        p.add_argument("--"+name,default=argparse.SUPPRESS)
    p.add_argument("--limit",type=int,default=10)
    p.add_argument("--offset",type=int,default=0)
    p.add_argument("--branches",dest="unique",action="store_false")
    p=sub.add_parser("call",help="Kalla á aðgerð, t.d. yfirlit")
    p.add_argument("tool")
    p.add_argument("data",nargs="?",default="{}",help="JSON eða - til að lesa af staðalinntaki")
    sub.add_parser("tools",help="Sjá öll verkfæri aðstoðarmanns")
    a=vars(parser.parse_args())
    action,folder=a.pop("action"),a.pop("home")
    try:
        if action in (None,"dashboard","bridge"):
            from .server import run
            return run(folder,a.get("port",0),not a.get("no_browser",False),action=="bridge")
        if action=="mcp":
            return mcp.stdio(folder)
        if action=="tools":
            result=mcp.tool_definitions()
        else:
            with Store(folder,actor="agent") as st:
                if action=="search":
                    result=call(st,"leit",a)
                else:
                    payload=json.loads(sys.stdin.buffer.read(mcp.LIMIT) if a["data"]=="-" else a["data"])
                    result=call(st,a["tool"].removeprefix("solufugl_"),payload)
        print(json.dumps(result,indent=2,ensure_ascii=False))
    except (Problem,json.JSONDecodeError) as ex:
        parser.error(str(ex))


if __name__=="__main__":
    main()

