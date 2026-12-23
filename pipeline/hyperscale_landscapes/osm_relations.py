"""Water relations for a bundle (found in the US-NY Stage 5 check).

data/overpass/web.ql ends ``out tags geom(bbox)``. In Overpass's ``tags``
mode a relation is printed without its members, so a lake mapped as a
multipolygon relation (Cayuga Lake, Lansing) reaches the bundle with its tags
and no shape, and the web app drew the lake as land. The print was right: the
Python build fetches water itself.

``fill_water_relations`` fetches the whole outline of each such relation,
assembles its rings, clips them to the model area (plus a margin, so the
shore at the edge is not cut short) and stores closed rings as members, the
form web/js/data/overpass.js already draws. A clipped lake in several pieces
becomes one element per piece (extra pieces get negative ids), since the
browser gives every inner ring to every outer of a relation.

Used for New York bundles only: the Scottish bundles are not rebaked, so
their files (and 3MF hashes) are unchanged.
"""
from __future__ import annotations

import math

from shapely.geometry import LineString, MultiPolygon, Polygon, box
from shapely.ops import linemerge, polygonize, unary_union

MARGIN_M = 100.0
SIMPLIFY_DEG = 2e-6          # about 0.2 m
M_PER_DEG_LAT = 111_320.0


def is_water(tags: dict) -> bool:
    return tags.get("natural") == "water" or "water" in tags


def needs_fill(el: dict) -> bool:
    return (el.get("type") == "relation" and is_water(el.get("tags") or {})
            and not any(m.get("geometry") for m in el.get("members") or []))


def _rings(ways):
    lines = [LineString([(p["lon"], p["lat"]) for p in w]) for w in ways if len(w) >= 2]
    if not lines:
        return []
    return list(polygonize(linemerge(lines)))


def outline(rel: dict):
    """The relation's area from its member ways (role outer / inner)."""
    ways = {"outer": [], "inner": []}
    for m in rel.get("members") or []:
        g = [p for p in (m.get("geometry") or []) if p]
        if m.get("type") == "way" and g:
            ways["inner" if m.get("role") == "inner" else "outer"].append(g)
    outer = unary_union(_rings(ways["outer"]))
    inner = unary_union(_rings(ways["inner"]))
    return outer.difference(inner) if not inner.is_empty else outer


def _pts(coords):
    return [{"lat": round(y, 7), "lon": round(x, 7)} for x, y in coords]


def clipped_members(area, bb: dict, margin_m: float = MARGIN_M) -> list[list[dict]]:
    """One member list per piece of ``area`` inside the model bbox plus margin."""
    dlat = margin_m / M_PER_DEG_LAT
    dlon = margin_m / (M_PER_DEG_LAT * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2)))
    clip = box(bb["min_lon"] - dlon, bb["min_lat"] - dlat, bb["max_lon"] + dlon, bb["max_lat"] + dlat)
    a = area.intersection(clip).simplify(SIMPLIFY_DEG, preserve_topology=True)
    polys = [a] if isinstance(a, Polygon) else list(a.geoms) if isinstance(a, MultiPolygon) else \
        [g for g in getattr(a, "geoms", []) if isinstance(g, Polygon)]
    out = []
    for p in sorted((p for p in polys if not p.is_empty), key=lambda p: -p.area):
        out.append([{"type": "way", "ref": 0, "role": "outer", "geometry": _pts(p.exterior.coords)}]
                   + [{"type": "way", "ref": 0, "role": "inner", "geometry": _pts(r.coords)} for r in p.interiors])
    return out


def fill_water_relations(elements: list[dict], bb: dict, fetch) -> tuple[list[dict], list[dict]]:
    """Elements with each member-less water relation given clipped rings.
    ``fetch(query) -> Overpass JSON``. Returns (elements, report rows)."""
    todo = [e for e in elements if needs_fill(e)]
    if not todo:
        return elements, []
    ids = ",".join(str(e["id"]) for e in todo)
    full = {e["id"]: e for e in fetch(f"[out:json][timeout:180];rel(id:{ids});out geom;").get("elements", [])
            if e.get("type") == "relation"}
    out, report = [], []
    for e in elements:
        if not needs_fill(e):
            out.append(e)
            continue
        f = full.get(e["id"])
        pieces = clipped_members(outline(f), bb) if f else []
        report.append({"id": e["id"], "name": (e.get("tags") or {}).get("name"), "pieces": len(pieces),
                       "note": None if f else "relation not returned by Overpass"})
        if not pieces:
            out.append(e)          # left as it was (no shape inside the model)
            continue
        for i, members in enumerate(pieces):
            out.append({"type": "relation", "id": e["id"] if i == 0 else -(e["id"] * 100 + i),
                        "tags": e.get("tags") or {}, "members": members,
                        "filled": "whole outline fetched and clipped to the model (osm_relations.py)"})
    return out, report


def building_polygons(el: dict, drawn=()) -> list[list[list[tuple[float, float]]]]:
    """[[outer, courtyard, ...], ...] as (lon, lat) rings for a building mapped as a
    relation, its member ways joined end to end. An outer way already drawn as a
    building of its own (``drawn``: way ids) is left out, so nothing stands twice.
    web/js/data/overpass.js buildingPolygons() is the same rule."""
    from shapely.geometry import LineString
    from shapely.ops import linemerge, polygonize
    def rings(role):
        ls = [LineString([(p["lon"], p["lat"]) for p in m["geometry"] if p]) for m in el.get("members", [])
              if (m.get("role") or "outer") == role and m.get("geometry") and sum(bool(p) for p in m["geometry"]) >= 2 and not (role == "outer" and m.get("ref") in drawn)]
        if not ls:
            return []
        return list(polygonize(linemerge(ls) if len(ls) > 1 else ls))
    inner = rings("inner")
    return [[list(o.exterior.coords), *[list(i.exterior.coords) for i in inner if o.contains(i.representative_point())]] for o in rings("outer")]
