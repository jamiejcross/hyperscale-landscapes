"""Zone of theoretical visibility: from where could the proposed buildings be
seen, given the shape of the land? (docs/ztv-method.md, approved by JC 23 Dec 2026)

    python -m hyperscale_landscapes.ztv larbert auchtertool-cato [--out DIR]     # 10 km: map sheets, GeoTIFFs and the layer
    python -m hyperscale_landscapes.ztv --ring greenock                          # only the layer, over the model and its detail ring

Two maps, always apart: over BARE ground, and SCREENED by the trees and
buildings of the LiDAR surface model. MODELLED. The proposal's outlines and
heights are the site record's; nothing is run where a height is not on record.

Where the record gives a height and a boundary but no layout, --ring maps where a
building of that height could be seen from if it stood anywhere inside the
boundary (JC, 23 Dec 2026).

For each cell of a 5 m British National Grid: is there a straight line from an
eye 1.6 m above the ground to any point of a building's roof, with curvature
and refraction as in eyelevel_math.py? Worked outward from each roof point along
rays one cell apart at the far edge, keeping the steepest slope met so far.
"""
from __future__ import annotations

import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .eyelevel_math import EARTH_R_M, REFRACTION_K
from .paths import data_dir
from .providers import DEFAULT_CACHE

RES_M = 5.0
REACH_M = 10_000.0
EYE_M = 1.6
EDGE_STEP_M = 25.0
GRID_M = 50.0                 # spacing of the points inside a boundary with no layout
STRIP_M = 60.0                # parts of a boundary narrower than this (access roads, cable routes) could not hold a building
COVER_M = 2.0                 # surface this far above the ground: under trees or a building, not assessed
DROP = (1 - 2 * REFRACTION_K) / (2 * EARTH_R_M)
TESTS = {"stated": (1.0, EYE_M), "lower": (0.75, EYE_M), "higher": (1.25, EYE_M), "eye_2m": (1.0, 2.0)}      # share of the stated height, eye height


def targets(site: dict) -> list[dict]:
    """The proposed buildings with an outline and a height, on the National Grid."""
    import shapely
    from pyproj import Transformer
    fwd = Transformer.from_crs(4326, 27700, always_xy=True).transform
    out = []
    for b in (site["properties"].get("massing") or {}).get("buildings") or []:
        if b.get("height_m") and b.get("geometry"):
            g = shapely.transform(shapely.geometry.shape(b["geometry"]), lambda c: np.column_stack(fwd(c[:, 0], c[:, 1])))
            out.append({"name": b["name"], "height_m": float(b["height_m"]), "evidence": b.get("evidence"), "kind": b.get("kind"), "height_basis": b.get("height_basis"), "geom": g if g.is_valid else g.buffer(0)})
    return out


def anywhere(site: dict) -> dict | None:
    """For a site with a stated height and a boundary but no layout: the boundary, and the ground in it wide
    enough for a building. None where there is a layout, or one is published but not yet traced."""
    import shapely
    from pyproj import Transformer
    m = site["properties"].get("massing") or {}
    e, red = m.get("extent") or {}, m.get("red_line") or {}
    if targets(site) or not e.get("height_m") or not red.get("geometry") or e.get("layout_note"):
        return None
    fwd = Transformer.from_crs(4326, 27700, always_xy=True).transform
    g = shapely.transform(shapely.geometry.shape(red["geometry"]), lambda c: np.column_stack(fwd(c[:, 0], c[:, 1]))).buffer(0)
    wide = g.buffer(-STRIP_M / 2).buffer(STRIP_M / 2).intersection(g)
    return {"name": "anywhere inside the boundary", "height_m": float(e["height_m"]), "evidence": "indicative", "kind": "anywhere", "height_basis": e.get("quote"), "geom": g, "wide": wide}


def boundary_points(wide) -> np.ndarray:
    """Points every GRID_M inside the ground wide enough for a building, and along its edge."""
    import shapely
    x0, y0, x1, y1 = wide.bounds
    X, Y = np.meshgrid(np.arange(x0 + GRID_M / 2, x1, GRID_M), np.arange(y0 + GRID_M / 2, y1, GRID_M))
    inside = shapely.contains_xy(wide, X, Y)
    edge = [p.exterior.interpolate(d).coords[0] for p in getattr(wide, "geoms", [wide]) for d in np.arange(0, p.exterior.length, GRID_M)]
    return np.vstack([np.column_stack([X[inside], Y[inside]]), np.array(edge)])


def roof_points(geom) -> np.ndarray:
    """Corners, points every 25 m along each roof edge, and the centre."""
    pts = []
    for p in getattr(geom, "geoms", [geom]):
        c = np.asarray(p.exterior.simplify(1.0).coords)
        for a, b in zip(c, c[1:]):
            n = max(1, math.ceil(math.hypot(*(b - a)) / EDGE_STEP_M))
            pts += [a + (b - a) * i / n for i in range(n)]
    c = geom.representative_point() if not geom.contains(geom.centroid) else geom.centroid
    return np.array([*pts, (c.x, c.y)])


def _read_square(args):
    from .providers import lidar
    e, n, cache = args
    box = (e, n, e + 1000, n + 1000)
    empty = np.full((200, 200), np.nan, np.float32)
    try:
        dtm, _, _, prog = lidar.read_surface(box, Path(cache), res_m=RES_M)
    except RuntimeError:
        return e, n, empty, empty
    try:
        fine, _, _, _ = lidar.read_surface(box, Path(cache), res_m=1.0, kind="dsm", match=np.kron(prog, np.ones((5, 5), np.uint8)))
        f = fine.reshape(200, 5, 200, 5)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            dsm = np.nanmax(f, axis=(1, 3))
    except RuntimeError:
        dsm = empty
    return e, n, dtm, dsm


