"""NAEI 1 km gridded emissions round a model (docs/claude-code-prompt-pollution.md,
Stage 1).

The UK National Atmospheric Emissions Inventory spreads national emission
totals onto a 1 km British National Grid using proxy data (population,
traffic, land use, reported point sources). The values are MODELLED
estimates of emissions per cell per year: not measurements, and not
concentrations or exposure.

Source (checked 2 Dec 2026): the "Download gridded emissions" form at
https://naei.energysecurity.gov.uk/data/maps/download-gridded-emissions posts
a pollutant and a year and redirects to a direct zip URL,
``.../download-gridded-emissions/<inventory>/<pollutant>/<year>`` (URL), here
inventory 24 (NAEI 2024 submission) and year 2024, the latest. Each zip
(about 35 MB) holds ASCII and GeoTIFF grids for the total and for each SNAP
sector, plus the point sources, on a grid with its lower-left corner at
(-50 000, -50 000) m BNG and 1 000 m cells. The zips stay in the cache (the
sector grids with them, for a later sector toggle); only the total is read.
Set NAEI_GRID_PATH to a folder of already-downloaded zips to skip the
download. The files do not state units: the NOx 2024 total grid sums to
782 kt, which fits tonnes per 1 km cell per year (= t/km²/yr); CO2 sums to
85 Mt, which fits tonnes of carbon (x 44/12 = 312 Mt CO2). Units are
recorded as inferred until checked against the NAEI mapping methodology.

Each pollutant is clipped to the model area plus one cell, snapped to the
1 km grid, and stored as uint16 with a scale and offset (nodata 65535).

    python -m hyperscale_landscapes.providers.naei larbert
    python -m hyperscale_landscapes.providers.naei --breaks     # cross-site class breaks -> data/naei_breaks.json
"""
from __future__ import annotations

import json
import math
import os
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import DEFAULT_CACHE
from .arcgis import bng_envelope, transformer
from .downloads import cached_file, sha256_of

BASE = "https://naei.energysecurity.gov.uk/data/maps/download-gridded-emissions"
INVENTORY = 24                 # the NAEI submission ("naei24")
YEAR = 2024                    # the latest year in that submission
POLLUTANTS = {                 # form code -> display name (the brief's default list; configurable)
    "nox": "NOx", "pm2_5": "PM2.5", "pm10": "PM10", "so2": "SO₂", "nh3": "NH₃", "voc": "NMVOC", "co2": "CO₂",
}
CELL_M = 1000.0
NODATA_U16 = 65535
UNIT = "t/km²/yr"
UNIT_NOTE = ("tonnes per 1 km cell per year; inferred from the grid totals (the files do not state units), "
             "to confirm against the NAEI mapping methodology")
# CO2 is mapped as carbon: its 2024 grid sums to 85 Mt, and x 44/12 gives 312 Mt CO2, the UK total.
UNITS = {"co2": "t C/km²/yr"}
UNIT_NOTES = {"co2": ("tonnes of carbon (not CO₂) per 1 km cell per year; inferred: the grid sums to 85 Mt, "
                      "which x 44/12 is the UK CO₂ total. To confirm against the NAEI mapping methodology")}
LICENCE_STATUS = ("confirmed by JC, 20 Dec 2026: Open Government Licence (the zip's licence note, for Great Britain "
                  "downloads); the grids are derived from OS, Royal Mail and ONS data")
ATTRIBUTION = ("NAEI gridded emissions: © Crown copyright (DESNZ), Open Government Licence. "
               "Contains OS data © Crown copyright and database right")
CLASSES = 5                    # ASSUMED: quantile classes for the drape
BREAKS_FILE = "naei_breaks.json"


def url(code: str, year: int = YEAR, inventory: int = INVENTORY) -> str:
    return f"{BASE}/{inventory}/{code}/{year}"


