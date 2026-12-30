"""Read-only open catalogue. CRM data is kept in a separate SQLite file."""
import csv
import io
import json
import re
from collections import Counter
from functools import lru_cache
from importlib.resources import files

from .categories import GROUP, GROUPS, matching_labels
from .locale_is import Problem, clean, company_key, host_of, number, shared_site, words

DATA = files("solufugl").joinpath("data")
META = json.loads(DATA.joinpath("meta.json").read_text("utf-8"))
PLACES = {
    "rvk": "reykjavik", "reykjavikur": "reykjavik", "reykjavikurborg": "reykjavik",
    "kopavogi": "kopavogur", "gardabae": "gardabaer", "mosfellsbae": "mosfellsbaer",
    "hafnarfirdi": "hafnarfjordur", "selfossi": "selfoss", "akureyrar": "akureyri",
    "akranesi": "akranes", "husavik": "husavik", "isafirdi": "isafjordur",
    "egilsstodum": "egilsstadir", "reykjanesbae": "reykjanesbaer", "vestmannaeyjum": "vestmannaeyjar",
    "sudurlandi": "sudurland", "vesturlandi": "vesturland", "austurlandi": "austurland",
    "nordurlandi": "nordurland", "sudurnesjum": "sudurnes", "vestfjordum": "vestfirdir",
    "hofudborgarsvaedinu": "hofudborgarsvaedid", "hofudborgarsvaedi": "hofudborgarsvaedid"
}
SYNONYMS = {"gisting": "Gisting og ferðaþjónusta", "matstadir": "Matur og drykkur"}


def origin(row):
    rid = row.get("id", "")
    if rid.startswith("osm:"):
        return "https://www.openstreetmap.org/" + rid[4:]
    return "https://explore.overturemaps.org/" if row.get("gers") else ""


def identity(row):
    """Use a company website to avoid multiple pitches to different outlets."""
    site = row.get("site", "")
    if site and not shared_site(site):
        return "web:" + host_of(site)
    if row.get("email"):
        return "mail:" + row["email"].lower()
    return "name:" + company_key(row["name"]) + ":" + words(row.get("town"))


def duplicate_keys(row):
    keys = {identity(row)}
    for k in ("kt", "email", "ref"):
        if row.get(k):
            keys.add(k+":"+str(row[k]).casefold())
    if row.get("id") and isinstance(row["id"], str):
        keys.add("ref:"+row["id"].lower())
    name = company_key(row["name"])
    if name and row.get("town"):
        keys.add("name:" + name + ":" + words(row["town"]))
    return keys


def as_lead(row):
    return {**row, "ref":row["id"], "source":origin(row),
            "source_label": ("OpenStreetMap" if row["id"].startswith("osm:") else "Overture Maps")
                            + (" · Overture Maps" if row["id"].startswith("osm:") and row.get("gers") else "")}


