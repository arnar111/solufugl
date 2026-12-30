"""Build a redistributable, offline business index from two open extracts.

Never merge a CRM into this file. Output is public data under ODbL 1.0.
"""
import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import shapely
from shapely import from_wkb
from shapely.geometry import Point
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from solufugl.categories import category
from solufugl.locale_is import (Problem, clean, company_key, email, host_of, phone, postal_code,
                                role_address, shared_site, website, words)

OUT = Path("solufugl/data")
SITE_IGNORE = set("""facebook.com m.facebook.com fb.me instagram.com linktr.ee visir.is map.is
    tripadvisor.com booking.com ja.is expedia.com google.com maps.google.com youtube.com x.com
    twitter.com linkedin.com icelandairhotels.com.preview web.archive.org google.is airbnb.com
    squarespace.com business.site wikipedia.org sites.google.com goo.gl""".split())
CITY = {
    "Hafnarfjarðarkaupstaður": "Hafnarfjörður", "Kópavogsbær": "Kópavogur",
    "Seltjarnarnesbær": "Seltjarnarnes", "Akureyrarbær": "Akureyri", "Reykjavíkurborg": "Reykjavík",
    "Garðabær": "Garðabær", "Mosfellsbær": "Mosfellsbær", "Grindavíkurbær": "Grindavík",
    "Akraneskaupstaður": "Akranes", "Hveragerðisbær": "Hveragerði", "Vestmannaeyjabær": "Vestmannaeyjar",
}
DUMMY = {"closed", "nafnlaust", "loka", "lokað", "private", "vacant", "hótel", "café", "restaurant",
         "veitingastaður", "shop", "test", "hotel", "unknown", "bar", "home", "tímabundið lokað", "íbúð"}


def short(s, n=150):
    return clean(str(s or "")[:n], n*2).lstrip("=+-@\t ").strip()


def valid(func, value):
    try:
        return func(value)
    except Problem:
        return ""


def distance(x1, y1, x2, y2):
    return math.hypot((x1-x2)*47000, (y1-y2)*111200)


def project(x, y, z=None):
    theta = math.radians(x + 19) * 0.9063
    r = 2965 - (y - 65) * 111.2
    return 280 + r * math.sin(theta), r * math.cos(theta) - 2740


def draw_land(geom):
    pieces = [geom] if geom.geom_type == "Polygon" else getattr(geom, "geoms", [])
    paths = []
    for p in pieces:
        if p.geom_type != "Polygon" or p.area < 2.2:
            continue
        pts = p.simplify(.68).exterior.coords
        paths.append("M" + " ".join(f"{x:.1f},{y:.1f}" for x,y in pts) + "Z")
    return "".join(paths)


def geography(osm):
    regions = {key: from_wkb(raw) for level, key, raw in osm["bounds"] if level == "5"}
    councils = {key: from_wkb(raw) for level, key, raw in osm["bounds"] if level == "6"}
    land = unary_union([from_wkb(raw) for raw in osm["coast"]]).buffer(0)
    if len(regions) != 8:
        raise ValueError("Expected all eight regions")
    paths = {}
    for name, region in regions.items():
        import numpy as np
        def project_points(xs, ys):
            theta = np.radians(xs + 19) * 0.9063
            r = 2965 - (ys - 65) * 111.2
            return 280 + r * np.sin(theta), r * np.cos(theta) - 2740
        shape = shapely.transform(region.intersection(land), project_points, interleaved=False)
        paths[name] = draw_land(shape)
        if not paths[name]:
            raise ValueError(f"Missing geometry for {name}")
    OUT.joinpath("regions.json").write_text(json.dumps(paths, ensure_ascii=False), "utf-8")
    for g in [*regions.values(), *councils.values()]:
        shapely.prepare(g)
    finder = shapely.STRtree(list(councils.values()))
    reference = {words(t):t for t,_,_ in osm["towns"]}
    reference.update({words(t):t for t in CITY.values()})
    reference.update({"reykjavik iceland":"Reykjavík", "reykjavikurborg":"Reykjavík", "vik i myrdal":"Vík",
                      "vestmannaeyjabaer":"Vestmannaeyjar", "rvk":"Reykjavík"})

    def locate(r):
        x, y = r["x"], r["y"]
        region = next((n for n,g in regions.items() if shapely.contains_xy(g, x, y)), "")
        if not region:
            return False
        r["region"] = region
        p = Point(x, y)
        idx = finder.query(p, predicate="within")
        council = list(councils)[idx[0]] if len(idx) else ""
        r["municipality"] = council
        town = reference.get(words(r["town"]))
        if not town:
            town = CITY.get(council, "")
        if not town:
            d, t = min((distance(x,y,a,b),name) for name,a,b in osm["towns"])
            town = t if d < 2200 else council.removeprefix("Sveitarfélagið ")
        if council in CITY and town not in (CITY[council], "Álftanes", "Hrísey", "Grundarhverfi", "Grímsey"):
            town = CITY[council]
        r["town"] = town or region
        r["x"], r["y"] = round(x, 5), round(y, 5)
        return True
    return locate


def first(p, key):
    return (p.get(key) or [""])[0] or ""


