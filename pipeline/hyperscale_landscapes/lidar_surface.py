"""The LiDAR surface on its own, for the "LiDAR" surface and the "Visual screening" view (JC, 24 Dec 2026).

    python -m hyperscale_landscapes.lidar_surface larbert auchtertool-cato [...]

Writes, in data/sites, for the web app to fetch only when one of the two is chosen:

  <site>.lidar.json.gz       heights of the surveyed surface (ground, trees and buildings) in metres, on nested
                             grids: about 5 m on the model, 10 m over the detail ring and, at sites with a 10 km
                             visibility map, 30 m to the edge of that map's circle
  <site>.lidar.shade.webp    relief shading of the same surface, 5 m cells, with <site>.lidar.near.webp, 2 m on the model
  <site>.lidar.screen.png    the visibility map with trees and buildings, and <site>.lidar.bare.png, bare ground
  lidar.json                 which sites have these files

Nothing here is read by the print, and the site bundles are not touched. Only Scottish Public Sector LiDAR is
used: where there is no survey there is no surface. Wires of mapped power lines are left out, as in ztv.py.
10 km maps are read from the GeoTIFFs of ztv.py (output/ztv), so run that first.
"""
from __future__ import annotations

import gzip
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from . import ztv as Z
from .eyelevel import decode_cells, sample_cells
from .paths import data_dir
from .providers import DEFAULT_CACHE

SCHEMA = "hyperscale-landscapes/site-lidar@1"
FAR_M, PER = 30.0, (6, 3)         # the widest spacing, and how many times finer the model and the ring are
GAP_DM = -9999                    # no survey, or outside the circle
PROPOSED = 10                     # the class of the proposed outlines in the visibility pictures
QUALITY = 72


def shade(z: np.ndarray, res: float) -> np.ndarray:
    """Relief shading 0..1: mostly from the north-west, with a little from three other sides so that no slope is lost."""
    gy, gx = np.gradient(np.where(np.isfinite(z), z, np.nanmean(z)), res)
    norm = np.sqrt(1 + gx ** 2 + gy ** 2)
    out = np.zeros(z.shape, np.float32)
    for az, w in ((315, 0.6), (270, 0.15), (0, 0.15), (45, 0.1)):
        a, el = math.radians(az), math.radians(42)
        lx, ly, lz = math.sin(a) * math.cos(el), math.cos(a) * math.cos(el), math.sin(el)
        out += w * np.clip((-gx * lx + gy * ly + lz) / norm, 0, 1)      # rows run south
    return np.clip(out / math.sin(math.radians(42)) * 0.78, 0, 1)


def encode_heights(z: np.ndarray) -> str:
    import base64
    dm = np.where(np.isfinite(z), np.round(np.nan_to_num(z) * 10), GAP_DM).astype(np.int32)
    return base64.b64encode(np.diff(dm, axis=1, prepend=0).astype("<i2").tobytes()).decode()


