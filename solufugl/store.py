"""Private workspace. One SQLite connection per operation, short, explicit writer locks."""
import json
import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

from .directory import duplicate_keys
from .locale_is import Problem, number
from .records import SETTINGS, blocked
from .research import now

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS config(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS leads(
 id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL, stage TEXT NOT NULL DEFAULT 'new',
 created TEXT NOT NULL, updated TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS identifiers(
 ident TEXT PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS by_lead ON identifiers(lead_id);
CREATE TABLE IF NOT EXISTS blocks(
 value TEXT PRIMARY KEY, at TEXT NOT NULL, note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts(
 id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, why TEXT NOT NULL,
 author TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
 reply_to INTEGER, created TEXT NOT NULL, updated TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1,
 approval TEXT, approved_at TEXT, sent_at TEXT, message_id TEXT, recipient TEXT, rendered TEXT, via TEXT
);
CREATE INDEX IF NOT EXISTS draft_lead ON drafts(lead_id);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON drafts(lead_id)
 WHERE status IN ('draft','approved','sending','unknown');
CREATE TABLE IF NOT EXISTS replies(
 id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
 subject TEXT NOT NULL, body TEXT NOT NULL, intent TEXT NOT NULL, message_id TEXT UNIQUE,
 received TEXT NOT NULL, handled INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS reply_lead ON replies(lead_id);
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
 lead_id INTEGER REFERENCES leads(id) ON DELETE SET NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts(
 id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, draft_id INTEGER REFERENCES drafts(id) ON DELETE SET NULL,
 state TEXT NOT NULL, via TEXT NOT NULL
);
PRAGMA user_version = 1;
"""


def home():
    base = Path(sys.argv[0]).resolve().parent if sys.argv[0].endswith(".pyz") else Path.cwd()
    return Path(os.environ.get("SOLUFUGL_HOME") or base / "gogn").resolve()


def encode(data):
    return json.dumps(data,ensure_ascii=False,separators=(",",":"))


def unpack(row):
    obj = dict(row)
    return {**json.loads(obj.pop("data")),**obj}


def version(row, value):
    if number(value,1,999999999) != row["rev"]:
        raise Problem("Færslan breyttist annars staðar. Endurhlaðið og reynið aftur.")


class Store:
    def __init__(self, folder=None, actor="owner"):
        self.folder = Path(folder or home())
        self.folder.mkdir(exist_ok=True,parents=True,mode=0o700)
        self.actor = actor
        self.db = sqlite3.connect(self.folder / "solufugl.sqlite3",timeout=10,isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA trusted_schema=OFF")
        v = self.db.execute("PRAGMA user_version").fetchone()[0]
        if v == 0:
            self.db.executescript(SCHEMA)
        elif v != 1:
            self.close()
            raise Problem("Gagnagrunnurinn var búinn til með nýrri útgáfu Sölufugls.")

    def __enter__(self):
        return self

    def close(self):
        self.db.close()

    def __exit__(self,*_):
        self.close()

    @contextmanager
    def write(self):
        if self.db.in_transaction:
            yield
            return
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.actor == "agent" and not self.settings()["agent"]:
                raise Problem("Slökkt er á aðgangi aðstoðarmanna.")
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def all(self,sql,*params):
        return [dict(row) for row in self.db.execute(sql,params)]

    def one(self,sql,*params):
        row = self.db.execute(sql,params).fetchone()
        if not row:
            raise Problem("Færslan fannst ekki.")
        return dict(row)

    def count(self,sql,*params):
        return self.db.execute(sql,params).fetchone()[0]

    def event(self,action,lid=None,detail=""):
        self.db.execute("INSERT INTO events(at,actor,action,lead_id,detail) VALUES (?,?,?,?,?)",
                         (now(),self.actor,action,lid,detail))

    def settings(self):
        s = self.db.execute("SELECT value FROM config WHERE key='profile'").fetchone()
        return {**SETTINGS,**(json.loads(s[0]) if s else {})}

    def put_settings(self,settings):
        self.db.execute("INSERT OR REPLACE INTO config(key,value) VALUES ('profile',?)",(encode(settings),))

    def blocks(self):
        return {r[0] for r in self.db.execute("SELECT value FROM blocks")}

    def saved(self):
        return {r[0]:r[1] for r in self.db.execute("SELECT ident,lead_id FROM identifiers")}

    def leads(self):
        return [unpack(row) for row in self.db.execute("SELECT * FROM leads ORDER BY updated DESC,id DESC")]

    def lead(self,id):
        return unpack(self.one("SELECT * FROM leads WHERE id=?",number(id,1,999999999)))

    def draft(self,id):
        return self.one("SELECT * FROM drafts WHERE id=?",number(id,1,999999999))

    def active(self,lid):
        return self.all("SELECT * FROM drafts WHERE lead_id=? AND status IN ('draft','approved','unknown','sending')",lid)

    def deactivate(self,lid):
        self.db.execute("""UPDATE drafts SET status='rejected',rev=rev+1,updated=?,approval=NULL
                           WHERE lead_id=? AND status IN ('draft','approved')""",(now(),lid))

    def invalidate(self,lid=None):
        self.db.execute("""UPDATE drafts SET status='draft',rev=rev+1,updated=?,approval=NULL,approved_at=NULL
                          WHERE status='approved' AND (? IS NULL OR lead_id=?)""",(now(),lid,lid))

    def _keys(self,lid,row):
        self.db.execute("DELETE FROM identifiers WHERE lead_id=?",(lid,))
        keys = duplicate_keys(row)
        try:
            self.db.executemany("INSERT INTO identifiers VALUES (?,?)",[(k,lid) for k in keys])
        except sqlite3.IntegrityError:
            raise Problem("Fyrirtæki með sama auðkenni, lén eða netfang er þegar á sölulistanum.") from None

    def save(self,rows,preview=False):
        added,existing,stopped = [],[],0
        with self.write():
            saved = self.saved()
            blocks = self.blocks()
            for row in rows:
                row = row.copy()
                row.pop("id",None)
                keys = duplicate_keys(row)
                seen = next((saved[k] for k in keys if k in saved),None)
                if seen is not None:
                    existing.append(seen)
                    continue
                if blocked(row,blocks):
                    stopped += 1
                    continue
                if preview:
                    lid = -1
                else:
                    stamp = now()
                    lid = self.db.execute("INSERT INTO leads(data,created,updated) VALUES (?,?,?)",
                                          (encode(row),stamp,stamp)).lastrowid
                    self._keys(lid,row)
                    self.event("Vistaði fyrirtæki",lid)
                for k in keys:
                    saved[k] = lid
                added.append(lid)
        return dict(added=len(added),duplicates=len(existing),blocked=stopped,
                    ids=added if not preview else [],existing=existing if not preview else [])

    def update(self,row,**changes):
        data = {**row,**changes}
        lid = data.pop("id")
        stage = data.pop("stage")
        for k in ("created","updated","rev"):
            data.pop(k,None)
        self._keys(lid,data)
        self.db.execute("UPDATE leads SET data=?,stage=?,rev=rev+1,updated=? WHERE id=?",
                        (encode(data),stage,now(),lid))
        return self.lead(lid)

