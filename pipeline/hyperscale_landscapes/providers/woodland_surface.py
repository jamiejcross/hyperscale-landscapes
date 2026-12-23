"""The woodland canopy as one printable surface.

Single trees are too small to print; a wood is not. The canopy height model
(``providers/canopy.py``: buildings, water, power lines and turbines already
masked) is smoothed over about 10 m and sampled on an 8 m grid in the app's
frame (row 0 north), which the site bundle carries and both tiers read.

What will print depends on the size of the print, so that is decided when the
model is built, by the same rules here (``printable``) and in
``web/js/geom/woodland.js``:
  * cells whose smoothed height is at least 2.5 m;
  * nothing narrower than 1 mm in print;
  * gaps smaller than 1 mm² are filled, patches smaller than 1 mm² dropped.
"""
from __future__ import annotations

import base64
import math
from pathlib import Path

import numpy as np

from . import BBox, DEFAULT_CACHE
from .canopy import META_CITATION, NOT_TREE_M, RES_M

CELL_M = 8.0
SIGMA_M = 4.0              # Gaussian, about a 10 m window
STEP_M = 0.2               # heights are stored in steps of 0.2 m (45 m = 225)
MIN_PRINT_MM = 1.0


def surface(bb: dict, osm_elements: list, cache_dir: Path = DEFAULT_CACHE) -> dict | None:
    """{"w", "h", "z": metres (h x w, row 0 north), ...facts}, or None where there is no canopy data."""
    from pyproj import Transformer
    from scipy.ndimage import gaussian_filter

    from . import canopy
    from .building_heights import surface_above_ground
    from ..bake import app_projection

    r = canopy.compute(bb, osm_elements, cache_dir)
    chm, meta = r["chm"], r["meta"]
    if not (meta["pct_lidar"] or meta["pct_fallback"]):
        return None
    _, width_m, height_m = app_projection(bb)
    w, h = max(1, round(width_m / CELL_M)), max(1, round(height_m / CELL_M))
    lon = bb["min_lon"] + (np.arange(w) + 0.5) / w * (bb["max_lon"] - bb["min_lon"])
    lat = bb["max_lat"] - (np.arange(h) + 0.5) / h * (bb["max_lat"] - bb["min_lat"])
    x, y = Transformer.from_crs(4326, r["crs"], always_xy=True).transform(*np.meshgrid(lon, lat))
    c, ro = (~r["transform"]) * (x, y)
    c = np.clip(c.astype(int), 0, chm.shape[1] - 1); ro = np.clip(ro.astype(int), 0, chm.shape[0] - 1)
    z = np.round(gaussian_filter(chm, SIGMA_M / RES_M)[ro, c] / STEP_M) * STEP_M
    tall = z >= NOT_TREE_M - 1e-6
    modelled = 0.0
    if meta["pct_fallback"] and tall.any():          # canopy standing where the LiDAR has no surface
        s = surface_above_ground(BBox(bb["min_lat"], bb["max_lat"], bb["min_lon"], bb["max_lon"]), cache_dir)
        if s is None:
            modelled = 100.0
        else:
            cc, rr = (~s[2]) * (x, y)
            inside = (cc >= 0) & (rr >= 0) & (cc < s[0].shape[1]) & (rr < s[0].shape[0])
            gap = ~inside
            gap[inside] = ~np.isfinite(s[0][rr[inside].astype(int), cc[inside].astype(int)])
            modelled = 100.0 * float((gap & tall).sum()) / float(tall.sum())
    return {"w": w, "h": h, "z": z, "width_m": width_m, "height_m": height_m,
            "years": sorted({v for v in meta["dsm_years"].values() if v}),
            "programmes": meta["dsm_programmes"], "pct_modelled": round(modelled, 1),
            "modelled_dates": meta["fallback_dates"], "canopy_ha": meta["canopy_over_2_5m_ha"]}


def section(s: dict | None) -> dict | None:
    """The bundle's ``woodland`` section."""
    if s is None:
        return None
    from .building_heights import lidar_credit
    z = np.round(s["z"] / STEP_M).astype(np.uint8)
    credit = sorted({lidar_credit(p) for p in s["programmes"]})
    return {"w": s["w"], "h": s["h"], "step_m": STEP_M, "cell_m": CELL_M, "smoothed_m": 10, "min_height_m": NOT_TREE_M,
            "evidence": "DATA" if s["pct_modelled"] < 100 else "MODELLED", "pct_modelled": s["pct_modelled"],
            "programmes": s["programmes"], "years": s["years"], "modelled_dates": s["modelled_dates"],
            "canopy_ha": s["canopy_ha"],
            "attribution": "; ".join(credit + ([META_CITATION] if s["pct_modelled"] else [])),
            "data": base64.b64encode(z.tobytes()).decode()}


