"""Shared parts of the seven context layers (docs/claude-code-prompt-seven-layers.md):
nature, heritage, community, grid, connectivity, night lights, historic maps.
Screen and artefact only: the print never reads them.

A provider turns its source into *features* in the app frame (metres east and
north of the model's south-west corner, as web/js/geo.js):

    {"type", "id", "name", "fields": [[label, value], ...], "link"?, "geom": shapely}

and ``section`` makes the bundle section the web app draws (web/js/scene/
site-layers-math.js):

  * ``areas`` / ``points``: everything that meets the model plus its context
    apron (APRON_M). An area keeps its **whole** outline (``full``, lon/lat,
    simplified) and the part on the model (``clip``, app frame) for drawing;
  * ``nearest``: for every type, the nearest one to the site, or null when
    there is none within SEARCH_M: an empty result is a result;
  * ``edge``: what lies off the model, for the arrows at the slab edge.

Distances are measured from the application boundary where the site record has
one, else from the site's pin, and ``measured_from`` says which.
"""
from __future__ import annotations

import json
import math
import re
import time
import urllib.parse
from pathlib import Path

import numpy as np

from .arcgis import Client, bng_envelope, esri_polygon, rings_of
from .water_supply import _polygonal, app_frame, bearing_deg, bng_to_lonlat, edge_point, flat_rings, lonlat_to_app

APRON_M = 1600.0          # context.PAD_M
SEARCH_M = 5000.0         # the brief: "including 'none within 5 km'"
FULL_TOLERANCE_M = 25.0   # ASSUMED: simplification of a whole outline, as the supply catchments
CLIP_TOLERANCE_M = 2.0    # ASSUMED: simplification of the part drawn on the model
MAX_EDGE = 6              # arrows per type


def clean(v):
    s = re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""
    return None if s.lower() in ("", "none", "null", "n/a", "na") else s


def title(v) -> str:
    """A publisher's name for a place; one in capitals reads in lower case ("GARDEN WOOD": Garden Wood)."""
    s = re.sub(r"\bW(?i:ma)\b", "WMA", clean(v) or "Unnamed")         # Wildlife Management Area
    if s != s.upper():
        return s
    return " ".join(w if "." in w or re.match(r"^[IVX]+$", w) else re.sub(r"[A-Z]+", lambda m: m.group().capitalize(), w).replace("'S", "'s") for w in s.split())


def year_or_date(v):
    """ArcGIS epoch milliseconds (may be negative), or a plain year, as text."""
    if v is None or v == "":
        return None
    n = float(v)
    if 1000 <= n <= 2200:
        return str(int(n))
    import datetime as dt
    return (dt.date(1970, 1, 1) + dt.timedelta(days=n // 86_400_000)).isoformat()


def client(cache_dir, name: str, label: str, transport=None) -> Client:
    return Client(Path(cache_dir) / "site_layers" / f"{name}.jsonl", label, fetch=transport)


def lonlat_envelope(bb: dict, margin_m: float) -> tuple[float, float, float, float]:
    dlat = margin_m / 111_320
    dlon = margin_m / (111_320 * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2)))
    return bb["min_lon"] - dlon, bb["min_lat"] - dlat, bb["max_lon"] + dlon, bb["max_lat"] + dlat


def wfs(c: Client, base: str, typename: str, env, fields: list[str], page: int = 500) -> list[dict]:
    """Every feature whose *shape* meets the BNG envelope, as GeoJSON features.
    INTERSECTS, not bbox: a bbox filter compares envelopes, and returns whole
    seas for a site on a coast. Only the named fields are asked for."""
    x0, y0, x1, y1 = (f"{v:.1f}" for v in env)
    ring = f"{x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}"
    out = []
    while True:
        q = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": typename, "srsName": "EPSG:27700",
             "outputFormat": "application/json", "propertyName": ",".join([*fields, "the_geom"]), "sortBy": fields[0],
             "cql_filter": f"INTERSECTS(the_geom,POLYGON(({ring})))", "count": page, "startIndex": len(out)}
        d = c.get_json(base + "?" + urllib.parse.urlencode(q))
        got = d.get("features") or []
        out += got
        total = d.get("numberMatched", d.get("totalFeatures"))
        if not got or (len(out) >= total if isinstance(total, int) else len(got) < page):
            return out


