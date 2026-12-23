"""The detail section of a site bundle (schema @10): the model's own kind of
data, 4 m survey LiDAR and the full web map query, in a ring round the model
(docs/claude-code-prompt-detail-ring-wide.md, stage 1).

CONTEXT, screen only: the print never reads it, and no other section changes.

Grid
  Cell-registered, row 0 at the north edge, encoded as the model's LiDAR
  (``int16-dm-rowdelta``). The cell size is the model grid's own (W / lidar.w
  by H / lidar.h in the app frame) and the pad is a whole number of cells on
  each side, so ring and model cell edges coincide. Each side is at least
  ``pad_m`` wide; the east or south side takes one more cell where the model
  has an odd number, so that the 8 m cells of ``elevation_far`` are exact
  2 x 2 blocks of the 4 m cells. Cells that belong to the model (or, in
  ``elevation_far``, to the 4 m grid) hold their western neighbour's value.

Size
  The ring starts at the width asked for and is thinned, then narrowed, until
  the gzipped section fits its budget (``fit``).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from . import detail_osm
from .context import M_PER_DEG_LAT, encode_grid, projection, raster_sampler
from .detail_osm import PAD_MAX_M as DETAIL_PAD_MAX_M
from .providers import DEFAULT_CACHE, BBox
from .providers import elevation as elev_provider
from .provenance import lookup as lookup_source

DETAIL_MAX_BYTES = 3_500_000
MARGIN_BYTES = 50_000
PAD_MIN_M = 800.0
SHRINK_M = 250.0
THIN_FROM_M = 800.0             # beyond this: no very small buildings, no paths
FAR_FROM_M = 1500.0             # beyond this: 8 m LiDAR and simplified outlines
SMALL_BUILDING_M2 = 20.0
SIMPLIFY_M = 2.0
ROUND_UDEG = 10                 # points to the nearest 0.00001 degree: at most about 0.6 m out
APRON_BEYOND_M = 1200.0         # fading apron kept past the ring
PATHS = {"path", "footway", "track", "steps"}
STEPS = ("small_buildings_and_paths", "lidar_8m", "simplify_2m", "round_1m")
# What web/js/data/overpass.js parseOSM reads (KEEP, classify and status).
TAGS = {"voltage", "operator", "start_date", "height", "building:levels", "railway", "usage", "historic", "man_made", "landuse",
        "natural", "amenity", "social_facility", "healthcare", "generator:source", "plant:source", "plant:storage", "highway",
        "waterway", "width", "building", "lanes", "height:hub", "hub_height", "rotor:diameter", "generator:output:electricity",
        "generator:method", "manufacturer", "model", "structure", "design", "line_attachment", "direction", "genus", "species",
        "leaf_type", "leaf_cycle", "taxon", "denotation", "power", "water", "disused", "abandoned"}
PREFIXES = ("disused:", "abandoned:", "construction:", "proposed:")


class RingTooBig(RuntimeError):
    """The narrowest, fully thinned ring is still over its budget."""


# ---------------------------------------------------------------- the grid

def pads(n: int, cell: float, pad_m: float) -> tuple[int, int]:
    """Whole cells (near, far) on the two sides of ``n`` model cells, each at
    least ``pad_m`` wide and together leaving an even total."""
    p = math.ceil(pad_m / cell - 1e-9)
    p += p % 2                       # even near side: the 8 m blocks of any two widths share their edges
    return p, p + n % 2


def grid_spec(W: float, H: float, w: int, h: int, pad_m: float) -> dict:
    """The ring's 4 m grid for a model of W x H metres and w x h cells (app frame)."""
    dx, dy = W / w, H / h
    (pw, pe), (pn, ps) = pads(w, dx, pad_m), pads(h, dy, pad_m)
    return {"dx": dx, "dy": dy, "pad_w": pw, "pad_e": pe, "pad_n": pn, "pad_s": ps, "w": w + pw + pe, "h": h + pn + ps,
            "x0": -pw * dx, "y_top": H + pn * dy}


