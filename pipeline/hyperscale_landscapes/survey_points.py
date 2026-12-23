"""Real survey returns for the Point Cloud style (JC, 23 Dec 2026).

Writes ``data/sites/<site>.points.bin.gz`` (at most MAX_BYTES) and a
``survey_points`` note in the bundle. Screen only: nothing here is printed.

The model's area is divided into square cells, about 2.8 m wide (more where the model is larger). Each cell
keeps one of its laser returns, taken at random, and a cell whose return came
from a tree keeps up to two more. Each return keeps its own place, rounded to
a quarter of a cell, and its own height above the survey's ground model,
rounded to 0.2 m. Cells that sent back no return stay empty.

The files class the points only as ground and not ground, so ``tree`` and
``building`` come from the canopy model and the mapped buildings. Returns more
than STRAY_M above the survey's own surface (birds, noise) are dropped.

The points are read from the public bucket in memory, one 1 km tile at a
time, and are not kept. Sites whose survey has no point file under the OGL
get no file, and the style draws its even scatter of dots there as before.

    python -m hyperscale_landscapes.survey_points SITE...

Needs the optional ``points`` extra (laspy, lazrs).

File: gzip of  uint32 length of a JSON header | header | arrays
  up    w x h bytes, row 0 north: height code of the cell's return, 255 none
  cls   one byte for each cell at or over RAISED: 1 tree, 2 building, 3 other
  more  two bytes for each tree cell: height codes of its extra returns, 255 none
  sub   half a byte for each return: up's, then more's (0 for a missing one);
        low two bits the column, high two the row, in quarters of the cell
"""
from __future__ import annotations

import gzip
import json
import math
import struct
import sys
import time

import numpy as np

from .paths import data_dir
from .providers import DEFAULT_CACHE

CELL_M, CELLS_MAX, MAX_BYTES = 2.8, 650_000, 1_000_000
STEP_M, NONE = 0.2, 255
RAISED = 5                  # code: 1 m above the ground
STRAY_M, SINK_M = 1.0, 1.0
TREE, BUILDING, OTHER = 1, 2, 3


def thin(cell, up, cls, sub, n: int, seed: int = 1):
    """One return at random for each of n cells, and up to two more where the first is a tree's."""
    order = np.random.default_rng(seed).permutation(len(cell))
    order = order[np.argsort(cell[order], kind="stable")]
    c = cell[order]
    start = np.r_[True, c[1:] != c[:-1]] if len(c) else np.zeros(0, bool)
    first = np.maximum.accumulate(np.where(start, np.arange(len(c)), 0)) if len(c) else np.zeros(0, int)
    out = {"up": np.full(n, NONE, np.uint8), "cls": np.zeros(n, np.uint8), "sub": np.zeros(n, np.uint8),
           "more": np.full((n, 2), NONE, np.uint8), "more_sub": np.zeros((n, 2), np.uint8)}
    a = order[start]
    out["up"][cell[a]], out["cls"][cell[a]], out["sub"][cell[a]] = up[a], cls[a], sub[a]
    # the extras: the next tree returns in the same cell
    t = np.nonzero((out["cls"][c] == TREE) & (cls[order] == TREE) & ~start)[0]
    if len(t):
        _, s, k = np.unique(first[t], return_index=True, return_inverse=True)
        rank = np.arange(len(t)) - s[k]
        for r in (0, 1):
            i = order[t[rank == r]]
            out["more"][cell[i], r], out["more_sub"][cell[i], r] = up[i], sub[i]
    return out


def merge(a: dict, b: dict) -> None:
    """Fill a's empty cells from b (the next tile)."""
    m = (a["up"] == NONE) & (b["up"] != NONE)
    for k in a:
        a[k][m] = b[k][m]


