"""Extract the minimum needed for the directory. Requires osmium and shapely only at build time."""
import json
import sys
from pathlib import Path

import osmium
from shapely import from_wkb, to_wkb
from shapely.geometry import LineString
from shapely.ops import polygonize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from solufugl.categories import category

FILE = Path(".cache/iceland.osm.pbf")
TAGS = ("amenity", "tourism", "shop", "craft", "office", "leisure", "healthcare")
factory = osmium.geom.WKBFactory()


def selected(t):
    if t.get("access") == "private" or t.get("disused") == "yes" or not t.get("name"):
        return ""
    for k in TAGS:
        v = (t.get(k) or "").split(";")[0]
        if not v or v in {"no", "vacant", "closed", "abandoned", "empty", "disused"}:
            continue
        c = category([v, k] if k in ("shop", "craft") or (k == "office" and v == "yes") else [v])
        if c:
            return c
    return ""


def extract():
    data, bounds, towns, shoreline = [], [], [], []
    with osmium.io.Reader(str(FILE)) as r:
        timestamp = r.header().get("osmosis_replication_timestamp")
    objects = (osmium.FileProcessor(str(FILE)).with_locations()
               .with_areas(osmium.filter.TagFilter(("boundary", "administrative")))
               .with_filter(osmium.filter.KeyFilter(*TAGS, "place", "boundary", "natural")))
    for o in objects:
        tags = o.tags
        if o.is_area():
            if tags.get("boundary") == "administrative" and tags.get("admin_level") in {"5", "6"}:
                geom = from_wkb(factory.create_multipolygon(o))
                if not geom.is_valid:
                    geom = geom.buffer(0)
                bounds.append([tags["admin_level"], tags["name"], to_wkb(geom, hex=True)])
            continue
        if o.is_way() and tags.get("natural") == "coastline":
            pts = [(n.lon, n.lat) for n in o.nodes if n.location.valid()]
            if len(pts) >= 2:
                shoreline.append(LineString(pts))
        if o.is_node() and tags.get("place") in {"city", "town", "village", "hamlet"} and tags.get("name"):
            towns.append([tags["name"], o.location.lon, o.location.lat])
        c = selected(tags)
        if not c:
            continue
        if o.is_node():
            x, y = o.location.lon, o.location.lat
            kind = "node"
        elif o.is_way():
            points = [(n.lon, n.lat) for n in o.nodes if n.location.valid()]
            if not points:
                continue
            x, y = (sum(a) / len(a) for a in zip(*points))
            kind = "way"
        else:
            continue
        data.append(dict(
            id=f"{kind}/{o.id}", name=tags["name"], cat=c,
            site=tags.get("website") or tags.get("contact:website") or "",
            phone=tags.get("phone") or tags.get("contact:phone") or "",
            email=tags.get("email") or tags.get("contact:email") or "",
            address=" ".join([tags.get("addr:street", ""), tags.get("addr:housenumber", "")]).strip(),
            zip=tags.get("addr:postcode", ""), town=tags.get("addr:city", ""),
            x=x, y=y
        ))
    print(len(data), "listings", len(towns), "towns", len(bounds), "boundaries")
    print([name for level, name, _ in bounds if level == "5"])
    shapes = sorted(polygonize(shoreline), key=lambda p: p.area, reverse=True)
    print("Polygon areas", [round(p.area, 4) for p in shapes[:8]])
    if not shapes or shapes[0].area < 10:
        raise ValueError("Shoreline was incomplete")
    coast = [to_wkb(p, hex=True) for p in shapes if p.area > 0.001]
    Path(".cache/osm.json").write_text(json.dumps(dict(
        data=data, towns=towns, bounds=bounds, coast=coast, timestamp=timestamp
    ), ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    extract()