def spec_box(bb: dict, spec: dict) -> dict:
    """The ring's outer lat/lon box."""
    to_ll, _, _ = projection(bb)
    w, n = to_ll(spec["x0"], spec["y_top"])
    e, s = to_ll(spec["x0"] + spec["w"] * spec["dx"], spec["y_top"] - spec["h"] * spec["dy"])
    return {"min_lat": float(s), "max_lat": float(n), "min_lon": float(w), "max_lon": float(e)}


def fetch_grid(bb: dict, spec: dict, cache_dir: Path = DEFAULT_CACHE) -> tuple[np.ndarray, dict]:
    """Survey heights on the ring's grid (each cell the mean of four samples), and where they came from.
    The finished grid is cached: it is a tenth of the size of the survey raster it is read from."""
    b = spec_box(bb, spec)
    key = json.dumps([bb, spec], sort_keys=True)
    f = Path(cache_dir) / "detail_grid" / f"{hashlib.sha256(key.encode()).hexdigest()[:20]}.npz"
    if f.exists():
        with np.load(f) as d:
            return d["z"].astype(np.float64), json.loads(str(d["meta"]))
    r = elev_provider.fetch(BBox(b["min_lat"], b["max_lat"], b["min_lon"], b["max_lon"]), cache_dir, prefer="survey", sea_ok=True)
    sample = raster_sampler(r.data["elev"].astype(np.float64), r.data["extent"])
    to_ll, _, _ = projection(bb)
    z = np.zeros((spec["h"], spec["w"]))
    c, q = np.arange(spec["w"]), np.arange(spec["h"])
    for fx in (0.25, 0.75):
        for fy in (0.25, 0.75):
            X, Y = np.meshgrid(spec["x0"] + (c + fx) * spec["dx"], spec["y_top"] - (q + fy) * spec["dy"])
            z += sample(*to_ll(X, Y)) / 4
    gap, gap_src = r.metadata.get("gap_fraction") or 0, r.metadata.get("gap_fill_source")
    attribution = lookup_source(r.source)["attribution"]
    attribution += elev_provider.gap_text(r.metadata)
    meta = {"source": r.source, "programmes": r.metadata.get("programmes"), "gap_fraction": gap, "gap_fill_source": gap_src,
               "gap_area": "the widest ring, with the model", "attribution": attribution}
    f.parent.mkdir(parents=True, exist_ok=True)
    part = f.with_suffix(".part.npz")
    np.savez_compressed(part, z=z.astype(np.float32), meta=json.dumps(meta))
    part.replace(f)
    return z.astype(np.float32).astype(np.float64), meta


def hollow(z: np.ndarray, r0: int, r1: int, c0: int, c1: int) -> np.ndarray:
    """The rows and columns given hold their western neighbour's value (they gzip to almost nothing)."""
    z = z.copy()
    z[r0:r1, c0:c1] = z[r0:r1, c0 - 1:c0]
    return z