def surfaces(box, cache_dir: Path = DEFAULT_CACHE, workers: int = 12):
    """(ground, highest surface, (e0, n1)) at 5 m over whole kilometre squares; NaN where there is no survey."""
    e0, n0 = (int(math.floor(v / 1000) * 1000) for v in box[:2])
    e1, n1 = (int(math.ceil(v / 1000) * 1000) for v in box[2:])
    d = Path(cache_dir) / "ztv"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"v1_{e0}_{n0}_{e1}_{n1}.npz"
    if not f.exists():
        rows, cols = (n1 - n0) // 5, (e1 - e0) // 5
        G, H = (np.full((rows, cols), np.nan, np.float32) for _ in range(2))
        jobs = [(e, n, str(cache_dir)) for e in range(e0, e1, 1000) for n in range(n0, n1, 1000)]
        from .providers import lidar
        for kind in ("dtm", "dsm"):
            lidar.tile_index(Path(cache_dir), kind=kind)
        with ThreadPoolExecutor(workers) as ex:
            for i, (e, n, g, h) in enumerate(ex.map(_read_square, jobs)):
                r, c = (n1 - n - 1000) // 5, (e - e0) // 5
                G[r:r + 200, c:c + 200], H[r:r + 200, c:c + 200] = g, h
                if i % 50 == 0:
                    print(f"  LiDAR squares {i}/{len(jobs)}", flush=True)
        part = f.with_suffix(".part.npz")
        np.savez_compressed(part, G=G, H=H)
        part.replace(f)
    with np.load(f) as z:
        return z["G"], z["H"], (e0, n1)


def sweep(surface: np.ndarray, eye: np.ndarray, origin, points: np.ndarray, reach: float = REACH_M, res: float = RES_M) -> np.ndarray:
    """Cells whose eye height (``eye``, NaN: not assessed) sees any of ``points`` (x, y, z) over ``surface``.
    Gaps in ``surface`` hide nothing."""
    from scipy.ndimage import map_coordinates
    rows, cols = surface.shape
    e0, n1 = origin
    solid = np.where(np.isfinite(surface), surface, -1e4).astype(np.float32)
    seen = np.zeros(surface.shape, bool)
    yy, xx = np.meshgrid(n1 - (np.arange(rows) + 0.5) * res, e0 + (np.arange(cols) + 0.5) * res, indexing="ij")
    n_ray = int(math.ceil(2 * math.pi * reach / res))
    d = np.arange(1, int(reach / res) + 1, dtype=np.float32) * res
    ang = np.arange(n_ray, dtype=np.float32) * (2 * math.pi / n_ray)
    sin, cos = np.sin(ang)[:, None], np.cos(ang)[:, None]
    for key in {(round(x, 2), round(y, 2)) for x, y, _ in points}:
        x0, y0 = key
        zs = [z for x, y, z in points if (round(x, 2), round(y, 2)) == key]
        prof = map_coordinates(solid, [(n1 - (y0 + sin * d)) / res - 0.5, (x0 + cos * d - e0) / res - 0.5], order=1, mode="constant", cval=-1e4)
        prof -= DROP * d * d
        dx, dy = xx - x0, yy - y0
        dist = np.hypot(dx, dy)
        want = (dist <= reach) & (dist > res) & np.isfinite(eye) & ~seen
        ray = np.rint(np.arctan2(dy[want], dx[want]) / (2 * math.pi / n_ray)).astype(int) % n_ray
        dc = dist[want]
        # the last sample at least one step short of the eye: what stands at the viewer is not in the way
        k = np.clip((dc / res).astype(int) - 2, -1, len(d) - 1)
        z_eye = eye[want] - DROP * dc * dc
        got = np.zeros(len(dc), bool)
        for z in zs:
            top = np.maximum.accumulate((prof - z) / d, axis=1)
            horizon = np.where(k >= 0, top[ray, np.maximum(k, 0)], -np.inf)
            got |= (z_eye - z) / dc >= horizon
        seen[want] = got
    return seen


WIRES_M = {"line": 15.0, "minor_line": 7.5}      # half-width of the strip along a mapped power line where wires are looked for
SOLID_PX = 5                                     # in that strip, what is at least this many metres across both ways is a tree or a building, not a wire.
#                                                # Larbert, 10 km: at 3 m, 72% of the points along pylon lines keep something over 6 m high; at 5 m, 28%


def wire_mask(els, shape, origin, res_m: float = RES_M) -> np.ndarray | None:
    """Cells along mapped overhead lines."""
    import shapely
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    g = [shapely.LineString(xy).buffer(w) for k, w in WIRES_M.items() for xy in _lines(e for e in els if (e.get("tags") or {}).get("power") == k)]
    return rasterize(g, shape, transform=from_origin(*origin, res_m, res_m), all_touched=True).astype(bool) if g else None


def thin_things(fine: np.ndarray, ground: np.ndarray, px: int = SOLID_PX) -> np.ndarray:
    """The 1 m cells that stand up from the ground but belong to nothing px metres across both ways.
    Wires are a few metres across at most in the 1 m survey, so they do not survive an opening of px metres; a tree or a house does."""
    from scipy.ndimage import binary_opening
    up = np.isfinite(fine) & (fine - ground > COVER_M)
    return up & ~binary_opening(np.pad(up, px, mode="edge"), np.ones((px, px), bool))[px:-px, px:-px]


def solid_top(fine: np.ndarray, ground: np.ndarray, px: int = SOLID_PX) -> np.ndarray:
    """The highest surface in each cell without thin things. fine: the 1 m surface; ground: the cells' ground."""
    k = round(fine.shape[0] / ground.shape[0])
    g = np.kron(ground, np.ones((k, k), np.float32))
    top = np.where(thin_things(fine, g, px), g, np.where(np.isfinite(fine), fine, -np.inf))
    top = top.reshape(ground.shape[0], k, ground.shape[1], k).max(axis=(1, 3))
    return np.where(np.isfinite(top), top, np.nan).astype(np.float32)


def _solid_square(args):
    from .providers import lidar
    e, n, ground, cache = args
    box = (e, n, e + 1000, n + 1000)
    try:
        _, _, _, prog = lidar.read_surface(box, Path(cache), res_m=RES_M)
        fine, _, _, _ = lidar.read_surface(box, Path(cache), res_m=1.0, kind="dsm", match=np.kron(prog, np.ones((5, 5), np.uint8)))
    except RuntimeError:
        return None
    return solid_top(fine, ground)


