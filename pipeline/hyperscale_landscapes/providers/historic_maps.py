"""The earliest US Geological Survey map of a New York site (seven-layers
brief, B), from the Historical Topographic Map Collection. Sources:
docs/sources-stage0/B-historic-maps.md.

One JPEG for each site, data/sites/<site>.historic.usgs.jpg, covering the
model and its apron, with rows linear in latitude (the app frame). The bundle
keeps only its bounds, sheets and survey dates; the browser loads the picture
when the layer is switched on.

Scotland has none yet. The National Library of Scotland's maps come through
MapTiler, whose terms do not allow a baked copy, so the library's permission
is needed first.
"""
from __future__ import annotations

import csv
import io
import math
import zipfile
from pathlib import Path

import numpy as np

from . import DEFAULT_CACHE
from . import site_layers as S
from .downloads import cached_file

INDEX = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Maps/Metadata/historicaltopo.zip"
MAX_SCALE = 62_500
RES_M = 5.0                 # the scans are about 5.3 m a pixel
QUALITY = 82
TEXT = "Historic map: U.S. Geological Survey, Historical Topographic Map Collection."


def sheets(rows, box) -> list[dict]:
    """The earliest sheets that cover ``box`` (shapely, lon/lat), earliest
    first, unreprinted scans preferred; each with the part it adds."""
    from shapely.geometry import box as mk
    cand = []
    for r in rows:
        try:
            q = mk(float(r["westbc"]), float(r["southbc"]), float(r["eastbc"]), float(r["northbc"]))
            scale, date = int(r["map_scale"]), int(r["date_on_map"])
        except ValueError:
            continue
        if scale <= MAX_SCALE and r["geotiff_url"] and q.intersection(box).area > 0:
            cand.append((date, bool(r["imprint_year"]), r["scan_id"], q, r))
    cand.sort(key=lambda c: c[:3])
    out, left = [], box
    for date, _, scan, q, r in cand:
        add = left.intersection(q)
        if add.area / box.area < 0.002:
            continue
        out.append({"name": r["map_name"], "edition": date, "surveyed": int(r["survey_year"]) if r["survey_year"] else None, "scan": scan, "scale": int(r["map_scale"]),
                    "url": r["geotiff_url"], "share": round(add.area / box.area, 3), "bounds": q.bounds})
        left = left.difference(q)
        if left.area / box.area < 0.002:
            break
    return out


def candidates(cache_dir) -> list[dict]:
    f = Path(cache_dir) / "usgs_htmc" / "historicaltopo.zip"
    cached_file(INDEX, f, "USGS historical map index")
    with zipfile.ZipFile(f) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        return [r for r in csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8", errors="replace")) if "New York" in r["primary_state"] or "NY" in r["state_list"]]


def picture(found: list[dict], env, shape) -> np.ndarray:
    """The sheets joined on a lon/lat grid, the earliest on top; white where none."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_bounds
    from rasterio.vrt import WarpedVRT
    h, w = shape
    out, done = np.full((h, w, 3), 255, np.uint8), np.zeros((h, w), bool)
    lon = env[0] + (np.arange(w) + 0.5) / w * (env[2] - env[0])
    lat = env[3] - (np.arange(h) + 0.5) / h * (env[3] - env[1])
    for s in found:
        x0, y0, x1, y1 = s["bounds"]
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="3"), rasterio.open("/vsicurl/" + s["url"]) as src, \
                WarpedVRT(src, crs="EPSG:4326", transform=from_bounds(*env, w, h), width=w, height=h, resampling=Resampling.bilinear) as v:
            a = np.moveaxis(v.read((1, 2, 3)), 0, 2)
        inside = ((lon >= x0) & (lon <= x1))[None, :] & ((lat >= y0) & (lat <= y1))[:, None] & ~done      # the sheet, not its printed margin
        out[inside] = a[inside]
        done |= inside
    return out


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None, out_dir=None) -> dict:
    from PIL import Image
    from shapely.geometry import box

    from ..paths import data_dir
    S.guard_us(site)
    sid, bb = site["properties"]["id"], site["properties"]["model_bbox"]
    env = S.lonlat_envelope(bb, S.APRON_M)
    found = sheets(candidates(cache_dir), box(*env))
    if not found:
        raise RuntimeError(f"{sid}: no historic map covers the site")
    mid = math.cos(math.radians((env[1] + env[3]) / 2))
    w, h = round((env[2] - env[0]) * 111_320 * mid / RES_M), round((env[3] - env[1]) * 111_320 / RES_M)
    f = Path(out_dir or data_dir() / "sites") / f"{sid}.historic.usgs.jpg"
    Image.fromarray(picture(found, env, (h, w))).save(f, "JPEG", quality=QUALITY, optimize=True)
    _, W, H = S.app_frame(bb)
    at = lambda x, y: ((x - bb["min_lon"]) / (bb["max_lon"] - bb["min_lon"]) * W, (y - bb["min_lat"]) / (bb["max_lat"] - bb["min_lat"]) * H)      # noqa: E731
    said = lambda s: f"{s['name']} quadrangle, {s['edition']} edition" + (f", surveyed {s['surveyed']}" if s["surveyed"] else "")      # noqa: E731
    slab = [s for s in found if box(*s["bounds"]).intersects(box(bb["min_lon"], bb["min_lat"], bb["max_lon"], bb["max_lat"]))]
    note = f"USGS 1:{found[0]['scale']:,} map: {'; '.join(said(s) for s in slab)}. It shows what surveyors recorded then, at that scale, not present conditions. Position by USGS."
    img = {"file": f.name, "bytes": f.stat().st_size, "w": w, "h": h, "bounds": dict(zip(("min_lon", "min_lat", "max_lon", "max_lat"), (round(v, 6) for v in env))),
           "app": [round(v, 1) for v in (*at(env[0], env[1]), *at(env[2], env[3]))],          # x0, y0, x1, y1: metres in the app frame
           "sheets": [{k: v for k, v in s.items() if k != "bounds"} for s in found]}
    _, measured = S.site_shape(site, bb)
    return {"fetched": S.time.strftime("%Y-%m-%d"), "measured_from": measured, "search_m": 0, "nearest": {}, "counts": {}, "areas": [], "points": [], "edge": [],
            "drapes": {"usgs": {"classes": [], "image": img, "note": note}},
            "sources": [S.source("U.S. Geological Survey", f"{s['name']}, New York, 1:{s['scale']:,}, {s['edition']} (scan {s['scan']})", s["url"], "US Government work; no use constraints stated", TEXT, published=str(s["edition"])) for s in found],
            "attribution": {"usgs": TEXT}, "labels": {"DATA": ["the scanned map, placed by the U.S. Geological Survey"]}}