def _open(m: np.ndarray, k: int) -> np.ndarray:
    """Keep only what a k x k square fits inside."""
    if k <= 1:
        return m.copy()
    h, w = m.shape
    out = np.zeros_like(m)
    if h < k or w < k:
        return out
    c = np.zeros((h + 1, w + 1), int); c[1:, 1:] = m.cumsum(0).cumsum(1)
    full = (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) == k * k
    for j in range(k):
        for i in range(k):
            out[j:j + full.shape[0], i:i + full.shape[1]] |= full
    return out


def printable(z: np.ndarray, cell_m: float, mm_per_m: float) -> tuple[np.ndarray, np.ndarray, dict]:
    """(mask, heights in m, facts): the cells that will print at this scale."""
    from scipy.ndimage import label
    wide = MIN_PRINT_MM / mm_per_m / cell_m            # 1 mm in cells
    least = wide * wide
    tall = z >= NOT_TREE_M - 1e-6
    m = _open(tall, max(1, math.ceil(wide - 1e-9)))
    lab, n = label(~m)                                 # 4-connected
    if n:
        size = np.bincount(lab.ravel(), minlength=n + 1)
        edge = np.zeros(n + 1, bool)
        for side in (lab[0], lab[-1], lab[:, 0], lab[:, -1]):
            edge[side] = True
        fill = (size < least) & ~edge; fill[0] = False
        m |= fill[lab]
    lab, n = label(m)
    if n:
        small = np.bincount(lab.ravel(), minlength=n + 1) < least; small[0] = False
        m &= ~small[lab]
    ha = cell_m * cell_m / 1e4
    facts = {"smoothed_ha": round(float(tall.sum()) * ha, 1), "printed_ha": round(float(m.sum()) * ha, 1),
             "dropped_ha": round(float((tall & ~m).sum()) * ha, 1), "gaps_filled_ha": round(float((m & ~tall).sum()) * ha, 1)}
    return m, np.maximum(z, NOT_TREE_M), facts


def text(facts: dict, years: list, pct_modelled: float) -> str:
    """One sentence for captions and files (the same as web/js/geom/woodland.js)."""
    when = ", ".join(y.replace("-", "–") for y in years)
    src = "MODELLED (Meta/WRI)" if pct_modelled >= 100 else f"from LiDAR surveyed {when}" + (
        f", {pct_modelled:g}% MODELLED (Meta/WRI)" if pct_modelled else "")
    return (f"Woodland: {facts['printed_ha']:g} ha of tree canopy at its average height, {src}; "
            f"{facts['dropped_ha']:g} ha too small to print is left out")


def decode(sec: dict) -> np.ndarray:
    return np.frombuffer(base64.b64decode(sec["data"]), np.uint8).reshape(sec["h"], sec["w"]) * float(sec["step_m"])


def load(bb: dict, site_id: str | None, cache_dir: Path = DEFAULT_CACHE) -> dict | None:
    """The woodland section for a build: a curated site's own (measured from its
    bundle's map data if it is not baked yet), else measured for the area."""
    import gzip
    import json
    from .. import regions
    from ..paths import data_dir
    from . import overpass_query
    if regions.for_bbox(bb).code != "GB-SCT":
        return None
    f = data_dir() / "sites" / f"{site_id}.bundle.json.gz"
    if site_id and f.exists():
        b = json.loads(gzip.decompress(f.read_bytes()))
        if b.get("bbox") == bb:
            return b.get("woodland") or section(surface(bb, b["osm"]["elements"], cache_dir))
    q = (data_dir() / "overpass" / "web.ql").read_text().replace(
        "{{bbox}}", f"{bb['min_lat']},{bb['min_lon']},{bb['max_lat']},{bb['max_lon']}")
    return section(surface(bb, overpass_query(q, timeout=240)["elements"], cache_dir))


def shape_and_height(sec: dict, width_m: float, height_m: float, mm_per_m: float):
    """(shapely area in the build's world metres, sampler(points) -> canopy height in m, facts)."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    w, h = sec["w"], sec["h"]
    dx, dy = width_m / w, height_m / h
    mask, z, facts = printable(decode(sec), sec["cell_m"], mm_per_m)
    runs = []                                          # one rectangle per run of cells along a row
    for r in range(h):
        d = np.diff(np.concatenate([[0], mask[r].astype(int), [0]]))
        runs += [box(a * dx, height_m - (r + 1) * dy, b * dx, height_m - r * dy)
                 for a, b in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0])]

    def height(pts):
        fx = np.clip(np.asarray(pts)[:, 0] / dx - 0.5, 0, w - 1); fy = np.clip((height_m - np.asarray(pts)[:, 1]) / dy - 0.5, 0, h - 1)
        c, r = np.minimum(fx.astype(int), w - 2), np.minimum(fy.astype(int), h - 2)
        tx, ty = fx - c, fy - r
        return (1 - ty) * ((1 - tx) * z[r, c] + tx * z[r, c + 1]) + ty * ((1 - tx) * z[r + 1, c] + tx * z[r + 1, c + 1])
    return unary_union(runs), height, facts