def query_unpaged(c: Client, layer_url: str, env, fields: str, key: str, sr: int = 27700, where: str = "1=1", extra: dict | None = None) -> list[dict]:
    """For ArcGIS services that refuse resultOffset: one request, and where the
    reply says it was cut short, the box is split in four and each asked again.
    Rows are kept once by ``key``."""
    x0, y0, x1, y1 = env
    fmt = "{:.1f}" if sr == 27700 else "{:.6f}"
    q = {"f": "json", "where": where, "outFields": fields, "returnGeometry": "true", "geometry": ",".join(fmt.format(v) for v in env),
         "geometryType": "esriGeometryEnvelope", "inSR": sr, "outSR": sr, "spatialRel": "esriSpatialRelIntersects", **(extra or {})}
    d = c.get_json(layer_url + "/query?" + urllib.parse.urlencode(q))
    rows = d.get("features") or []
    if d.get("exceededTransferLimit"):
        if max(x1 - x0, y1 - y0) < (10 if sr == 27700 else 1e-4):
            raise RuntimeError(f"{layer_url}: too many records in one place")
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        rows = [r for e in ((x0, y0, mx, my), (mx, y0, x1, my), (x0, my, mx, y1), (mx, my, x1, y1))
                for r in query_unpaged(c, layer_url, e, fields, key, sr, where, extra)]
    seen: dict = {}
    for r in rows:
        seen.setdefault((r["attributes"][key], json.dumps(r.get("geometry"), sort_keys=True)), r)
    return list(seen.values())


def bng_to_app(geom, bb):
    return lonlat_to_app(bng_to_lonlat(geom), bb)


def esri_shape(f: dict):
    """An Esri JSON feature's geometry as shapely (point, multipoint or polygon)."""
    from shapely.geometry import MultiPoint, Point
    g = f.get("geometry") or {}
    if "x" in g:
        return Point(g["x"], g["y"]) if g["x"] not in (None, "NaN") else Point()
    if "points" in g:
        return MultiPoint(g["points"])
    return esri_polygon(rings_of(f))


def valid(g):
    from shapely import make_valid
    return g if g.is_valid else _polygonal(make_valid(g)) if "Polygon" in g.geom_type else make_valid(g)


def site_shape(site: dict, bb: dict):
    """(geometry in the app frame, what it is) that distances are measured from."""
    from shapely.geometry import Point, box, shape
    p = site["properties"]
    rl = (p.get("massing") or {}).get("red_line") or {}
    if rl.get("geometry"):
        return valid(lonlat_to_app(shape(rl["geometry"]), bb)), "the application boundary"
    if p.get("location"):
        return lonlat_to_app(Point(*p["location"][:2]), bb), "the site's pin (no boundary on record)"
    _, W, H = app_frame(bb)
    return box(0, 0, W, H).centroid, "the middle of the model (no site position on record)"


def direction(red, g) -> tuple[float, float]:
    """(distance in m, bearing in degrees) from the site to the nearest part of g; 0 where they meet."""
    from shapely.ops import nearest_points
    d = red.distance(g)
    a, b = nearest_points(red, g) if d > 0 else (red.centroid, g.representative_point())
    return d, bearing_deg(b.x - a.x, b.y - a.y)


def edge_at(W, H, x, y) -> tuple[float, float]:
    """Where the line from the model's middle to (x, y) leaves the model."""
    return edge_point(W, H, bearing_deg(x - W / 2, y - H / 2))


def merged(feats: list[dict]) -> list[dict]:
    """One feature for each (type, id): a site mapped in several parts is one site."""
    from shapely.ops import unary_union
    groups: dict = {}
    for f in feats:
        groups.setdefault((f["type"], f["id"]), []).append(f)
    out = []
    for g in groups.values():
        out.append(g[0] if len(g) == 1 else {**g[0], "geom": unary_union([x["geom"] for x in g])})
    return out


