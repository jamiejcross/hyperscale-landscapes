"""Indigenous nations and territory: the tiered rule (decided by JC, 2 Dec 2026;
DATA_LICENCES.md, PLAN.md; US-NY brief, Stage 0d).

JC assigns each site's tier, and contact with each Nation is JC's. This module
does only what the rule gives to code:

  * the **boundary test**: does the model extent, or its 1.6 km context apron,
    intersect a reservation or territory boundary? A crossing forces Tier A
    whatever tier is entered;
  * the **release gate**: does ``contact_status`` meet the tier?
  * for Tier A builds, keeping features **outside** the boundary, and for Tier
    A and B, dropping cultural, gathering, hunting or burial places that a
    provider returns (counted, never named);
  * the **public view**: the only part of ``indigenous_context`` that may leave
    the site record (tier, each Nation's own name, quoted statements and their
    sources). ``contact_log`` never leaves it.

Boundaries come from the Census TIGERweb AIANNH service (current layers:
federal reservations, off-reservation trust lands, state reservations), a US
Government work, or from a boundary a Nation publishes. None is ever
constructed here.
"""
from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from pyproj import Transformer
from shapely import transform as shp_transform
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union

APRON_M = 1600.0          # the context apron (context.PAD_M)
TIGERWEB = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/AIANNHA/MapServer"
TIGER_LAYERS = {2: "Federal American Indian Reservations", 3: "Off-Reservation Trust Lands",
                4: "State American Indian Reservations"}
TIGER_SOURCE = "Census TIGERweb AIANNHA (current), layers 2-4"
RELEASE = {"A": {"agreed"}, "B": {"notified", "in dialogue", "agreed"}, "C": {"notified", "in dialogue", "agreed"}}
CULTURAL_KEYS = ("historic", "heritage")   # OSM keys dropped near territory for Tier A and B (rule 3)


def working_crs(lon: float) -> int:
    """UTM on NAD83(2011) by longitude: zone 17N west of 78°W, else 18N (New York)."""
    from .regions import US_NY
    return US_NY.working_crs(lon, 0.0)


def _to_metric(lon0: float):
    fwd = Transformer.from_crs(4326, working_crs(lon0), always_xy=True)
    return lambda g: shp_transform(g, lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1])))


def extent(bb: dict, apron_m: float = APRON_M):
    """The model bbox plus the apron, in the working CRS (mitred corners)."""
    lon0 = (bb["min_lon"] + bb["max_lon"]) / 2
    model = _to_metric(lon0)(box(bb["min_lon"], bb["min_lat"], bb["max_lon"], bb["max_lat"]))
    return model, model.buffer(apron_m, join_style=2)


def boundary_test(bb: dict, territories: list[dict], apron_m: float = APRON_M) -> dict:
    """Test the model extent plus apron against territory features (GeoJSON
    Features in lon/lat). Returns whether it intersects and each feature's
    distance from the model, nearest first."""
    lon0 = (bb["min_lon"] + bb["max_lon"]) / 2
    to_m = _to_metric(lon0)
    model, ext = extent(bb, apron_m)
    hits = []
    for f in territories:
        g = to_m(shape(f["geometry"]))
        p = f.get("properties") or {}
        hits.append({"name": p.get("NAME") or p.get("name"), "geoid": p.get("GEOID"), "layer": p.get("_layer"),
                     "distance_m": round(g.distance(model)), "intersects": bool(g.intersects(ext)),
                     "overlap_ha": round(g.intersection(ext).area / 1e4, 1)})
    hits.sort(key=lambda h: h["distance_m"])
    return {"intersects": any(h["intersects"] for h in hits), "apron_m": apron_m,
            "crs": f"EPSG:{working_crs(lon0)}", "features": hits}


def fetch_territories(bb: dict, cache_dir: Path, search_m: float = 60_000) -> list[dict]:
    """TIGERweb AIANNH features within search_m of the model, cached as GeoJSON."""
    cache = Path(cache_dir) / "aiannh"
    cache.mkdir(parents=True, exist_ok=True)
    key = "_".join(f"{bb[k]:.5f}" for k in ("min_lat", "max_lat", "min_lon", "max_lon"))
    path = cache / f"aiannh_{key}_{int(search_m)}.geojson"
    if path.exists():
        return json.loads(path.read_text())["features"]
    lat = (bb["min_lat"] + bb["max_lat"]) / 2
    dlat, dlon = search_m / 111_000, search_m / (111_000 * math.cos(math.radians(lat)))
    env = f"{bb['min_lon'] - dlon},{bb['min_lat'] - dlat},{bb['max_lon'] + dlon},{bb['max_lat'] + dlat}"
    feats = []
    for lid, lname in TIGER_LAYERS.items():
        q = urllib.parse.urlencode({"geometry": env, "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                                    "spatialRel": "esriSpatialRelIntersects", "outFields": "GEOID,NAME,BASENAME",
                                    "returnGeometry": "true", "outSR": 4326, "f": "geojson"})
        req = urllib.request.Request(f"{TIGERWEB}/{lid}/query?{q}", headers={"User-Agent": "hyperscale-landscapes"})
        with urllib.request.urlopen(req, timeout=90) as r:
            for f in json.load(r).get("features", []):
                f["properties"]["_layer"] = lname
                feats.append(f)
    path.write_text(json.dumps({"type": "FeatureCollection", "source": TIGER_SOURCE, "features": feats}))
    return feats


