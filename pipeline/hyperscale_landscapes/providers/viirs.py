"""Night lights: NASA's Black Marble annual composites (seven-layers brief, F).
Sources and licence: docs/sources-stage0/F-night-lights.md.

VNP46A4 v002 (Suomi-NPP), one 10-degree tile a year, 15 arc-second cells in
latitude and longitude. Its files need a free NASA Earthdata token, read from
the environment variable EARTHDATA_TOKEN here and nowhere else. A file is
about 100 to 170 MB: it is fetched once, checked against NASA's checksum,
cut to the sites and deleted.

The values are never resampled or smoothed: a cell is a cell.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import urllib.parse
import urllib.request
import warnings
from pathlib import Path

import numpy as np

from . import DEFAULT_CACHE, require_online
from . import site_layers as S
from .water_supply import app_frame

SEARCH = "https://cmr.earthdata.nasa.gov/search/granules.umm_json"
COLLECTION = "C3860065683-LAADS"
HOST = "data.laadsdaac.earthdatacloud.nasa.gov"
FIELD = "AllAngle_Composite_Snow_Free"
FILL = -999.9
CELLS = 240                     # a degree
MARGIN_M = 5500.0               # the brief's 5 km, and a cell
NEAR_M = 5000.0
CITATION = "Night lights: NASA Black Marble VNP46A4 v002, NASA LAADS DAAC, doi:10.5067/VIIRS/VNP46A4.002."
BREAKS = [0.5, 1, 2, 4, 8, 16, 32, 64]      # ASSUMED: nW/cm2/sr, doubling (0.5 is the product's own threshold)
UNIT = "nW/cm\u00b2/sr"
NOTE = ("VIIRS cells are about 500 m; light spreads beyond its source ('blooming'), so a bright cell doesn't place a light exactly. "
        "Values under 0.5 are given as zero. The satellite sees little blue light, so a change to white LED lamps can look like dimming.")


def tile_of(lon: float, lat: float) -> tuple[int, int]:
    return math.floor((lon + 180) / 10), math.floor((90 - lat) / 10)


def window(bb: dict, margin_m: float = MARGIN_M) -> tuple[int, int, int, int]:
    """(row0, row1, col0, col1) in the site's tile: whole cells covering the model and ``margin_m`` round it."""
    w, s, e, n = S.lonlat_envelope(bb, margin_m)
    h, v = tile_of((w + e) / 2, (s + n) / 2)
    lon0, lat0 = h * 10 - 180, 90 - v * 10
    r0, r1 = math.floor((lat0 - n) * CELLS), math.ceil((lat0 - s) * CELLS)
    c0, c1 = math.floor((w - lon0) * CELLS), math.ceil((e - lon0) * CELLS)
    if min(r0, c0) < 0 or max(r1, c1) > 10 * CELLS:
        raise RuntimeError("the site's surroundings cross two Black Marble tiles")
    return r0, r1, c0, c1


def granules(tile: tuple[int, int], get=None) -> dict[int, dict]:
    """year -> {url, file, md5, produced}, from NASA's catalogue (no login)."""
    h, v = tile
    q = urllib.parse.urlencode({"collection_concept_id": COLLECTION, "point": f"{h * 10 - 175},{85 - v * 10}", "page_size": 100})
    if get is None:
        def get(url):
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "hyperscale-landscapes"}), timeout=60) as r:
                return json.load(r)
    out = {}
    for item in get(f"{SEARCH}?{q}")["items"]:
        u = item["umm"]
        url = next((r["URL"] for r in u["RelatedUrls"] if r["URL"].startswith(f"https://{HOST}/") and r["URL"].endswith(".h5")), None)
        m = re.search(r"VNP46A4\.A(\d{4})001\.h(\d\d)v(\d\d)\.002\.", url or "")
        if not m or (int(m[2]), int(m[3])) != (h, v):
            continue
        info = u["DataGranule"]["ArchiveAndDistributionInformation"][0]
        out[int(m[1])] = {"url": url, "file": url.rsplit("/", 1)[1], "md5": info["Checksum"]["Value"], "produced": u["DataGranule"]["ProductionDateTime"][:10]}
    return dict(sorted(out.items()))