def zip_path(code: str, year: int = YEAR, cache_dir: Path = DEFAULT_CACHE) -> tuple[Path, dict]:
    """The pollutant's zip, from NAEI_GRID_PATH if set, else downloaded once into the cache."""
    name = f"naei{INVENTORY}_{code}_{year}.zip"
    local = os.environ.get("NAEI_GRID_PATH")
    if local and (Path(local) / name).exists():
        p = Path(local) / name
        return p, {"url": url(code, year), "file": name, "retrieved": None, "bytes": p.stat().st_size,
                   "sha256": sha256_of(p), "from": "NAEI_GRID_PATH"}
    rec = cached_file(url(code, year), Path(cache_dir) / "naei" / name, "NAEI gridded emissions")
    return Path(cache_dir) / "naei" / name, rec


def parse_asc(text: str) -> tuple[dict, np.ndarray]:
    """An ESRI ASCII grid -> (header, float32 array with NaN for nodata), row 0 north."""
    lines = text.split("\n", 6)
    hdr = {}
    for ln in lines[:6]:
        k, v = ln.split()
        hdr[k.lower()] = float(v)
    a = np.array(lines[6].split(), dtype=np.float32).reshape(int(hdr["nrows"]), int(hdr["ncols"]))
    a[a == hdr.get("nodata_value", -9999)] = np.nan
    return hdr, a


_grids: dict = {}


def total_grid(code: str, year: int = YEAR, cache_dir: Path = DEFAULT_CACHE) -> tuple[dict, np.ndarray, dict]:
    """(header, grid, file record) for a pollutant's total, parsed once and
    kept as .npy beside the zip."""
    key = (code, year)
    if key in _grids:
        return _grids[key]
    zp, rec = zip_path(code, year, cache_dir)
    npy, hj = zp.with_suffix(".total.npy"), zp.with_suffix(".total.json")
    if npy.exists() and hj.exists():
        hdr, a = json.loads(hj.read_text()), np.load(npy)
    else:
        with zipfile.ZipFile(zp) as z:
            member = next(n for n in z.namelist() if n.startswith("ASCII_layers/total") and n.endswith(".asc"))
            hdr, a = parse_asc(z.read(member).decode("ascii"))
            hdr["member"] = member
            hdr["sectors"] = sorted(n.split("/")[-1] for n in z.namelist()
                                    if n.startswith("ASCII_layers/") and n.endswith(".asc") and "/total" not in n)
        np.save(npy, a)
        hj.write_text(json.dumps(hdr))
    _grids[key] = (hdr, a, rec)
    return _grids[key]


def quantise(v: np.ndarray) -> dict:
    """Float grid (NaN = nodata) -> uint16 with scale and offset; value = q * scale + offset."""
    ok = np.isfinite(v)
    lo = float(min(0.0, v[ok].min())) if ok.any() else 0.0
    hi = float(v[ok].max()) if ok.any() else 0.0
    scale = (hi - lo) / (NODATA_U16 - 1) if hi > lo else 1.0
    q = np.full(v.shape, NODATA_U16, dtype=np.uint16)
    q[ok] = np.round((v[ok] - lo) / scale).astype(np.uint16)
    return {"scale": scale, "offset": lo, "nodata": NODATA_U16, "q": q}


def dequantise(q: np.ndarray, scale: float, offset: float, nodata: int = NODATA_U16) -> np.ndarray:
    out = q.astype(np.float64) * scale + offset
    out[q == nodata] = np.nan
    return out


def clip_window(hdr: dict, env: tuple) -> tuple[int, int, int, int]:
    """(row0, col0, h, w) of the cells covering the envelope (xmin, ymin, xmax, ymax), row 0 north."""
    x0, y0, cs, nr = hdr["xllcorner"], hdr["yllcorner"], hdr["cellsize"], int(hdr["nrows"])
    c0, c1 = int(math.floor((env[0] - x0) / cs)), int(math.ceil((env[2] - x0) / cs))
    r_s, r_n = int(math.floor((env[1] - y0) / cs)), int(math.ceil((env[3] - y0) / cs))   # rows counted from the south
    return nr - r_n, c0, r_n - r_s, c1 - c0