class Directory:
    def __init__(self):
        self.rows = {}
        self.index = []
        self.regions, self.cats, self.towns = Counter(), Counter(), Counter()
        source = DATA.joinpath("island.csv")
        self.contacts_included = source.is_file()
        if not self.contacts_included:
            source = DATA.joinpath("fyrirtaeki.csv")
        content = source.read_bytes().decode("utf-8-sig")
        for row in csv.DictReader(io.StringIO(content)):
            row["x"] = float(row["x"])
            row["y"] = float(row["y"])
            self.rows[row["id"]] = row
            self.regions[row["region"]] += 1
            self.towns[row["town"]] += 1
            self.cats[row["cat"]] += 1
            site = host_of(row["site"])
            place = words(" ".join(row[k] for k in ("town","zip","region","municipality")))
            label = words(row["name"])
            hay = " ".join([label, words(row["cat"]), place, words(row["address"]), words(site)])
            rank = (bool(row["site"]) * 5 + bool(row["phone"]) * 2 +
                    bool(row["email"]) * 4 + bool(row["address"]) + bool(row["zip"]) +
                    (row["id"].startswith("osm:") and bool(row["gers"])) * 3)
            self.index.append((row, hay, place, label, rank, identity(row), duplicate_keys(row)))
        self.index.sort(key=lambda x: (-x[4], x[3]))
        if len(self.rows) != META["listings"]:
            raise RuntimeError("Skrá og lýsigögn stemma ekki.")

    def get(self, ref):
        if ref not in self.rows:
            raise Problem("Færslan fannst ekki í fyrirtækjaskrá Sölufugls.")
        return as_lead(self.rows[ref])

    def options(self):
        return dict(meta={**META, "contacts_included":self.contacts_included}, regions=self.regions, towns=self.towns, categories=self.cats,
                    groups={g: sorted(k for k, grp in GROUP.items() if grp == g) for g in GROUPS})

    def search(self, args, saved=None):
        q, where, cat, region, has = (words(clean(args.get(k),120)) for k in ("q","place","cat","region","has"))
        limit, offset = number(args.get("limit", 30), 1, 100), number(args.get("offset",0), 0, 50000)
        unique = args.get("unique", True)
        if not isinstance(unique, bool):
            raise Problem("Veldu hvort sameina eigi starfsstöðvar.")
        if has not in {"","site","phone","email","missing","new"}:
            raise Problem("Óþekkt sía.")
        if where in {"island", "islandi", "allt landid"}:
            where = ""
        # Recognise simple natural-language queries, also without diacritics.
        if not where:
            loc = re.fullmatch(r"(.+?) (?:a|i) (.+)", q)
            if loc and (matching_labels(loc[1]) or loc[1] in SYNONYMS):
                q, where = loc.groups()
        where = PLACES.get(where, where)
        label_set = matching_labels(cat)
        query_labels = matching_labels(q)
        if q in SYNONYMS:
            query_labels = {label for label,g in GROUP.items() if g == SYNONYMS[q]}
        if cat and not label_set:
            raise Problem("Atvinnugreinin fannst ekki. Prófaðu frjálsa leit.")
        if region and not any(words(r) == region for r in self.regions):
            raise Problem("Landshlutinn fannst ekki.")
        terms = [PLACES.get(t, t) for t in q.split()]
        saved = saved or {}
        hits = []
        seen = set()
        for row, hay, place, label, rank, key, keys in self.index:
            if where and (where not in place or (where.isdigit() and row["zip"] != where)):
                continue
            if label_set and row["cat"] not in label_set:
                continue
            if q and row["cat"] not in query_labels and (query_labels or not all(t in hay for t in terms)):
                continue
            if region and words(row["region"]) != region:
                continue
            if has in ("email","phone","site") and not row[has] or has == "missing" and row["site"]:
                continue
            saved_id = next((saved[k] for k in keys if k in saved), None)
            if has == "new" and saved_id:
                continue
            if unique and key in seen:
                continue
            seen.add(key)
            hits.append((row, label, rank, saved_id))
        if args.get("sort") == "name":
            hits.sort(key=lambda x:x[1])
        elif args.get("sort") == "town":
            hits.sort(key=lambda x:(x[0]["town"],x[1]))
        elif q and not query_labels:
            hits.sort(key=lambda x:(x[1] != q, not x[1].startswith(q), -x[2], x[1]))
        counts = Counter(r[0]["region"] for r in hits)
        return {
            "total":len(hits), "regions":dict(counts), "offset":offset,
            "sites":sum(bool(r[0]["site"]) for r in hits),
            "emails":sum(bool(r[0]["email"]) for r in hits),
            "rows":[{**as_lead(r),"saved":saved_id} for r,_,_,saved_id in hits[offset:offset+limit]],
            "attribution":META["attribution"], "licence":META["licence"],
        }


@lru_cache(maxsize=1)
def directory():
    return Directory()