def nested(model, ring, reach) -> list[dict]:
    """The grids' frames, finest first, each inside the next with its edge on the next one's lines.
    model: (W, H); ring: how far the detail ring reaches, m; reach: (x0, y0, x1, y1) of the 10 km map, or None."""
    W, H = model
    nx, ny = max(1, round(W / FAR_M)), max(1, round(H / FAR_M))
    dx, dy = W / nx, H / ny
    frame = lambda w, s, e, n, k: {"x0_m": -w * dx, "y_top_m": H + n * dy, "dx_m": dx / k, "dy_m": dy / k, "w": (nx + w + e) * k + 1, "h": (ny + s + n) * k + 1}
    i, j = int(ring // dx), int(ring // dy)
    out = [frame(0, 0, 0, 0, PER[0]), frame(i, j, i, j, PER[1])]
    if reach:
        x0, y0, x1, y1 = reach
        out.append(frame(math.ceil(-x0 / dx), math.ceil(-y0 / dy), math.ceil((x1 - W) / dx), math.ceil((y1 - H) / dy), 1))
    return out


def vertices(f: dict):
    return f["x0_m"] + np.arange(f["w"]) * f["dx_m"], f["y_top_m"] - np.arange(f["h"]) * f["dy_m"]


def join_edges(z: np.ndarray, f: dict, outer: np.ndarray, g: dict) -> np.ndarray:
    """z with its outline laid on the wider grid's straight edges, so that no crack shows between the two."""
    k = round(g["dx_m"] / f["dx_m"])
    c0, r0 = round((f["x0_m"] - g["x0_m"]) / g["dx_m"]), round((g["y_top_m"] - f["y_top_m"]) / g["dy_m"])
    nc, nr = (f["w"] - 1) // k, (f["h"] - 1) // k
    z = z.copy()
    line = lambda v, n: np.interp(np.arange(n * k + 1) / k, np.arange(n + 1), v)
    z[0], z[-1] = line(outer[r0, c0:c0 + nc + 1], nc), line(outer[r0 + nr, c0:c0 + nc + 1], nc)
    z[:, 0], z[:, -1] = line(outer[r0:r0 + nr + 1, c0], nr), line(outer[r0:r0 + nr + 1, c0 + nc], nr)
    return z


def block_mean(z: np.ndarray, k: int) -> np.ndarray:
    """Running mean over k cells; NaN only where every cell is NaN."""
    from scipy.ndimage import uniform_filter
    ok = np.isfinite(z)
    n = uniform_filter(ok.astype(np.float32), k, mode="nearest")
    s = uniform_filter(np.where(ok, z, 0).astype(np.float32), k, mode="nearest")
    return np.where(n > 1e-3, s / np.maximum(n, 1e-3), np.nan)


def pick(a: np.ndarray, origin, E, N, fill):
    """The 5 m cells of ``a`` at National Grid points; ``fill`` outside."""
    e0, n1 = origin
    r, c = np.floor((n1 - N) / Z.RES_M).astype(int), np.floor((E - e0) / Z.RES_M).astype(int)
    ok = (r >= 0) & (c >= 0) & (r < a.shape[0]) & (c < a.shape[1])
    return np.where(ok, a[np.clip(r, 0, a.shape[0] - 1), np.clip(c, 0, a.shape[1] - 1)], fill)


def picture(path: Path, s: np.ndarray, app) -> dict:
    from PIL import Image
    Image.fromarray(np.uint8(np.round(s * 255)), "L").convert("RGB").save(path, "WEBP", quality=QUALITY, method=4)
    return {"file": path.name, "bytes": path.stat().st_size, "app": [round(float(v), 1) for v in app]}


def bake(site_id: str, cache_dir: Path = DEFAULT_CACHE, wide_dir: Path | None = None) -> dict:
    import rasterio
    import shapely
    from pyproj import Transformer
    from rasterio.features import geometry_mask
    from rasterio.transform import from_bounds
    t0 = time.time()
    sites = data_dir() / "sites"
    wide_dir = wide_dir or data_dir().parent / "output" / "ztv"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    bundle = json.loads(gzip.decompress((sites / f"{site_id}.bundle.json.gz").read_bytes()))
    dsm = json.loads(gzip.decompress((sites / f"{site_id}.eyelevel.json.gz").read_bytes()))["elevation"].get("lidar_dsm")
    if not dsm:
        raise SystemExit(f"{site_id}: no LiDAR surface model")
    ring = Z.ring_box(bundle)
    (W, H), T = ring["model"], Z.targets(site)
    pad = -max(ring["app"][0], ring["app"][1])
    tifs = {k: wide_dir / f"{site_id}_{k}_stated.tif" for k in ("bare", "screened")}
    wide = "visibility" in bundle and all(f.exists() for f in tifs.values())
    lon, lat = (np.array([bundle["bbox"][k] for k in q]) for q in (("min_lon", "max_lon"), ("min_lat", "max_lat")))
    to_app = lambda E, N: ((np.asarray(a[0]) - lon[0]) / (lon[1] - lon[0]) * W, (np.asarray(a[1]) - lat[0]) / (lat[1] - lat[0]) * H) if (a := Transformer.from_crs(27700, 4326, always_xy=True).transform(E, N)) else None
    centres = np.array([[t["geom"].centroid.x, t["geom"].centroid.y] for t in T]) if wide else None
    reach = None
    if wide:
        x, y = to_app(centres[:, 0], centres[:, 1])
        reach = (x.min() - Z.REACH_M, y.min() - Z.REACH_M, x.max() + Z.REACH_M, y.max() + Z.REACH_M)
    frames = nested((W, H), pad, reach)
    f = frames[-1]
    app = (f["x0_m"], f["y_top_m"] - (f["h"] - 1) * f["dy_m"], f["x0_m"] + (f["w"] - 1) * f["dx_m"], f["y_top_m"])
    if wide:                                    # the same squares as the map, so the survey is on disk already
        b = np.array([t["geom"].bounds for t in T])
        box = (*(b[:, :2].min(0) - Z.REACH_M), *(b[:, 2:].max(0) + Z.REACH_M))
    else:
        x0, y0, x1, y1 = ring["app"]
        X, Y = ring["to_bng"]([x0, x1, x0, x1], [y0, y0, y1, y1])
        box = (X.min(), Y.min(), X.max(), Y.max())
    G, S, org = Z.surfaces(box, cache_dir)
    strip = Z.wire_mask(Z.power_lines((org[0], org[1] - Z.RES_M * G.shape[0], org[0] + Z.RES_M * G.shape[1], org[1]), cache_dir) if wide else ring["power"], G.shape, org)
    if strip is not None:
        import hashlib
        keep = Path(cache_dir) / "ztv" / f"wires{Z.SOLID_PX}_{hashlib.sha1(np.packbits(strip).tobytes()).hexdigest()[:10]}_v1_{org[0]}_{org[1] - 5 * G.shape[0]}_{org[0] + 5 * G.shape[1]}_{org[1]}.npz"
        if keep.exists():
            with np.load(keep) as q:
                S = q["H"]
        else:
            S = Z.without_wires(G, S, strip, org, cache_dir)
    top = np.where(np.isfinite(S), np.fmax(S, G), G)
    if wide:
        yy, xx = np.meshgrid(org[1] - (np.arange(G.shape[0]) + 0.5) * Z.RES_M, org[0] + (np.arange(G.shape[1]) + 0.5) * Z.RES_M, indexing="ij")
        near = np.zeros(G.shape, bool)
        for cx, cy in centres:
            near |= np.hypot(xx - cx, yy - cy) <= Z.REACH_M
        del xx, yy
    # heights
    L = bundle["elevation"]["lidar"]
    fine = sample_cells(decode_cells(L), dsm["h"], dsm["w"]) + decode_cells(dsm)      # 2 m on the model, as at eye level
    zs = []
    for k, g in enumerate(frames):
        xs, ys = vertices(g)
        if k == 0:
            from scipy.ndimage import map_coordinates
            r, c = (H - ys) / H * dsm["h"] - 0.5, xs / W * dsm["w"] - 0.5
            zs.append(map_coordinates(block_mean(fine, 2), np.meshgrid(r, c, indexing="ij"), order=1, mode="nearest"))
            continue
        E, N = ring["to_bng"](*np.meshgrid(xs, ys))
        z = pick(block_mean(top, 2 if k == 1 else 6), org, E, N, np.nan)
        z[~np.isfinite(pick(top, org, E, N, np.nan))] = np.nan
        if wide and k == 2:
            z[~pick(near, org, E, N, False)] = np.nan
        zs.append(z)
    for k in range(len(zs) - 1, 0, -1):          # from the outside in
        zs[k - 1] = join_edges(zs[k - 1], frames[k - 1], zs[k], frames[k])
    # shading, on 5 m cells of the app's own frame, and 2 m on the model
    w, h = round((app[2] - app[0]) / Z.RES_M), round((app[3] - app[1]) / Z.RES_M)
    xs, ys = app[0] + (np.arange(w) + 0.5) * (app[2] - app[0]) / w, app[3] - (np.arange(h) + 0.5) * (app[3] - app[1]) / h
    E, N = ring["to_bng"](*np.meshgrid(xs, ys))
    shades = {"wide": picture(sites / f"{site_id}.lidar.shade.webp", pick(shade(top, Z.RES_M), org, E, N, 1.0), app),
              "near": picture(sites / f"{site_id}.lidar.near.webp", shade(fine, W / dsm["w"]), (0, 0, W, H))}
    # the visibility maps
    screen = None
    if "visibility" in bundle:
        from PIL import Image
        V = bundle["visibility"]
        screen = {}
        for kind in ("screened", "bare"):
            D = V["drapes"][kind]
            legend = D["legend"] if kind == "screened" else [x for x in D["legend"] if x["c"] != 9]
            if wide:
                with rasterio.open(tifs[kind]) as src:
                    a = pick(src.read(1), (src.bounds.left, src.bounds.top), E, N, 255)
                v = np.zeros(a.shape, np.uint8)
                for i, (lo, hi, _, _) in enumerate(Z.bands(len(T), Z.noun_of(T)), 1):
                    v[(a >= lo) & (a <= hi)] = i
                v[a == 0], v[a == 254] = Z.NONE_SEEN, 9
                at = app
            else:
                v, at = np.array(Image.open(sites / D["raster"]["file"])), D["raster"]["app"]
            if T:                               # the proposed outlines in black, as on the map sheets
                geoms = [shapely.transform(t["geom"], lambda q: np.column_stack(to_app(q[:, 0], q[:, 1]))) for t in T]
                v[~geometry_mask(geoms, v.shape, from_bounds(*at, v.shape[1], v.shape[0]), all_touched=True)] = PROPOSED
                legend = [*legend, {"c": PROPOSED, "colour": "#111111", "name": "The proposed buildings" if Z.noun_of(T) == "building" else "The areas proposed for building"}]
            screen[kind] = {**Z.raster(v, at, {x["c"]: x["colour"] for x in legend}, sites / f"{site_id}.lidar.{'screen' if kind == 'screened' else 'bare'}.png"), "legend": legend, "note": D["note"]}
    years = dsm["survey_years"]
    doc = {"schema": SCHEMA, "site": site_id, "bbox": bundle["bbox"], "fetched": time.strftime("%Y-%m-%d"), "survey_years": years, "gap_dm": GAP_DM,
           "levels": [{**{k: round(v, 5) for k, v in g.items()}, "data": encode_heights(z)} for g, z in zip(frames, zs)],
           "shade": shades, "screen": screen, "reach_km": Z.REACH_M / 1000 if wide else round(pad / 1000, 2), "circle": bool(wide),
           "no_survey_share": round(float(1 - np.isfinite(pick(top, org, E, N, np.nan)[pick(near, org, E, N, False)] if wide else pick(top, org, E, N, np.nan)).mean()), 4),
           "attribution": dsm["attribution"]}
    out = sites / f"{site_id}.lidar.json.gz"
    out.write_bytes(gzip.compress(json.dumps(doc, separators=(",", ":")).encode(), 9, mtime=0))
    size = out.stat().st_size + sum(s["bytes"] for s in shades.values()) + (screen["screened"]["bytes"] if screen else 0)
    return {"site": site_id, "file": out.name, "screen": bool(screen), "circle": bool(wide), "reach_km": doc["reach_km"], "survey_years": years,
            "bytes": size, "no_survey_share": doc["no_survey_share"], "levels": [[g["w"], g["h"]] for g in frames], "seconds": round(time.time() - t0, 1)}


def index() -> dict:
    """data/sites/lidar.json, from the files present."""
    sites, out = data_dir() / "sites", {}
    for f in sorted(sites.glob("*.lidar.json.gz")):
        d = json.loads(gzip.decompress(f.read_bytes()))
        parts = [f.name, *(s["file"] for s in d["shade"].values()), *([d["screen"]["screened"]["file"]] if d["screen"] else [])]
        out[d["site"]] = {"file": f.name, "bytes": sum((sites / p).stat().st_size for p in parts), "screen": bool(d["screen"]), "circle": d["circle"], "reach_km": d["reach_km"], "survey_years": d["survey_years"]}
    (sites / "lidar.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        raise SystemExit(0)
    for sid in (a for a in sys.argv[1:] if a != "--index"):
        print(json.dumps(bake(sid)), flush=True)
    if "--index" in sys.argv:
        print(json.dumps(index()))