def model_cells(bb: dict, origin: tuple[float, float], w: int, h: int, cs: float = CELL_M) -> np.ndarray:
    """Share (0-1) of each clipped cell that lies inside the model area (the
    lat/lon bbox drawn in BNG). Row 0 north."""
    from shapely.geometry import Polygon, box
    t = np.linspace(0, 1, 9)
    lon = np.concatenate([bb["min_lon"] + t * (bb["max_lon"] - bb["min_lon"]), np.full(9, bb["max_lon"]),
                          bb["max_lon"] - t * (bb["max_lon"] - bb["min_lon"]), np.full(9, bb["min_lon"])])
    lat = np.concatenate([np.full(9, bb["min_lat"]), bb["min_lat"] + t * (bb["max_lat"] - bb["min_lat"]),
                          np.full(9, bb["max_lat"]), bb["max_lat"] - t * (bb["max_lat"] - bb["min_lat"])])
    e, n = transformer(4326, 27700).transform(lon, lat)
    poly = Polygon(zip(e, n))
    W, N = origin
    share = np.zeros((h, w))
    for j in range(h):
        for i in range(w):
            c = box(W + i * cs, N - (j + 1) * cs, W + (i + 1) * cs, N - j * cs)
            share[j, i] = poly.intersection(c).area / (cs * cs)
    return share


def nodes_app(bb: dict, origin: tuple[float, float], w: int, h: int, cs: float = CELL_M) -> list[float]:
    """The clipped grid's cell corners, transformed from BNG into the app frame
    (metres east and north of the model's SW corner, as the SPRI pins), so the
    web app can draw each 1 km cell where it falls: BNG is turned a little
    against the lat/lon model. Flat [x0, y0, x1, y1, ...], w + 1 per row,
    rows from the north edge of the clip."""
    from .spri import app_frame
    place, _, _ = app_frame(bb)
    W, N = origin
    out = []
    for j in range(h + 1):
        for i in range(w + 1):
            out += place(W + i * cs, N - j * cs)["app"]
    return out


def clip(bb: dict, code: str, year: int = YEAR, cache_dir: Path = DEFAULT_CACHE) -> dict:
    hdr, a, rec = total_grid(code, year, cache_dir)
    env = bng_envelope(bb, CELL_M)          # the model area plus one cell
    r0, c0, h, w = clip_window(hdr, env)
    v = a[r0:r0 + h, c0:c0 + w].astype(np.float64)
    origin = (hdr["xllcorner"] + c0 * hdr["cellsize"], hdr["yllcorner"] + (int(hdr["nrows"]) - r0) * hdr["cellsize"])
    share = model_cells(bb, origin, w, h, hdr["cellsize"])
    q = quantise(v)
    inside = v[(share > 0) & np.isfinite(v)]
    return {
        "pollutant": POLLUTANTS.get(code, code), "code": code, "year": year, "inventory": f"NAEI {2000 + INVENTORY} submission",
        "unit": UNITS.get(code, UNIT), "unit_note": UNIT_NOTES.get(code, UNIT_NOTE),
        "grid": {"format": "u16", "w": w, "h": h, "cell_m": hdr["cellsize"],
                 "origin_bng": [origin[0], origin[1]], "origin_is": "north-west corner of cell (0, 0); rows run south",
                 "scale": q["scale"], "offset": q["offset"], "nodata": q["nodata"],
                 "data": q["q"].ravel().tolist(),
                 "model_share": [round(float(x), 3) for x in share.ravel()],
                 "nodes_app": nodes_app(bb, origin, w, h, hdr["cellsize"]),
                 "nodes_are": "cell corners in app-frame metres east and north of the model's SW corner, flat [x, y, ...], (w + 1) per row, rows from the north"},
        "stats_model_cells": ({"cells": int(inside.size), "min": float(inside.min()), "median": float(np.median(inside)),
                               "max": float(inside.max())} if inside.size else {"cells": 0}),
        "uk_grid_total_t": float(np.nansum(a)),
        "file": {**rec, "member": hdr.get("member"), "sectors_cached": hdr.get("sectors", [])},
    }


