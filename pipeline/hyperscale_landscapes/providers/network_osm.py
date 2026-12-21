"""OpenStreetMap's substations, data centres and telephone exchanges round a
site, shared by the grid and connectivity layers. The public servers are often
full, so each region is asked for once, kept in the data cache, and cut to each
site here. The date of the map data is recorded: a mirror can be months behind.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from . import DEFAULT_CACHE, overpass_query
from . import site_layers as S

GRID_M = 15_000          # ASSUMED: the brief's search radius for the grid
CONNECT_M = 25_000       # ASSUMED: the brief's search radius for connectivity
# south, west, north, east: every curated site with CONNECT_M round it
REGIONS = {"GB-SCT": (54.60, -6.60, 58.20, -1.60), "US-NY": (42.05, -79.40, 43.60, -73.30)}
QUERIES = {
    "power": 'nwr["power"="substation"]["voltage"~"[0-9]{5}"]',
    "telecom": 'nwr["telecom"~"^(data_center|data_centre|exchange)$"]({b});nwr["building"~"^(data_center|data_centre)$"]({b});nwr["man_made"="data_center"]',
}
KEEP = ("name", "voltage", "substation", "operator", "ref", "telecom", "building", "man_made", "power", "frequency", "disused", "construction", "proposed", "start_date")
TEXT = "© OpenStreetMap contributors, ODbL."


def middle(site: dict) -> tuple[float, float]:
    """(lon, lat) of the site: its pin, or the middle of the model."""
    p = site["properties"]
    if p.get("location"):
        return tuple(p["location"][:2])
    b = p["model_bbox"]
    return (b["min_lon"] + b["max_lon"]) / 2, (b["min_lat"] + b["max_lat"]) / 2


def region(name: str, what: str, cache_dir=DEFAULT_CACHE, ask=None) -> dict:
    """{"elements": [{"id", "lon", "lat", "tags"}], "base": the map data's date} for a whole region."""
    f = Path(cache_dir) / "network_osm" / f"{name}_{what}.json"
    if ask is None and f.exists():
        return json.loads(f.read_text())
    b = ",".join(map(str, REGIONS[name]))
    q = f"[out:json][timeout:170];({QUERIES[what].replace('({b})', f'({b})')}({b}););out tags center;"
    d = (ask or (lambda q: overpass_query(q, timeout=200)))(q)
    if d.get("remark"):                 # Overpass reports a time-out inside a successful reply
        raise RuntimeError(f"Overpass: {d['remark']}")
    out = {"base": (d.get("osm3s") or {}).get("timestamp_osm_base"), "elements": []}
    for e in d["elements"]:
        c = e.get("center") or e
        if "lat" in c:
            out["elements"].append({"id": f"{e['type'][0]}{e['id']}", "lon": round(c["lon"], 6), "lat": round(c["lat"], 6), "tags": {k: v for k, v in e.get("tags", {}).items() if k in KEEP}})
    if ask is None:
        if not out["elements"]:
            raise RuntimeError(f"Overpass: nothing returned for {name} {what}")
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f".{os.getpid()}.part")
        tmp.write_text(json.dumps(out))
        tmp.replace(f)
    return out


def fetch(site: dict, what: str, radius_m: float, cache_dir=DEFAULT_CACHE, ask=None) -> dict:
    """The region's elements within ``radius_m`` of the site."""
    lon, lat = middle(site)
    d = region(site["properties"].get("region") or "GB-SCT", what, cache_dir, ask)
    kx, ky = 111_320 * math.cos(math.radians(lat)), 111_320
    near = [e for e in d["elements"] if math.hypot((e["lon"] - lon) * kx, (e["lat"] - lat) * ky) <= radius_m]
    return {"base": d["base"], "elements": near}


def source(d: dict, title: str, n: int) -> dict:
    return S.source("OpenStreetMap contributors", title, "https://overpass-api.de/", "Open Database Licence 1.0", TEXT, n=n, published=(d.get("base") or "")[:10] or None)


if __name__ == "__main__":
    import sys
    for name in sys.argv[1:] or REGIONS:
        for what in QUERIES:
            d = region(name, what)
            print(name, what, len(d["elements"]), d["base"], flush=True)
