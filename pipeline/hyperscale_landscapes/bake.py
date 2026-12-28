"""Bake a curated site's browser bundle (PLAN.md §11).

The bundle holds the raw Overpass response for the shared web query
(data/overpass/web.ql) and the site's elevation, so the web app can build
the site without contacting any third-party service. Elevation is the
Scottish LiDAR terrain model at 4 m (gaps filled from Copernicus 30 m and
recorded); if LiDAR is unavailable, the Terrarium tiles are bundled instead.

Schema @3 (25 Nov 2026) adds two optional sections; @2 bundles stay readable
because the app reads only ``osm`` and ``elevation`` and treats the rest as
optional:

  * ``props``: trees (packed binary records, see TREE_RECORD), wind turbines,
    power-line supports and lines, all in the app's local frame (metres east
    and north of the bbox SW corner, equirectangular at the bbox mid-latitude,
    as web/js/geo.js makeProjection), with bearings computed in that frame.
  * ``subsurface``: BGS geology along the walls, boreholes, pits and mine plans
    (providers/subsurface.py), marked ``nonCommercial``.

Schema @4 (25 Nov 2026) adds an optional ``context`` section: coarse terrain
and the main infrastructure in a band round the model area, for the
screen-only context apron (context.py). @2 and @3 bundles stay readable.

Schema @5 (1 Dec 2026) adds an optional ``water`` section, screen and
artefact only (the print never reads it): ``supply_catchments`` (Scottish
Water, providers/water_supply.py) and ``surface_water`` (SEPA flood map v3.0
extents as a run-length-coded grid, providers/surface_water.py). Older
bundles stay readable.

Schema @6 (2 Dec 2026) adds an optional ``pollution`` section, screen and
artefact only: ``spri`` (sites reporting to SEPA's Scottish Pollutant
Release Inventory within the model area plus a buffer, joined to SEPA's
authorised sites; REPORTED, providers/spri.py) and ``naei`` (NAEI 1 km
gridded emissions clipped to the model plus one cell; MODELLED,
providers/naei.py). The two are kept apart and never combined. Older
bundles stay readable.

Schema @7 (3 Dec 2026, US-NY brief Stage 4) adds ``region`` (absent means
GB-SCT) and, for New York sites, ``landcover``, ``imagery``, ``indigenous``,
``dev_only`` and ``not_baked``, with US sections under their own keys
(``water.hydrography``; ``pollution.tri``, ``nei``, ``eia860``). Scottish
bundles are not rebaked for it.

Schema @8 (21 Dec 2026, eye-level brief) adds ``eyelevel``: the name and size
of the site's eye-level companion file (LiDAR surface model and 10 km horizon
terrain, eyelevel.py), which the app loads only for an eye-level view.

Schema @9 (21 Dec 2026, seven-layers brief) adds the site layers, each an
optional section of its own and all of one form (providers/site_layers.py),
screen and artefact only: ``nature`` and ``heritage`` (designations round the
site, with the nearest of each type).

Schema @10 (22 Dec 2026, detail-ring brief) adds ``detail``: 4 m survey LiDAR
and the full web map query in a ring of up to 3 km round the model (detail.py),
screen only. The ``context`` section then reaches at least 1,200 m past the
ring and records the width drawn with the ring off (``pad_plain_m``), the
offset that meets the ring (``offset_ring_m``) and the water outlines the
print was made with (``osm.outlines``).

Schema @11 (23 Dec 2026, GIS quality brief) adds ``building_heights``: heights
measured from LiDAR inside each building outline, keyed by OpenStreetMap type
and id and kept apart from the OpenStreetMap data (providers/building_heights.py).
The print and the screen both read it. Scotland only. It also adds ``woodland``:
the tree canopy smoothed over about 10 m on an 8 m grid, read only when a print
file with woodland is asked for (providers/woodland_surface.py).

    python -m hyperscale_landscapes.bake auchtertool-cato
    python -m hyperscale_landscapes.bake --reuse auchtertool-cato     # keep the bundle's OSM and elevation
    python -m hyperscale_landscapes.bake --context auchtertool-cato   # add or refresh only the context section
    python -m hyperscale_landscapes.bake --context-power auchtertool-cato   # only context.power (cached OSM)
    python -m hyperscale_landscapes.bake --water auchtertool-cato     # add or refresh only the water section
    python -m hyperscale_landscapes.bake --pollution auchtertool-cato # add or refresh only the pollution section
    python -m hyperscale_landscapes.bake --regulatory lysander       # New York: add or refresh only the DEC records
    python -m hyperscale_landscapes.bake --environment lysander      # New York: add or refresh only DEC's environmental quality layers
    python -m hyperscale_landscapes.eyelevel auchtertool-cato         # the eye-level companion file
    python -m hyperscale_landscapes.bake --heights auchtertool-cato   # add or refresh only the measured building heights
    python -m hyperscale_landscapes.bake --woodland auchtertool-cato  # add or refresh only the woodland canopy for the print
    python -m hyperscale_landscapes.bake --layers auchtertool-cato    # add or refresh only the site layers
    python -m hyperscale_landscapes.bake --layers=nature,heritage auchtertool-cato   # only those named
    python -m hyperscale_landscapes.bake --layers-ring auchtertool-cato   # only what the site layers draw across the detail ring, and the night lights
    python -m hyperscale_landscapes.bake --detail auchtertool-cato    # add or refresh only the detail ring, and the context that moves out with it
    python -m hyperscale_landscapes.bake --detail --detail-pad=1500 auchtertool-cato   # the same, at a width in metres
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import struct
import sys
import time
import urllib.request

import numpy as np

from .paths import data_dir
from .providers import USER_AGENT, BBox, DEFAULT_CACHE, overpass_query
from .providers import elevation as elev_provider
from .provenance import lookup as lookup_source

TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ZOOM = 14
MAX_BUNDLE_BYTES = 5_000_000
LIDAR_RES_M = 4.0
CONTEXT_ROOM_BYTES = 350_000       # kept for the context section when the detail ring is fitted
SCHEMA = "hyperscale-landscapes/site-bundle@11"
M_PER_DEG_LAT = 111_320.0          # as web/js/geo.js
# One tree: x, y (uint16, from the bbox SW corner, in TREE_XY_UNIT), h (uint16 dm),
# archetype (uint8), source (uint8), crown radius (uint8 dm, capped at 25.5 m).
TREE_RECORD = "<HHHBBB"
TREE_FIELDS = ["x", "y", "h_dm", "archetype", "source", "crown_r_dm"]


def tiles_for(bb, z=ZOOM):
    def x(lon): return (lon + 180) / 360 * 2 ** z
    def y(lat):
        r = math.radians(lat)
        return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z
    for ty in range(int(y(bb["max_lat"])), int(y(bb["min_lat"])) + 1):
        for tx in range(int(x(bb["min_lon"])), int(x(bb["max_lon"])) + 1):
            yield z, tx, ty


def _write(out, bundle) -> bytes:
    data = gzip.compress(json.dumps(bundle, separators=(",", ":")).encode(), 9)
    if len(data) > MAX_BUNDLE_BYTES:
        raise SystemExit(f"Bundle is {len(data)/1e6:.1f} MB, over the 5 MB repository limit")
    out.write_bytes(data)
    return data


def bake(site_id: str, reuse: bool = False) -> dict:
    """Bake a site's bundle. With reuse=True the existing bundle's OSM data and
    elevation are kept (so the print model is unchanged) and only the @3
    sections are added or refreshed."""
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    bb = site["properties"]["model_bbox"]
    out = sites / f"{site_id}.bundle.json.gz"
    if reuse and out.exists():
        bundle = json.loads(gzip.decompress(out.read_bytes()))
        if bundle.get("bbox") != bb:
            raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake without --reuse")
        bundle["schema"] = SCHEMA
        for k in ("props", "subsurface", "context", "water", "pollution"):
            bundle.pop(k, None)
        lidar = bundle["elevation"].get("lidar")
    else:
        bundle = base_bundle(bb, site_id)
        _write(out, bundle)     # trees and structures read the site's OSM from the bundle on disk
        lidar = bundle["elevation"].get("lidar")
    base_bytes = len(gzip.compress(json.dumps(bundle, separators=(",", ":")).encode(), 9))
    add_sections(bundle, site, site_id)
    add_site_layers(bundle, site)
    data = _write(out, bundle)
    _index(sites, site_id, out, bundle)
    return {"file": str(out), "bytes": len(data), "added_bytes": len(data) - base_bytes,
            "trees": bundle["props"]["trees"]["count"], "turbines": len(bundle["props"]["turbines"]),
            "supports": len(bundle["props"]["supports"]), "elevation": lidar["source"] if lidar else "terrarium",
            "elements": len(bundle["osm"].get("elements", []))}


def with_building_relations(elements: list, relations: list) -> list:
    """Buildings mapped as relations, with their members' outlines, in place of any copy without them."""
    got = {r["id"]: {"type": "relation", "id": r["id"], "tags": r["tags"],
                     "members": [{k: m[k] for k in ("type", "ref", "role", "geometry")} for m in r["members"] if m.get("geometry")]} for r in relations}
    return [e for e in elements if not (e["type"] == "relation" and e["id"] in got)] + list(got.values())