def effective_tier(ic: dict) -> str | None:
    """The tier the build uses: a boundary crossing always forces A."""
    return "A" if ic.get("boundary_intersects") else ic.get("tier")


def release_check(ic: dict | None) -> tuple[bool, str]:
    """Whether a site may be released under the tiered rule, and why not."""
    if ic is None:
        return False, "no indigenous_context recorded"
    tier = effective_tier(ic)
    if tier is None or ic.get("decided_by") != "JC":
        return False, "tier not yet decided by JC"
    if ic.get("boundary_intersects") and ic.get("tier") != "A":
        return False, f"boundary crossed: Tier A applies, not {ic.get('tier')}"
    status = ic.get("contact_status")
    if status == "declined":
        return False, "contact_status is declined"
    if status not in RELEASE[tier]:
        need = "agreed" if tier == "A" else "notified, in dialogue or agreed"
        return False, f"Tier {tier} needs contact_status {need}; it is {status}"
    return True, f"Tier {tier}, contact_status {status}"


def site_release_check(site_props: dict) -> tuple[bool, str]:
    """release_check for a site record (the release gate reads the record only through this)."""
    return release_check(site_props.get("indigenous_context"))


def site_tier(site_props: dict) -> str | None:
    """The tier a site record's build uses, or None while JC has not set one."""
    return effective_tier(site_props.get("indigenous_context") or {})


def is_tier_a(site_props: dict) -> bool:
    """Whether nothing may be baked or drawn for a site record (Tier A)."""
    return site_tier(site_props) == "A"


def public_view(ic: dict | None) -> dict | None:
    """The only part of indigenous_context that may enter a bundle, export or
    manifest: tier, each Nation's own name, quoted statements with sources, and
    JC's site note (full and short), which is the project's text, not the Nation's."""
    if not ic:
        return None
    out = {"tier": effective_tier(ic), "nations": []}
    note = ic.get("site_note")
    if note and note.get("text"):
        out["site_note"] = {k: note[k] for k in ("text", "short", "by", "date") if note.get(k)}
    for n in ic.get("nations", []):
        row = {"self_name": n["self_name"]}
        st = n.get("statement")
        if st:
            row["statement"] = {k: st[k] for k in ("quote", "source", "date")}
        out["nations"].append(row)
    return out


def for_bake(site_props: dict, site_id: str | None, elements: list[dict]) -> tuple[list[dict], int, dict | None]:
    """What a bundle may carry for a site (bake.add_us_sections): the OSM
    elements with Tier A/B cultural features dropped, the number dropped, and
    the public view. The record itself is read only here. Tier A is refused:
    every layer would first have to be clipped to the outside of the
    boundary, which is not implemented."""
    ic = site_props.get("indigenous_context")
    tier = effective_tier(ic) if ic else None
    if tier == "A":
        raise SystemExit(f"{site_id}: Tier A (boundary crossed or set by JC): baking must clip every layer to the "
                         "outside of the boundary first; not implemented, so not baked")
    kept, n = drop_cultural(elements, tier)
    return kept, n, public_view(ic)


def outside(features: list[dict], territories: list[dict]) -> tuple[list[dict], int]:
    """Tier A: keep only what lies outside every territory boundary. Features
    that cross a boundary are clipped to the outside; those wholly inside are
    dropped. Returns (kept, number dropped or clipped)."""
    if not territories:
        return features, 0
    terr = unary_union([shape(t["geometry"]) for t in territories])
    kept, n = [], 0
    for f in features:
        g = shape(f["geometry"])
        if not g.intersects(terr):
            kept.append(f)
            continue
        n += 1
        rest = g.difference(terr)
        if not rest.is_empty:
            kept.append({**f, "geometry": mapping(rest)})
    return kept, n


def drop_cultural(features: list[dict], tier: str | None) -> tuple[list[dict], int]:
    """Tier A and B: drop features tagged as historic or heritage places
    (rule 3). Only the count is reported, never the names."""
    if tier not in ("A", "B"):
        return features, 0
    kept = [f for f in features if not any(k in (f.get("tags") or f.get("properties") or {}) for k in CULTURAL_KEYS)]
    return kept, len(features) - len(kept)