def without_wires(G, H, strip, origin, cache_dir: Path, workers: int = 12) -> np.ndarray:
    """H with the wires taken out of the strip along mapped overhead lines. Left in, they stand in the map as a solid wall."""
    e0, n1 = origin
    raised = strip & (H - G > COVER_M)
    squares = sorted({(r // 200, c // 200) for r, c in zip(*np.nonzero(raised))})
    out = H.copy()
    jobs = [(e0 + c * 1000, n1 - (r + 1) * 1000, G[r * 200:(r + 1) * 200, c * 200:(c + 1) * 200], str(cache_dir)) for r, c in squares]
    with ThreadPoolExecutor(workers) as ex:
        for (r, c), top in zip(squares, ex.map(_solid_square, jobs)):
            if top is None:
                continue
            at = np.s_[r * 200:(r + 1) * 200, c * 200:(c + 1) * 200]
            out[at] = np.where(raised[at] & np.isfinite(top), top, H[at])
    return out


def _building(job):
    path, geom, polys, tops, box, reach = job      # geom: a building, or points (x, y, height above it) already worked out
    with np.load(path) as z:
        G, H = z["G"], z["H"]
    e0, n1 = box
    from rasterio.features import geometry_mask
    from rasterio.transform import from_origin
    solid = np.where(np.isfinite(H), np.fmax(H, G), G)
    inside = ~geometry_mask(polys, G.shape, from_origin(e0, n1, RES_M, RES_M), all_touched=True)
    solid[inside] = G[inside]                 # what stands inside the proposed outlines today would go
    covered = np.isfinite(H) & (H - G > COVER_M)
    out = {}
    for kind, surf, stand in (("bare", G, G), ("screened", solid, np.where(covered | ~np.isfinite(H), np.nan, G))):
        for name, (top, eye) in tops.items():
            pts = geom + [0, 0, top] if isinstance(geom, np.ndarray) else np.column_stack([roof_points(geom), np.full(len(roof_points(geom)), top)])
            out[kind, name] = np.packbits(sweep(surf, stand + eye, box, pts, reach))
    return out


def bundle_elements(bundle: dict) -> list:
    """The OpenStreetMap elements of a bundle: the model's and its surroundings'."""
    return [e for o in (bundle.get("osm"), (bundle.get("context") or {}).get("osm")) for e in (o or {}).get("elements", [])]


def ring_box(bundle: dict) -> dict:
    """The model and its detail ring: ``app`` (x0, y0, x1, y1) in metres from the model's south-west
    corner, and to_bng, from those metres to the National Grid."""
    from pyproj import Transformer
    bb, E = bundle["bbox"], bundle["detail"].get("elevation_far") or bundle["detail"]["elevation"]
    mlat = 111_320.0
    mlon = mlat * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    fwd = Transformer.from_crs(4326, 27700, always_xy=True).transform
    return {"app": (E["x0_m"], E["y_top_m"] - E["h"] * E["dy_m"], E["x0_m"] + E["w"] * E["dx_m"], E["y_top_m"]),
            "model": ((bb["max_lon"] - bb["min_lon"]) * mlon, (bb["max_lat"] - bb["min_lat"]) * mlat),
            "power": bundle_elements(bundle),
            "to_bng": lambda x, y: fwd(bb["min_lon"] + np.asarray(x) / mlon, bb["min_lat"] + np.asarray(y) / mlat)}


def compute(site_id: str, cache_dir: Path = DEFAULT_CACHE, workers: int = 6, ring: dict | None = None) -> dict:
    """Both maps, to 10 km with the height tests; with ``ring`` (ring_box), at the stated height over that box only."""
    site = json.loads((data_dir() / "sites" / f"{site_id}.geojson").read_text())
    T, free = targets(site), anywhere(site)
    if free and not ring:
        raise SystemExit(f"{site_id}: no layout on record, so only the layer over the model and its ring is made (--ring)")
    if free:
        T = [free]
    if not T:
        raise SystemExit(f"{site_id}: no proposed building with an outline and a height on record")
    b = np.array([t["geom"].bounds for t in T])
    reach, tests = REACH_M, TESTS
    box = (*(b[:, :2].min(0) - REACH_M), *(b[:, 2:].max(0) + REACH_M))
    if ring:                      # everything between a building and a place in the box is in the box too
        x0, y0, x1, y1 = ring["app"]
        X, Y = ring["to_bng"]([x0, x1, x0, x1], [y0, y0, y1, y1])
        box = (X.min(), Y.min(), X.max(), Y.max())
        reach, tests = float(max(np.hypot(np.abs(b[:, [0, 2]][:, :, None] - X).max(), np.abs(b[:, [1, 3]][:, :, None] - Y).max()), RES_M)), {"stated": TESTS["stated"]}
    G, H, org = surfaces(box, cache_dir)
    e0, n1 = org
    from rasterio.features import geometry_mask
    from rasterio.transform import from_origin
    tr = from_origin(e0, n1, RES_M, RES_M)
    strip = wire_mask(ring["power"] if ring else power_lines((e0, n1 - RES_M * G.shape[0], e0 + RES_M * G.shape[1], n1), cache_dir), G.shape, org)
    jobs = []
    f = Path(cache_dir) / "ztv" / f"v1_{e0}_{n1 - 5 * G.shape[0]}_{e0 + 5 * G.shape[1]}_{n1}.npz"
    if strip is not None:
        import hashlib
        f = f.with_name(f"wires{SOLID_PX}_{hashlib.sha1(np.packbits(strip).tobytes()).hexdigest()[:10]}_{f.name}")
        if not f.exists():
            part = f.with_suffix(".part.npz")
            np.savez(part, G=G, H=without_wires(G, H, strip, org, cache_dir))
            part.replace(f)
        with np.load(f) as z:
            H = z["H"]
    for t in T:
        under = G[~geometry_mask([t["geom"]], G.shape, tr)]
        t["base"] = float(np.nanmedian(under))
        t["ground_range"] = [round(float(np.nanmin(under)), 1), round(float(np.nanmax(under)), 1)]
        if free:                  # each point stands on its own ground; a cell counts if it could see any of them
            P = boundary_points(t["wide"])
            z = G[((n1 - P[:, 1]) / RES_M).astype(int), ((P[:, 0] - e0) / RES_M).astype(int)]
            P = np.column_stack([P, z])[np.isfinite(z)]
            t["points"] = len(P)
            jobs += [(f, P[i::4 * workers], [t["geom"]], {k: (t["height_m"] * v, eye) for k, (v, eye) in tests.items()}, org, reach) for i in range(4 * workers)]
            continue
        jobs.append((f, t["geom"], [u["geom"] for u in T], {k: (t["base"] + t["height_m"] * v, eye) for k, (v, eye) in tests.items()}, org, reach))
    with ProcessPoolExecutor(min(workers, len(jobs))) as ex:
        res = list(ex.map(_building, jobs))
    count = {k: sum(np.unpackbits(r[k])[:G.size].reshape(G.shape).astype(np.uint8) for r in res) for k in res[0]}
    if free:
        count = {k: np.minimum(c, 1) for k, c in count.items()}
    yy, xx = np.meshgrid(n1 - (np.arange(G.shape[0]) + 0.5) * RES_M, e0 + (np.arange(G.shape[1]) + 0.5) * RES_M, indexing="ij")
    import shapely
    near = np.zeros(G.shape, bool)
    for t in T:
        c = t["geom"].centroid
        near |= np.hypot(xx - c.x, yy - c.y) <= reach
    own = ~geometry_mask([shapely.unary_union([t["geom"] for t in T])], G.shape, tr)
    covered = np.isfinite(H) & (H - G > COVER_M)
    # 0..n: buildings that could be seen; 254: under trees or a building, not assessed; 255: outside, or no survey
    layers = {}
    for (kind, name), c in count.items():
        v = c.copy()
        v[~near | ~np.isfinite(G) | own] = 255
        if kind == "screened":
            v[(v != 255) & covered] = 254
            v[(v != 255) & ~np.isfinite(H)] = 255
        layers[kind, name] = v
    return {"site": site_id, "props": site["properties"], "targets": T, "origin": org, "layers": layers, "ground": G, "surface": H, "near": near, "wires": strip is not None}


def stats(r: dict) -> dict:
    ha = RES_M ** 2 / 1e4
    out = {}
    for (kind, name), v in r["layers"].items():
        ok = v < 254
        out[f"{kind}_{name}"] = {"assessed_km2": round(float(ok.sum()) * ha / 100, 1), "could_be_seen_km2": round(float((ok & (v > 0)).sum()) * ha / 100, 1),
                                 "share": round(float((ok & (v > 0)).sum() / max(1, ok.sum())), 3),
                                 "not_assessed_km2": round(float((v == 254).sum()) * ha / 100, 1),
                                 "no_survey_km2": round(float(((v == 255) & r["near"]).sum()) * ha / 100, 1)}
    return out


def write_tif(path: Path, v: np.ndarray, origin, tags: dict) -> None:
    import rasterio
    from rasterio.transform import from_origin
    path.unlink(missing_ok=True)
    with rasterio.open(path, "w", driver="COG", width=v.shape[1], height=v.shape[0], count=1, dtype="uint8", crs="EPSG:27700",
                       transform=from_origin(*origin, RES_M, RES_M), nodata=255, compress="DEFLATE", overview_resampling="nearest") as dst:
        dst.write(v, 1)
        dst.update_tags(**tags)


# ----------------------------------------------------- what is mapped round the site

PATHS = "footway|path|cycleway|bridleway|track|steps|pedestrian"

MAPPED = {"buildings": 'way["building"];out ids bb;',
          "paths": f'(way["highway"~"^({PATHS})$"]["foot"~"^(yes|designated|permissive)$"];way["highway"~"^({PATHS})$"]["access"~"^(yes|permissive)$"];way["designation"~"core_path|public_footpath|public_bridleway"];);out tags geom;',
          "water": '(way["natural"="water"];relation["natural"="water"];);out geom;'}


def _bounds(box) -> str:
    from pyproj import Transformer
    e0, n0, e1, n1 = box
    lon, lat = Transformer.from_crs(27700, 4326, always_xy=True).transform(np.array([e0, e1, e0, e1]), np.array([n0, n0, n1, n1]))
    return f"{lat.min():.5f},{lon.min():.5f},{lat.max():.5f},{lon.max():.5f}"


def power_lines(box, cache_dir: Path = DEFAULT_CACHE) -> list:
    """OpenStreetMap overhead lines in a National Grid box. Stops if no server answers: without them the wires would hide too much."""
    from .detail_osm import cached_query
    return cached_query(f'[out:json][timeout:180][bbox:{_bounds(box)}];way["power"~"^(line|minor_line)$"];out tags geom;', cache_dir)["elements"]


def mapped(box, cache_dir: Path = DEFAULT_CACHE) -> dict | None:
    """OpenStreetMap buildings (bounds only), paths tagged for public access or
    as core paths, and open water in a National Grid box; None if no server answers."""
    from .detail_osm import cached_query
    head = f"[out:json][timeout:180][bbox:{_bounds(box)}];"
    out = {}
    try:
        for k, q in MAPPED.items():
            d = cached_query(head + q, cache_dir)
            out[k], out["base"] = d["elements"], d["osm3s"]["timestamp_osm_base"]
    except (RuntimeError, OSError):
        return None
    return out


def _lines(els):
    from pyproj import Transformer
    f = Transformer.from_crs(4326, 27700, always_xy=True).transform
    for e in els:
        g = [(p["lon"], p["lat"]) for p in e.get("geometry") or [] if p]
        if len(g) > 1:
            yield np.column_stack(f(*np.array(g).T))


def water_mask(els, shape, origin) -> np.ndarray:
    from rasterio.features import geometry_mask
    from rasterio.transform import from_origin
    from .gis import _area, _to_bng
    f = _to_bng()
    polys = [g for g in (_area(e, f) for e in els) if g is not None and not g.is_empty]
    return ~geometry_mask(polys, shape, from_origin(*origin, RES_M, RES_M)) if polys else np.zeros(shape, bool)


def counts(r: dict, osm: dict) -> dict:
    """Mapped buildings and km of public path from which a building could be seen. A mapped building
    counts where any cell under it or within 10 m of it could see one; only totals are kept."""
    from pyproj import Transformer
    f = Transformer.from_crs(4326, 27700, always_xy=True).transform
    e0, n1 = r["origin"]
    B = np.array([[b["bounds"][k] for k in ("minlon", "minlat", "maxlon", "maxlat")] for b in osm["buildings"]])
    x0, y0 = f(B[:, 0], B[:, 1])
    x1, y1 = f(B[:, 2], B[:, 3])
    c0, c1 = ((np.minimum(x0, x1) - 10 - e0) / RES_M).astype(int), ((np.maximum(x0, x1) + 10 - e0) / RES_M).astype(int) + 1
    r0, r1 = ((n1 - np.maximum(y0, y1) - 10) / RES_M).astype(int), ((n1 - np.minimum(y0, y1) + 10) / RES_M).astype(int) + 1
    R, C = r["near"].shape
    rc, cc = np.clip((r0 + r1) // 2, 0, R - 1), np.clip((c0 + c1) // 2, 0, C - 1)
    near = r["near"][rc, cc] & (r0 >= 0) & (c0 >= 0) & (r1 < R) & (c1 < C)
    mids, metres = [], []
    for g in _lines(osm["paths"]):
        for a, b in zip(g[:-1], g[1:]):
            d = float(np.hypot(*(b - a)))
            n = max(1, int(math.ceil(d / RES_M)))
            t = (np.arange(n) + 0.5)[:, None] / n
            mids.append(a + (b - a) * t)
            metres.append(np.full(n, d / n))
    P, L = np.concatenate(mids), np.concatenate(metres)
    pc, pr = ((P[:, 0] - e0) / RES_M).astype(int), ((n1 - P[:, 1]) / RES_M).astype(int)
    ok = (pc >= 0) & (pr >= 0) & (pc < C) & (pr < R)
    pc, pr, L = pc[ok], pr[ok], L[ok]
    out = {"osm_base": osm["base"], "mapped_buildings": int(near.sum()), "public_path_km": round(float(L[r["near"][pr, pc]].sum()) / 1000, 1)}
    for (kind, name), v in r["layers"].items():
        hit = ((v > 0) & (v < 254)).astype(np.int32)
        I = np.pad(hit.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        i = np.flatnonzero(near)
        n = I[r1[i], c1[i]] - I[r0[i], c1[i]] - I[r1[i], c0[i]] + I[r0[i], c0[i]]
        out[f"{kind}_{name}"] = {"mapped_buildings": int((n > 0).sum()), "public_path_km": round(float(L[hit[pr, pc] > 0].sum()) / 1000, 1),
                                 "path_not_assessed_km": round(float(L[v[pr, pc] == 254].sum()) / 1000, 1)}
    return out


# --------------------------------------------------------------------- the maps

WORDING = {"bare": "Places from which the proposed buildings could be seen, worked out from the shape of the land. Trees and buildings are not included. MODELLED.",
           "screened": "Places from which the proposed buildings could be seen, worked out from the shape of the land, with trees and buildings as surveyed in {years}. Trees are felled, planted and lose their leaves, so this is not a permanent screen. MODELLED."}
ANYWHERE = "Places from which a building {h:g} m high, the height on record, could be seen if it stood anywhere inside the site boundary, worked out from the shape of the land{cover}. No layout is on record here. A building would fill only part of the site, so the places that could see it would be fewer than shown."
RAMP = ["#fdbe85", "#f16913", "#8c2d04"]
UNSEEN, NOT_ASSESSED, NO_SURVEY = "#f4f4f4", "#b9c4b4", "#ffffff"
NONE_SEEN = 8                 # the class drawn pale in the browser, so that the land's own colours are not read as the map's


def bands(n: int, noun: str = "building") -> list[tuple[int, int, str, str]]:
    """(from, to, colour, wording) for up to three groups of the number of buildings."""
    cuts = [(k, k) for k in range(1, n + 1)] if n <= 3 else [(1, n // 2), (n // 2 + 1, n - 1), (n, n)]
    cols = RAMP[-len(cuts):] if len(cuts) < 3 else RAMP
    if len(cuts) == 2:
        cols = [RAMP[0], RAMP[2]]
    say = lambda a, b: f"Both {noun}s" if a == n == 2 else f"All {n} {noun}s" if a == n and n > 1 else f"The {noun}" if n == 1 else f"{a} of {n} {noun}s" if a == b else f"{a} to {b} of {n} {noun}s"
    return [(a, b, c, f"{say(a, b)} could be seen") for (a, b), c in zip(cuts, cols)]


def years_of(site_id: str) -> str:
    import gzip
    b = json.loads(gzip.decompress((data_dir() / "sites" / f"{site_id}.eyelevel.json.gz").read_bytes()))
    return str(b["elevation"]["lidar_dsm"]["survey_years"]).replace("–", " to ").replace("-", " to ")


def noun_of(targets: list[dict]) -> str:
    return "developable area" if any(t.get("kind") == "developable area" for t in targets) else "building"


def raster(v: np.ndarray, app, colours: dict[int, str], path: Path) -> dict:
    """A class picture for the browser: a palette PNG of 5 m cells, 0 clear, in its own file beside the bundle."""
    from PIL import Image
    im = Image.fromarray(v, "P")
    pal = [0] * 768
    for c, h in colours.items():
        pal[3 * c:3 * c + 3] = [int(h[k:k + 2], 16) for k in (1, 3, 5)]
    im.putpalette(pal[:3 * (max(colours) + 1)])
    im.save(path, "PNG", optimize=True, transparency=0, bits=4)
    return {"file": path.name, "bytes": path.stat().st_size, "app": [round(float(x), 1) for x in app], "cell_m": RES_M}


def section(r: dict, bundle: dict, summary: dict, years: str, out: Path | None = None) -> dict:
    """The bundle's ``visibility`` section: both maps over the model and its detail ring (JC, 23 Dec 2026), as pictures of 5 m cells:
    <site>.visibility.bare.png and .screened.png in ``out`` (data/sites)."""
    out = out or data_dir() / "sites"
    ring = ring_box(bundle)
    x0, y0, x1, y1 = ring["app"]
    w, h = round((x1 - x0) / RES_M), round((y1 - y0) / RES_M)
    dx, dy = (x1 - x0) / w, (y1 - y0) / h
    xs, ys = x0 + (np.arange(w) + 0.5) * dx, y1 - (np.arange(h) + 0.5) * dy
    E, N = ring["to_bng"](*np.meshgrid(xs, ys))
    e0, n1 = r["origin"]
    R, C = r["ground"].shape
    row, col = np.floor((n1 - N) / RES_M).astype(int), np.floor((E - e0) / RES_M).astype(int)
    inside = (row >= 0) & (col >= 0) & (row < R) & (col < C)
    on_model = ((xs > 0) & (xs < ring["model"][0]))[None, :] & ((ys > 0) & (ys < ring["model"][1]))[:, None]
    n, noun = len(r["targets"]), noun_of(r["targets"])
    legend = [{"c": i, "colour": c, "name": t} for i, (_, _, c, t) in enumerate(bands(n, noun), 1)] + [{"c": NONE_SEEN, "colour": UNSEEN, "name": "None could be seen"}, {"c": 9, "colour": NOT_ASSESSED, "name": "Under trees or a building: not assessed"}]
    basis = sorted({b for t in r["targets"] if (b := t.get("height_basis")) and "max" in b.lower()})
    heights = " Heights are the maximum on record, not final designs." if basis else ""
    shape = " The record gives the areas that could be built on, not buildings, so each is taken as filled to its maximum height." if noun != "building" else ""
    free = next((t for t in r["targets"] if t.get("kind") == "anywhere"), None)
    if free:
        legend[0]["name"], legend[1]["name"] = "A building could be seen, if it stood in some part of the site", "Could not be seen, wherever it stood in the site"
    what = "a building of the stated height anywhere inside the site boundary" if free else "the proposed buildings"
    drapes = {}
    for kind in ("bare", "screened"):
        v = np.where(inside, r["layers"][kind, "stated"][np.clip(row, 0, R - 1), np.clip(col, 0, C - 1)], 255)
        k = np.zeros(v.shape, np.uint8)
        for i, (a, b, _, _) in enumerate(bands(n, noun), 1):
            k[(v >= a) & (v <= b)] = i
        k[v == 0], k[v == 254] = NONE_SEEN, 9
        share = lambda where: {int(c): round(float((k[where] == c).mean()), 4) for c in np.unique(k) if c}
        on, all_ = share(on_model), share(np.ones(k.shape, bool))
        note = WORDING[kind].format(years=years).removesuffix(" MODELLED.") + f" Eye {EYE_M} m above the ground. Buildings stand on the ground as surveyed, as no finished floor level is on record.{heights}{shape}"
        if free:
            cover = ". Trees and buildings are not included" if kind == "bare" else f", with trees and buildings as surveyed in {years}. Trees are felled, planted and lose their leaves, so this is not a permanent screen"
            note = ANYWHERE.format(h=free["height_m"], cover=cover) + f" Eye {EYE_M} m above the ground. Tested at points every {GRID_M:g} m, each on the ground as surveyed; parts of the site narrower than {STRIP_M:g} m, such as access strips, are left out. Trees and buildings now inside the boundary are taken as gone. Flues and roof plant are not included."
        blank = " Places left without colour are open water, inside the site boundary or not surveyed." if free else " Places left without colour are open water, inside the proposed outlines or not surveyed."
        drapes[kind] = {"classes": [{"c": c, "share": on.get(c, 0), "share_ring": all_[c]} for c in sorted(all_)], "legend": legend,
                        "raster": raster(k, ring["app"], {x["c"]: x["colour"] for x in legend}, out / f"{r['site']}.visibility.{kind}.png"), "seen_from_share": round(float(((v > 0) & (v < 254)).sum() / max(1, (v < 254).sum())), 4),
                        "note": note + (" Wires of mapped overhead power lines are left out." if kind == "screened" and r.get("wires") else " An overhead power line counts as solid, which can hide too much." if kind == "screened" else "") + blank}
    return {"fetched": time.strftime("%Y-%m-%d"), "measured_from": what, "search_m": REACH_M, "nearest": {}, "counts": {}, "areas": [], "points": [], "edge": [],
            "drapes": drapes, "summary": summary, "caveat": "Shows where a building could be seen from, not where one would stand, how it would look or what effect it would have." if free else "Shows where the buildings could be seen from, not how they would look or what effect they would have.", "tolerances_m": {"cell": RES_M},
            "sources": [{"publisher": "Scottish Government", "title": "Scottish Public Sector LiDAR, terrain and surface models", "licence": "Open Government Licence v3.0",
                         "service": "https://remotesensingdata.gov.scot/", "attribution": f"Scottish Government LiDAR ({years}), Open Government Licence v3.0", "retrieved": time.strftime("%Y-%m-%d")}],
            "attribution": {k: f"Visibility: this project, from Scottish Government LiDAR ({years}), Open Government Licence v3.0" for k in drapes},
            "labels": {"MODELLED": [f"which cells could see {what}"], "ASSUMED": ["eye height", "the buildings' base level", *(["that a building could stand anywhere inside the boundary"] if free else [])]}}


def sheet(path: Path, r: dict, kind: str, summary: dict, years: str, osm: dict | None) -> None:
    """An A3 landscape map sheet at 300 dpi, 1:80,000."""
    from PIL import Image, ImageDraw, ImageFont
    dpi, mm = 300, 300 / 25.4
    page = Image.new("RGB", (int(420 * mm), int(297 * mm)), "white")
    d = ImageDraw.Draw(page)
    face = lambda pt, bold=False: ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", int(pt * dpi / 72), index=1 if bold else 0)
    v, G, n = r["layers"][kind, "stated"], r["ground"], len(r["targets"])
    z = np.where(np.isfinite(G), G, np.nanmin(G))
    gy, gx = np.gradient(z, RES_M)
    shade = np.clip((1 + 2 * (gx - gy)) / np.sqrt(1 + 4 * (gx ** 2 + gy ** 2)) / 1.5, 0.35, 1)
    rgb = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)
    img = np.empty((*v.shape, 3))
    img[:] = rgb(UNSEEN)
    for a, b, c, _ in bands(n):
        img[(v >= a) & (v <= b)] = rgb(c)
    img[v == 254] = rgb(NOT_ASSESSED)
    img *= (0.55 + 0.45 * shade / shade.max())[..., None]
    void = v == 255
    yy, xx = np.indices(v.shape)
    img[void] = 255
    gap = void & r["near"]
    img[gap & ((xx + yy) % 12 < 2)] = 150
    pic = Image.fromarray(np.uint8(np.clip(img, 0, 255)))
    scale = 80_000
    px = RES_M * 1000 / scale * mm
    w, h = int(v.shape[1] * px), int(v.shape[0] * px)
    ox, oy = int(14 * mm), int((297 * mm - h) / 2)
    page.paste(pic.resize((w, h), Image.LANCZOS), (ox, oy))
    e0, n1 = r["origin"]
    at = lambda e, nn: (ox + (e - e0) / RES_M * px, oy + (n1 - nn) / RES_M * px)
    small = face(6.5)
    for e in range(int(math.ceil(e0 / 5000)) * 5000, int(e0 + v.shape[1] * RES_M), 5000):
        a, b = at(e, n1), at(e, n1 - v.shape[0] * RES_M)
        d.line([a, b], fill="#8a8a8a", width=2)
        d.text((b[0], b[1] + 6), f"{e // 1000}", font=small, fill="black", anchor="mt")
    for nn in range(int(math.ceil((n1 - v.shape[0] * RES_M) / 5000)) * 5000, int(n1), 5000):
        a, b = at(e0, nn), at(e0 + v.shape[1] * RES_M, nn)
        d.line([a, b], fill="#8a8a8a", width=2)
        d.text((a[0] - 6, a[1]), f"{nn // 1000}", font=small, fill="black", anchor="rm")
    for t in r["targets"]:
        for g in getattr(t["geom"], "geoms", [t["geom"]]):
            d.polygon([at(*q) for q in g.exterior.coords], fill="black")
    d.rectangle([ox, oy, ox + w, oy + h], outline="black", width=3)
    # the text column
    x, y, wide = ox + w + int(9 * mm), oy, int(420 * mm) - (ox + w + int(9 * mm)) - int(12 * mm)

    def say(text, f, gap=2.0):
        nonlocal y
        line = ""
        for word in [*text.split(), None]:
            if word is None or d.textlength(f"{line} {word}".strip(), font=f) > wide:
                d.text((x, y), line, font=f, fill="black")
                y += int(f.size * 1.28)
                line = word or ""
            else:
                line = f"{line} {word}".strip()
        y += int(gap * mm)
    name = r["props"]["name"]
    say(name, face(17, True), 1)
    say("Zone of theoretical visibility: " + ("bare ground" if kind == "bare" else "with trees and buildings"), face(12, True), 3)
    say(WORDING[kind].format(years=years), face(9.5), 3)
    for c, t in [(c, t) for _, _, c, t in bands(n)] + [(UNSEEN, "None could be seen")] + ([(NOT_ASSESSED, "Under trees or a building: not assessed")] if kind == "screened" else []) + ([("hatch", "No survey" + (" (mostly the Firth of Forth)" if r["site"] == "auchtertool-cato" else ""))] if gap.any() else []):
        k = int(5 * mm)
        d.rectangle([x, y, x + k, y + k * 0.7], fill="white" if c == "hatch" else c, outline="black", width=2)
        if c == "hatch":
            for i in range(0, k, 14):
                d.line([x + i, y + k * 0.7, min(x + i + k * 0.7, x + k), y + max(0, i + k * 0.7 - k)], fill="#777777", width=2)
        d.text((x + k + 24, y + k * 0.35), t, font=face(9), fill="black", anchor="lm")
        y += int(5.4 * mm)
    y += int(2 * mm)
    hs = sorted({t["height_m"] for t in r["targets"]})
    say(f"Buildings: {n}, {' and '.join(f'{v:g} m' for v in hs)} high above the ground as surveyed. No finished floor level is on record. Outlines: {', '.join(sorted({str(t['evidence']) for t in r['targets']}))}. Flues and roof plant are not included unless their height is on record.", face(8.5))
    s = summary["area"]
    row = lambda k: s[f"{kind}_{k}"]
    say("Area from which any building could be seen", face(9.5, True), 0.6)
    tests = [("stated", "At the stated height"), ("lower", "Test: 25% lower"), ("higher", "Test: 25% higher"), ("eye_2m", "Test: eye at 2 m")]
    for k, t in tests:
        d.text((x, y), t, font=face(8.5), fill="black")
        d.text((x + wide, y), f"{row(k)['could_be_seen_km2']:g} km² ({100 * row(k)['share']:.1f}%)", font=face(8.5), fill="black", anchor="ra")
        y += int(4 * mm)
    y += int(1 * mm)
    say(f"Of the {row('stated')['assessed_km2']:g} km² assessed" + (f"; {row('stated')['not_assessed_km2']:g} km² under trees or buildings is not assessed." if kind == "screened" else "."), face(8.5))
    c = summary.get("mapped")
    if c:
        k = c[f"{kind}_stated"]
        say("In that area", face(9.5, True), 0.6)
        say(f"{k['mapped_buildings']:,} of {c['mapped_buildings']:,} mapped buildings stand at or within 10 m of a place from which a proposed building could be seen. Mapped buildings are not all homes.", face(8.5), 1)
        hid = k["path_not_assessed_km"]
        say(f"{k['public_path_km']:g} km of the {c['public_path_km'] - hid:.1f} km of public path assessed." + (f" Another {hid:g} km is under trees or a building and is not assessed." if hid else "") + " Public path means OpenStreetMap paths tagged for public access or as core paths, and that record is incomplete.", face(8.5))
    say(f"Method: LiDAR terrain averaged to {RES_M:g} m" + ("; the highest surveyed surface in each cell as the screen. Wires of mapped overhead power lines are left out" if kind == "screened" else "") + f". Eye {EYE_M} m above the ground. Reach 10 km from each building. Curvature and refraction as NatureScot, Visual Representation of Wind Farms (2017), Annex D. Points every {EDGE_STEP_M:g} m round each roof edge, its corners and its centre."
        + ("" if osm else " Open water is not marked, so the area assessed includes it."), face(8), 1.5)
    say("This map shows where the buildings could be seen from. It does not show how they would look, or what effect they would have.", face(8), 1.5)
    say(f"Contains Scottish Government LiDAR data, Open Government Licence v3.0." + (" Buildings, paths and water: © OpenStreetMap contributors, ODbL." if osm else "") + f" British National Grid, numbers in km. Made {time.strftime('%d %B %Y').lstrip('0')}.", face(8), 1)
    # scale bar and north
    bx, by, km = x, oy + h - int(6 * mm), 1000 * 1000 / scale * mm
    for i in range(4):
        d.rectangle([bx + i * km, by, bx + (i + 1) * km, by + int(1.6 * mm)], fill="black" if i % 2 == 0 else "white", outline="black", width=2)
    for i in range(5):
        d.text((bx + i * km, by - 8), f"{i}" + (" km" if i == 4 else ""), font=small, fill="black", anchor="mb")
    d.text((bx, by + int(2.4 * mm)), f"1:{scale:,} on A3", font=small, fill="black")
    nx, ny = x + wide - int(6 * mm), by + int(1.6 * mm)
    d.polygon([(nx, ny - int(9 * mm)), (nx - int(2 * mm), ny), (nx, ny - int(1.6 * mm)), (nx + int(2 * mm), ny)], fill="black")
    d.text((nx, ny - int(9.6 * mm)), "N", font=face(9, True), fill="black", anchor="mb")
    page.save(path, "PDF", resolution=dpi)
    page.resize((page.width // 2, page.height // 2), Image.LANCZOS).save(path.with_suffix(".png"))


def _wet(r: dict, cache_dir: Path) -> dict | None:
    """Open water taken out of every map; the OpenStreetMap answer, or None if no server gave one."""
    e0, n1 = r["origin"]
    R, C = r["ground"].shape
    osm = mapped((e0, n1 - R * RES_M, e0 + C * RES_M, n1), cache_dir)
    if osm:
        w = water_mask(osm["water"], (R, C), r["origin"])
        for v in r["layers"].values():
            v[w] = 255
        r["near"] = r["near"] & ~w
    return osm


def _keep(site_id: str, r: dict, summary: dict, years: str) -> int:
    """The section put in the site's bundle; the bundle's size."""
    import gzip
    from .bake import _write
    f = data_dir() / "sites" / f"{site_id}.bundle.json.gz"
    bundle = json.loads(gzip.decompress(f.read_bytes()))
    bundle["visibility"] = section(r, bundle, summary, years)
    return len(_write(f, bundle))


def run_ring(site_id: str, cache_dir: Path = DEFAULT_CACHE) -> dict:
    """Only the layer, over the model and its detail ring, at the stated height: no sheets or files."""
    import gzip
    bundle = json.loads(gzip.decompress((data_dir() / "sites" / f"{site_id}.bundle.json.gz").read_bytes()))
    r = compute(site_id, cache_dir, ring=ring_box(bundle))
    osm = _wet(r, cache_dir)
    if not osm:
        raise SystemExit(f"{site_id}: no OpenStreetMap server answered, so open water cannot be left out; try again later")
    summary = {"extent": "the model and its detail ring", **({"points_tested": r["targets"][0]["points"]} if "points" in r["targets"][0] else {}), "area": stats(r), "osm_base": osm["base"]}
    return {"site": site_id, "bundle_bytes": _keep(site_id, r, summary, years_of(site_id)), **summary}


def run(site_id: str, out: Path, cache_dir: Path = DEFAULT_CACHE, r: dict | None = None) -> dict:
    r = r or compute(site_id, cache_dir)
    osm = _wet(r, cache_dir)
    years = years_of(site_id)
    summary = {"area": stats(r), **({"mapped": counts(r, osm)} if osm else {})}
    out.mkdir(parents=True, exist_ok=True)
    for (kind, name), v in r["layers"].items():
        write_tif(out / f"{site_id}_{kind}_{name}.tif", v, r["origin"], {"LABEL": "MODELLED", "TITLE": WORDING[kind].format(years=years), "TEST": name,
                  "VALUES": "0 none; 1 and up: number of proposed buildings that could be seen; 254 under trees or a building, not assessed; 255 outside, open water or no survey",
                  "SOURCE": "Scottish Government LiDAR, Open Government Licence v3.0"})
    for kind in ("bare", "screened"):
        sheet(out / f"{site_id}_{kind}.pdf", r, kind, summary, years, osm)
    (out / f"{site_id}.json").write_text(json.dumps(summary, indent=1))
    return {"site": site_id, "bundle_bytes": _keep(site_id, r, summary, years), **summary}


if __name__ == "__main__":
    args = sys.argv[1:]
    out = Path("output/ztv")
    if "--out" in args:
        i = args.index("--out")
        out = Path(args[i + 1])
        del args[i:i + 2]
    if not args or args[0] in ("-h", "--help"):
        raise SystemExit(__doc__)
    for sid in [a for a in args if a != "--ring"]:
        print(json.dumps(run_ring(sid) if "--ring" in args else run(sid, out)), flush=True)
