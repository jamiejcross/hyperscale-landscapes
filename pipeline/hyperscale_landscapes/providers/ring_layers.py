"""The site layers that reach across the detail ring (JC, 28 Dec 2026): what
lies past the model, kept beside each layer's own part on the model, which is
never changed.

  * ``community.drapes.simd.ring`` and ``connectivity.drapes.gigabit.ring``:
    {"reach_m": [x0, y0, x1, y1], "classes": [{"c", "share", "clip"}]};
  * ``community.ring_areas``: every community council in reach, with its outline;
  * ``night_lights``: its own grid of cells, made wider from the cuts already saved
    (viirs.widen: nothing is fetched), in its latest year only.

The reach is the ring's own box, model included, in app metres. Shapes are
cut a little past it, so that no cut edge is drawn. Screen only, as the ring
is. A site with no ring (killean-cowal) keeps its layers on the model.

Community councils need the downloaded national file, as community_uk.py:
COMMUNITY_COUNCILS_GEOJSON names it. Run this again if a ring's width changes.
"""
from __future__ import annotations

import os
import zipfile
from pathlib import Path

from . import DEFAULT_CACHE
from . import community_uk as U
from . import connectivity as K
from . import site_layers as S
from .downloads import cached_file
from .water_supply import _polygonal, app_frame, flat_rings

PAST_M = 60.0             # cut this far past the ring, out of sight
DRAPE_TOLERANCE_M = 8.0   # ASSUMED: simplification of the class areas in the ring
LINE_TOLERANCE_M = 4.0    # ASSUMED: and of the council outlines


def reach(bundle: dict) -> tuple[float, float, float, float] | None:
    """The ring's box in app metres (x0, y0, x1, y1), or None where there is no ring."""
    d, bb = bundle.get("detail"), bundle["bbox"]
    if not d:
        return None
    to_xy, _, _ = app_frame(bb)
    b = d["bbox"]
    (x0, x1), (y0, y1) = to_xy([b["min_lon"], b["max_lon"]], [b["min_lat"], b["max_lat"]])
    return float(x0), float(y0), float(x1), float(y1)


def margin(bb: dict, r) -> float:
    """How far the ring reaches past the model, at its widest."""
    _, W, H = app_frame(bb)
    return max(-r[0], -r[1], r[2] - W, r[3] - H)


def class_ring(r, feats: list[dict], tolerance_m: float = DRAPE_TOLERANCE_M) -> dict:
    """The class areas over the ring's box. Neighbouring classes are simplified
    together, so that their shared edges stay shared: no slivers between them."""
    from shapely import coverage_simplify
    from shapely.geometry import box
    from shapely.ops import unary_union
    whole, cut, by = box(*r), box(*r).buffer(PAST_M, join_style=2), {}
    for f in feats:
        if f["geom"].intersects(cut):
            by.setdefault(f["c"], []).append(f["geom"])
    cs = sorted(by)
    joined = [_polygonal(unary_union(by[c])) for c in cs]
    simple = coverage_simplify(joined, tolerance_m) if joined else []
    out = []
    for c, g, s in zip(cs, joined, simple):
        clip = _polygonal(S.valid(s).intersection(cut))
        share = g.intersection(whole).area / whole.area
        if share > 0 and not clip.is_empty:
            out.append({"c": c, "share": round(share, 4), "clip": ints(clip)})
    return {"reach_m": [round(v, 1) for v in r], "classes": out}


def ints(g) -> list:
    """flat_rings to the metre, as whole numbers (the ring is drawn at about a pixel a metre)."""
    return [[[int(v) for v in ring] for ring in part] for part in flat_rings(g, 0)]


def deprivation(bb: dict, r, cache_dir=DEFAULT_CACHE, transport=None) -> dict:
    c = S.client(cache_dir, "community_uk_v1", "Scottish statistics", transport)
    rows, _ = c.query(U.SIMD, S.bng_envelope(bb, margin(bb, r) + PAST_M), extra={"outFields": "datazone,decilev2", "geometryPrecision": 1})
    return class_ring(r, [{"c": int(f["attributes"]["decilev2"]), "geom": S.valid(S.bng_to_app(S.valid(S.esri_shape(f)), bb))} for f in rows])


def gigabit(bb: dict, r, cache_dir=DEFAULT_CACHE) -> dict:
    oa, _ = K.coverage(cache_dir)
    f = Path(cache_dir) / "nrs" / "output-area-2022-mhw.zip"
    cached_file(K.AREAS, f, "NRS output areas")
    with zipfile.ZipFile(f) as z:
        shp, dbf = (z.read(next(n for n in z.namelist() if n.lower().endswith(e))) for e in (".shp", ".dbf"))
    shapes = K.read_shapes(shp, dbf, S.bng_envelope(bb, margin(bb, r) + PAST_M))
    return class_ring(r, [{"c": K.band(oa[code][1]), "geom": S.valid(S.bng_to_app(S.valid(S.esri_polygon(rings)), bb))} for code, rings in shapes if code in oa])


def councils(bb: dict, r, path: str) -> list[dict]:
    """[{"type", "id", "name", "ring_ha", "clip"}]: the councils in reach, the largest part first."""
    from shapely.geometry import box
    whole, cut, out = box(*r), box(*r).buffer(PAST_M, join_style=2), []
    for a in U.hub_councils(path, bb):
        inside = a["geom"].intersection(whole).area
        if inside <= 1:
            continue
        clip = _polygonal(S.valid(a["geom"].simplify(LINE_TOLERANCE_M, preserve_topology=True)).intersection(cut))
        out.append({"type": "council", "id": a["id"], "name": a["name"], "ring_ha": round(inside / 1e4, 1), "clip": ints(clip)})
    return sorted(out, key=lambda a: -a["ring_ha"])


def add(bundle: dict, site: dict, cache_dir=DEFAULT_CACHE) -> dict:
    """Add or refresh the parts of the site layers that reach across the ring.
    Everything else in those sections is kept as it is."""
    from . import viirs
    bb, r = bundle["bbox"], reach(bundle)
    if "night_lights" in bundle:
        bundle["night_lights"] = viirs.widen(bundle["night_lights"], bb, margin(bb, r) if r else S.APRON_M, cache_dir)
    com, con = bundle.get("community") or {}, bundle.get("connectivity") or {}
    simd, giga = (com.get("drapes") or {}).get("simd"), (con.get("drapes") or {}).get("gigabit")
    if not simd and not giga:
        return bundle                       # New York: its own layers stay on the model
    for d in (simd, giga):
        if d:
            d.pop("ring", None)
    com.pop("ring_areas", None)
    if not r:
        return bundle
    path = os.environ.get("COMMUNITY_COUNCILS_GEOJSON")
    if "council" in com.get("nearest", {}) and not path:
        raise SystemExit("community councils across the ring need the downloaded national file: name it in COMMUNITY_COUNCILS_GEOJSON")
    if simd:
        simd["ring"] = deprivation(bb, r, cache_dir)
    if giga:
        giga["ring"] = gigabit(bb, r, cache_dir)
    if "council" in com.get("nearest", {}):
        com["ring_areas"] = councils(bb, r, path)
    return bundle
