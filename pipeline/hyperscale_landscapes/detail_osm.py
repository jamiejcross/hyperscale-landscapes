"""The full map query (data/overpass/web.ql) over a detail ring: fetched as
side bands, split again when one times out, and joined by OSM id
(docs/claude-code-prompt-detail-ring-wide.md, Stage 1).

A site is always asked for at the widest ring, once; narrower rings are cut
from that. Every tile's reply is kept in the data cache by its query text.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path

from .context import M_PER_DEG_LAT
from .paths import data_dir
from .providers import DEFAULT_CACHE, overpass_query

PAD_MAX_M = 3000.0
MARGIN_M = 20.0            # the ring's pad is a whole number of cells, so a little wider than asked
MIN_TILE_M = 400.0


def ring_box(bb: dict, pad_m: float) -> tuple[float, float, float, float]:
    """(south, west, north, east) of the model bbox grown by ``pad_m``."""
    dlat = pad_m / M_PER_DEG_LAT
    dlon = pad_m / (M_PER_DEG_LAT * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2)))
    return bb["min_lat"] - dlat, bb["min_lon"] - dlon, bb["max_lat"] + dlat, bb["max_lon"] + dlon


def bands(bb: dict, box) -> list[tuple]:
    """The ring as four boxes round the model: south, north, west, east."""
    s, w, n, e = box
    return [(s, w, bb["min_lat"], e), (bb["max_lat"], w, n, e), (bb["min_lat"], w, bb["max_lat"], bb["min_lon"]), (bb["min_lat"], bb["max_lon"], bb["max_lat"], e)]


def tile_query(tile, box) -> str:
    """web.ql for features in ``tile``, their geometry given over the whole
    ring box, so that a feature in two tiles comes back the same from each."""
    q, f = (data_dir() / "overpass" / "web.ql").read_text(), lambda b: ",".join(f"{v:.6f}" for v in b)
    i = q.rindex("{{bbox}}")
    return (q[:i] + f(box) + q[i + 8:]).replace("{{bbox}}", f(tile))


def halves(tile) -> list[tuple]:
    s, w, n, e = tile
    if (n - s) > (e - w) * math.cos(math.radians((s + n) / 2)):
        m = (s + n) / 2
        return [(s, w, m, e), (m, w, n, e)]
    m = (w + e) / 2
    return [(s, w, n, m), (s, m, n, e)]


def _file(q: str, cache: Path) -> Path:
    return cache / f"{hashlib.sha256(q.encode()).hexdigest()[:20]}.json"


def fetch_tile(tile, box, cache: Path, ask) -> tuple[list, str]:
    """(elements, date of the map data) for a tile; a failed tile is split in two."""
    q = tile_query(tile, box)
    f = _file(q, cache)
    if f.exists():
        d = json.loads(f.read_text())
        return d["elements"], d["base"]
    try:
        if any(_file(tile_query(t, box), cache).exists() for t in halves(tile)):
            raise TimeoutError("timed out before: already split")
        d = ask(q)
        if d.get("remark"):                    # Overpass reports a time-out inside a successful reply
            raise RuntimeError(d["remark"])
    except Exception as e:
        if not re.search(r"tim(?:ed|e)[ -]?out|504|out of memory", str(e), re.I):      # refused or unreachable: more, smaller requests would make it worse
            raise
        if (tile[2] - tile[0]) * M_PER_DEG_LAT < 2 * MIN_TILE_M and (tile[3] - tile[1]) * M_PER_DEG_LAT < 2 * MIN_TILE_M:
            raise
        parts = [fetch_tile(t, box, cache, ask) for t in halves(tile)]
        return [e for els, _ in parts for e in els], min(b for _, b in parts)
    out = {"base": d["osm3s"]["timestamp_osm_base"], "elements": d["elements"]}
    cache.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f".{os.getpid()}.part")
    tmp.write_text(json.dumps(out, separators=(",", ":")))
    tmp.replace(f)
    return out["elements"], out["base"]


def cached_query(q: str, cache_dir=DEFAULT_CACHE) -> dict:
    """A small Overpass query, its reply kept beside the tiles."""
    f = Path(cache_dir) / "detail_osm" / f"q_{hashlib.sha256(q.encode()).hexdigest()[:20]}.json"
    if f.exists():
        return json.loads(f.read_text())
    d = overpass_query(q, timeout=240)
    if d.get("remark"):
        raise RuntimeError(d["remark"])
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d, separators=(",", ":")))
    return d


def merge(tiles: list[list]) -> list[dict]:
    """One of each feature, in a fixed order."""
    by = {(e["type"], e["id"]): e for els in tiles for e in els}
    return [by[k] for k in sorted(by)]


def fetch(bb: dict, cache_dir=DEFAULT_CACHE, ask=None) -> dict:
    """{"elements", "base", "box"}: the web query over the widest ring."""
    box = ring_box(bb, PAD_MAX_M + MARGIN_M)
    ask = ask or (lambda q: overpass_query(q, timeout=240, rounds=2))
    got = [fetch_tile(t, box, Path(cache_dir) / "detail_osm", ask) for t in bands(bb, box)]
    return {"elements": merge([els for els, _ in got]), "base": min(b for _, b in got), "box": box}
