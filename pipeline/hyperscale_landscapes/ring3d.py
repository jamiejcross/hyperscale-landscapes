"""Buildings and trees in 3D across the detail ring (trial, 26 Scottish sites, Dec 2026).

Writes ``data/sites/<site>.ring3d.json.gz``, a file of its own that the page
loads after the model and the ring are on screen, and a ``ring3d`` note in the
bundle that names it. CONTEXT, screen only: nothing here is printed, and no
other section of the bundle changes.

Buildings
  Heights are measured as the model's are (providers/building_heights.py): the
  survey's surface model minus its ground model at 1 m, inside each
  OpenStreetMap outline. The outlines themselves are already in the bundle's
  ``detail`` section and are not repeated; a building that crosses the model's
  edge is given here again, cut back to the part outside it.

Trees
  Tops come from the same canopy model and rules as the model's trees
  (providers/canopy.py, trees.py). They are thinned to the tallest top per
  cell, and the cells grow with distance from the model (BANDS). A symbol that
  stands for several trees is drawn wider, so that a wood still reads as a
  wood: its crown radius is multiplied by the square root of their number, up
  to WIDEST of a cell. A top beside a tall building and nearly as tall is taken
  to be the building's own edge and left out (TOWER).

The survey is read once for both, over the network, and is not kept: only the
canopy grid is cached.

    python -m hyperscale_landscapes.ring3d SITE [--full] [--out FILE]

``--full`` also writes ``<site>.ring3dfull.json.gz`` for computers: the same
buildings, and trees that close up the woodland, in the ring and on the model
(``model_trees``, which the page draws in place of the bundle's thinned ones):
  every tree top found, its crown as wide as the canopy that belongs to it
      (eyelevel_trees.crowns: a watershed, and a circle of equal area);
  then estimated trees where canopy of MIN_HEIGHT_M or more is still bare, one
      per cell of FILL, at the mean canopy height measured there. Their number
      and exact positions are not data; their source is "estimated".
Phones and tablets load the thinned file. A site that has a full file gets a
new one at each run.

prints the time each step took and the size of the file.
"""
from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

import numpy as np

from .paths import data_dir
from .providers import DEFAULT_CACHE, BBox

SCHEMA = "hyperscale-landscapes/ring3d@1"
BANDS = [(800.0, 10.0), (1500.0, 15.0), (float("inf"), 25.0)]      # (metres from the model's edge, cell in metres)
FILL = [(800.0, 5), (float("inf"), 8)]   # (metres from the model's edge, cell in metres), for estimated trees
FILL_SHARE, FILL_WIDER = 0.35, 1.25      # a cell this bare gets one; its crown over the circle of equal area
WIDEST = 0.6
TOWER = {"taller_than_m": 15.0, "within_m": 6.0, "share_of_height": 0.7}


def distance(x, y, W: float, H: float):
    """Metres from the model's edge (0 inside it), in the app frame."""
    return np.hypot(np.maximum(0, np.maximum(-x, x - W)), np.maximum(0, np.maximum(-y, y - H)))


def thin(x, y, h, crown, d, bands=BANDS):
    """The tallest top in each cell, cells growing with distance ``d``:
    (indices kept, tops in each one's cell, drawn crown radii)."""
    keep, count, drawn, lo = [], [], [], 0.0
    for hi, cell in bands:
        i = np.nonzero((d > lo) & (d <= hi))[0]
        lo = hi
        if not len(i):
            continue
        key = np.floor(y[i] / cell).astype(np.int64) * 1_000_003 + np.floor(x[i] / cell).astype(np.int64)
        order = np.lexsort((-h[i], key))
        k = key[order]
        first = np.r_[True, k[1:] != k[:-1]]
        _, n = np.unique(k, return_counts=True)
        j = i[order[first]]
        keep.append(j)
        count.append(n)
        drawn.append(np.maximum(crown[j], np.minimum(crown[j] * np.sqrt(n), WIDEST * cell)))
    if not keep:
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
    return np.concatenate(keep), np.concatenate(count), np.concatenate(drawn)


