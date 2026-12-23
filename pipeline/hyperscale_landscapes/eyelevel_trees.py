"""Separate trees for the eye-level view (GIS quality brief, stage 8a).

Adds ``trees`` to ``data/sites/<site>.eyelevel.json.gz`` (never the main
bundle, and never read by the print):

  every tree top found in the canopy height model (trees.detect_tops, before
      it is thinned for the model view), with
  crown radius    measured: the canopy is divided between the tops by a
      watershed, and the radius is that of a circle of the same area;
  crown base      measured from the raw survey points: the BASE_PCT th
      percentile of the heights of returns over 1 m above the ground inside
      the crown, held to at most BASE_MAX of the tree's height;
  low             one bit per cell of the 2 m surface model: hedges, scrub
      and other growth that stands outside every crown.

The points are read from the public bucket in memory, one 1 km tile at a
time, and are not kept. They are classed only as ground and not ground, so
buildings, power lines and turbines are left out through the canopy model's
masks, and returns well above the tree top are dropped as strays. Where a
tile has no point file, or the file's terms are not the OGL (Phase 2), the
base is BASE_ASSUMED of the height and flagged ASSUMED.

    python -m hyperscale_landscapes.eyelevel_trees SITE...

Needs the optional ``points`` extra (laspy, lazrs).
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import struct
import sys
import time
import urllib.error
import urllib.request

import numpy as np

from .paths import data_dir
from .providers import DEFAULT_CACHE, USER_AGENT, require_online

RECORD, FIELDS = "<HHHBBB", ["x", "y", "h", "crown_r", "base", "type"]    # decimetres; type: bit 7 set where the base is assumed
ASSUMED_BIT = 128
BASE_PCT, BASE_MAX, BASE_ASSUMED = 5, 0.42, 0.25
MIN_RETURNS = 10            # fewer inside a crown: its base is assumed
R_MIN_M, R_MAX_M = 1.0, 9.0
STRAY_M = 1.0               # returns this far above the tree's own top are dropped
LOW_MAX_M = 6.0             # taller leftovers are edges of masked structures, not hedges
LAZ_SUFFIX = {"phase-3": "PHASE3", "phase-4": "PHASE4", "phase-5": "PHASE5", "phase-6": "PHASE6"}
NOT_OGL = {"phase-2"}       # DATA_LICENCES.md: its point clouds are the stated exception


def crowns(chm: np.ndarray, rows, cols, floor_m: float) -> np.ndarray:
    """Label of the tree each canopy pixel belongs to (1-based; 0 = none)."""
    import heapq
    from scipy import ndimage as ndi
    # Flood from the tops down, highest pixel first. (scipy's watershed_ift follows the smallest steps
    # rather than the highest ground, so it lets one crown run into its neighbour.)
    H, W = chm.shape
    sm = ndi.gaussian_filter(np.asarray(chm, np.float32), 1.0, mode="nearest")
    z = np.pad(sm, 1).ravel().tolist()
    lab = np.full((H + 2, W + 2), -1, np.int64)
    lab[1:-1, 1:-1] = np.where(chm >= floor_m, 0, -1)
    lab = lab.ravel().tolist()
    w = W + 2
    r = np.clip(np.round(rows).astype(int), 0, H - 1) + 1
    c = np.clip(np.round(cols).astype(int), 0, W - 1) + 1
    heap = []
    for i, p in enumerate((r * w + c).tolist()):
        lab[p] = i + 1
        heap.append((-z[p], i, p))
    heapq.heapify(heap)
    order = len(heap)
    near = (-1, 1, -w, w, -w - 1, -w + 1, w - 1, w + 1)
    while heap:
        _, _, p = heapq.heappop(heap)
        for d in near:
            q = p + d
            if lab[q] == 0:
                lab[q] = lab[p]
                order += 1
                heapq.heappush(heap, (-z[q], order, q))
    return np.maximum(np.array(lab, np.int32).reshape(H + 2, W + 2)[1:-1, 1:-1], 0)


def crown_radii(lab: np.ndarray, n: int, res_m: float) -> tuple[np.ndarray, int]:
    """Radius of a circle of each crown's area, and how many had to be clamped."""
    r = np.sqrt(np.bincount(lab.ravel(), minlength=n + 1)[1:n + 1] * res_m ** 2 / np.pi)
    c = np.clip(r, R_MIN_M, R_MAX_M)
    return c, int((c != r).sum())