def section(site: dict, codes=None, cache_dir: Path = DEFAULT_CACHE, year: int = YEAR) -> dict:
    """The bundle's pollution.naei section for one site."""
    bb = site["properties"]["model_bbox"]
    codes = list(codes or POLLUTANTS)
    with ThreadPoolExecutor(max_workers=4) as ex:       # downloads at most 4 at a time (cap 8)
        list(ex.map(lambda c: zip_path(c, year, cache_dir), codes))
    return {
        "fetched": time.strftime("%Y-%m-%d"),
        "source": {"publisher": "UK National Atmospheric Emissions Inventory (DESNZ)", "page": BASE,
                   "url_pattern": f"{BASE}/<inventory>/<pollutant>/<year>", "inventory": INVENTORY, "year": year},
        "pollutants": {c: clip(bb, c, year, cache_dir) for c in codes},
        "default": "nox",
        "clip": "the model area plus one 1 km cell, snapped to the NAEI grid",
        "caveat": "Modelled emissions estimates, not measured concentrations or exposure.",
        "attribution": ATTRIBUTION,
        "licence_status": LICENCE_STATUS,
        "labels": {"MODELLED": ["cell values (t/km²/yr; CO₂ as t C/km²/yr)", "pollutant", "year"],
                   "ASSUMED": [f"{CLASSES} quantile classes across the curated sites (data/{BREAKS_FILE})"]},
    }


def fetch(site: dict, cache_dir: Path = DEFAULT_CACHE) -> dict:
    return section(site, cache_dir=cache_dir)


# ---------------------------------------------------------------- class breaks

def quantile_breaks(values, k: int = CLASSES) -> list[float]:
    """k-1 breaks splitting the values into k quantile classes (ties collapse,
    so fewer classes are possible on flat data)."""
    v = np.sort(np.asarray([x for x in values if x is not None and math.isfinite(x)], dtype=float))
    if not v.size:
        return []
    qs = [float(np.quantile(v, i / k)) for i in range(1, k)]
    out = []
    for b in qs:
        if not out or b > out[-1]:
            out.append(b)
    return out


def cross_site_breaks(bundles: dict) -> dict:
    """Quantile breaks per pollutant over the model cells of every curated
    site ({site_id: bundle}); cells weighted equally whatever their share."""
    pooled: dict = {}
    meta = {}
    for sid, b in bundles.items():
        n = ((b.get("pollution") or {}).get("naei") or {}).get("pollutants") or {}
        for code, p in n.items():
            g = p["grid"]
            v = dequantise(np.array(g["data"], dtype=np.uint16), g["scale"], g["offset"], g["nodata"])
            share = np.array(g["model_share"])
            pooled.setdefault(code, []).extend(v[(share > 0) & np.isfinite(v)].tolist())
            meta[code] = (p["year"], p["unit"])
    return {"schema": "hyperscale-landscapes/naei-breaks@1", "classes": CLASSES, "method": "quantiles of the model "
            "cells of all curated sites (ASSUMED)", "made": time.strftime("%Y-%m-%d"),
            "sites": sorted(bundles), "pollutants": {c: {"year": meta[c][0], "unit": meta[c][1], "cells": len(v),
                                                         "breaks": quantile_breaks(v)} for c, v in pooled.items()}}


def _main(argv):
    from ..paths import data_dir
    import gzip
    sites = data_dir() / "sites"
    if "--breaks" in argv:
        bundles = {p.name.split(".")[0]: json.loads(gzip.decompress(p.read_bytes())) for p in sites.glob("*.bundle.json.gz")}
        out = cross_site_breaks(bundles)
        (data_dir() / BREAKS_FILE).write_text(json.dumps(out, indent=1) + "\n")
        print(json.dumps({c: v["breaks"] for c, v in out["pollutants"].items()}, indent=1))
        return
    for sid in [a for a in argv if not a.startswith("--")]:
        s = section(json.loads((sites / f"{sid}.geojson").read_text()))
        for c, p in s["pollutants"].items():
            print(sid, c, p["grid"]["w"], "x", p["grid"]["h"], p["stats_model_cells"], f"UK {p['uk_grid_total_t'] / 1e3:.0f} kt", flush=True)


if __name__ == "__main__":
    import sys
    _main(sys.argv[1:])