def note_fallback(sec: dict, meta: dict) -> None:
    """Record, and credit, canopy heights taken from the global map where there is no LiDAR (canopy.py)."""
    credit = meta["sources"]["fallback"]
    if not credit:
        return
    for k in ("trees", "model_trees"):
        if k in sec:
            sec[k]["canopy_fallback_pct"] = max(0.01, meta["pct_fallback"])          # of the land in the detail area
            if credit not in sec[k]["attribution"]:
                sec[k]["attribution"] += f" Where there is no LiDAR: {credit}."


def _crowns(a):
    from .eyelevel_trees import crowns
    return crowns(*a)


def crown_labels(chm, rows, cols, floor_m: float, tiles: int = 5, margin: int = 40, workers: int = 5) -> np.ndarray:
    """eyelevel_trees.crowns over a large area: in tiles that overlap by more than a crown's width."""
    from concurrent.futures import ProcessPoolExecutor
    H, W = chm.shape
    out, R, C, jobs = np.zeros(chm.shape, np.int32), np.linspace(0, H, tiles + 1).astype(int), np.linspace(0, W, tiles + 1).astype(int), []
    for i in range(tiles):
        for j in range(tiles):
            a, b, c, d = max(0, R[i] - margin), min(H, R[i + 1] + margin), max(0, C[j] - margin), min(W, C[j + 1] + margin)
            k = np.nonzero((rows >= a) & (rows <= b - 1) & (cols >= c) & (cols <= d - 1))[0]
            jobs.append((i, j, a, c, k, (chm[a:b, c:d], rows[k] - a, cols[k] - c, floor_m)))
    with ProcessPoolExecutor(workers) as ex:
        for (i, j, a, c, k, _), lab in zip(jobs, ex.map(_crowns, [t[-1] for t in jobs])):
            out[R[i]:R[i + 1], C[j]:C[j + 1]] = np.r_[0, k + 1][lab][R[i] - a:R[i + 1] - a, C[j] - c:C[j + 1] - c]
    return out


def discs(rows, cols, radii, shape) -> np.ndarray:
    """The ground that crowns of these radii cover (pixels of 1 m)."""
    from rasterio.features import rasterize
    from shapely.geometry import Point
    if not len(rows):
        return np.zeros(shape, bool)
    return rasterize(((Point(c + 0.5, r + 0.5).buffer(k, 8), 1) for r, c, k in zip(rows, cols, radii)), out_shape=shape, dtype="uint8").astype(bool)