class _NasaOnly(urllib.request.HTTPRedirectHandler):
    """The token goes to NASA's data host and to no address it redirects to."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).hostname != HOST:
            new.headers.pop("Authorization", None)
            new.unredirected_hdrs.pop("Authorization", None)
        return new


def download(g: dict, path: Path) -> None:
    require_online("NASA Black Marble")
    token = os.environ.get("EARTHDATA_TOKEN")
    if not token:
        raise RuntimeError("night lights need a NASA Earthdata token in the environment variable EARTHDATA_TOKEN")
    req = urllib.request.Request(g["url"], headers={"User-Agent": "hyperscale-landscapes", "Authorization": f"Bearer {token}"})
    md5 = hashlib.md5()
    with urllib.request.build_opener(_NasaOnly).open(req, timeout=120) as r, open(path, "wb") as f:
        while chunk := r.read(1 << 20):
            md5.update(chunk)
            f.write(chunk)
    if md5.hexdigest() != g["md5"]:
        raise RuntimeError(f"{g['file']} does not match NASA's checksum")


def read_window(path: Path, win) -> dict[str, np.ndarray]:
    import rasterio
    import rasterio.errors
    from rasterio.windows import Window
    r0, r1, c0, c1 = win
    out = {}
    warnings.filterwarnings("ignore", category=rasterio.errors.NotGeoreferencedWarning)     # placed from the tile's own number
    with rasterio.open(path) as top:
        subs = top.subdatasets
    for key, name in (("radiance", FIELD), ("num", FIELD + "_Num"), ("quality", FIELD + "_Quality")):
        sub = next(s for s in subs if s.endswith("/" + name))
        with rasterio.open(sub) as src:
            if (src.height, src.width) != (10 * CELLS, 10 * CELLS):
                raise RuntimeError(f"{path.name}: unexpected grid {src.shape}")
            out[key] = src.read(1, window=Window(c0, r0, c1 - c0, r1 - r0))
    return out


def allowed(site: dict) -> None:
    """The release gate and the Indigenous-territory rule, before anything is fetched."""
    p = site["properties"]
    if p.get("region") == "US-NY":
        from .. import indigenous
        from ..release_gate import assert_public_ok
        if indigenous.is_tier_a(p):
            raise RuntimeError("nothing is fetched for a Tier A site")
        assert_public_ok(p)


def crops(sites: dict[str, dict], cache_dir=DEFAULT_CACHE, log=print) -> dict[str, dict[int, Path]]:
    """Every site's cut of every year, fetching only the files some site still lacks."""
    folder = Path(cache_dir) / "viirs"
    folder.mkdir(parents=True, exist_ok=True)
    for s in sites.values():
        allowed(s)
    by_tile: dict = {}
    for sid, s in sites.items():
        b = s["properties"]["model_bbox"]
        by_tile.setdefault(tile_of(b["min_lon"], b["min_lat"]), []).append(sid)
    out: dict = {sid: {} for sid in sites}
    for tile, ids in by_tile.items():
        index = folder / "granules_h{:02d}v{:02d}.json".format(*tile)
        if not index.exists():
            index.write_text(json.dumps(granules(tile)))
        for year, g in json.loads(index.read_text()).items():
            want = {}
            for sid in ids:
                win = window(sites[sid]["properties"]["model_bbox"])
                f = folder / f"{year}_h{tile[0]:02d}v{tile[1]:02d}_{'_'.join(map(str, win))}.npz"
                out[sid][int(year)] = f
                if not f.exists():
                    want[f] = win
            if want:
                with tempfile.TemporaryDirectory(dir=folder) as t:
                    path = Path(t) / g["file"]
                    download(g, path)
                    for f, win in want.items():
                        part = Path(t) / "part.npz"
                        np.savez_compressed(part, **read_window(path, win), source=g["file"], produced=g["produced"], md5=g["md5"])
                        part.replace(f)
                log(f"  night lights {year}: {len(want)} sites")
    return out


def near_mask(bb: dict, win, x: float, y: float, reach_m: float) -> tuple[np.ndarray, tuple[int, int]]:
    """Cells whose centre is within ``reach_m`` of (x, y) in the app frame, and the cell that holds it."""
    _, W, H = app_frame(bb)
    r0, r1, c0, c1 = win
    lon0, lat0 = cell_origin(bb, win)
    X = (lon0 + (np.arange(c1 - c0) + 0.5) / CELLS - bb["min_lon"]) / (bb["max_lon"] - bb["min_lon"]) * W
    Y = (lat0 - (np.arange(r1 - r0) + 0.5) / CELLS - bb["min_lat"]) / (bb["max_lat"] - bb["min_lat"]) * H
    d = np.hypot(X[None, :] - x, Y[:, None] - y)
    return d <= reach_m, tuple(int(i) for i in np.unravel_index(np.argmin(d), d.shape))


def cell_origin(bb: dict, win) -> tuple[float, float]:
    """(west, north) edge of a window, in degrees."""
    h, v = tile_of(bb["min_lon"], bb["min_lat"])
    return h * 10 - 180 + win[2] / CELLS, 90 - v * 10 - win[0] / CELLS


