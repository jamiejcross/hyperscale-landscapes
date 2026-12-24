"""Terrain good enough to stand in (eye-level brief, stage 2).

Bakes ``data/sites/<site>.eyelevel.json.gz``, a companion to the site bundle
that the web app loads only when an eye-level view is opened, so the first
view of a model never waits for it. Screen only: nothing here is read by the
print. It holds, under the names they would have in the bundle:

  elevation.lidar_dsm   Scottish LiDAR surface model (first returns: trees,
      hedges, roofs) at 2 m over the model area, as HEIGHT ABOVE THE BUNDLE'S
      OWN 4 m DTM (``relative_to``), so DTM + this = DSM. Differences under
      0.5 m are stored as 0: they are grass, crops and noise. Wires of mapped
      overhead lines are taken out (``wires_removed_ha``). Encoded as
      ``elevation.lidar`` (int16 decimetres, delta-coded along each row, row 0
      north, spanning the bbox exactly). Each cell is from the same survey as
      the DTM where that survey has a DSM. New York: null. USGS 3DEP publishes
      a bare-earth DEM and the point cloud, but no first-return surface.
  context.horizon       Copernicus GLO-30 out to ``horizon_km`` round the
      model, vertex-registered as ``context.elevation``, with that section's
      own offset. Cells inside the context area are a constant run. In New
      York the horizon stops short of any Tier A boundary (indigenous.py).
  frame                 quadratic fits between the app's local frame and the
      region's grid (EPSG:27700, or UTM on NAD83(2011)), with their residual.

The bundle itself gets ``eyelevel``: the file's name, size and a summary.

    python -m hyperscale_landscapes.eyelevel [--eyelevel-horizon KM] SITE...
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import sys
import time

import numpy as np

from .context import M_PER_DEG_LAT, encode_grid, grid_spec, raster_sampler, vertex_xy
from .paths import data_dir
from .provenance import lookup as lookup_source
from .providers import DEFAULT_CACHE, BBox
from .providers import elevation as elev_provider

SCHEMA = "hyperscale-landscapes/site-eyelevel@1"
HORIZON_KM = 10.0
HORIZON_CELL_M = 40.0
DSM_RES_M = 2.0
DSM_FLOOR_M = 0.5
DSM_MIN_COVER = 0.5          # under this share of the model, no DSM option


def _frame(bb: dict):
    mlon = M_PER_DEG_LAT * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    return mlon, (bb["max_lon"] - bb["min_lon"]) * mlon, (bb["max_lat"] - bb["min_lat"]) * M_PER_DEG_LAT


def grid_epsg(region: str, bb: dict) -> int:
    if region != "US-NY":
        return 27700
    from .indigenous import working_crs
    return working_crs((bb["min_lon"] + bb["max_lon"]) / 2)


def frame_fit(bb: dict, epsg: int, reach_m: float) -> dict:
    """Quadratic fits app frame <-> grid over the model plus ``reach_m``."""
    from pyproj import Transformer
    mlon, W, H = _frame(bb)
    fwd = Transformer.from_crs(4326, epsg, always_xy=True)
    gx, gy = np.meshgrid(np.linspace(-reach_m, W + reach_m, 25), np.linspace(-reach_m, H + reach_m, 25))
    x, y = gx.ravel(), gy.ravel()
    E, N = fwd.transform(bb["min_lon"] + x / mlon, bb["min_lat"] + y / M_PER_DEG_LAT)

    def fit(a, b, targets, a0, b0, s):
        u, v = (a - a0) / s, (b - b0) / s
        A = np.column_stack([np.ones_like(u), u, v, u * u, u * v, v * v])
        cs = [np.linalg.lstsq(A, t, rcond=None)[0] for t in targets]
        return cs, max(float(np.abs(A @ c - t).max()) for c, t in zip(cs, targets))

    app0, s = (W / 2, H / 2), W / 2 + reach_m
    e0, n0 = float(np.mean(E)), float(np.mean(N))
    to_grid, r1 = fit(x, y, (E, N), *app0, s)
    to_app, r2 = fit(E, N, (x, y), e0, n0, s)
    rnd = lambda cs: [[round(float(v), 4) for v in c] for c in cs]
    return {"epsg": epsg, "app": {"x0": round(app0[0], 4), "y0": round(app0[1], 4), "s": round(s, 4)},
            "grid": {"x0": round(e0, 4), "y0": round(n0, 4), "s": round(s, 4)},
            "to_grid": rnd(to_grid), "to_app": rnd(to_app), "reach_m": reach_m, "residual_m": round(max(r1, r2), 3)}


def encode_cells(z: np.ndarray) -> str:
    dm = np.round(z * 10).astype(np.int32)
    return base64.b64encode(np.diff(dm, axis=1, prepend=0).astype("<i2").tobytes()).decode()


def decode_cells(g: dict) -> np.ndarray:
    d = np.frombuffer(base64.b64decode(g["data"]), dtype="<i2").reshape(g["h"], g["w"])
    return np.cumsum(d.astype(np.int32), axis=1) / 10


def sample_cells(z: np.ndarray, h: int, w: int) -> np.ndarray:
    """Cell-registered bilinear resampling to h x w, as elevation.js lidarSampler."""
    from scipy.ndimage import map_coordinates
    r = (np.arange(h) + 0.5) / h * z.shape[0] - 0.5
    c = (np.arange(w) + 0.5) / w * z.shape[1] - 0.5
    return map_coordinates(z, np.meshgrid(r, c, indexing="ij"), order=1, mode="nearest")


def without_thin(grid: np.ndarray, ground: np.ndarray, fine: np.ndarray, strip: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The 2 m surface with thin things in ``strip`` taken out, and the cells changed. fine: the same surface at 1 m."""
    from .ztv import thin_things
    k = round(fine.shape[0] / grid.shape[0])
    g = np.kron(ground, np.ones((k, k), np.float32))
    thin = thin_things(fine, g) & np.kron(strip, np.ones((k, k), bool))
    cells = lambda a: a.reshape(grid.shape[0], k, grid.shape[1], k)
    hit = cells(thin).any(axis=(1, 3))
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mean = np.nanmean(cells(np.where(thin, g, fine)), axis=(1, 3))
    hit &= np.isfinite(mean)
    return np.where(hit, np.fmin(mean, grid), grid).astype(np.float32), hit      # the two reads are averaged differently: never higher than before