def elevation_sections(z: np.ndarray, full: dict, spec: dict, model: tuple[int, int], far: bool) -> dict:
    """``elevation`` (4 m) and, when ``far``, ``elevation_far`` (8 m), cut from
    the widest grid. model: the model's (w, h) in cells."""
    top, left = full["pad_n"] - spec["pad_n"], full["pad_w"] - spec["pad_w"]
    z = z[top:top + spec["h"], left:left + spec["w"]]
    mw, mh = model

    def section(a, s, step, inner):
        dx, dy = s["dx"] * step, s["dy"] * step
        r0, r1, c0, c1 = inner
        return {"format": "int16-dm-rowdelta", "registration": "cell", "w": a.shape[1], "h": a.shape[0], "dx_m": round(dx, 6), "dy_m": round(dy, 6),
                "x0_m": round(s["x0"], 4), "y_top_m": round(s["y_top"], 4), "res_m": round((dx + dy) / 2, 2),
                "hole": {"row0": r0, "row1": r1, "col0": c0, "col1": c1}, "data": encode_grid(hollow(a, *inner))}
    if not far:
        return {"elevation": section(z, spec, 1, (spec["pad_n"], spec["pad_n"] + mh, spec["pad_w"], spec["pad_w"] + mw))}
    near = grid_spec(spec["dx"] * mw, spec["dy"] * mh, mw, mh, FAR_FROM_M)
    t, k = spec["pad_n"] - near["pad_n"], spec["pad_w"] - near["pad_w"]
    fine = z[t:t + near["h"], k:k + near["w"]]
    coarse = z.reshape(spec["h"] // 2, 2, spec["w"] // 2, 2).mean(axis=(1, 3))
    return {"elevation": section(fine, near, 1, (near["pad_n"], near["pad_n"] + mh, near["pad_w"], near["pad_w"] + mw)),
            "elevation_far": section(coarse, spec, 2, (t // 2, (t + near["h"]) // 2, k // 2, (k + near["w"]) // 2))}


# ---------------------------------------------------------------- OSM

def _runs(e: dict) -> list[list[dict]]:
    """A feature's lines of points (None where Overpass cut the geometry at the box)."""
    if e["type"] == "node":
        return [[e]]
    if e["type"] == "way":
        return [e.get("geometry") or []]
    return [m["geometry"] for m in e.get("members") or [] if m.get("geometry")]


def keep_tags(t: dict) -> dict:
    named = not ("highway" in t or "waterway" in t)
    return {k: v for k, v in t.items() if k in TAGS or k.startswith(PREFIXES) or (k == "name" and named)}


def prepare(elements: list[dict], bb: dict) -> tuple[list[dict], int]:
    """Features not wholly inside the model, each with its reach from the
    model edge, its box and its footprint in metres; and how many were dropped."""
    mlon = M_PER_DEG_LAT * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    W, H = (bb["max_lon"] - bb["min_lon"]) * mlon, (bb["max_lat"] - bb["min_lat"]) * M_PER_DEG_LAT
    out, dropped = [], 0
    for e in elements:
        runs = _runs(e)
        P = np.array([((p["lon"] - bb["min_lon"]) * mlon, (p["lat"] - bb["min_lat"]) * M_PER_DEG_LAT) for r in runs for p in r if p])
        if not len(P):
            continue
        x, y = P[:, 0], P[:, 1]
        if x.min() >= 0 and y.min() >= 0 and x.max() <= W and y.max() <= H:
            dropped += 1
            continue
        t = e.get("tags") or {}
        area = None
        if "building" in t and e["type"] == "way":
            area = abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))) / 2
        # nearest the feature's box comes to the model, and to a ring's outer edge
        gap = lambda lo, hi, n: max(0.0, lo - n, -hi)
        near = math.hypot(gap(x.min(), x.max(), W), gap(y.min(), y.max(), H))
        out.append({"e": e, "runs": runs, "near": near, "gx": gap(x.min(), x.max(), W), "gy": gap(y.min(), y.max(), H), "area": area,
                    "path": t.get("highway") in PATHS, "tags": keep_tags(t)})
    return out, dropped


def _coded(run: list, mlon: float, simplify: bool, rounded: bool = False) -> list:
    """Points as whole micro-degrees [lat, lon], each after the first as its
    difference from the last; null marks a cut in the geometry. ``rounded``:
    to ROUND_UDEG, which packs smaller, with points that fall together left out."""
    if simplify and len(run) > 2 and all(run):
        from shapely.geometry import LineString
        s = LineString([(p["lon"] * mlon, p["lat"] * M_PER_DEG_LAT) for p in run]).simplify(SIMPLIFY_M, preserve_topology=False)
        closed = run[0]["lat"] == run[-1]["lat"] and run[0]["lon"] == run[-1]["lon"]
        if len(s.coords) >= (4 if closed else 2):
            run = [{"lon": x / mlon, "lat": y / M_PER_DEG_LAT} for x, y in s.coords]
            if closed:
                run[-1] = run[0]
    if rounded:
        at = lambda p: p and {k: round(p[k] * 1e6 / ROUND_UDEG) * ROUND_UDEG / 1e6 for k in ("lat", "lon")}
        q = [at(p) for p in run]
        q = [p for i, p in enumerate(q) if not i or p != q[i - 1]]
        if len(q) >= (4 if run[0] == run[-1] else 2):
            run = q
    out, la, lo = [], 0, 0
    for p in run:
        if not p:
            if out and out[-1] is not None:
                out.append(None)
            continue
        a, b = round(p["lat"] * 1e6), round(p["lon"] * 1e6)
        out += [a - la, b - lo]
        la, lo = a, b
    return out


def osm_elements(feats: list[dict], bb: dict, pad: tuple[float, float], thin: bool, simplify: bool, rounded: bool = False) -> list[dict]:
    """The features of a ring ``pad`` = (east-west, north-south) metres wide, coded for the bundle."""
    mlon = M_PER_DEG_LAT * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    out = []
    for f in feats:
        if f["gx"] > pad[0] or f["gy"] > pad[1]:
            continue
        if thin and f["near"] > THIN_FROM_M and (f["path"] or (f["area"] is not None and f["area"] < SMALL_BUILDING_M2)):
            continue
        far = f["near"] > FAR_FROM_M
        key = (simplify and far, rounded and far)
        coded = f.setdefault("coded", {})
        if key not in coded:
            e = f["e"]
            el = {"t": e["type"][0], "id": e["id"], "tags": f["tags"]}
            if e["type"] == "relation":
                ms = [m for m in e.get("members") or [] if m.get("geometry")]
                el["m"] = [[m.get("role", ""), _coded(m["geometry"], mlon, *key)] for m in ms]
            else:
                el["g"] = _coded(f["runs"][0], mlon, *key)
            coded[key] = el
        out.append(coded[key])
    return out


def decode_elements(coded: list[dict]) -> list[dict]:
    """Overpass-shaped elements again (web/js/scene/ring-math.js does the same)."""
    def pts(g):
        out, a, b, i = [], 0, 0, 0
        while i < len(g):
            if g[i] is None:
                out.append(None)
                i += 1
                continue
            a, b = a + g[i], b + g[i + 1]
            out.append({"lat": a / 1e6, "lon": b / 1e6})
            i += 2
        return out
    out = []
    for e in coded:
        if e["t"] == "n":
            out.append({"type": "node", "id": e["id"], "tags": e["tags"], **pts(e["g"])[0]})
        elif e["t"] == "w":
            out.append({"type": "way", "id": e["id"], "tags": e["tags"], "geometry": pts(e["g"])})
        else:
            out.append({"type": "relation", "id": e["id"], "tags": e["tags"],
                        "members": [{"type": "way", "role": r, "geometry": pts(g)} for r, g in e["m"]]})
    return out


# ---------------------------------------------------------------- the fit

def gz_size(obj) -> int:
    return len(gzip.compress(json.dumps(obj, separators=(",", ":")).encode(), 9))


def budget(rest_bytes: int, max_bundle: int = 5_000_000) -> int:
    return min(DETAIL_MAX_BYTES, max_bundle - rest_bytes - MARGIN_BYTES)


def attempts(asked_m: float):
    """(width, thinning steps) in the order they are tried."""
    for n in range(len(STEPS) + 1):
        yield asked_m, STEPS[:n]
    w = asked_m - SHRINK_M
    while w > PAD_MIN_M:
        yield w, STEPS
        w -= SHRINK_M
    if asked_m > PAD_MIN_M:
        yield PAD_MIN_M, STEPS


def fit(build, asked_m: float, limit: int, log=print) -> tuple[dict, list[dict]]:
    """The first attempt whose section fits ``limit``. build(width, steps) -> section."""
    tried = []
    for width, steps in attempts(asked_m):
        sec = build(width, steps)
        size = gz_size(sec)
        tried.append({"pad_m": width, "steps": list(steps), "bytes": size})
        log(f"  ring {width:.0f} m, {len(steps)} thinning steps: {size / 1e6:.2f} MB of {limit / 1e6:.2f}")
        if size <= limit:
            return sec, tried
    raise RingTooBig(f"an {PAD_MIN_M:.0f} m ring with all thinning is {tried[-1]['bytes']} bytes, over its {limit}")


def asked_pad(props: dict, override: float | None = None) -> float:
    """The width a site asks for: its detail_pad_m (0 for no ring), else the widest."""
    v = override if override is not None else props.get("detail_pad_m")
    if v is None:
        return DETAIL_PAD_MAX_M
    if v == 0:
        return 0.0
    if not PAD_MIN_M <= v <= DETAIL_PAD_MAX_M:
        raise SystemExit(f"detail_pad_m must be 0, or from {PAD_MIN_M:.0f} to {DETAIL_PAD_MAX_M:.0f}: {v}")
    return float(v)


def ring_osm(site: dict, site_id: str | None, cache_dir: Path = DEFAULT_CACHE) -> dict:
    """The ring's raw features: water relations given their outlines (web.ql
    sends them bare), and in New York the release gate and Indigenous rule applied."""
    from .osm_relations import fill_water_relations
    props, bb = site["properties"], site["properties"]["model_bbox"]
    got = detail_osm.fetch(bb, cache_dir)
    s, w, n, e = got["box"]
    box = {"min_lat": s, "max_lat": n, "min_lon": w, "max_lon": e}
    elements, filled = fill_water_relations(got["elements"], box, lambda q: detail_osm.cached_query(q, cache_dir))
    out = {"fetched_features": len(got["elements"]), "osm_base": got["base"], "water_relations_filled": len(filled), "dropped_cultural": 0}
    if props.get("region") == "US-NY":
        from . import indigenous
        elements, out["dropped_cultural"], _ = indigenous.for_bake(props, site_id, elements)
    out["elements"] = elements
    return out


def detail_section(site: dict, bundle: dict, rest_bytes: int, site_id: str | None = None, pad_m: float | None = None,
                   cache_dir: Path = DEFAULT_CACHE, log=print) -> dict | None:
    """The bundle's ``detail`` section, or None where a site has no ring."""
    props, bb = site["properties"], bundle["bbox"]
    L = bundle["elevation"].get("lidar")
    asked = asked_pad(props, pad_m)
    if not asked or not L:
        return None
    if props.get("region") == "US-NY":
        from . import indigenous
        from .release_gate import assert_public_ok
        if indigenous.is_tier_a(props):
            return None                  # nothing may be fetched or drawn round a Tier A site
        assert_public_ok(props)
    _, W, H = projection(bb)
    model = (L["w"], L["h"])
    full = grid_spec(W, H, *model, asked)
    z, meta = fetch_grid(bb, full, cache_dir)
    raw = ring_osm(site, site_id, cache_dir)
    feats, dropped = prepare(raw.pop("elements"), bb)
    osm_meta = {"query": "web-v2", **raw, "dropped_inside": dropped, "coding": "micro-degree-deltas",
                "attribution": lookup_source("osm-overpass")["attribution"]}

    def build(width, steps):
        spec = grid_spec(W, H, *model, width)
        els = elevation_sections(z, full, spec, model, "lidar_8m" in steps and width > FAR_FROM_M)
        b = spec_box(bb, spec)
        items = osm_elements(feats, bb, (spec["pad_w"] * spec["dx"], spec["pad_n"] * spec["dy"]),
                             STEPS[0] in steps, STEPS[2] in steps, STEPS[3] in steps)
        for e in els.values():
            e.update(meta)
        return {"label": "CONTEXT", "pad_requested_m": asked, "pad_m": width, "bbox": {k: round(v, 7) for k, v in b.items()},
                "thinning": list(steps), "frame": "metres east and north of the bbox SW corner (web/js/geo.js makeProjection)",
                **els, "osm": {**osm_meta, "kept": len(items), "elements": items}}
    sec, tried = fit(build, asked, budget(rest_bytes), log)
    sec["bytes_gzipped"] = tried[-1]["bytes"]
    sec["fit"] = tried
    return sec


def edge_heights(detail: dict):
    """The ring's outermost cells: (x, y in app metres, height), for the apron's offset."""
    from .context import decode_grid
    E = detail.get("elevation_far") or detail["elevation"]
    z = decode_grid(E["data"], E["w"], E["h"])
    xs, ys = E["x0_m"] + (np.arange(E["w"]) + 0.5) * E["dx_m"], E["y_top_m"] - (np.arange(E["h"]) + 0.5) * E["dy_m"]
    X, Y = np.meshgrid(xs, ys)
    m = np.zeros(z.shape, bool)
    m[[0, -1], :] = m[:, [0, -1]] = True
    return X[m], Y[m], z[m]