def pack(g: dict, head: dict) -> bytes:
    up = g["up"]
    raised, tree = (up != NONE) & (up >= RAISED), g["cls"] == TREE
    sub = np.concatenate([g["sub"][up != NONE], g["more_sub"][tree].reshape(-1)])
    if len(sub) % 2:
        sub = np.r_[sub, np.uint8(0)]
    head = {**head, "none": NONE, "step_m": STEP_M, "raised_code": RAISED, "returns": int((up != NONE).sum() + (g["more"][tree] != NONE).sum()),
            "arrays": [["up", int(up.size)], ["cls", int(raised.sum())], ["more", int(2 * tree.sum())], ["sub", int(len(sub) // 2)]]}
    h = json.dumps(head, separators=(",", ":")).encode()
    body = b"".join([up.tobytes(), g["cls"][raised].tobytes(), g["more"][tree].tobytes(), (sub[0::2] | (sub[1::2] << 4)).astype(np.uint8).tobytes()])
    return gzip.compress(struct.pack("<I", len(h)) + h + body, 9, mtime=0)


def unpack(data: bytes) -> tuple[dict, dict]:
    raw = gzip.decompress(data)
    n = struct.unpack("<I", raw[:4])[0]
    head, o, arrays = json.loads(raw[4:4 + n]), 4 + n, {}
    for k, size in head["arrays"]:
        arrays[k] = np.frombuffer(raw, np.uint8, size, o)
        o += size
    return head, arrays


def _affine(bb):
    """National Grid -> metres in the model's frame (x east, y north), as a quadratic fit; the worst error in metres."""
    from pyproj import Transformer
    from .bake import app_projection
    to_xy, W, H = app_projection(bb)
    lon, lat = np.meshgrid(np.linspace(bb["min_lon"], bb["max_lon"], 9), np.linspace(bb["min_lat"], bb["max_lat"], 9))
    e, n = Transformer.from_crs(4326, 27700, always_xy=True).transform(lon.ravel(), lat.ravel())
    x, y = to_xy(lon.ravel(), lat.ravel())
    e0, n0 = float(e.mean()), float(n.mean())
    f = lambda e, n: np.stack([np.ones_like(e), e, n, e * n, e * e, n * n], -1)
    A = f((e - e0) / 1000, (n - n0) / 1000)
    kx, ky = (np.linalg.lstsq(A, np.asarray(v), rcond=None)[0] for v in (x, y))
    err = float(max(abs(A @ kx - x).max(), abs(A @ ky - y).max()))
    def go(e, n):
        a = f((e - e0) / 1000, (n - n0) / 1000)
        return a @ kx, a @ ky
    return go, W, H, err


def compute(site: str, bundle: dict, dsm: dict, cell_m: float | None = None, workers: int = 3) -> tuple[dict, dict] | None:
    """The thinned returns on the model's cells, and the note about them. None where the survey has no point file under the OGL."""
    from concurrent.futures import ThreadPoolExecutor
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject
    from scipy.ndimage import maximum_filter
    from . import eyelevel_trees as T
    from .providers import canopy, lidar
    progs = [p for p in dsm.get("programmes") or [] if p in T.LAZ_SUFFIX and p not in T.NOT_OGL]
    if not progs:
        return None
    bb, elements = bundle["bbox"], bundle["osm"]["elements"]
    to_app, W, H, err = _affine(bb)
    if err > 0.1:
        raise SystemExit(f"{site}: the frame fit is {err:.2f} m out")
    cell = cell_m or max(CELL_M, math.sqrt(W * H / CELLS_MAX))
    w, h = math.ceil(W / cell), math.ceil(H / cell)
    c = canopy.compute(bb, elements, DEFAULT_CACHE)
    chm, tr, res = c["chm"], c["transform"], canopy.RES_M
    rows, cols = chm.shape
    bounds = (tr.c, tr.f + rows * tr.e, tr.c + cols * tr.a, tr.f)

    def surface(kind):
        a, (west, north), _, _ = lidar.read_surface(bounds, DEFAULT_CACHE, res_m=res, kind=kind)
        out = np.full(chm.shape, np.nan, np.float32)
        reproject(source=a, destination=out, src_transform=from_origin(west, north, res, res), src_crs="EPSG:27700", dst_transform=tr, dst_crs="EPSG:27700",
                  src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.nearest)
        return out
    ground, top = surface("dtm"), surface("dsm")
    top = maximum_filter(np.where(np.isnan(top), -1e6, top), 3)
    built = canopy._mask(elements, lambda g: "building" in g and g["building"] != "no", tr, chm.shape, 1.0)
    canopy_on = maximum_filter(np.nan_to_num(chm) > canopy.NOT_TREE_M, 3)
    e0, n1, e1, n0 = tr.c, tr.f, bounds[2], bounds[1]
    names = [T.tile_name(e * 1000 + 1, n * 1000 + 1) for n in range(int(n0 // 1000), int(n1 // 1000) + 1) for e in range(int(e0 // 1000), int(e1 // 1000) + 1)]

    def one(job):
        k, name = job
        for prog in progs:
            keys = T._tile_keys(prog, name)
            if not keys:
                continue
            got, info = [], {"tiles": [], "points": 0, "strays": 0}
            for key in keys:
                x, y, z, _ = T.read_points(key)
                info["tiles"].append(key.rsplit("/", 1)[-1]); info["points"] += len(x)
                ax, ay = to_app(x, y)
                ok = (ax >= 0) & (ay >= 0) & (ax < W) & (ay < H)
                i, j = np.floor((x - e0) / tr.a).astype(np.int64), np.floor((y - n1) / tr.e).astype(np.int64)
                ok &= (i >= 0) & (j >= 0) & (i < cols) & (j < rows)
                ax, ay, z, i, j = ax[ok], ay[ok], z[ok], i[ok], j[ok]
                up = z - ground[j, i]
                good = np.isfinite(up) & (up > -SINK_M) & (z < top[j, i] + STRAY_M) & (up < STEP_M * (NONE - 1))
                info["strays"] += int((~good & np.isfinite(up)).sum())
                ax, ay, up, i, j = ax[good], ay[good], up[good], i[good], j[good]
                code = np.clip(np.rint(up / STEP_M), 0, NONE - 1).astype(np.uint8)
                cls = np.where(code < RAISED, 0, np.where(built[j, i], BUILDING, np.where(canopy_on[j, i], TREE, OTHER))).astype(np.uint8)
                fx, fy = ax / W * w, (H - ay) / H * h
                cx, cy = np.minimum(fx.astype(np.int64), w - 1), np.minimum(fy.astype(np.int64), h - 1)
                sub = (np.minimum(3, ((fx - cx) * 4).astype(np.int64)) | (np.minimum(3, ((fy - cy) * 4).astype(np.int64)) << 2)).astype(np.uint8)
                got.append((cy * w + cx, code, cls, sub))
            return prog, info, thin(*(np.concatenate(v) for v in zip(*got)), w * h, seed=k + 1)
        return None, {"missing": name}, None

    grid, info = thin(*(np.zeros(0, np.int64),) * 4, w * h), {"tiles": [], "tiles_missing": [], "points_read": 0, "strays_dropped": 0, "programmes": []}
    with ThreadPoolExecutor(workers) as ex:
        for prog, i, g in ex.map(one, list(enumerate(names))):
            if g is None:
                info["tiles_missing"].append(i["missing"])
                continue
            merge(grid, g)
            info["tiles"] += i["tiles"]; info["points_read"] += i["points"]; info["strays_dropped"] += i["strays"]
            if prog not in info["programmes"]:
                info["programmes"].append(prog)
    head = {"schema": "hyperscale-landscapes/survey-points@1", "site": site, "bbox": bb, "w": w, "h": h, "W_m": round(W, 2), "H_m": round(H, 2),
            "cell_m": round(cell, 2), "evidence": "DATA", "survey_years": dsm["survey_years"], "attribution": dsm.get("attribution"), **info}
    return grid, head


def bake(site: str) -> dict:
    from . import bake as B
    t0 = time.time()
    sites = data_dir() / "sites"
    bun = sites / f"{site}.bundle.json.gz"
    dsm = json.loads(gzip.decompress((sites / f"{site}.eyelevel.json.gz").read_bytes()))["elevation"].get("lidar_dsm") or {}
    cell = None
    while True:
        got = compute(site, json.loads(gzip.decompress(bun.read_bytes())), dsm, cell)
        if got is None:
            return {"site": site, "file": None, "why": "no point file under the OGL for this survey"}
        grid, head = got
        data = pack(grid, head)
        if len(data) <= MAX_BYTES:
            break
        cell = head["cell_m"] * math.sqrt(len(data) / MAX_BYTES) * 1.03
        print(f"  {site}: {len(data):,} bytes; again with cells of {cell:.2f} m", file=sys.stderr, flush=True)
    f = sites / f"{site}.points.bin.gz"
    f.write_bytes(data)
    head, _ = unpack(data)
    bundle = json.loads(gzip.decompress(bun.read_bytes()))      # read again: another step may have written it meanwhile
    bundle["survey_points"] = {"file": f.name, "bytes": len(data), **{k: head[k] for k in ("returns", "cell_m", "survey_years", "programmes", "evidence")}}
    B._write(bun, bundle)
    up = grid["up"]
    return {"site": site, "bytes": len(data), "bundle_bytes": bun.stat().st_size, "returns": head["returns"], "cell_m": head["cell_m"], "cells_with_none": round(float((up == NONE).mean()), 3),
            "tree": round(float((grid["cls"] == TREE).mean()), 3), "building": round(float((grid["cls"] == BUILDING).mean()), 3), "other": round(float((grid["cls"] == OTHER).mean()), 3),
            "points_read": head["points_read"], "strays": head["strays_dropped"], "missing": head["tiles_missing"], "programmes": head["programmes"], "seconds": round(time.time() - t0)}


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        raise SystemExit(0)
    for sid in sys.argv[1:]:
        print(json.dumps(bake(sid)), flush=True)