def year_classes(values: np.ndarray, cover: np.ndarray) -> list[dict]:
    """[{"c", "share"}]: the share of the model in each class (0: under the first break)."""
    ok = values >= 0
    c = np.digitize(values, BREAKS)
    return [{"c": int(k), "share": round(float(cover[ok & (c == k)].sum()), 4)} for k in range(len(BREAKS) + 1) if cover[ok & (c == k)].sum() > 0.00005]


def at_site(site: dict, bb: dict, win) -> tuple[np.ndarray, str]:
    """The cells the application boundary touches, or the one that holds the pin."""
    from shapely.geometry import box
    red, measured = S.site_shape(site, bb)
    X, Y = edges(bb, win)
    hit = np.array([[red.intersects(box(X[c], Y[r + 1], X[c + 1], Y[r])) for c in range(len(X) - 1)] for r in range(len(Y) - 1)])
    return hit, measured


def edges(bb: dict, win) -> tuple[np.ndarray, np.ndarray]:
    """Cell edges in the app frame: x west to east, y north to south."""
    _, W, H = app_frame(bb)
    lon0, lat0 = cell_origin(bb, win)
    lon, lat = lon0 + np.arange(win[3] - win[2] + 1) / CELLS, lat0 - np.arange(win[1] - win[0] + 1) / CELLS
    return (lon - bb["min_lon"]) / (bb["max_lon"] - bb["min_lon"]) * W, (lat - bb["min_lat"]) / (bb["max_lat"] - bb["min_lat"]) * H


def summary(site: dict, bb: dict, win, years: list[int], rad: np.ndarray) -> dict:
    """What the panel says: the site's cells in the first and last year, and the brightest cell within 5 km."""
    hit, measured = at_site(site, bb, win)
    red, _ = S.site_shape(site, bb)
    mean = [round(float(r[hit & (r >= 0)].mean()), 1) if (hit & (r >= 0)).any() else None for r in rad]
    a, b = mean[0], mean[-1]
    c = red.centroid
    near, _ = near_mask(bb, win, c.x, c.y, NEAR_M)
    last = np.where(near, rad[-1], -1.0)
    r, k = np.unravel_index(int(np.argmax(last)), last.shape)
    X, Y = edges(bb, win)
    x, y = (X[k] + X[k + 1]) / 2 - c.x, (Y[r] + Y[r + 1]) / 2 - c.y
    return {"cells": int(hit.sum()), "basis": measured, "by_year": mean, "first": {"year": years[0], "value": a}, "last": {"year": years[-1], "value": b},
            "change_pct": round(100 * (b - a) / a) if a is not None and b is not None and a >= BREAKS[0] else None,
            "brightest": {"value": round(float(last[r, k]), 1), "m": round(math.hypot(x, y)), "bearing": round(math.degrees(math.atan2(x, y)) % 360), "within_m": int(NEAR_M)}}


def fetch(site: dict, cache_dir=DEFAULT_CACHE) -> dict:
    """The map is of the latest year only (JC, 28 Dec 2026); ``lights`` keeps the site's own value for every year."""
    allowed(site)
    bb = site["properties"]["model_bbox"]
    files = crops({site["properties"]["id"]: site}, cache_dir)[site["properties"]["id"]]
    years = sorted(files)
    parts = [np.load(files[y]) for y in years]
    win = window(bb)
    rad = np.stack([np.where(p["radiance"] < 0, -1.0, p["radiance"]) for p in parts]).astype(float)
    # the drape: the latest year on the model and its surroundings, whole cells, as they are
    r0, r1, c0, c1 = window(bb, S.APRON_M)
    sub = (slice(r0 - win[0], r1 - win[0]), slice(c0 - win[2], c1 - win[2]))
    X, Y = edges(bb, (r0, r1, c0, c1))
    _, W, H = app_frame(bb)
    wide, tall = np.diff(np.clip(X, 0, W)) / W, -np.diff(np.clip(Y, 0, H)) / H
    cover = tall[:, None] * wide[None, :]
    vals = rad[(slice(None), *sub)]
    drape = {"classes": year_classes(vals[-1], cover), "note": NOTE, "unit": UNIT, "breaks": BREAKS,
             "grid": {"w": c1 - c0, "h": r1 - r0, "x0_m": round(float(X[0]), 2), "y_top_m": round(float(Y[0]), 2),
                      "dx_m": round(float(X[1] - X[0]), 4), "dy_m": round(float(Y[0] - Y[1]), 4), "years": years[-1:], "scale": 0.1,
                      "values": [[int(round(v * 10)) if v >= 0 else None for v in a.ravel()] for a in vals[-1:]]}}
    obs = np.stack([p["num"][sub] for p in parts]).astype(float)
    weak = np.stack([p["quality"][sub] != 0 for p in parts])
    src = S.source("NASA", "Black Marble VNP46A4 v002, annual composites from Suomi-NPP VIIRS", "https://doi.org/10.5067/VIIRS/VNP46A4.002", "CC0 1.0", CITATION,
                   files=[str(p["source"]) for p in parts], field=FIELD)
    return {**S.section(site, bb, [], []), "lights": summary(site, bb, win, years, rad), "drapes": {"lights": drape}, "sources": [src],
            "observations": {"median": round(float(np.median(obs))), "least": int(obs.min()), "poor_or_filled_share": round(float(weak.mean()), 3)},
            "attribution": {"lights": CITATION}, "labels": {"DATA": ["satellite radiance, annual composites, as published"], "ASSUMED": ["class breaks and colours"]}}