def fill(chm, bare, d, bands=FILL):
    """Estimated trees for canopy that no crown covers: (row, col, height, crown radius)."""
    got, lo = [np.zeros((0, 4))], -1.0
    for hi, s in bands:
        r, c = np.nonzero(bare & (d > lo) & (d <= hi))
        lo = hi
        _, inv, n = np.unique((r // s).astype(np.int64) * 1_000_003 + c // s, return_inverse=True, return_counts=True)
        mean = lambda v: np.bincount(inv, v, len(n)) / np.maximum(n, 1)
        ok = n >= FILL_SHARE * s * s
        got.append(np.c_[mean(r), mean(c), mean(chm[r, c]), FILL_WIDER * np.sqrt(n / np.pi)][ok])
    return np.concatenate(got).T


def tower_edges(x, y, h, outlines, heights, rule=TOWER):
    """Which tops are probably the edge of a tall building that its outline misses."""
    from shapely import STRtree, points
    tall = [(g, z) for g, z in zip(outlines, heights) if z > rule["taller_than_m"]]
    out = np.zeros(len(x), bool)
    if tall and len(x):
        i, j = STRtree([g for g, _ in tall]).query(points(x, y), predicate="dwithin", distance=rule["within_m"])
        out[i[h[i] >= rule["share_of_height"] * np.array([z for _, z in tall])[j]]] = True
    return out


def cut_outside(geom, W: float, H: float) -> list:
    """The parts of an outline (app metres) outside the model: [[outer ring, hole, ...], ...]."""
    from shapely.geometry import box
    g = geom.difference(box(0, 0, W, H))
    r = lambda ring: [[round(x, 2), round(y, 2)] for x, y in ring.coords]
    return [[r(p.exterior), *[r(q) for q in p.interiors]] for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area >= 1]


def compute(site_id: str, bundle: dict, site: dict, cache_dir: Path = DEFAULT_CACHE, full: bool = False) -> tuple[dict, dict | None, dict]:
    """(the file's contents, the full file's or None, seconds taken by each step)."""
    from pyproj import Transformer
    from rasterio.transform import from_origin
    from . import detail as D
    from . import detail_osm, trees
    from .bake import app_projection, encode_trees
    from .providers import building_heights as BH
    from .providers import canopy, lidar, woodland

    secs, t = {}, time.time()

    def lap(k):
        nonlocal t
        secs[k], t = round(time.time() - t, 1), time.time()

    det, bb = bundle["detail"], bundle["detail"]["bbox"]
    ring = D.ring_osm(site, site_id, cache_dir)
    elements = detail_osm.merge([bundle["osm"]["elements"], ring["elements"]])          # the ring's last: the model's copies are cut at its edge
    to_xy, W, H = app_projection(bundle["bbox"])
    lap("map_data")

    # one reading of the survey, for the heights and for the canopy
    bounds = canopy._bounds(BBox(bb["min_lat"], bb["max_lat"], bb["min_lon"], bb["max_lon"]), 27700)
    dtm, origin, used, src = lidar.read_surface(bounds, cache_dir, 1.0, kind="dtm")
    lap("read_ground")
    dsm, _, dsm_used, dsm_src = lidar.read_surface(bounds, cache_dir, 1.0, kind="dsm", match=src)
    lap("read_surface")
    above = dsm - dtm
    above[dsm_src != src] = np.nan
    gaps = float(np.isnan(above).mean())

    m = BH.measure(bb, elements, cache_dir, surface=(above, dsm_src, from_origin(*origin, 1.0, 1.0)))
    inside, cut = {f"{e['type'][0]}{e['id']}" for e in bundle["osm"]["elements"]}, {}
    ids = {f"{e['t']}{e['id']}": e for e in det["osm"]["elements"] if "building" in e["tags"] and e["t"] != "n"}
    from shapely.geometry import box as rect
    model = rect(0, 0, W, H)
    raw = {f"{e['type'][0]}{e['id']}": e for e in ring["elements"]}
    for k in ids:
        if k in inside and k in raw and (g := BH.outline(raw[k], lambda lo, la: to_xy(np.asarray(lo), np.asarray(la)))) is not None and g.intersects(model):
            cut[k] = cut_outside(g, W, H)
    m["buildings"] = {k: v for k, v in m["buildings"].items() if k in ids}
    heights = BH.section(m)
    lap("building_heights")

    c = canopy.compute(bb, elements, cache_dir, epsg=27700, read=lambda b, *a, kind="dtm", **k: (dtm, origin, used, src) if kind == "dtm" else (dsm, origin, dsm_used, dsm_src))
    dtm = dsm = above = None      # frees the memory; not del, which pyflakes reads as undefining them in the lambda above
    lap("canopy")
    tops = every = trees.detect_tops(c["chm"], canopy.RES_M)
    ok = tops["h"] < trees.CLIP_M - 0.05
    tops, tr = {k: v[ok] for k, v in tops.items()}, c["transform"]
    e, n = tr.c + (tops["col"] + 0.5) * tr.a, tr.f + (tops["row"] + 0.5) * tr.e
    x, y = to_xy(*Transformer.from_crs(27700, 4326, always_xy=True).transform(e, n))
    known = [(g, v[0] / 10) for k, v in ((heights or {}).get("rows") or {}).items()
             if v[0] / 10 > TOWER["taller_than_m"] and k in raw and (g := BH.outline(raw[k], lambda lo, la: to_xy(np.asarray(lo), np.asarray(la)))) is not None]
    used_top = np.nonzero(ok)[0]
    edge = tower_edges(x, y, tops["h"], [g for g, _ in known], [z for _, z in known])
    x, y, e, n, tops = x[~edge], y[~edge], e[~edge], n[~edge], {k: v[~edge] for k, v in tops.items()}
    d = distance(x, y, W, H)
    lap("find_trees")
    wl = woodland.fetch(bb, cache_dir, osm_elements=elements)
    x0, y0, x1, y1 = _rect(det)
    years = sorted({v for p in set(used) | set(dsm_used) if (v := (lidar.PROGRAMME_CAPTURE.get(p) or {}).get("years"))})

    def section(x, y, h, crown, arche, source, x0, y0, w, hgt, **more):
        return {**encode_trees(x - x0, y - y0, h, crown, arche, source, w, hgt), "x0_m": round(x0, 2), "y0_m": round(y0, 2),
                "archetypes": trees.ARCHETYPES, "sources": [*trees.SOURCES, "estimated"], **more, "attribution": "Trees: " + " ".join(BH.lidar_credit(p) for p in dsm_used)}

    head = {"schema": SCHEMA, "label": "CONTEXT", "site": site_id, "pad_m": det["pad_m"], "frame": det["frame"], "survey_years": years, "survey_gap_fraction": round(gaps, 4),
            "buildings": {**(heights or {}), "in_ring": len(ids), "cut": cut}}
    in_ring = lambda x, y: (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)

    i, count, crown = thin(x, y, tops["h"], tops["crown_r"], d)
    kind = trees.classify(e[i], n[i], tops["h"][i], wl)
    on = ~kind["drop"] & in_ring(x[i], y[i])
    j = i[on]
    out = {**head, "trees": {**section(x[j], y[j], tops["h"][j], crown[on], kind["archetype"][on], kind["source"][on], x0, y0, x1 - x0, y1 - y0,
                                      detected=int((d > 0).sum()), stands_for=int(count[on].sum()), tower_edges_left_out=int(edge.sum()), tower_rule=TOWER,
                                      bands_m=[[None if b == float("inf") else b, s] for b, s in BANDS])}}
    out["trees"]["sources"] = trees.SOURCES
    note_fallback(out, c["meta"])
    lap("tree_types_and_pack")
    closed = None
    if full:
        from .eyelevel_trees import crown_radii
        chm, shape = c["chm"], c["chm"].shape
        lab = crown_labels(chm, every["row"], every["col"], canopy.NOT_TREE_M)
        R, _ = crown_radii(lab, len(every["h"]), canopy.RES_M)
        kind = trees.classify(e, n, tops["h"], wl)
        keep = ~kind["drop"]
        mine = used_top[~edge][keep]                                        # rows of ``every`` that are drawn
        left_out = np.ones(len(R) + 1, bool)
        left_out[0], left_out[mine + 1] = False, False                      # canopy of felled, clipped and tower-edge tops is not filled
        canopy_px = (chm >= trees.MIN_HEIGHT_M) & ~left_out[lab]
        rr, cc = np.nonzero(canopy_px)
        px = lambda r, c_: to_xy(*[np.asarray(v) for v in Transformer.from_crs(27700, 4326, always_xy=True).transform(tr.c + (c_ + 0.5) * tr.a, tr.f + (r + 0.5) * tr.e)])
        dist = np.full(shape, np.inf, np.float32)
        dist[rr, cc] = distance(*px(rr, cc), W, H)
        cover = discs(every["row"][mine], every["col"][mine], R[mine], shape)
        fr, fc, fh, fcr = fill(chm, canopy_px & ~cover, dist)
        fe, fn = tr.c + (fc + 0.5) * tr.a, tr.f + (fr + 0.5) * tr.e
        fk = trees.classify(fe, fn, fh, wl)
        ok_f = ~fk["drop"]
        fx, fy = px(fr, fc)
        both = lambda a, b: np.r_[np.asarray(a)[keep], np.asarray(b)[ok_f]]
        ax, ay, ah, ar = both(x, fx), both(y, fy), both(tops["h"], fh), np.r_[R[mine], fcr[ok_f]]
        aa, src_ = both(kind["archetype"], fk["archetype"]), np.r_[kind["source"][keep], np.full(int(ok_f.sum()), len(trees.SOURCES))]
        filled = cover | discs(fr[ok_f], fc[ok_f], fcr[ok_f], shape)
        ad = distance(ax, ay, W, H)

        def share(cov, zone):
            return round(100 * float((cov & zone).sum()) / max(1, int(zone.sum())), 1)

        def part(on, zone, x0, y0, w, hgt):
            est = src_[on] == len(trees.SOURCES)
            return section(ax[on], ay[on], ah[on], ar[on], aa[on], src_[on], x0, y0, w, hgt, every=True, estimated=int(est.sum()),
                           canopy_covered_pct={"measured": share(cover, zone), "with_estimated": share(filled, zone)},
                           rules={"crown_radius": "watershed of the 1 m canopy height model; circle of equal area", "estimated": {"cells_m": [[None if b == float("inf") else b, s] for b, s in FILL], "share_bare": FILL_SHARE, "height": "mean canopy height of the bare part"}})

        closed = {**head, "trees": part((ad > 0) & in_ring(ax, ay), canopy_px & (dist > 0), x0, y0, x1 - x0, y1 - y0),
                  "model_trees": part(ad == 0, canopy_px & (dist == 0), 0.0, 0.0, W, H)}
        note_fallback(closed, c["meta"])
        lap("close_woodland")
    return out, closed, secs


def _rect(det: dict) -> tuple:
    e = det.get("elevation_far") or det["elevation"]
    return e["x0_m"], e["y_top_m"] - e["h"] * e["dy_m"], e["x0_m"] + e["w"] * e["dx_m"], e["y_top_m"]


def bake(site_id: str, out: Path | None = None, full: bool = False) -> dict:
    """Write the site's file; with no ``out``, also name it in the bundle."""
    from .bake import _write
    sites, t0 = data_dir() / "sites", time.time()
    path = sites / f"{site_id}.bundle.json.gz"
    bundle, site = json.loads(gzip.decompress(path.read_bytes())), json.loads((sites / f"{site_id}.geojson").read_text())
    if not bundle.get("detail"):
        raise SystemExit(f"{site_id}: no detail ring")
    if site["properties"].get("region") == "US-NY":
        raise SystemExit(f"{site_id}: New York has no surface survey to measure from")
    full = not out and (full or "full" in bundle.get("ring3d", {}))
    sec, every, secs = compute(site_id, bundle, site, full=full)
    pack = lambda s: gzip.compress(json.dumps(s, separators=(",", ":")).encode(), 9, mtime=0)
    data = pack(sec)
    f = Path(out) if out else sites / f"{site_id}.ring3d.json.gz"
    f.write_bytes(data)
    if not out:
        bundle = json.loads(gzip.decompress(path.read_bytes()))          # read again: another step may have written it meanwhile
        bundle["ring3d"] = {"file": f.name, "bytes": len(data), "label": "CONTEXT", "buildings": len(sec["buildings"].get("rows", {})), "trees": sec["trees"]["count"], "survey_years": sec["survey_years"]}
        if "canopy_fallback_pct" in sec["trees"]:
            bundle["ring3d"]["canopy_fallback_pct"] = sec["trees"]["canopy_fallback_pct"]
        if every:
            g = sites / f"{site_id}.ring3dfull.json.gz"
            g.write_bytes(pack(every))
            bundle["ring3d"]["full"] = {"file": g.name, "bytes": g.stat().st_size, "trees": every["trees"]["count"], "estimated": every["trees"]["estimated"],
                                        "model_trees": every["model_trees"]["count"], "model_estimated": every["model_trees"]["estimated"]}
        _write(path, bundle)
    B = sec["buildings"]
    checks = {}
    for r in B["rows"].values():
        checks[B["checks"][r[4]]] = checks.get(B["checks"][r[4]], 0) + 1
    return {"site": site_id, "file": str(f), "bytes": len(data), "bundle_bytes": path.stat().st_size, "seconds": round(time.time() - t0, 1), "steps": secs,
            "buildings_in_ring": B["in_ring"], "measured": len(B["rows"]), "checks": checks, "cut_at_edge": len(B["cut"]), "tallest_m": max(r[0] for r in B["rows"].values()) / 10,
            "tower_edges_left_out": sec["trees"]["tower_edges_left_out"], "trees_detected": sec["trees"]["detected"], "trees_drawn": sec["trees"]["count"], "stands_for": sec["trees"]["stands_for"], "survey_gap_fraction": sec["survey_gap_fraction"], "full": bundle["ring3d"].get("full") if every else None,
            "canopy_covered_pct": every and {k: every[k]["canopy_covered_pct"] for k in ("model_trees", "trees")},
            "bytes_buildings": len(gzip.compress(json.dumps(B).encode(), 9)), "bytes_trees": len(gzip.compress(json.dumps(sec["trees"]).encode(), 9))}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site")
    ap.add_argument("--out", help="write here instead, and leave the bundle as it is")
    ap.add_argument("--full", action="store_true", help="also write the file with every tree, for computers")
    a = ap.parse_args()
    print(json.dumps(bake(a.site, a.out, a.full), indent=1))
