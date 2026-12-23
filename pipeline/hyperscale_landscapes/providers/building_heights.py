"""Building heights measured from LiDAR (GIS quality brief, Stage 2).

Height = surface model minus terrain model (DSM - DTM), both from the Scottish
Public Sector LiDAR (OGL v3) at 1 m and, wherever it has both, from the same
survey, inside each OpenStreetMap building outline. Outlines are shrunk by 1 m
so that a wall cell half on the ground does not count, unless under 8 m2 would
be left; courtyards are left out.

Each building keeps its 90th percentile (near the ridge of a pitched roof), its
median, the number of 1 m cells, the survey programme, and any doubt:

  no roof found       the median is under 2 m: demolished, built after the
                      survey, or mapped out of place. Not used as a height.
  under a power line  too few cells are clear of power lines, their supports
                      and wind turbines (the buffers in canopy.py). Not used.
  possible tree       a small building whose 90th percentile stands well above
                      its median. Used, and listed.
  part much taller    a building with one part over 8 m above the rest, such as
                      a reactor hall. Where the taller part covers 100 m2 or
                      more in one piece it is drawn as a block of its own, and
                      the rest at its own 90th percentile. A smaller one is a
                      tree, a mast or a chimney: the building keeps its median.
  partly surveyed     as above, but the survey misses over half of the outline
                      (Hunterston B's reactor building), so its parts cannot be
                      told apart: one block at the 90th percentile of what was seen.

The height of a building is chosen by ``choose()``, in this order: the height
in OpenStreetMap; LiDAR (DATA); storeys x 3 m (ASSUMED); 6 m (ASSUMED). The
browser has the same rule in web/js/geom/building-height.js, and both are
tested on pipeline/tests/fixtures/building_heights.json. Measurements are kept
beside the OpenStreetMap tags, never written into them.

Areas outside Scotland's LiDAR have no measurements, and New York has none:
its elevation product is bare ground only.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import numpy as np

from . import BBox, DEFAULT_CACHE
from . import lidar

log = logging.getLogger(__name__)

RES_M = 1.0
SHRINK_M = 1.0
MIN_CELLS = 8                # of 1 m2: fewer after shrinking, and the whole outline is used
MIN_CELLS_ANY = 4            # fewer in the whole outline: not measured
NO_ROOF_M = 2.0
TREE_AREA_M2 = 100.0
TREE_SPREAD_M = 3.0
STOREY_M = 3.0
ASSUMED_M = 6.0
PAD_M = 30.0
STAT = "p90"                 # the measurement used as the height
UNEVEN_M = 8.0
PARTIAL = "partly surveyed"
PART_M2 = 100.0
CACHE_VERSION = "v1"

NO_ROOF = "no roof found"
POWER_LINE = "under a power line"
TREE = "possible tree"
UNEVEN = "part much taller"
CHECKS = ["", NO_ROOF, POWER_LINE, TREE, UNEVEN, PARTIAL]
NOT_USED = {NO_ROOF, POWER_LINE}


# ---------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------

def _number(v) -> float | None:
    """The leading positive number of an OSM value ('12', '12.5 m'), or None."""
    m = re.match(r"\s*(\d+(?:\.\d+)?)", str(v)) if v is not None else None
    return float(m.group(1)) if m and float(m.group(1)) > 0 else None


def choose(tags: dict, measured: dict | None, stat: str = STAT) -> tuple[float, str]:
    """(height in metres, source) for one building. Sources: ``osm`` (a height
    in OpenStreetMap), ``lidar`` (DATA), ``storeys`` and ``assumed`` (ASSUMED).
    ``stat``: ``p90`` or ``med`` (the choice between them is JC's)."""
    h = _number(tags.get("height"))
    if h is not None:
        return h, "osm"
    if measured and measured.get(stat) is not None and measured.get("check") not in NOT_USED:
        return float(measured[stat]), "lidar"
    n = _number(tags.get("building:levels"))
    if n is not None:
        return n * STOREY_M, "storeys"
    return ASSUMED_M, "assumed"


# ---------------------------------------------------------------------------
# Outlines
# ---------------------------------------------------------------------------

def outline(el: dict, project):
    """A building element's outline (with courtyards) as a shapely geometry in
    the working CRS, or None. ``project(lons, lats) -> xs, ys``."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import polygonize, unary_union

    def line(g):
        pts = [(p["lon"], p["lat"]) for p in g or [] if p]      # `out geom(bbox)` leaves nulls outside the box
        return list(zip(*project(*zip(*pts)))) if len(pts) >= 2 else None

    if el["type"] == "way":
        c = line(el.get("geometry"))
        if not c or len(c) < 4 or c[0] != c[-1]:
            return None
        g = Polygon(c)
    elif el["type"] == "relation":
        def rings(role):
            ls = [line(m.get("geometry")) for m in el.get("members", []) if (m.get("role") or "outer") == role]
            return unary_union(list(polygonize(unary_union([LineString(c) for c in ls if c])))) if any(ls) else None
        g = rings("outer")
        if g is None or g.is_empty:
            return None
        holes = rings("inner")
        if holes is not None:
            g = g.difference(holes)
    else:
        return None
    if not g.is_valid:
        g = g.buffer(0)
    return None if g.is_empty else g


# ---------------------------------------------------------------------------
# Measuring
# ---------------------------------------------------------------------------

def _taller(win, m, cut):
    """(masks of the pieces of ``m`` over ``cut`` that cover PART_M2 or more, the rest)."""
    from scipy import ndimage as ndi
    lab, n = ndi.label(ndi.binary_opening(m & (np.nan_to_num(win) > cut)))
    high = [lab == i for i in range(1, n + 1) if (lab == i).sum() * RES_M ** 2 >= PART_M2]
    if not high:
        return [], m
    rest = m & ~ndi.binary_dilation(np.any(high, axis=0), iterations=2)
    return (high, rest) if rest.any() else ([], m)


def _part_outline(mask, t, geom):
    """One piece's outline, straightened by up to 1.5 m and kept just inside the building's."""
    from rasterio.features import shapes
    from shapely.geometry import Polygon, shape
    from shapely.ops import unary_union
    g = unary_union([shape(s) for s, v in shapes(mask.astype(np.uint8), mask, transform=t) if v])
    g = g.buffer(1.0, join_style=2).simplify(1.5).intersection(geom.buffer(-0.3))      # +1 m: the outline was shrunk before measuring
    g = max(g.geoms, key=lambda p: p.area) if hasattr(g, "geoms") and len(g.geoms) else g
    return Polygon(g.exterior) if g.geom_type == "Polygon" and g.area >= PART_M2 / 2 else None


def measure_one(geom, above: np.ndarray, transform, blocked: np.ndarray | None = None) -> dict | None:
    """p90, median and cell count of ``above`` (metres above the ground, NaN
    where there is no survey) inside one outline; None if it cannot be measured."""
    from rasterio.features import geometry_mask
    from rasterio.transform import from_origin

    x0, y0, x1, y1 = geom.bounds
    west, north, res = transform.c, transform.f, transform.a
    r0, r1 = max(0, int((north - y1) / res) - 1), min(above.shape[0], int((north - y0) / res) + 2)
    c0, c1 = max(0, int((x0 - west) / res) - 1), min(above.shape[1], int((x1 - west) / res) + 2)
    if r1 <= r0 or c1 <= c0:
        return None
    win = above[r0:r1, c0:c1]
    t = from_origin(west + c0 * res, north - r0 * res, res, res)
    inside = lambda g: np.zeros(win.shape, bool) if g.is_empty else geometry_mask([g], win.shape, t, invert=True)
    m = inside(geom.buffer(-SHRINK_M))
    if m.sum() * res * res < MIN_CELLS:
        m = inside(geom)
    whole = int(m.sum())
    m &= np.isfinite(win)
    if m.sum() < MIN_CELLS_ANY:
        return None
    out, at = {}, (r0, c0, m)
    if blocked is not None:
        clear = m & ~blocked[r0:r1, c0:c1]
        if clear.sum() < min(MIN_CELLS, m.sum()):
            out["check"] = POWER_LINE
        else:
            m = clear
    v = np.maximum(win[m], 0)
    p90, med = float(np.percentile(v, 90)), float(np.median(v))
    if "check" not in out:
        if med < NO_ROOF_M:
            out["check"] = NO_ROOF
        elif geom.area < TREE_AREA_M2 and p90 - med > TREE_SPREAD_M:
            out["check"] = TREE
        elif p90 - med > UNEVEN_M and m.sum() < whole / 2:
            out["check"] = PARTIAL
        elif p90 - med > UNEVEN_M:
            out["check"] = UNEVEN
            high, rest = _taller(win, m, (p90 + med) / 2)
            p90 = float(np.percentile(np.maximum(win[rest], 0), 90)) if high else med
            if high:
                out["parts"] = [{"p90": round(float(np.percentile(win[k], 90)), 1), "geom": g} for k in high if (g := _part_outline(k, t, geom)) is not None]
    return {"p90": round(p90, 1), "med": round(med, 1), "n": int(m.sum()), "area": round(float(geom.area), 1), "_at": at, **out}


def surface_above_ground(box: BBox, cache_dir: Path = DEFAULT_CACHE, force: bool = False):
    """(metres above ground at 1 m, programme index per cell, transform), or
    None where there is no LiDAR surface model. Cached."""
    from rasterio.transform import from_origin
    from .elevation import _bbox_osgb_bounds

    cache = Path(cache_dir) / "building_heights"
    cache.mkdir(parents=True, exist_ok=True)
    f = cache / f"above_{CACHE_VERSION}_{box.min_lat:.5f}_{box.max_lat:.5f}_{box.min_lon:.5f}_{box.max_lon:.5f}.npz"
    if f.exists() and not force:
        z = np.load(f, allow_pickle=False)
        a = z["dm"].astype(np.float32) / 10
        a[z["dm"] == -32768] = np.nan
        return a, z["src"], from_origin(*z["origin"], RES_M, RES_M)
    bounds = _bbox_osgb_bounds(box, pad_m=PAD_M)
    try:
        dtm, origin, _, dtm_src = lidar.read_surface(bounds, cache_dir, RES_M, kind="dtm")
        dsm, _, _, src = lidar.read_surface(bounds, cache_dir, RES_M, kind="dsm", match=dtm_src)
    except RuntimeError as e:
        log.info("No LiDAR surface here (%s): building heights are not measured", e)
        return None
    a = dsm - dtm
    if not np.isfinite(a).any():
        return None
    # A cell whose two surfaces come from different surveys is not a height.
    a[src != dtm_src] = np.nan
    dm = np.where(np.isfinite(a), np.clip(np.round(a * 10), -32767, 32767), -32768).astype(np.int16)
    np.savez_compressed(f, dm=dm, src=src, origin=np.array(origin, float))
    return surface_above_ground(box, cache_dir)          # as every later run reads it


def measure(bb: dict, elements: list, cache_dir: Path = DEFAULT_CACHE, surface=None) -> dict | None:
    """Measure every building in Overpass ``elements`` (`out geom`). Returns
    {"buildings": {"w123": {p90, med, n, area, years, programme[, check]}},
    "programmes": {programme: years}} or None where nothing can be measured."""
    from pyproj import Transformer
    from .canopy import _mask, _structure_buffer

    box = BBox(bb["min_lat"], bb["max_lat"], bb["min_lon"], bb["max_lon"])
    s = surface or surface_above_ground(box, cache_dir)
    if s is None:
        return None
    above, src, transform = s
    project = Transformer.from_crs(4326, 27700, always_xy=True).transform
    back = Transformer.from_crs(27700, 4326, always_xy=True).transform
    blocked = _mask(elements, _structure_buffer, transform, above.shape)
    out, progs = {}, {}
    for el in elements:
        if "building" not in (el.get("tags") or {}) or el["type"] == "node":
            continue
        g = outline(el, project)
        m = g is not None and measure_one(g, above, transform, blocked)
        if not m:
            continue
        r0, c0, mask = m.pop("_at")
        idx = np.bincount(src[r0:r0 + mask.shape[0], c0:c0 + mask.shape[1]][mask]).argmax()
        prog = lidar.PRIORITY[idx] if idx < len(lidar.PRIORITY) else None
        m["programme"] = prog
        for p in m.get("parts", []):
            p["ring"] = [[round(x, 7), round(y, 7)] for x, y in zip(*back(*p.pop("geom").exterior.xy))]
        progs[prog] = (lidar.PROGRAMME_CAPTURE.get(prog) or {}).get("years")
        out[f"{el['type'][0]}{el['id']}"] = m
    return {"buildings": out, "programmes": progs} if out else None


# ---------------------------------------------------------------------------
# In a site bundle, and in words
# ---------------------------------------------------------------------------

FIELDS = ["p90_dm", "med_dm", "cells", "programme", "check"]


def section(r: dict | None) -> dict | None:
    """The bundle's ``building_heights`` section (@11): the measurements, keyed
    by OpenStreetMap type and id, apart from the OpenStreetMap data itself."""
    if not r:
        return None
    progs = sorted(r["programmes"], key=str)
    parts = {k: [[round(p["p90"] * 10), p["ring"]] for p in m["parts"]] for k, m in r["buildings"].items() if m.get("parts")}
    return {"res_m": RES_M, "height_is": STAT, "evidence": "DATA",
            "programmes": [{"id": p, "years": r["programmes"][p]} for p in progs],
            "checks": CHECKS, "fields": FIELDS,
            "rows": {k: [round(m["p90"] * 10), round(m["med"] * 10), m["n"], progs.index(m["programme"]), CHECKS.index(m.get("check", ""))]
                     for k, m in r["buildings"].items()},
            **({"parts": parts} if parts else {}),
            "attribution": "Building heights: " + " ".join(lidar_credit(p) for p in progs)}


def lidar_credit(programme: str) -> str:
    c = (lidar.PROGRAMME_CAPTURE.get(programme) or {}).get("credit", "to verify")
    return f"{lidar.PROGRAMME_NAMES.get(programme, programme)} (credit: {c}), Open Government Licence v3.0."


def heights_text(counts: dict, years: list[str], raised_m: float = 0) -> str:
    """What an output says about its building heights. The same rule as
    heightsText() in web/js/geom/building-height.js."""
    n = lambda k: counts.get(k, 0)
    if not sum(counts.values()):
        return ""
    est, parts = n("storeys") + n("assumed"), []
    if n("lidar"):
        when = ", ".join(sorted(y.replace("-", "–") for y in years if y))
        parts.append(f"{n('lidar'):,} measured by LiDAR" + (f" ({when})" if when else ""))
    if n("osm"):
        parts.append(f"{n('osm'):,} recorded in OpenStreetMap")
    if est:
        parts.append(f"{est:,} estimated")
    s = "Building heights: " + ", ".join(parts) + ("" if n("lidar") else " (none measured)")
    return s + (f"; buildings under {raised_m:g} m raised to {raised_m:g} m so they print" if raised_m else "")


def site_report(site_id: str, cache_dir: Path = DEFAULT_CACHE) -> dict:
    """The brief's table for one curated site, from its bundle's OSM data."""
    import gzip
    from ..paths import data_dir
    b = json.loads(gzip.decompress((data_dir() / "sites" / f"{site_id}.bundle.json.gz").read_bytes()))
    els = b["osm"]["elements"]
    r = measure(b["bbox"], els, cache_dir)
    tags = {f"{e['type'][0]}{e['id']}": e["tags"] for e in els if "building" in (e.get("tags") or {})}
    out = {"site": site_id, "buildings": len(tags), "relations": sum(k[0] == "r" for k in tags)}
    if not r:
        return {**out, "measured": 0}
    M = r["buildings"]
    big = {k: m for k, m in M.items() if m["area"] >= 20}
    change = np.array([abs(m["p90"] - choose(tags[k], None)[0]) for k, m in big.items()])
    sheds = [m["p90"] for m in big.values() if m["area"] > 1000]
    src = {}
    for k, t in tags.items():
        s = choose(t, M.get(k))[1]
        src[s] = src.get(s, 0) + 1
    checks = {}
    for m in M.values():
        if "check" in m:
            checks[m["check"]] = checks.get(m["check"], 0) + 1
    return {**out, "measured": len(M), "measured_20m2": len(big), "mean_change_m": round(float(change.mean()), 1),
            "over_3m_pct": round(100 * float((change > 3).mean())), "median_over_1000m2": round(float(np.median(sheds)), 1) if sheds else None,
            "under_2m_20m2": sum(m["med"] < NO_ROOF_M for m in big.values()), "max_p90": max(m["p90"] for m in M.values()),
            "sources": src, "checks": checks, "programmes": r["programmes"],
            "osm_differs_3m": [(k, _number(t["height"]), M[k]["p90"]) for k, t in tags.items()
                               if _number(t.get("height")) and k in M and abs(_number(t["height"]) - M[k]["p90"]) > 3]}


if __name__ == "__main__":       # python -m hyperscale_landscapes.providers.building_heights [site ...]
    import sys
    logging.basicConfig(level=logging.WARNING)
    for sid in sys.argv[1:]:
        print(json.dumps(site_report(sid)), flush=True)