def base_bundle(bb: dict, site_id: str | None) -> dict:
    """OSM (the shared web query) and elevation for a model bbox: the part of
    a bundle the print model is built from."""
    q = (data_dir() / "overpass" / "web.ql").read_text().replace(
        "{{bbox}}", f"{bb['min_lat']},{bb['min_lon']},{bb['max_lat']},{bb['max_lon']}")
    osm = overpass_query(q, timeout=240)
    q = (data_dir() / "overpass" / "building_relations.ql").read_text().replace(
        "{{bbox}}", f"{bb['min_lat']},{bb['min_lon']},{bb['max_lat']},{bb['max_lon']}")
    osm["elements"] = with_building_relations(osm["elements"], overpass_query(q, timeout=240)["elements"])
    lidar = lidar_grid(bb)
    elevation, elev_attr = {}, "elevation: Mapzen Terrain Tiles"
    if lidar:
        elevation["lidar"] = lidar
        elev_attr = lidar["attribution"]
    else:
        tiles = {}
        for z, x, y in tiles_for(bb):
            req = urllib.request.Request(TERRARIUM.format(z=z, x=x, y=y), headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                tiles[f"{z}/{x}/{y}"] = base64.b64encode(r.read()).decode()
        elevation.update({"zoom": ZOOM, "tiles": tiles})
    return {"schema": SCHEMA, "site": site_id,
            "query": "web-v3", "fetched": time.strftime("%Y-%m-%d"),
            "bbox": bb,   # the app ignores a bundle whose area differs from the site's
            "attribution": f"© OpenStreetMap contributors; {elev_attr}",
            "osm": osm, "elevation": elevation}


def add_heights(bundle: dict) -> dict:
    """Add or refresh ``building_heights`` (@11); absent where there is no LiDAR surface model."""
    from .providers import building_heights as BH
    sec = BH.section(BH.measure(bundle["bbox"], bundle["osm"]["elements"], DEFAULT_CACHE))
    bundle["schema"] = SCHEMA
    bundle.pop("building_heights", None)
    if sec:
        bundle["building_heights"] = {**sec, "fetched": time.strftime("%Y-%m-%d")}
    return bundle


def add_woodland(bundle: dict) -> dict:
    """Add or refresh ``woodland`` (@11): the smoothed canopy, for the print; absent where there is no canopy data."""
    from .providers import woodland_surface as W
    sec = W.section(W.surface(bundle["bbox"], bundle["osm"]["elements"], DEFAULT_CACHE))
    bundle["schema"] = SCHEMA
    bundle.pop("woodland", None)
    if sec:
        bundle["woodland"] = {**sec, "fetched": time.strftime("%Y-%m-%d")}
    return bundle


def bake_heights(site_id: str, out=None, add=None) -> dict:
    """Only the measured building heights; every other section is kept. ``out``: write
    somewhere else, leaving the site's own bundle as it is."""
    from pathlib import Path
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    if region_of(site, site_id).code == "US-NY":
        raise SystemExit(f"{site_id}: no building heights in New York (3DEP is bare ground only)")
    path = sites / f"{site_id}.bundle.json.gz"
    before = path.read_bytes()
    bundle = (add or add_heights)(json.loads(gzip.decompress(before)))
    after = _write(Path(out) if out else path, bundle)
    sec = bundle.get("building_heights")
    return {"site": site_id, "bundle_before": len(before), "bundle_after": len(after), "measured": len(sec["rows"]) if sec else 0}


def region_of(site: dict, site_id: str | None):
    """A curated site's own region (Scotland when the record has none); an
    area that is not a curated site takes its region from its bbox."""
    from . import regions
    props = site["properties"]
    if props.get("region") or site_id:
        return regions.for_site(props)
    return regions.for_bbox(props["model_bbox"])


def add_sections(bundle: dict, site: dict, site_id: str | None) -> dict:
    """The screen sections (@3–@6): props, subsurface, context, water and
    pollution, and for a curated site the detail ring (@10). `site` needs only properties.model_bbox (an area that is not a
    curated site passes site_id None). A US site takes its own path (@7)."""
    if region_of(site, site_id).code == "US-NY":
        return add_us_sections(bundle, site, site_id)
    bb = bundle["bbox"]
    bundle["props"] = props_section(site_id, site, bb, bundle["osm"]["elements"])
    bundle["subsurface"] = subsurface_section(site, bb)
    bundle["water"] = water_section(site)
    bundle["pollution"] = pollution_section(site)
    if site_id:
        add_heights(bundle)
        add_woodland(bundle)
    return add_ring(bundle, site, site_id) if site_id else add_context(bundle, site)


# ---------------------------------------------------------------- @7: New York

# Coded in Stage 3 and verified by JC (3 Dec 2026), but not baked: tax parcels
# are fetched by the parcel numbers an application names, and no site record
# names any yet.
UNVERIFIED_US = ("ny_parcels",)


def add_us_sections(bundle: dict, site: dict, site_id: str | None) -> dict:
    """The screen sections for a New York site (US-NY brief, Stage 4). Same
    props and context as Scotland; US sources for the rest, each under its
    own key so nothing is read as a Scottish layer:

      * subsurface: SGMC bedrock on the walls (1:250,000), in the walls' unit
        keys (LEX_D, RCS_D, layer); no boreholes or pits;
      * water.hydrography: 3DHP / NHDPlus HR / WBD;
      * pollution: tri (REPORTED), nei (INVENTORY), eia860 (REPORTED), apart;
      * landcover: NLCD land cover and tree canopy (MODELLED);
      * imagery.naip: the NAIP drape as a JPEG (screen only);
      * indigenous: the public view of the site's Indigenous record (indigenous.public_view);
      * regulatory: DEC remediation sites (with DEC's remediation site
        boundaries) and DEC wells, orphaned wells and mines (REGULATORY),
        apart from the pollution section;
      * environment: DEC's Environmental Quality Layers inside the model
        area (REGULATORY).

    FEMA flood zones are absent (unreachable from here; DATA_LICENCES.md), and
    tax parcels are not baked (UNVERIFIED_US).
    """
    import base64 as b64
    from . import indigenous
    from .providers import eia860, naip, nei, nlcd, tri, usgs_hydro
    bb, props = bundle["bbox"], site["properties"]
    # A public US site (not dev_only) needs the release gate clear for it
    from .release_gate import assert_public_ok
    assert_public_ok(props)
    # Water relations arrive without members (web.ql's "out tags"): give
    # them their clipped outline (osm_relations.py), before anything reads them
    from .osm_relations import fill_water_relations
    bundle["osm"]["elements"], filled = fill_water_relations(bundle["osm"]["elements"], bb,
                                                             lambda q: overpass_query(q, timeout=240))
    if filled:
        bundle["osm"]["water_relations_filled"] = filled
    # Tier A refused; Tier B drops cultural features (indigenous.for_bake)
    elements, n, public = indigenous.for_bake(props, site_id, bundle["osm"]["elements"])
    if n:
        bundle["osm"]["elements"], bundle["osm"]["dropped_cultural"] = elements, n
    bundle["schema"] = SCHEMA
    bundle["region"] = "US-NY"
    bundle["dev_only"] = bool(props.get("dev_only"))
    bundle["props"] = props_section(site_id, site, bb, bundle["osm"]["elements"])
    bundle["subsurface"] = us_subsurface_section(bb)
    bundle["water"] = {"hydrography": usgs_hydro.fetch(bb)}
    bundle["pollution"] = {"tri": tri.fetch(bb), "nei": nei.fetch(props), "eia860": eia860.fetch(bb)}
    bundle["landcover"] = nlcd.fetch(bb)
    img = naip.bake(bb)
    with open(img.pop("path"), "rb") as f:
        bundle["imagery"] = {"naip": {**img, "data": b64.b64encode(f.read()).decode()}}
    bundle["indigenous"] = public
    bundle["regulatory"] = regulatory_section(bb)
    bundle["environment"] = environment_section(bb)
    bundle["not_baked"] = {"flood": "FEMA NFHL unreachable from this network (held)",
                           "not_yet_wired": list(UNVERIFIED_US)}
    return add_ring(bundle, site, site_id) if site_id else add_context(bundle, site)


# ---------------------------------------------------------------- @10: the detail ring

def add_context(bundle: dict, site: dict) -> dict:
    from .context import context_section
    bundle["context"] = context_section(site, bundle)
    return bundle


def add_ring(bundle: dict, site: dict, site_id: str | None, pad_m: float | None = None) -> dict:
    """The detail ring (detail.py) and the context apron, which moves out with
    it. The ring's budget leaves room for the apron, whose real size is known
    only once there is a ring: a ring that leaves too little is fitted again."""
    from .detail import budget, detail_section, gz_size
    bundle["schema"] = SCHEMA
    rest = {k: v for k, v in bundle.items() if k not in ("detail", "context")}
    held, spare = model_outlines(bundle), CONTEXT_ROOM_BYTES
    for _ in range(3):
        sec = detail_section(site, rest, gz_size(rest) + spare, site_id, pad_m, log=lambda m: print(f"{site_id}{m}", file=sys.stderr, flush=True))
        bundle.pop("detail", None)
        if sec:
            bundle["detail"] = sec
        add_context(bundle, site)
        if held:
            bundle["context"]["osm"]["outlines"] = held
        need = gz_size(bundle["context"])
        if not sec or sec["bytes_gzipped"] <= budget(gz_size(rest) + need):
            return bundle
        spare = need
    raise RuntimeError(f"{site_id}: no detail ring leaves room for the terrain round it")


def model_outlines(bundle: dict) -> list:
    """The print completes water cut by the model's box from the context's
    outlines (overpass.js ``whole``). The wider context has other, longer ones,
    so those the print was made with are kept beside it."""
    old = (bundle.get("context") or {}).get("osm") or {}
    if "outlines" in old:
        return old["outlines"]
    cut = lambda e: any(p is None for g in [e.get("geometry")] + [m.get("geometry") for m in e.get("members") or []] for p in g or [])
    ids = {(e["type"], e["id"]) for e in bundle.get("osm", {}).get("elements", [])
           if ((e.get("tags") or {}).get("natural") == "water" or (e.get("tags") or {}).get("water")) and cut(e)}
    return [e for e in old.get("elements", []) if (e["type"], e["id"]) in ids]


def bake_detail(site_id: str, pad_m: float | None = None) -> dict:
    """Add or refresh only the detail ring, and the context section that moves
    out with it. Every other section is kept exactly as it is (so the print
    model cannot change)."""
    from .detail import gz_size
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    out = sites / f"{site_id}.bundle.json.gz"
    before = out.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != site["properties"]["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    old_context = gz_size(bundle["context"])
    add_ring(bundle, site, site_id, pad_m)
    data = _write(out, bundle)
    d, e = bundle.get("detail"), bundle["context"]["elevation"]
    row = {"site": site_id, "bytes_before": len(before), "bytes_after": len(data), "context_before": old_context,
           "context_after": gz_size(bundle["context"]), "offset_m": e["offset_m"], "offset_ring_m": e.get("offset_ring_m")}
    if d:
        grids = [d[k] for k in ("elevation", "elevation_far") if k in d]
        o = d["osm"]
        row.update({"asked_m": d["pad_requested_m"], "pad_m": d["pad_m"], "thinning": d["thinning"], "detail_bytes": d["bytes_gzipped"],
                    "grids": [f'{g["w"]}x{g["h"]} @ {g["res_m"]:.0f} m' for g in grids], "gap_fraction": grids[0]["gap_fraction"],
                    "gap_fill_source": grids[0]["gap_fill_source"], "osm": [o["fetched_features"], o["dropped_inside"], o["kept"]],
                    "dropped_cultural": o["dropped_cultural"], "water_filled": o["water_relations_filled"]})
    return row


def site_layer_providers(region: str) -> dict:
    """section name -> provider module, for a region."""
    from .providers import community_ny, community_uk, connectivity, grid_ny, grid_uk, heritage, heritage_ny, historic_maps, nature, nature_ny, viirs
    if region == "US-NY":
        return {"nature": nature_ny, "heritage": heritage_ny, "community": community_ny, "grid": grid_ny, "connectivity": connectivity, "night_lights": viirs, "historic_maps": historic_maps}
    return {"nature": nature, "heritage": heritage, "community": community_uk, "grid": grid_uk, "connectivity": connectivity, "night_lights": viirs}


def add_site_layers(bundle: dict, site: dict, names=None) -> dict:
    """Fetch the site layers into the bundle (all of them, or those named).
    The US providers refuse a Tier A site and one the release gate holds."""
    mods = site_layer_providers(site["properties"].get("region") or "GB-SCT")
    unknown = set(names or ()) - set(mods)
    if unknown:
        raise SystemExit(f"no such site layer here: {', '.join(sorted(unknown))}")
    for name in names or mods:
        bundle[name] = mods[name].fetch(site)
    bundle["schema"] = SCHEMA
    if {"community", "connectivity", "night_lights"} & set(names or mods):
        from .providers import ring_layers
        ring_layers.add(bundle, site)
    return bundle


def bake_layers_ring(site_id: str) -> dict:
    """Add or refresh only what the site layers draw across the detail ring
    (providers/ring_layers.py). Every other section is kept exactly as it is."""
    from .providers import ring_layers
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    out = sites / f"{site_id}.bundle.json.gz"
    before = out.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != site["properties"]["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    ring_layers.add(bundle, site)
    data = _write(out, bundle)
    g, com = bundle["night_lights"]["drapes"]["lights"]["grid"], bundle.get("community") or {}
    classes = lambda sec, k: len((((bundle.get(sec) or {}).get("drapes") or {}).get(k) or {}).get("ring", {}).get("classes", []))      # noqa: E731
    return {"site": site_id, "bytes_before": len(before), "bytes_after": len(data), "night_cells": [g["w"], g["h"]], "night_years": g["years"],
            "simd_classes": classes("community", "simd"), "gigabit_classes": classes("connectivity", "gigabit"), "councils": len(com.get("ring_areas", []))}


def bake_layers(site_id: str, names=None) -> dict:
    """Add or refresh only the site layers. Every other section is kept
    exactly as it is (so the print model cannot change)."""
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    out = sites / f"{site_id}.bundle.json.gz"
    before = out.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != site["properties"]["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    add_site_layers(bundle, site, names)
    data = _write(out, bundle)
    done = names or site_layer_providers(site["properties"].get("region") or "GB-SCT")
    return {"site": site_id, "bytes_before": len(before), "bytes_after": len(data),
            "layers": {n: {t: (v and [v["name"], v["m"], v["bearing"]]) for t, v in bundle[n]["nearest"].items()} for n in done}}


def regulatory_section(bb: dict) -> dict:
    """New York State regulatory records round a model (REGULATORY; screen
    only): DEC remediation sites and DEC Division of Mineral Resources wells
    and mines."""
    from .providers import dec_minerals, dec_remediation
    return {"remediation": dec_remediation.fetch(bb), "minerals": dec_minerals.fetch(bb)}


def environment_section(bb: dict) -> dict:
    """DEC's "Environmental Quality Layers" inside the model area (REGULATORY; screen only)."""
    from .providers import dec_environment
    return dec_environment.fetch(bb)


def bake_environment(site_id: str) -> dict:
    """Add or refresh only a New York bundle's environment section. Every
    other section is kept exactly as it is (so the print model cannot change)."""
    from .release_gate import assert_public_ok
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    if site["properties"].get("region") != "US-NY":
        raise SystemExit(f"{site_id}: not a New York site")
    assert_public_ok(site["properties"])
    out = sites / f"{site_id}.bundle.json.gz"
    before = out.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != site["properties"]["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    bundle["environment"] = e = environment_section(bundle["bbox"])
    data = _write(out, bundle)
    return {"site": site_id, "bytes_before": len(before), "bytes_after": len(data),
            "environment": e["counts"], "left_out": e["left_out"]}


def bake_regulatory(site_id: str) -> dict:
    """Add or refresh only a New York bundle's regulatory section. Every
    other section is kept exactly as it is (so the print model cannot change)."""
    from .release_gate import assert_public_ok
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    if site["properties"].get("region") != "US-NY":
        raise SystemExit(f"{site_id}: not a New York site")
    assert_public_ok(site["properties"])
    out = sites / f"{site_id}.bundle.json.gz"
    before = out.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != site["properties"]["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    bundle["regulatory"] = r = regulatory_section(bundle["bbox"])
    bundle["not_baked"] = {**bundle.get("not_baked", {}), "not_yet_wired": list(UNVERIFIED_US)}
    data = _write(out, bundle)
    return {"site": site_id, "bytes_before": len(before), "bytes_after": len(data),
            "remediation": r["remediation"]["counts"], "minerals": r["minerals"]["counts"]}


def us_subsurface_section(bb: dict) -> dict:
    """SGMC bedrock along the walls, in the unit keys the walls already read."""
    from .providers import geology_us
    g = geology_us.fetch(bb)
    units = [{"LEX": u["unit_link"], "LEX_D": u.get("unit_name") or u.get("map_sym"), "RCS_D": u.get("rocktype1"),
              "TYPE_D": "bedrock", "MAX_PERIOD": u.get("unit_age"), "MAP_SYM": u.get("map_sym"),
              "MAP_SRC": u.get("map_ref"), "layer": "bedrock"} for u in g["walls"]["units"]]
    sides = {}
    for s, d in g["walls"]["sides"].items():
        n = len(d["m"])
        sides[s] = {"m": d["m"], "bedrock": d["bedrock"], "superficial": [-1] * n, "artificial": [-1] * n,
                    "mass_movement": [-1] * n, "shallow_coal": [0] * n}
    return {"fetched": g["fetched"], "walls": {"step_m": g["walls"]["step_m"], "units": units, "sides": sides},
            "boreholes": [], "pits": [], "nominal_thickness_m": None, "layers": g["layers"],
            "not_included": g["not_included"], "scale": g["scale"], "caption": g["caption"],
            "sources": g["sources"], "nonCommercial": False, "attribution": g["attribution"], "labels": g["labels"]}


def bake_context(site_id: str) -> dict:
    """Add or refresh only the @4 context section. Every other section of the
    bundle is kept exactly as it is (so the print model cannot change)."""
    from .context import context_section
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    out = sites / f"{site_id}.bundle.json.gz"
    before = out.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != site["properties"]["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    bundle.pop("context", None)
    base = len(gzip.compress(json.dumps(bundle, separators=(",", ":")).encode(), 9))
    bundle["schema"] = SCHEMA
    bundle["context"] = c = context_section(site, bundle)
    data = _write(out, bundle)
    _index(sites, site_id, out, bundle)
    e = c["elevation"]
    kinds = {}
    for el in c["osm"]["elements"]:
        t = el["tags"]
        k = next((x for x in ("building", "highway", "power", "railway", "waterway", "landuse", "natural", "man_made", "place") if x in t), "other")
        kinds[k] = kinds.get(k, 0) + 1
    return {"site": site_id, "bytes_before": len(before), "bytes_after": len(data), "added_bytes": len(data) - base,
            "offset_m": e["offset_m"], "offset_spread_m": e["offset_spread_m"], "offset_against": e["offset_against"],
            "grid": f'{e["w"]}x{e["h"]} @ {e["dx_m"]:.2f}x{e["dy_m"]:.2f} m', "elements": len(c["osm"]["elements"]),
            "dropped_inside": c["osm"]["dropped_inside"], "kinds": kinds}


def water_section(site: dict) -> dict:
    """The @5 water section: supply catchments and SEPA surface-water extents."""
    from .providers import surface_water, water_supply
    return {"supply_catchments": water_supply.fetch(site), "surface_water": surface_water.fetch(site)}


def bake_water(site_id: str) -> dict:
    """Add or refresh only the @5 water section. Every other section of the
    bundle is kept exactly as it is (so the print model cannot change)."""
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    out = sites / f"{site_id}.bundle.json.gz"
    before = out.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != site["properties"]["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    bundle.pop("water", None)
    base = len(gzip.compress(json.dumps(bundle, separators=(",", ":")).encode(), 9))
    bundle["schema"] = SCHEMA
    bundle["water"] = w = water_section(site)
    data = _write(out, bundle)
    sc, sw = w["supply_catchments"], w["surface_water"]
    return {"site": site_id, "bytes_before": len(before), "bytes_after": len(data), "added_bytes": len(data) - base,
            "catchments": [c["plant"] for c in sc["catchments"]], "catchment_share": sc["share_of_bbox"],
            "surface_water_share": sw["share_of_bbox"],
            "methods": {k: v["method"] for k, v in sw["layers"].items()},
            "sewer_catchments": sc["extras"].get("sewer_catchments", {}).get("count"),
            "septic_tanks": sc["extras"].get("septic_tanks", {}).get("count")}


_spri_years = None


def pollution_section(site: dict) -> dict:
    """The @6 pollution section: SPRI sites (REPORTED) and NAEI grids (MODELLED), kept apart."""
    global _spri_years
    from .providers import naei, spri
    if _spri_years is None:
        _spri_years = spri.load_years()      # five workbooks, parsed once per run
    return {"spri": spri.fetch(site, years=_spri_years), "naei": naei.fetch(site)}


def bake_pollution(site_id: str) -> dict:
    """Add or refresh only the @6 pollution section. Every other section of
    the bundle is kept exactly as it is (so the print model cannot change)."""
    from .providers import spri
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    out = sites / f"{site_id}.bundle.json.gz"
    before = out.read_bytes()
    bundle = json.loads(gzip.decompress(before))
    if bundle.get("bbox") != site["properties"]["model_bbox"]:
        raise SystemExit(f"{site_id}: the bundle's area differs from the site's; rebake in full")
    bundle.pop("pollution", None)
    base = len(gzip.compress(json.dumps(bundle, separators=(",", ":")).encode(), 9))
    bundle["schema"] = SCHEMA
    bundle["pollution"] = p = pollution_section(site)
    data = _write(out, bundle)
    sp, na = p["spri"], p["naei"]
    return {"site": site_id, "bytes_before": len(before), "bytes_after": len(data), "added_bytes": len(data) - base,
            "spri": sp["counts"], "joins": sp["join"]["counts"],
            "top_air": spri.top_pollutants(sp, "Air"), "top_water": spri.top_pollutants(sp, "Water"),
            "data_centre_permits": [d["holder"] for d in sp["data_centre_permits"]],
            "naei": {c: {"cells": v["stats_model_cells"], "grid": [v["grid"]["w"], v["grid"]["h"]]}
                     for c, v in na["pollutants"].items()}}


def bake_context_power(site_id: str) -> dict:
    """Add or refresh only context.power, from the cached context response
    (fetched again only if the cache is gone). Everything else is kept."""
    from .context import context_power, fetch_osm, grid_spec, padded_bbox, projection
    sites = data_dir() / "sites"
    out = sites / f"{site_id}.bundle.json.gz"
    bundle = json.loads(gzip.decompress(out.read_bytes()))
    c = bundle.get("context")
    if not c:
        raise SystemExit(f"{site_id}: no context section; run --context first")
    bb = bundle["bbox"]
    _, W, H = projection(bb)
    osm = fetch_osm(padded_bbox(bb, grid_spec(W, H, c["pad_m"])))
    c["power"] = context_power(osm, bb)
    _write(out, bundle)
    return {"site": site_id, **c["power"]["summary"]}


def _index(sites, site_id, out, bundle):
    idx_path = sites / "index.json"
    idx = json.loads(idx_path.read_text())
    for s in idx["sites"]:
        if s["id"] == site_id:
            s["bundle"] = out.name
            s["bundle_fetched"] = bundle["fetched"]
    idx_path.write_text(json.dumps(idx, indent=2, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- @3 sections

def app_projection(bb: dict):
    """The web app's local frame (web/js/geo.js makeProjection)."""
    mlon = M_PER_DEG_LAT * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    to_xy = lambda lon, lat: ((lon - bb["min_lon"]) * mlon, (lat - bb["min_lat"]) * M_PER_DEG_LAT)
    return to_xy, (bb["max_lon"] - bb["min_lon"]) * mlon, (bb["max_lat"] - bb["min_lat"]) * M_PER_DEG_LAT


def encode_trees(x, y, h, crown_r, archetype, source, width_m: float, height_m: float) -> dict:
    """Pack trees (app-frame metres) into TREE_RECORD structs, base64. Decimetres
    when the site fits in a uint16 (6.55 km), else a 0.5 m grid."""
    unit = 0.1 if max(width_m, height_m) <= 65535 * 0.1 else 0.5
    if max(width_m, height_m) > 65535 * unit:
        raise ValueError("site too large for uint16 tree positions")
    order = sorted(range(len(x)), key=lambda i: (round(y[i] / unit), round(x[i] / unit)))
    buf = bytearray()
    for i in order:
        buf += struct.pack(TREE_RECORD, min(65535, max(0, round(x[i] / unit))), min(65535, max(0, round(y[i] / unit))),
                           min(65535, max(0, round(h[i] * 10))), int(archetype[i]), int(source[i]),
                           min(255, max(0, round(crown_r[i] * 10))))
    return {"record": TREE_RECORD, "fields": TREE_FIELDS, "xy_unit_m": unit, "h_unit_m": 0.1,
            "crown_r_unit_m": 0.1, "count": len(x), "data": base64.b64encode(bytes(buf)).decode()}


def decode_trees(t: dict) -> dict:
    raw = base64.b64decode(t["data"])
    rec = list(struct.iter_unpack(t["record"], raw))
    u = t["xy_unit_m"]
    return {"x": [r[0] * u for r in rec], "y": [r[1] * u for r in rec], "h": [r[2] * t["h_unit_m"] for r in rec],
            "archetype": [r[3] for r in rec], "source": [r[4] for r in rec],
            "crown_r": [r[5] * t["crown_r_unit_m"] for r in rec]}


def props_section(site_id: str | None, site: dict, bb: dict, elements: list) -> dict:
    """Trees, turbines and power-line supports in the app frame. With no
    site_id (an area that is not a curated site) the trees are found from the
    bbox and the elements given."""
    from pyproj import Transformer
    from . import structures, trees

    to_xy, W, H = app_projection(bb)
    r1 = lambda v: round(v, 1)
    t = trees.typed_for_site(site_id) if site_id else trees.typed_for_area(bb, elements)
    lon, lat = Transformer.from_crs(t.get("crs", "EPSG:27700"), "EPSG:4326", always_xy=True).transform(t["x"], t["y"])
    xs, ys, keep = [], [], []
    for i, (a, b) in enumerate(zip(lon, lat)):
        px, py = to_xy(a, b)
        if 0 <= px <= W and 0 <= py <= H:
            xs.append(px); ys.append(py); keep.append(i)
    tr = encode_trees(xs, ys, [float(t["h"][i]) for i in keep], [float(t["crown_r"][i]) for i in keep],
                      [int(t["archetype"][i]) for i in keep], [int(t["source"][i]) for i in keep], W, H)
    chm = {k: t["chm"].get(k) for k in ("dtm_programmes", "dsm_programmes", "dsm_years", "pct_lidar",
                                         "pct_fallback", "pct_no_data", "fallback_dates", "canopy_over_5m_ha")}
    tr.update({"origin": {"lon": bb["min_lon"], "lat": bb["min_lat"], "frame": "web/js/geo.js makeProjection"},
               "archetypes": trees.ARCHETYPES, "sources": trees.SOURCES,
               "thin_cell_m": t["summary"]["thin_cell_m"], "detected": t["summary"]["detected"],
               "capped": t["summary"]["capped"], "chm": chm, "height_m": t["height_m"],
               "typing": {k: t["typing"][k] for k in ("by_archetype", "by_source", "woodland_fetched", "sources",
                                                      "dropped_felled")}})
    s = structures.extract(elements, to_xy, site["properties"].get("turbines"))
    turbines = [{"x": r1(to_xy(o["lon"], o["lat"])[0]), "y": r1(to_xy(o["lon"], o["lat"])[1]),
                 "hub_height": o["hub_height"], "rotor_diameter": o["rotor_diameter"], "source": o["source"],
                 "facing": o["facing"], "facing_source": o["facing_source"], "osm": o["osm"]} for o in s["turbines"]]
    supports = [{"x": r1(to_xy(o["lon"], o["lat"])[0]), "y": r1(to_xy(o["lon"], o["lat"])[1]),
                 "kind": o["kind"], "voltage_kv": o["voltage_kv"], "height": o["height"],
                 "height_source": o["height_source"], "bearing": o["bearing"], "osm": o["osm"]} for o in s["supports"]]
    lines = [{"kind": o["kind"], "voltage_kv": o["voltage_kv"], "osm": o["osm"],
              "xy": [[r1(v) for v in to_xy(*c)] for c in o["coords"]]} for o in s["lines"]]
    return {"frame": "metres east and north of the bbox SW corner (web/js/geo.js makeProjection)",
            "trees": tr, "turbines": turbines, "supports": supports, "lines": lines,
            "structures_summary": s["summary"], "structures_rules": s["rules"],
        }


def subsurface_section(site: dict, bb: dict) -> dict:
    """The subsurface provider's output, made compact for the browser: no
    per-point lon/lat (recomputable from the bbox and step), boreholes and
    pits in the app frame."""
    from .providers import subsurface
    sub = subsurface.fetch(site)
    to_xy, _, _ = app_projection(bb)
    r1 = lambda v: round(v, 1)
    sides = {s: {k: v for k, v in d.items() if k != "lonlat"} for s, d in sub["walls"]["sides"].items()}
    scan_base = "https://api.bgs.ac.uk/sobi-scans/v1/borehole/scans/items/"
    bores = []
    for b in sub["boreholes"]:
        if b["lon"] is None:
            continue
        x, y = to_xy(b["lon"], b["lat"])
        scan = b.get("scan_url") or ""
        bores.append({"ref": b["ref"], "name": b["name"], "length_m": b["length_m"], "year": b["year"],
                      "x": r1(x), "y": r1(y), "inside": b["inside"],
                      "scan": scan.removeprefix(scan_base) if scan.startswith(scan_base) else (scan or None),
                      "ags": b.get("ags_url")})
    pits = []
    for p in sub["pits"]:
        x, y = to_xy(p["lon"], p["lat"])
        pits.append({**{k: p[k] for k in ("ref", "name", "status", "class", "plans", "coal_by_stripped_name")},
                     "coal_by_name": bool(p.get("coal_by_name")),
                     "x": r1(x), "y": r1(y)})
    return {"fetched": sub["fetched"], "walls": {"step_m": sub["walls"]["step_m"], "units": sub["walls"]["units"],
                                                 "sides": sides},
            "boreholes": bores, "borehole_scan_base": scan_base, "pits": pits,
            "nominal_thickness_m": sub["nominal_thickness_m"], "sources": sub["sources"],
            "nonCommercial": True, "attribution": sub["attribution"], "labels": sub["labels"]}


def lidar_grid(bb: dict) -> dict | None:
    """The site's LiDAR terrain as a compact grid for the browser: decimetres
    as int16, delta-coded along each row (it gzips to a fraction of raw).
    Row 0 is the north edge; the grid spans the bbox exactly. None if LiDAR
    is unavailable for this area."""
    box = BBox(bb["min_lat"], bb["max_lat"], bb["min_lon"], bb["max_lon"])
    try:
        r = elev_provider.fetch(box, DEFAULT_CACHE, prefer="survey")     # Scottish LiDAR, or 3DEP S1M in the US
    except Exception as e:     # noqa: BLE001 - any failure means "use Terrarium"
        print(f"  LiDAR unavailable ({e}); bundling Terrarium tiles", file=sys.stderr)
        return None
    z = r.data["elev"].astype(np.float64)
    k = max(1, round(LIDAR_RES_M / r.metadata.get("resolution_m", 2.0)))
    h, w = (z.shape[0] // k) * k, (z.shape[1] // k) * k
    z = z[:h, :w].reshape(h // k, k, w // k, k).mean(axis=(1, 3))
    dm = np.round(z * 10).astype(np.int32)
    delta = np.diff(dm, axis=1, prepend=0).astype(np.int16)
    attribution = lookup_source(r.source)["attribution"]
    gap, gap_src = r.metadata.get("gap_fraction") or 0, r.metadata.get("gap_fill_source")
    attribution += elev_provider.gap_text(r.metadata)
    return {"format": "int16-dm-rowdelta", "w": int(dm.shape[1]), "h": int(dm.shape[0]),
            "res_m": LIDAR_RES_M, "data": base64.b64encode(delta.tobytes()).decode(),
            "source": r.source, "programmes": r.metadata.get("programmes"),
            "gap_fraction": gap, "gap_fill_source": gap_src, "attribution": attribution,
            **({"gap_interpolated": r.metadata["gap_interpolated"]} if r.metadata.get("gap_interpolated") else {})}


if __name__ == "__main__":
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__)
        raise SystemExit(0)
    ring_pad = next((float(a.partition("=")[2]) for a in args if a.startswith("--detail-pad=")), None)
    reuse, context_only, power_only = "--reuse" in args, "--context" in args, "--context-power" in args
    for sid in [a for a in args if not a.startswith("--")] or ["auchtertool-cato"]:
        layers = next((a for a in args if a.split("=")[0] == "--layers"), None)
        if "--layers-ring" in args:
            print(json.dumps(bake_layers_ring(sid)), flush=True)
        elif layers:
            print(json.dumps(bake_layers(sid, [n for n in layers.partition("=")[2].split(",") if n] or None)), flush=True)
        elif "--detail" in args or ring_pad is not None:
            print(json.dumps(bake_detail(sid, ring_pad)), flush=True)
        elif "--heights" in args:
            print(json.dumps(bake_heights(sid)), flush=True)
        elif "--woodland" in args:
            print(json.dumps(bake_heights(sid, add=add_woodland)), flush=True)
        elif "--water" in args:
            print(json.dumps(bake_water(sid)), flush=True)
        elif "--environment" in args:
            print(json.dumps(bake_environment(sid)), flush=True)
        elif "--regulatory" in args:
            print(json.dumps(bake_regulatory(sid)), flush=True)
        elif "--pollution" in args:
            print(json.dumps(bake_pollution(sid)), flush=True)
        elif power_only:
            print(json.dumps(bake_context_power(sid)), flush=True)
        else:
            print(json.dumps(bake_context(sid)) if context_only else bake(sid, reuse=reuse), flush=True)