def _no_wires(grid, ground, origin, match, bundle):
    """Wires of mapped overhead lines taken out as in the visibility maps (ztv.py): a line of sight passes between them."""
    from .providers import lidar
    from .ztv import bundle_elements, wire_mask
    strip = wire_mask(bundle_elements(bundle), grid.shape, origin, DSM_RES_M)
    if strip is None or not strip.any():
        return grid, 0.0
    e0, n1 = origin
    box = (e0, n1 - grid.shape[0] * DSM_RES_M, e0 + grid.shape[1] * DSM_RES_M, n1)
    k = round(DSM_RES_M)
    fine, _, _, _ = lidar.read_surface(box, DEFAULT_CACHE, res_m=1.0, kind="dsm", match=np.kron(match, np.ones((k, k), np.uint8)))
    out, hit = without_thin(grid, ground, fine, strip)
    return out, round(float(hit.sum()) * DSM_RES_M ** 2 / 1e4, 1)


def dsm_layer(bundle: dict) -> tuple[dict | None, str | None]:
    """The LiDAR surface model over the model area, or (None, why not)."""
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject
    from .providers import lidar
    L = bundle["elevation"].get("lidar")
    if not L or not str(L["source"]).startswith("scottish-lidar"):
        return None, "no Scottish LiDAR terrain in this bundle"
    bb = bundle["bbox"]
    box = BBox(bb["min_lat"], bb["max_lat"], bb["min_lon"], bb["max_lon"])
    bounds = elev_provider._bbox_osgb_bounds(box, pad_m=60.0)
    ground, _, _, match = lidar.read_surface(bounds, DEFAULT_CACHE, res_m=DSM_RES_M, kind="dtm")
    try:
        grid, (west, north), used, src = lidar.read_surface(bounds, DEFAULT_CACHE, res_m=DSM_RES_M, kind="dsm", match=match)
    except RuntimeError as e:
        return None, str(e)
    grid, wires = _no_wires(grid, ground, (west, north), match, bundle)
    _, W, H = _frame(bb)
    w, h = round(W / DSM_RES_M), round(H / DSM_RES_M)
    dst = np.full((h, w), np.nan, np.float32)
    reproject(source=grid, destination=dst, src_transform=from_origin(west, north, DSM_RES_M, DSM_RES_M), src_crs="EPSG:27700",
              dst_transform=from_origin(bb["min_lon"], bb["max_lat"], (bb["max_lon"] - bb["min_lon"]) / w, (bb["max_lat"] - bb["min_lat"]) / h),
              dst_crs="EPSG:4326", src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.bilinear)
    cover = float(1 - np.isnan(dst).mean())
    if cover < DSM_MIN_COVER:
        return None, f"the LiDAR surface model covers only {100 * cover:.0f}% of the model"
    above = dst - sample_cells(decode_cells(L), h, w)
    above[np.isnan(above) | (above < DSM_FLOOR_M)] = 0
    years = {p: lidar.PROGRAMME_CAPTURE.get(p, {}).get("years") for p in used}
    share = {p: round(float((src == lidar.PRIORITY.index(p)).mean()), 4) for p in used if p in lidar.PRIORITY}
    main = max(share, key=share.get) if share else used[0]
    return {"format": "int16-dm-rowdelta", "w": w, "h": h, "res_m": DSM_RES_M, "relative_to": "elevation.lidar",
            "floor_m": DSM_FLOOR_M, "source": f"scottish-lidar-{main}-dsm", "programmes": used, "programme_share": share,
            "years": years, "survey_years": years.get(main), "coverage": round(cover, 4),
            "same_survey_as_dtm": round(float((src == match)[src != 255].mean()), 4), "above_2m": round(float((above > 2).mean()), 4), "wires_removed_ha": wires,
            "attribution": L["attribution"].replace("Elevation:", "Surface model:"), "data": encode_cells(above)}, None


