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

``--full`` also writes ``<site>.ring3dfull.json.gz``: the same buildings with
every tree that was found, for computers. Phones and tablets load the thinned
file. A site that has a full file gets a new one at each run.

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
EVERY = [(float("inf"), None)]          # the full file: no thinning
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
        if cell is None:
            keep.append(i)
            count.append(np.ones(len(i), int))
            drawn.append(crown[i])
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
    del dtm, dsm, above
    lap("canopy")
    tops = trees.detect_tops(c["chm"], canopy.RES_M)
    ok = tops["h"] < trees.CLIP_M - 0.05
    tops, tr = {k: v[ok] for k, v in tops.items()}, c["transform"]
    e, n = tr.c + (tops["col"] + 0.5) * tr.a, tr.f + (tops["row"] + 0.5) * tr.e
    x, y = to_xy(*Transformer.from_crs(27700, 4326, always_xy=True).transform(e, n))
    known = [(g, v[0] / 10) for k, v in ((heights or {}).get("rows") or {}).items()
             if v[0] / 10 > TOWER["taller_than_m"] and k in raw and (g := BH.outline(raw[k], lambda lo, la: to_xy(np.asarray(lo), np.asarray(la)))) is not None]
    edge = tower_edges(x, y, tops["h"], [g for g, _ in known], [z for _, z in known])
    x, y, e, n, tops = x[~edge], y[~edge], e[~edge], n[~edge], {k: v[~edge] for k, v in tops.items()}
    d = distance(x, y, W, H)
    lap("find_trees")
    wl = woodland.fetch(bb, cache_dir, osm_elements=elements)
    x0, y0, x1, y1 = _rect(det)
    years = sorted({v for p in set(used) | set(dsm_used) if (v := (lidar.PROGRAMME_CAPTURE.get(p) or {}).get("years"))})

    def contents(bands):
        i, count, crown = thin(x, y, tops["h"], tops["crown_r"], d, bands)
        kind = trees.classify(e[i], n[i], tops["h"][i], wl)
        on = ~kind["drop"]
        on &= (x[i] >= x0) & (x[i] <= x1) & (y[i] >= y0) & (y[i] <= y1)
        j = i[on]
        packed = encode_trees(x[j] - x0, y[j] - y0, tops["h"][j], crown[on], kind["archetype"][on], kind["source"][on], x1 - x0, y1 - y0)
        return {"schema": SCHEMA, "label": "CONTEXT", "site": site_id, "pad_m": det["pad_m"], "frame": det["frame"], "survey_years": years, "survey_gap_fraction": round(gaps, 4),
                "buildings": {**(heights or {}), "in_ring": len(ids), "cut": cut},
                "trees": {**packed, "x0_m": round(x0, 2), "y0_m": round(y0, 2), "archetypes": trees.ARCHETYPES, "sources": trees.SOURCES, **({"every": True} if bands is EVERY else {}),
                          "detected": int((d > 0).sum()), "stands_for": int(count[on].sum()), "tower_edges_left_out": int(edge.sum()), "tower_rule": TOWER, "bands_m": [[None if b == float("inf") else b, s] for b, s in bands],
                          "attribution": "Trees: " + " ".join(BH.lidar_credit(p) for p in dsm_used)}}

    out, every = contents(BANDS), contents(EVERY) if full else None
    lap("tree_types_and_pack")
    return out, every, secs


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
        if every:
            g = sites / f"{site_id}.ring3dfull.json.gz"
            g.write_bytes(pack(every))
            bundle["ring3d"]["full"] = {"file": g.name, "bytes": g.stat().st_size, "trees": every["trees"]["count"]}
        _write(path, bundle)
    B = sec["buildings"]
    checks = {}
    for r in B["rows"].values():
        checks[B["checks"][r[4]]] = checks.get(B["checks"][r[4]], 0) + 1
    return {"site": site_id, "file": str(f), "bytes": len(data), "bundle_bytes": path.stat().st_size, "seconds": round(time.time() - t0, 1), "steps": secs,
            "buildings_in_ring": B["in_ring"], "measured": len(B["rows"]), "checks": checks, "cut_at_edge": len(B["cut"]), "tallest_m": max(r[0] for r in B["rows"].values()) / 10,
            "tower_edges_left_out": sec["trees"]["tower_edges_left_out"], "trees_detected": sec["trees"]["detected"], "trees_drawn": sec["trees"]["count"], "stands_for": sec["trees"]["stands_for"], "survey_gap_fraction": sec["survey_gap_fraction"], "full": bundle["ring3d"].get("full") if every else None,
            "bytes_buildings": len(gzip.compress(json.dumps(B).encode(), 9)), "bytes_trees": len(gzip.compress(json.dumps(sec["trees"]).encode(), 9))}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site")
    ap.add_argument("--out", help="write here instead, and leave the bundle as it is")
    ap.add_argument("--full", action="store_true", help="also write the file with every tree, for computers")
    a = ap.parse_args()
    print(json.dumps(bake(a.site, a.out, a.full), indent=1))
