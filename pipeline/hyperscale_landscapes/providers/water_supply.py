"""Scottish Water public water supply catchments for a site
(docs/claude-code-prompt-water.md, Stage 1).

A supply catchment is the land that drains to a water treatment works
intake. The public layer (checked 1 Dec 2026) has 369 polygons in British
National Grid and only these fields: ``PlantNumber`` (a code such as
WSC000242), ``facility_id`` (sometimes empty) and area/length. It carries no
treatment-works name, so the code is the label (DATA); no names are guessed.

Every catchment that intersects the model area is kept twice:

  * ``full``: the whole polygon, simplified (FULL_TOLERANCE_M, ASSUMED), in
    lon/lat, so the model can say where the catchment goes beyond the slab;
  * ``clip``: clipped to the model area and simplified to the drape
    resolution (CLIP_TOLERANCE_M, ASSUMED), in the app frame, for drawing.

A site in no catchment is recorded as such (``in_any: false``); an empty
result is not an error. Most urban sites sit downstream of their supply.

Sewer catchments (Drainage Operational Areas) and septic-tank works from the
same publisher are fetched into the cache for a later stage and counted, but
not put in the bundle.

    python -m hyperscale_landscapes.providers.water_supply ravenscraig
    python -m hyperscale_landscapes.providers.water_supply --report     # all sites
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np

from . import DEFAULT_CACHE
from .arcgis import Client, bng_envelope, esri_polygon, rings_of, transformer

ORG = "https://services3.arcgis.com/SClJFeTjrkPbtMzT/arcgis/rest/services"
SUPPLY_URL = ORG + "/SW_Water_Supply_Catchments_Public_%28view%29/FeatureServer/0"
SEWER_URL = ORG + "/SWSewerCatchmentsPublic_%28view%29/FeatureServer/0"
SEPTIC_URL = ORG + "/SWSepticTanksPublic_%28view%29/FeatureServer/0"

QUERY_MARGIN_M = 1000.0       # the brief's envelope: bbox plus 1 km
FULL_TOLERANCE_M = 25.0       # ASSUMED: simplification of the whole catchment
CLIP_TOLERANCE_M = 4.0        # ASSUMED: the drape/LiDAR resolution
CACHE_VERSION = "v1"
M_PER_DEG_LAT = 111_320.0     # as web/js/geo.js
LICENCE_STATUS = ("confirmed by JC, 20 Dec 2026: Open Government Licence (ISO metadata); the data.gov.uk summary "
                  "says 'Licence: not set'")


# ---------------------------------------------------------------- frames

def app_frame(bb: dict):
    """The web app's local frame (web/js/geo.js makeProjection): metres east
    and north of the bbox SW corner, equirectangular at the mid-latitude.
    Returns (to_xy(lon, lat) for arrays, W, H)."""
    mlon = M_PER_DEG_LAT * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    to_xy = lambda lon, lat: ((np.asarray(lon) - bb["min_lon"]) * mlon, (np.asarray(lat) - bb["min_lat"]) * M_PER_DEG_LAT)
    return to_xy, (bb["max_lon"] - bb["min_lon"]) * mlon, (bb["max_lat"] - bb["min_lat"]) * M_PER_DEG_LAT


def bng_to_lonlat(geom):
    import shapely
    t = transformer(27700, 4326)
    return shapely.transform(geom, lambda c: np.column_stack(t.transform(c[:, 0], c[:, 1])))


def lonlat_to_app(geom, bb: dict):
    import shapely
    to_xy, _, _ = app_frame(bb)
    return shapely.transform(geom, lambda c: np.column_stack(to_xy(c[:, 0], c[:, 1])))


def bearing_deg(dx: float, dy: float) -> float:
    """Compass bearing (clockwise from north) of a vector in the app frame."""
    return math.degrees(math.atan2(dx, dy)) % 360.0


def edge_point(W: float, H: float, bearing: float) -> tuple[float, float]:
    """Where a ray from the slab centre on ``bearing`` leaves the slab: the
    anchor for a "catchment continues" arrow."""
    dx, dy = math.sin(math.radians(bearing)), math.cos(math.radians(bearing))
    ts = [t for t in ((W / 2) / abs(dx) if dx else math.inf, (H / 2) / abs(dy) if dy else math.inf)]
    t = min(ts)
    return W / 2 + dx * t, H / 2 + dy * t


# ---------------------------------------------------------------- encoding

def flat_rings(geom, dp: int) -> list[list[list[float]]]:
    """A (Multi)Polygon as [[ring, ...], ...]; each ring a flat [x0, y0, x1, y1, ...]
    without the closing vertex, rounded to ``dp`` decimals."""
    polys = [] if geom.is_empty else (list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom])
    out = []
    for p in polys:
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        rings = []
        for r in [p.exterior, *p.interiors]:
            c = np.asarray(r.coords)[:-1]
            rings.append([round(float(v), dp) for v in c.ravel()])
        out.append(rings)
    return out


def from_flat_rings(parts) :
    from shapely.geometry import MultiPolygon, Polygon
    polys = []
    for rings in parts:
        rs = [np.asarray(r, float).reshape(-1, 2) for r in rings]
        polys.append(Polygon(rs[0], rs[1:]))
    return MultiPolygon(polys) if len(polys) != 1 else polys[0]


def _polygonal(g):
    from shapely.geometry import MultiPolygon
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    parts = [x for x in getattr(g, "geoms", []) if x.geom_type == "Polygon"]
    return MultiPolygon(parts)


# ---------------------------------------------------------------- fetch

def _client(cache_dir) -> Client:
    return Client(Path(cache_dir) / "water" / f"scottish_water_{CACHE_VERSION}.jsonl", "Scottish Water catchments")


def catchments(bb: dict, client: Client) -> list[dict]:
    from shapely.geometry import box
    to_xy, W, H = app_frame(bb)
    slab = box(0, 0, W, H)
    feats, _ = client.query(SUPPLY_URL, bng_envelope(bb, QUERY_MARGIN_M), extra={"geometryPrecision": 1})
    out = []
    for f in feats:
        bng = esri_polygon(rings_of(f))
        if bng.is_empty:
            continue
        xy = lonlat_to_app(bng_to_lonlat(bng), bb)
        clip = _polygonal(xy.intersection(slab))
        if clip.is_empty or clip.area < 1.0:
            continue          # within the 1 km query margin but not on the model
        clip_s = _polygonal(clip.simplify(CLIP_TOLERANCE_M, preserve_topology=True))
        full_s = bng.simplify(FULL_TOLERANCE_M, preserve_topology=True)
        cx, cy = xy.centroid.x, xy.centroid.y
        verts = np.vstack([np.asarray(p.exterior.coords) for p in (xy.geoms if xy.geom_type == "MultiPolygon" else [xy])])
        d = np.hypot(verts[:, 0] - W / 2, verts[:, 1] - H / 2)
        far = int(np.argmax(d))
        a = f["attributes"]
        out.append({
            "plant": a.get("PlantNumber"), "facility_id": a.get("facility_id"),
            "area_km2": round(bng.area / 1e6, 3),
            "share_of_bbox": round(clip.area / (W * H), 4),
            "share_in_bbox": round(clip.area / xy.area, 4),
            "extends_beyond": bool(xy.difference(slab).area > 1.0),
            "centroid": {"bearing_deg": round(bearing_deg(cx - W / 2, cy - H / 2), 1),
                         "km": round(math.hypot(cx - W / 2, cy - H / 2) / 1000, 2)},
            "reach": {"bearing_deg": round(bearing_deg(verts[far, 0] - W / 2, verts[far, 1] - H / 2), 1),
                      "km": round(float(d[far]) / 1000, 2)},
            "clip": flat_rings(clip_s, 1),
            "full": flat_rings(bng_to_lonlat(full_s), 5),
        })
    out.sort(key=lambda c: -c["share_of_bbox"])
    return out


def extras(bb: dict, client: Client) -> dict:
    """Sewer catchments and septic-tank works over the model area: cached for
    a later stage, only counted here."""
    env = bng_envelope(bb, 0)
    res = {}
    for k, url in (("sewer_catchments", SEWER_URL), ("septic_tanks", SEPTIC_URL)):
        try:
            feats, _ = client.query(url, env, extra={"geometryPrecision": 1})
            res[k] = {"service": url, "count": len(feats)}
        except RuntimeError as e:
            res[k] = {"service": url, "error": str(e)[:200]}
    return res


def fetch(site: dict, cache_dir: Path = DEFAULT_CACHE, with_extras: bool = True) -> dict:
    """The water.supply_catchments section for one site (a data/sites/*.geojson Feature)."""
    from shapely.ops import unary_union
    bb = site["properties"]["model_bbox"]
    client = _client(cache_dir)
    meta = client.get_json(SUPPLY_URL + "?f=json")
    edited = (meta.get("editingInfo") or {}).get("dataLastEditDate")
    cs = catchments(bb, client)
    union = unary_union([from_flat_rings(c["clip"]) for c in cs]) if cs else None
    _, W, H = app_frame(bb)
    share = round(union.area / (W * H), 4) if union is not None else 0.0
    return {
        "fetched": time.strftime("%Y-%m-%d"),
        "in_any": bool(cs),
        "note": None if cs else "Not within a Scottish Water public supply catchment.",
        "share_of_bbox": share,
        "catchments": cs,
        "frames": {"clip": "app frame metres (0.1 m)", "full": "lon/lat (5 dp)"},
        "tolerances_m": {"full": FULL_TOLERANCE_M, "clip": CLIP_TOLERANCE_M},
        "query_margin_m": QUERY_MARGIN_M,
        "source": {"publisher": "Scottish Water", "layer": meta.get("name"), "title": "Water Supply Catchments (public view)",
                   "service": SUPPLY_URL,
                   "data_last_edited": time.strftime("%Y-%m-%d", time.gmtime(edited / 1000)) if edited else None,
                   "fields_used": ["PlantNumber", "facility_id"], "licence_status": LICENCE_STATUS},
        "extras": extras(bb, client) if with_extras else {},
        "attribution": "Water supply catchments: Scottish Water",
        "labels": {"DATA": ["catchment boundaries", "catchment plant codes (PlantNumber) and facility ids"],
                   "ASSUMED": [f"boundary simplification: {CLIP_TOLERANCE_M:g} m on the model, "
                               f"{FULL_TOLERANCE_M:g} m for the whole catchment"]},
    }


def _main(argv):
    from ..paths import data_dir
    sites = data_dir() / "sites"
    ids = [a for a in argv if not a.startswith("--")] or sorted(p.name[:-8] for p in sites.glob("*.geojson"))
    for sid in ids:
        s = fetch(json.loads((sites / f"{sid}.geojson").read_text()))
        print(sid, s["in_any"], s["share_of_bbox"], [(c["plant"], c["share_of_bbox"], c["centroid"]) for c in s["catchments"]],
              s["extras"], flush=True)


if __name__ == "__main__":
    import sys
    _main(sys.argv[1:])