def section(site: dict, bb: dict, types: list[str], feats: list[dict], *, search_m: float = SEARCH_M, reach_m: float = APRON_M,
            full: bool = True, arrows: set | None = None) -> dict:
    """The bundle section for a set of features (see the module's docstring).
    ``full=False`` leaves out whole outlines (class drapes); ``arrows`` limits
    the types that get edge arrows; ``reach_m`` is how far beyond the model a
    feature is kept."""
    from shapely.geometry import box
    _, W, H = app_frame(bb)
    slab = box(0, 0, W, H)
    keep = slab.buffer(reach_m, join_style=2)
    red, measured = site_shape(site, bb)
    to_lonlat = lambda x, y: [round(bb["min_lon"] + x / W * (bb["max_lon"] - bb["min_lon"]), 6),   # noqa: E731
                              round(bb["min_lat"] + y / H * (bb["max_lat"] - bb["min_lat"]), 6)]
    areas, points, edge, nearest, counts = [], [], [], {}, {}
    for t in types:
        nearest[t], counts[t] = None, {"on_model": 0, "near": 0}
        mine = []
        for f in (x for x in merged(feats) if x["type"] == t):
            g = f["geom"]
            if g.is_empty:
                continue
            d, brg = direction(red, g)
            if d <= search_m:
                mine.append((d, brg, f))
        mine.sort(key=lambda m: m[0])
        if mine:
            d, brg, f = mine[0]
            nearest[t] = {"name": f["name"], "m": round(d), "bearing": round(brg), "id": f["id"]}
        off = []
        for d, brg, f in mine:
            g, on = f["geom"], f["geom"].intersects(slab)
            near = on or g.intersects(keep)
            if not on:
                off.append((d, brg, f))
            if not near:
                continue
            counts[t]["on_model" if on else "near"] += 1
            rec = {"type": t, "id": f["id"], "name": f["name"], "fields": [[k, v] for k, v in f.get("fields", []) if v not in (None, "")],
                   **({"link": f["link"]} if f.get("link") else {}), **({"category": f["category"]} if f.get("category") else {}), "m": round(d), "bearing": round(brg)}
            if "Polygon" in g.geom_type:
                clip = _polygonal(g.intersection(slab))
                clip = _polygonal(clip.simplify(CLIP_TOLERANCE_M, preserve_topology=True)) if not clip.is_empty else clip
                rec["area_ha"] = round(g.area / 1e4, 2)
                rec["extends"] = bool(on and g.difference(slab).area > 1.0)
                rec["clip"] = flat_rings(clip, 1)
                if full:
                    simple = g.simplify(FULL_TOLERANCE_M, preserve_topology=True)
                    from shapely import transform
                    ll = transform(simple, lambda c: np.column_stack((bb["min_lon"] + c[:, 0] / W * (bb["max_lon"] - bb["min_lon"]),
                                                                      bb["min_lat"] + c[:, 1] / H * (bb["max_lat"] - bb["min_lat"]))))
                    rec["full"] = flat_rings(_polygonal(ll), 5)
                if rec["extends"]:
                    rest = g.difference(slab)
                    big = max(getattr(rest, "geoms", [rest]), key=lambda p: p.area)
                    ex, ey = edge_at(W, H, big.centroid.x, big.centroid.y)
                    rec["continues"] = {"bearing": round(bearing_deg(big.centroid.x - W / 2, big.centroid.y - H / 2)), "app": [round(ex, 1), round(ey, 1)]}
                if on or full:
                    areas.append(rec)
            else:
                p = g.representative_point()
                rec["app"], rec["lonlat"] = [round(p.x, 1), round(p.y, 1)], to_lonlat(p.x, p.y)
                rec["in_bbox"] = bool(on)
                if not on:                       # the pin stands on the slab edge, on the bearing from the model's middle
                    rec["edge_bearing"], rec["outside_m"] = round(bearing_deg(p.x - W / 2, p.y - H / 2), 1), round(slab.distance(p))
                points.append(rec)
        if arrows is None or t in arrows:
            for d, brg, f in off[:MAX_EDGE]:
                from shapely.ops import nearest_points
                q = nearest_points(slab, f["geom"])[1]
                ex, ey = edge_at(W, H, q.x, q.y)
                edge.append({"type": t, "name": f["name"], "m": round(d), "bearing": round(brg), "app": [round(ex, 1), round(ey, 1)]})
    return {"fetched": time.strftime("%Y-%m-%d"), "measured_from": measured, "search_m": search_m, "nearest": nearest, "counts": counts,
            "areas": areas, "points": points, "edge": edge,
            "tolerances_m": {"clip": CLIP_TOLERANCE_M, "full": FULL_TOLERANCE_M}}


def class_drape(bb: dict, feats: list[dict], tolerance_m: float = 4.0) -> list[dict]:
    """[{"c": class, "clip": rings}] for features carrying a class ``c``, dissolved by class on the model."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    _, W, H = app_frame(bb)
    slab, by = box(0, 0, W, H), {}
    for f in feats:
        g = _polygonal(f["geom"].intersection(slab))
        if not g.is_empty:
            by.setdefault(f["c"], []).append(g)
    return [{"c": c, "share": round(u.area / (W * H), 4), "clip": flat_rings(_polygonal(u.simplify(tolerance_m, preserve_topology=True)), 1)}
            for c, gs in sorted(by.items()) for u in [_polygonal(unary_union(gs))]]


def source(publisher: str, title: str, url: str, licence: str, attribution: str, *, published=None, n=None, **more) -> dict:
    return {"publisher": publisher, "title": title, "service": url, "licence": licence, "attribution": attribution,
            **({"published": published} if published else {}), **({"features": n} if n is not None else {}), "retrieved": time.strftime("%Y-%m-%d"), **more}


def load_site(site_id: str) -> dict:
    from ..paths import data_dir
    return json.loads((data_dir() / "sites" / f"{site_id}.geojson").read_text())


def guard_us(site: dict) -> None:
    """Nothing is fetched, baked or drawn for a Tier A site; a public New York
    site also needs the release gate clear (indigenous.py, release_gate.py)."""
    from .. import indigenous
    from ..release_gate import assert_public_ok
    if indigenous.is_tier_a(site["properties"]):
        raise SystemExit(f"{site['properties'].get('id')}: Tier A: no layer is fetched")
    assert_public_ok(site["properties"])


__all__ = ["bng_envelope"]