class BaseHistogram:
    """Heights above ground of the returns in each crown, in decimetre bins."""
    def __init__(self, h):
        self.h, self.bins = np.asarray(h), 470
        self.n = np.zeros((len(h) + 1, self.bins), np.int32)
        self.strays = 0

    def add(self, label, above):
        ok = (label > 0) & (above > 1.0)
        label, above = label[ok], above[ok]
        high = above > self.h[label - 1] + STRAY_M
        self.strays += int(high.sum())
        label, b = label[~high], np.minimum(self.bins - 1, (above[~high] * 10).astype(np.int64))
        self.n += np.bincount(label.astype(np.int64) * self.bins + b, minlength=self.n.size).reshape(self.n.shape).astype(np.int32)

    def result(self):
        """base (m), assumed (bool), raw percentile share of height."""
        n = self.n[1:]
        tot = n.sum(1)
        at = (np.cumsum(n, 1) >= np.maximum(1, np.ceil(tot * BASE_PCT / 100))[:, None]).argmax(1) / 10
        assumed = tot < MIN_RETURNS
        base = np.where(assumed, BASE_ASSUMED * self.h, np.minimum(at, BASE_MAX * self.h))
        return base, assumed, np.where(assumed, np.nan, at / np.maximum(self.h, 0.1)), tot


def tile_name(e: float, n: float) -> str:
    """1 km square, e.g. NS8483."""
    from .providers.lidar import _LETTERS, _grid_origin
    e0, n0 = int(e // 100_000) * 100_000, int(n // 100_000) * 100_000
    sq = next(a + b for a in "NSTHJO" for b in _LETTERS if _grid_origin(a + b) == (e0, n0))
    return f"{sq}{int(e - e0) // 1000:02d}{int(n - n0) // 1000:02d}"


def _tile_keys(programme: str, name: str) -> list[str]:
    from .providers.lidar import BUCKET
    import re
    require_online(f"LiDAR point file list {name}")
    url = f"{BUCKET}/?list-type=2&prefix=lidar/{programme}/laz/27700/gridded/{name}_"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
        return re.findall(r"<Key>([^<]+\.laz)</Key>", r.read().decode())


def read_points(key: str):
    """x, y, z of a point file, read in memory and not kept."""
    import laspy
    from .providers.lidar import BUCKET
    require_online(f"LiDAR points {key}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{BUCKET}/{key}", headers={"User-Agent": USER_AGENT}), timeout=180) as r:
                raw = r.read()
            break
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(3)
    las = laspy.read(io.BytesIO(raw))
    return np.asarray(las.x), np.asarray(las.y), np.asarray(las.z), len(raw)


