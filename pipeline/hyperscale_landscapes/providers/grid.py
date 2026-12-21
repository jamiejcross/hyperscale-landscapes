"""Shared parts of the grid layer (seven-layers brief, A): the substations
round a site and the connection queue at each.

The registers give a connection point's *name*, not its position, so an entry
is placed by matching that name to a mapped substation within GRID_M. The
place is the connection point, not the project's site, and every count is a
minimum: an entry whose name matches nothing mapped is left out and counted.
Generation and demand are never added together.
"""
from __future__ import annotations

import re

from . import network_osm as N
from . import site_layers as S

HIGH_KV, LOW_KV = 110, 33          # transmission and grid substations; primary substations
WORDS = r"\b(gsp|grid|supply|point|substation|sub|station|switching|switchyard|s/s|collector|bus|kv|the|power|primary)\b"
CAPTION = "Queue positions change weekly. An entry is placed at its connection point, found by name, so each count is a minimum."


def norm(name) -> str:
    """A connection point's name for matching: no voltages, no "GSP", no punctuation."""
    s = (name or "").lower().replace("&", " and ").replace("'", "")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"\d+(\.\d+)?(\s*/\s*\d+(\.\d+)?)*\s*k\.?v?\b", " ", s)
    s = re.sub(WORDS, " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def kv(tags) -> float:
    out = [float(v) / 1000 for v in re.findall(r"\d+(?:\.\d+)?", tags.get("voltage", "")) if float(v) >= 1000]
    return max(out, default=0.0)


def substations(osm: dict, bb: dict, names: dict | None = None) -> list[dict]:
    """The mapped substations of 33 kV and over as section features. ``names``
    gives a name to one the map leaves unnamed: {osm id: (name, why)}."""
    from shapely.geometry import Point
    out = []
    for e in osm["elements"]:
        t = e["tags"]
        v = kv(t)
        if t.get("power") != "substation" or v < LOW_KV or t.get("substation") in ("traction", "minor_distribution"):
            continue
        given = (names or {}).get(e["id"])
        name = given[0] if given else S.clean(t.get("name"))
        out.append({"type": "high" if v >= HIGH_KV else "primary", "id": e["id"], "name": name or f"Unnamed {v:g} kV substation", "named": bool(name), "kv": v,
                    "geom": S.lonlat_to_app(Point(e["lon"], e["lat"]), bb),
                    "fields": [["Voltage", f"{v:g} kV"], ["Operator", S.clean(t.get("operator"))], ["Name", given[1] if given else None]]})
    return out


def section(site: dict, bb: dict, subs: list[dict], entries: list[dict], place) -> dict:
    """The bundle section. ``entries`` are the register's; ``place(entry)``
    gives the matched substation feature, or None."""
    red, _ = S.site_shape(site, bb)
    at: dict = {}
    for e in entries:
        s = place(e)
        if s:
            at.setdefault(s["id"], []).append(e)
    by = {s["id"]: s for s in subs}
    groups = []
    for sid, es in at.items():
        s = by[sid]
        d, brg = S.direction(red, s["geom"])
        es.sort(key=lambda e: -(e["mw"] or 0))
        groups.append({"id": sid, "name": s["name"], "kv": s["kv"], "m": round(d), "bearing": round(brg), "entries": es})
        s["fields"].append(["In the connection queue", f"{len(es)} project{'s' if len(es) != 1 else ''}"])
    groups.sort(key=lambda g: g["m"])
    out = S.section(site, bb, ["high", "primary"], subs, search_m=N.GRID_M, arrows={"high", "primary"})
    every = [e for g in groups for e in g["entries"]]
    return {**out, "queue": groups, "totals": totals(every), "headroom": None, "caption": CAPTION}


def totals(every: list[dict]) -> dict:
    """Counts and MW not yet connected: demand and generation apart, always."""
    wait = [e for e in every if not e.get("built")]
    out = {"entries": len(every), "waiting": len(wait)}
    for side in ("demand", "generation"):
        es = [e for e in wait if e["side"] == side]
        big = max(es, key=lambda e: e["mw"] or 0, default=None)
        out[side] = {"entries": len(es), "mw": round(sum(e["mw"] or 0 for e in es), 1), "largest": big and {"name": big["name"], "mw": big["mw"]}}
    return out