def horizon_layer(bundle: dict, km: float = HORIZON_KM, region: str = "GB-SCT") -> dict:
    """Copernicus GLO-30 out to ``km`` round the model."""
    bb, C = bundle["bbox"], bundle["context"]
    asked = km
    if region == "US-NY":                        # stop short of any territory boundary
        from . import indigenous
        near = indigenous.boundary_test(bb, indigenous.fetch_territories(bb, DEFAULT_CACHE), km * 1000)["features"]
        if near:
            km = min(km, math.floor(near[0]["distance_m"] / 1000 / 1.5))      # (/1.5: the square's corners reach further)
        if km * 1000 <= C["pad_m"]:
            raise SystemExit("a territory boundary lies inside the horizon: none baked")
    mlon, W, H = _frame(bb)
    spec = grid_spec(W, H, km * 1000, HORIZON_CELL_M)
    xs, ys = vertex_xy(spec)
    lon, lat = bb["min_lon"] + xs / mlon, bb["min_lat"] + ys / M_PER_DEG_LAT
    coarse, ext = elev_provider._fetch_copernicus(BBox(lat[-1], lat[0], lon[0], lon[-1]), DEFAULT_CACHE)
    z = raster_sampler(coarse.astype(np.float64), ext)(*np.meshgrid(lon, lat))
    sea = z <= 0.05
    offset = C["elevation"]["offset_m"]
    z = np.where(sea, 0, np.maximum(0, z + offset))
    ce, d = C["elevation"], 2 * HORIZON_CELL_M                                # cells well inside the context are never drawn
    X, Y = np.meshgrid(xs, ys)
    inner = (X > ce["x0_m"] + d) & (X < ce["x0_m"] + (ce["w"] - 1) * ce["dx_m"] - d) & (Y < ce["y_top_m"] - d) & (Y > ce["y_top_m"] - (ce["h"] - 1) * ce["dy_m"] + d)
    z[inner] = 0
    return {"format": "int16-dm-rowdelta", "w": spec["w"], "h": spec["h"], "data": encode_grid(z), "registration": "vertex", "dx_m": round(spec["dx"], 4), "dy_m": round(spec["dy"], 4),
            "x0_m": round(spec["x0"], 3), "y_top_m": round(spec["y_top"], 3), "horizon_km": km, "horizon_asked_km": asked,
            "offset_m": offset, "source": "copernicus-30m", "source_res_m": 30,
            "note": f"Copernicus GLO-30 (about 30 m; a radar surface, so it stands partly on woodland and buildings) on a {HORIZON_CELL_M:.0f} m grid",
            "attribution": lookup_source("copernicus-30m")["attribution"]}