def overture(filename):
    with filename.open(encoding="utf-8") as src:
        for line in src:
            feat = json.loads(line)
            t = feat["properties"]
            a = first(t, "addresses") or {}
            if a.get("country") != "IS" or t.get("operating_status") not in {None, "open"}:
                continue
            if t.get("confidence", 0) < .55:
                continue
            tags = t.get("taxonomy") or {}
            cat = category(reversed(tags.get("hierarchy") or []))
            if not cat or tags.get("primary") in {"ev_charging_station","parking","parking_garage","atm"}:
                continue
            if t["sources"][0]["license"] not in {"CDLA-Permissive-2.0","Apache-2.0","CC0-1.0"}:
                raise ValueError("Check the licences before importing new sources")
            x, y = feat["geometry"]["coordinates"][:2]
            yield dict(id=feat["id"], name=t["names"]["primary"], x=x,y=y, cat=cat,
                       town=a.get("locality"), address=a.get("freeform"), zip=a.get("postcode"),
                       site=first(t,"websites"), email=first(t,"emails"), phone=first(t,"phones"),
                       dataset=t["sources"][0]["dataset"])


def sanitise(r):
    r["name"] = short(r["name"], 100)
    if (r["name"].casefold() in DUMMY or not company_key(r["name"]) or
        not re.search("[a-zA-Zá-öþæÁ-ÖÞÆ]", r["name"]) or "@" in r["name"]):
        return False
    r["address"] = short(r["address"], 100)
    r["zip"] = valid(postal_code, r["zip"])
    r["site"] = valid(website, str(r["site"] or "").split(";")[0])
    host = host_of(r["site"])
    if shared_site(r["site"]) or any(host == h or host.endswith("."+h) for h in SITE_IGNORE) or host.endswith(".example"):
        r["site"] = ""
    if r["site"]:
        p = urlsplit(r["site"])
        r["site"] = "https://" + p.netloc + p.path.rstrip("/")
    r["phone"] = valid(phone, (r["phone"] or "").split(";")[0])
    addr = valid(email, (r["email"] or "").split(";")[0])
    r["email"] = addr if role_address(addr, r["site"]) else ""
    return bool(r["site"] or r["phone"] or r["email"] or (r["address"] and r.get("id","").startswith(("node/", "way/"))))


def build():
    osm = json.loads(Path(".cache/osm.json").read_text("utf-8"))
    ov = Path(".cache/places.geojsonl")
    release = json.loads(Path(str(ov)+".state").read_text("utf-8"))["last_release"]
    locate = geography(osm)
    idx = defaultdict(list)
    records = []
    merged = 0
    for row in [*osm["data"], *overture(ov)]:
        if not sanitise(row) or not locate(row):
            continue
        key = company_key(row["name"])
        host = host_of(row["site"])
        keys = [("n",key)] + [(k,v) for k,v in (("h",host), ("p",row["phone"]), ("e",row["email"])) if v]
        twin = None
        for old in (o for k in keys for o in idx[k]):
            d = distance(old["x"],old["y"],row["x"],row["y"])
            same_name = company_key(old["name"]) == key
            same_domain = host and host_of(old["site"]) == host
            same_phone = old["phone"] and old["phone"] == row["phone"]
            same_addr = old["email"] and old["email"] == row["email"]
            if (same_name and (d < 180 or ((same_domain or same_phone or same_addr) and d < 600))
                    or same_name and (same_phone or same_addr) and old["town"] == row["town"] and (not row["address"] or not old["address"] or words(old["address"]) == words(row["address"]))
                    or (same_domain or same_phone or same_addr) and d < 100 and old["cat"] == row["cat"]
                    or (same_domain and same_phone and d < 100)):
                twin = old
                break
        if twin:
            merged += 1
            if "dataset" in row and not twin.get("gers"):
                twin["gers"] = row["id"]
                twin["dataset"] = row["dataset"]
                for k in ("site","phone","zip","address","email"):
                    if not twin[k]:
                        twin[k] = row[k]
                if not role_address(twin["email"], twin["site"]):
                    twin["email"] = ""
            continue
        for k in keys:
            idx[k].append(row)
        if "dataset" in row:
            row["gers"] = row["id"]
            row["id"] = "ov:" + row["id"]
        else:
            row["id"] = "osm:" + row["id"]
        records.append(row)
    columns = ["id","name","cat","region","town","municipality","zip","address","site","phone","email","x","y","gers","dataset"]
    records.sort(key=lambda r: (words(r["name"]), r["id"]))
    with (OUT / "island.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    meta = dict(osm=osm["timestamp"], overture=release, listings=len(records), merged=merged,
                osm_records=sum(r["id"].startswith("osm:") for r in records),
                ov_records=sum(bool(r.get("gers")) for r in records),
                sites=sum(bool(r["site"]) for r in records), roles=sum(bool(r["email"]) for r in records),
                domains=len(set(host_of(r["site"]) for r in records if r["site"])),
                categories=len(set(r["cat"] for r in records)),
                licence="https://opendatacommons.org/licenses/odbl/1-0/",
                attribution="© OpenStreetMap contributors, Geofabrik, Overture Maps Foundation og gagnaveitur hennar.")
    OUT.joinpath("meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False)+"\n","utf-8")
    print(meta)
    print(Counter(r["region"] for r in records))
    print(Counter(r["cat"] for r in records).most_common(10))


if __name__ == "__main__":
    build()