def cached_window(tile: tuple[int, int], year: int, win, cache_dir=DEFAULT_CACHE) -> np.ndarray:
    """A year's radiance over ``win``, put together from every saved cut of the tile that
    overlaps it: the cells of all cuts are on the tile's one grid. NaN where NASA gives no
    value. Nothing is fetched, and a cell that no cut holds is refused, never estimated."""
    r0, r1, c0, c1 = win
    out, have = np.full((r1 - r0, c1 - c0), np.nan), np.zeros((r1 - r0, c1 - c0), bool)
    for f in sorted((Path(cache_dir) / "viirs").glob("{}_h{:02d}v{:02d}_*.npz".format(year, *tile))):
        a0, a1, b0, b1 = map(int, f.stem.split("_")[2:])
        i0, i1, j0, j1 = max(r0, a0), min(r1, a1), max(c0, b0), min(c1, b1)
        if i0 >= i1 or j0 >= j1:
            continue
        with np.load(f) as z:
            v = z["radiance"][i0 - a0:i1 - a0, j0 - b0:j1 - b0].astype(float)
        v = np.where(v < 0, np.nan, v)
        at = (slice(i0 - r0, i1 - r0), slice(j0 - c0, j1 - c0))
        if not np.array_equal(v[have[at]], out[at][have[at]], equal_nan=True):
            raise RuntimeError(f"{f.name} disagrees with another saved cut")
        out[at], have[at] = v, True
    if not have.all():
        raise RuntimeError(f"night lights {year}: {int((~have).sum())} of {have.size} cells are in no saved cut")
    return out


def widen(section: dict, bb: dict, reach_m: float, cache_dir=DEFAULT_CACHE) -> dict:
    """A copy of a baked section whose grid reaches ``reach_m`` past the model, in its latest
    year only, from the cuts already saved. The cells it had must come out the same; everything
    but the grid is kept as it is."""
    old = section["drapes"]["lights"]["grid"]
    year, win = old["years"][-1], window(bb, reach_m)
    vals = cached_window(tile_of(bb["min_lon"], bb["min_lat"]), year, win, cache_dir)
    X, Y = edges(bb, win)
    h, w = vals.shape
    grid = {**old, "w": w, "h": h, "x0_m": round(float(X[0]), 2), "y_top_m": round(float(Y[0]), 2),
            "dx_m": round(float(X[1] - X[0]), 4), "dy_m": round(float(Y[0] - Y[1]), 4), "years": [year],
            "values": [[None if math.isnan(v) else int(round(v * 10)) for v in vals.ravel()]]}
    # where the old grid lies on the new one: the same cells, by their place on the tile
    j, i = (old["x0_m"] - float(X[0])) / float(X[1] - X[0]), (float(Y[0]) - old["y_top_m"]) / float(Y[0] - Y[1])
    c, r = round(j), round(i)
    if max(abs(j - c), abs(i - r)) > 0.01 or (old["dx_m"], old["dy_m"]) != (grid["dx_m"], grid["dy_m"]):
        raise RuntimeError("the baked night lights are on another grid: the site's area has changed since")
    if min(r, c) < 0 or r + old["h"] > h or c + old["w"] > w:
        raise RuntimeError("the baked night lights reach further than the wider grid")
    new = np.array(grid["values"][0], dtype=object).reshape(h, w)[r:r + old["h"], c:c + old["w"]]
    if new.ravel().tolist() != old["values"][-1]:
        raise RuntimeError(f"the saved cuts do not give the baked night lights of {year}")
    return {**section, "drapes": {**section["drapes"], "lights": {**section["drapes"]["lights"], "grid": grid}}}