def bake_eyelevel(site_id: str, km: float = HORIZON_KM) -> dict:
    """Write the companion file and the bundle's pointer to it. Every other
    section of the bundle is kept as it is, so the print cannot change."""
    from . import bake as B, indigenous
    from .release_gate import assert_public_ok
    t0 = time.time()
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    props = site["properties"]
    region = props.get("region") or "GB-SCT"
    if region == "US-NY":
        assert_public_ok(props)
        if indigenous.is_tier_a(props):
            raise SystemExit(f"{site_id}: Tier A site: no eye-level terrain is baked")
    path = sites / f"{site_id}.bundle.json.gz"
    before = path.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != props["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    if region == "US-NY":
        dsm, why = None, "USGS 3DEP has no first-return surface product (a bare-earth DEM and the point cloud only)"
    else:
        dsm, why = dsm_layer(bundle)
    horizon = horizon_layer(bundle, km, region)
    doc = {"schema": SCHEMA, "site": site_id, "region": region, "fetched": time.strftime("%Y-%m-%d"), "bbox": bundle["bbox"],
           "frame": frame_fit(bundle["bbox"], grid_epsg(region, bundle["bbox"]), horizon["horizon_km"] * 1000),
           "elevation": {"lidar_dsm": dsm, "lidar_dsm_missing": why}, "context": {"horizon": horizon}}
    out = sites / f"{site_id}.eyelevel.json.gz"
    # separate trees (eyelevel_trees.py) stand on the surface's own grid: kept while that is the same survey and size
    old = json.loads(gzip.decompress(out.read_bytes())) if out.exists() else {}
    trees = old.get("trees")
    if trees and dsm and all((old["elevation"]["lidar_dsm"] or {}).get(k) == dsm[k] for k in ("w", "h", "survey_years")) and old["bbox"] == doc["bbox"]:
        doc["trees"] = trees
    elif trees:
        print(f"{site_id}: the surface has changed, so its separate trees are left out: run eyelevel_trees {site_id} again", flush=True)
    data = gzip.compress(json.dumps(doc, separators=(",", ":")).encode(), 9, mtime=0)
    out.write_bytes(data)
    bundle["schema"] = B.SCHEMA
    bundle["eyelevel"] = {"file": out.name, "bytes": len(data), "horizon_km": horizon["horizon_km"], "dsm": bool(dsm),
                          "dsm_years": dsm and dsm["survey_years"], **({"trees": trees["count"]} if "trees" in doc else {})}
    after = B._write(path, bundle)
    return {"site": site_id, "bundle_before": len(before), "bundle_after": len(after), "eyelevel_bytes": len(data),
            "dsm_coverage": dsm and dsm["coverage"], "dsm_years": dsm and dsm["survey_years"], "dsm_same_survey": dsm and dsm["same_survey_as_dtm"],
            "above_2m": dsm and dsm["above_2m"], "no_dsm": why, "horizon_km": horizon["horizon_km"], "horizon_grid": f'{horizon["w"]}x{horizon["h"]}',
            "frame_residual_m": doc["frame"]["residual_m"], "seconds": round(time.time() - t0, 1)}


if __name__ == "__main__":
    args, km = sys.argv[1:], HORIZON_KM
    if "-h" in args or "--help" in args or not args:
        print(__doc__)
        raise SystemExit(0)
    if "--eyelevel-horizon" in args:
        i = args.index("--eyelevel-horizon")
        km = float(args[i + 1])
        del args[i:i + 2]
    for sid in args:
        print(json.dumps(bake_eyelevel(sid, km)), flush=True)