def measure_bases(lab, h, dtm, transform, programme: str, workers: int = 4) -> dict:
    """Crown bases from the point files under the canopy raster."""
    from concurrent.futures import ThreadPoolExecutor
    H = BaseHistogram(h)
    info = {"programme": programme, "tiles": [], "tiles_missing": [], "points": 0, "bytes_read": 0}
    if programme in NOT_OGL or programme not in LAZ_SUFFIX:
        info["note"] = "point files not used: not under the OGL, or none listed for this survey"
        return {"hist": H, "info": info}
    rows, cols = lab.shape
    e0, n1 = transform.c, transform.f
    e1, n0 = e0 + cols * transform.a, n1 + rows * transform.e
    names = [tile_name(e * 1000 + 1, n * 1000 + 1) for n in range(int(n0 // 1000), int(n1 // 1000) + 1) for e in range(int(e0 // 1000), int(e1 // 1000) + 1)]

    def one(name):
        got = []
        for key in _tile_keys(programme, name):
            x, y, z, size = read_points(key)
            c, r = np.floor((x - e0) / transform.a).astype(np.int64), np.floor((y - n1) / transform.e).astype(np.int64)
            ok = (c >= 0) & (r >= 0) & (c < cols) & (r < rows)
            c, r = c[ok], r[ok]
            L = lab[r, c]
            t = L > 0
            got.append((L[t], z[ok][t] - dtm[r[t], c[t]], len(x), size, key.rsplit("/", 1)[-1]))
        return name, got

    with ThreadPoolExecutor(workers) as ex:
        for name, got in ex.map(one, names):
            if not got:
                info["tiles_missing"].append(name)
            for L, a, n, size, key in got:
                H.add(L, a)
                info["tiles"].append(key); info["points"] += n; info["bytes_read"] += size
    return {"hist": H, "info": info}


def pack_bits(mask: np.ndarray) -> str:
    return base64.b64encode(np.packbits(mask.astype(np.uint8).ravel(), bitorder="little").tobytes()).decode()


def encode(x, y, h, r, base, kind, assumed) -> dict:
    dm = lambda v, top: np.clip(np.round(np.asarray(v) * 10), 0, top).astype(int)
    X, Y, Hh, R, B = dm(x, 65535), dm(y, 65535), dm(h, 65535), dm(r, 255), dm(base, 255)
    T = np.asarray(kind).astype(int) | np.where(assumed, ASSUMED_BIT, 0)
    order = np.lexsort((X, Y))
    data = b"".join(struct.pack(RECORD, X[i], Y[i], Hh[i], R[i], B[i], T[i]) for i in order)
    return {"record": RECORD, "fields": FIELDS, "unit_m": 0.1, "count": len(X), "data": base64.b64encode(data).decode()}


def decode(t: dict) -> dict:
    a = np.array(list(struct.iter_unpack(t["record"], base64.b64decode(t["data"]))), dtype=float).reshape(-1, len(t["fields"]))
    ty = a[:, 5].astype(int)
    return {"x": a[:, 0] / 10, "y": a[:, 1] / 10, "h": a[:, 2] / 10, "crown_r": a[:, 3] / 10, "base": a[:, 4] / 10,
            "type": ty & 127, "assumed": (ty & ASSUMED_BIT) > 0}


def tree_layer(site_id: str, bundle: dict, dsm: dict) -> tuple[dict, dict]:
    """The ``trees`` section, and the working arrays (for the report)."""
    from pyproj import Transformer
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject
    from . import trees
    from .bake import app_projection
    from .eyelevel import decode_cells
    from .providers import canopy, lidar
    from .providers import woodland as wl

    bb, elements = bundle["bbox"], bundle["osm"]["elements"]
    c = canopy.compute(bb, elements, DEFAULT_CACHE)
    chm, tr, res = c["chm"], c["transform"], canopy.RES_M
    t = trees.detect_tops(chm, res)
    clipped = t["h"] >= trees.CLIP_M - 0.05
    t = {k: v[~clipped] for k, v in t.items()}
    E, N = tr.c + (t["col"] + 0.5) * tr.a, tr.f + (t["row"] + 0.5) * tr.e
    n = len(E)
    ty = trees.classify(E, N, t["h"], wl.fetch(bb, DEFAULT_CACHE, osm_elements=elements))
    lab = crowns(chm, t["row"], t["col"], canopy.NOT_TREE_M)
    r, clamped = crown_radii(lab, n, res)

    rows, cols = chm.shape
    bounds = (tr.c, tr.f + rows * tr.e, tr.c + cols * tr.a, tr.f)
    dtm, (west, north), _, src = lidar.read_surface(bounds, DEFAULT_CACHE, res_m=res, kind="dtm")
    ground = np.full(chm.shape, np.nan, np.float32)
    reproject(source=dtm, destination=ground, src_transform=from_origin(west, north, res, res), src_crs="EPSG:27700", dst_transform=tr, dst_crs="EPSG:27700",
              src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.nearest)
    ground = np.where(np.isnan(ground), 1e6, ground)              # no ground: its points fall below 1 m and are ignored
    got = measure_bases(lab, t["h"], ground, tr, dsm["source"].removeprefix("scottish-lidar-").removesuffix("-dsm"))
    base, assumed, share, returns = got["hist"].result()

    lon, lat = Transformer.from_crs(27700, 4326, always_xy=True).transform(E, N)
    to_xy, W, H = app_projection(bb)
    x, y = to_xy(np.asarray(lon), np.asarray(lat))
    keep = (x >= 0) & (y >= 0) & (x <= W) & (y <= H)

    # Growth outside every crown, on the surface model's own cells.
    h2, w2 = dsm["h"], dsm["w"]
    dst_t = from_origin(bb["min_lon"], bb["max_lat"], (bb["max_lon"] - bb["min_lon"]) / w2, (bb["max_lat"] - bb["min_lat"]) / h2)
    crown = np.zeros((h2, w2), np.float32)
    reproject(source=(lab > 0).astype(np.float32), destination=crown, src_transform=tr, src_crs="EPSG:27700", dst_transform=dst_t, dst_crs="EPSG:4326", resampling=Resampling.average)
    struct_mask = canopy._mask(elements, canopy._structure_buffer, tr, chm.shape)
    ms = np.zeros((h2, w2), np.float32)
    reproject(source=struct_mask.astype(np.float32), destination=ms, src_transform=tr, src_crs="EPSG:27700", dst_transform=dst_t, dst_crs="EPSG:4326", resampling=Resampling.average)
    built = canopy._mask(elements, lambda g: "building" in g and g["building"] != "no", tr, chm.shape, 2.0)
    mb = np.zeros((h2, w2), np.float32)
    reproject(source=built.astype(np.float32), destination=mb, src_transform=tr, src_crs="EPSG:27700", dst_transform=dst_t, dst_crs="EPSG:4326", resampling=Resampling.average)
    above = decode_cells(dsm)
    out_of_crown = (above > 0) & (crown < 0.5) & (mb < 0.25)
    low = out_of_crown & (above <= LOW_MAX_M) & (ms < 0.5)

    A = [i for i in range(len(trees.ARCHETYPES))]
    sec = encode(x[keep], y[keep], t["h"][keep], r[keep], base[keep], ty["archetype"][keep], assumed[keep])
    cell_ha = (W / w2) * (H / h2) / 1e4
    ok = keep & ~assumed
    sec.update({"types": trees.ARCHETYPES, "low": {"w": w2, "h": h2, "bits": pack_bits(low), "order": "row 0 north, least significant bit first", "max_m": LOW_MAX_M, "ha": round(float(low.sum()) * cell_ha, 1)},
                "raised_not_drawn_ha": round(float((out_of_crown & ~low).sum()) * cell_ha, 1),
                "crown_radius": {"evidence": "DATA", "median_m": round(float(np.median(r[keep])), 1), "clamped": clamped, "clamp_m": [R_MIN_M, R_MAX_M], "method": "watershed of the 1 m canopy height model; circle of equal area"},
                "crown_base": {"evidence": "DATA where measured; ASSUMED where flagged", "measured": int(ok.sum()), "assumed": int((keep & assumed).sum()),
                               "held_to_cap": int((keep & (share > BASE_MAX)).sum()), "median_share_of_height": round(float(np.median((base / t["h"])[keep])), 3),
                               "rule": f"{BASE_PCT}th percentile of returns over 1 m, at most {BASE_MAX:g} of the height; assumed {BASE_ASSUMED:g} of the height with under {MIN_RETURNS} returns",
                               "strays_dropped": got["hist"].strays, **got["info"]},
                "typed_by_default_in_felled_woodland": int((keep & ty["drop"]).sum()), "excluded_at_clip": int(clipped.sum()),
                "by_type": {trees.ARCHETYPES[a]: int((ty["archetype"][keep] == a).sum()) for a in A},
                "survey_years": dsm["survey_years"], "leaves": "SCHEMATIC"})
    return sec, {"chm": chm, "lab": lab, "tops": t, "base": base, "share": share, "returns": returns, "assumed": assumed, "r": r, "hist": got["hist"].n, "keep": keep, "above": above, "low": low, "out": out_of_crown, "ms": ms}


def bake(site_id: str) -> dict:
    """Add the section to a site's existing companion file. Nothing else in it, or in the bundle, changes but the file's size."""
    from . import bake as B
    t0 = time.time()
    sites = data_dir() / "sites"
    comp, bun = sites / f"{site_id}.eyelevel.json.gz", sites / f"{site_id}.bundle.json.gz"
    before = comp.read_bytes()
    doc, bundle = json.loads(gzip.decompress(before)), json.loads(gzip.decompress(bun.read_bytes()))
    dsm = doc["elevation"]["lidar_dsm"]
    if doc["region"] == "US-NY" or not dsm:
        raise SystemExit(f"{site_id}: no LiDAR surface model, so no trees to separate")
    doc["trees"], _ = tree_layer(site_id, bundle, dsm)
    data = gzip.compress(json.dumps(doc, separators=(",", ":")).encode(), 9, mtime=0)
    if len(data) > 5_000_000:
        raise SystemExit(f"{site_id}: {len(data):,} bytes is over the 5 MB limit; nothing written")
    comp.write_bytes(data)
    bundle["eyelevel"].update(bytes=len(data), trees=doc["trees"]["count"])
    B._write(bun, bundle)
    return {"site": site_id, "before": len(before), "after": len(data), "seconds": round(time.time() - t0, 1),
            **{k: v for k, v in doc["trees"].items() if k not in ("data", "low", "fields", "record", "types")}, "low_ha": doc["trees"]["low"]["ha"]}


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        raise SystemExit(0)
    for sid in sys.argv[1:]:
        print(json.dumps(bake(sid)), flush=True)
