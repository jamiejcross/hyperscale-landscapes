"""Buildings provider: OSM Overpass (default) or Overture Maps (opt-in).

OSM is the default so that every output carries a single, simple ODbL
attribution.  Overture can be requested with ``prefer="overture"``.

Returns list of dicts: {"coords": [(lon, lat), ...], "height": float}
"""

import json
import logging
from pathlib import Path

from . import BBox, ProviderResult, DEFAULT_CACHE, overpass_query, require_online

log = logging.getLogger(__name__)

# Latest Overture Maps release (update when new releases land)
OVERTURE_RELEASE = "2026-05-20.0"
OVERTURE_S3_PATH = (
    f"s3://overturemaps-us-west-2/release/{OVERTURE_RELEASE}"
    f"/theme=buildings/type=building/*"
)

DEFAULT_FLOOR_HEIGHT = 3.0  # Overture: metres per floor when height is null
DEFAULT_BUILDING_HEIGHT = 6.0  # Overture: when both height and num_floors are null


# ---------------------------------------------------------------------------
# Overture Maps via DuckDB
# ---------------------------------------------------------------------------

def _fetch_overture(bbox: BBox, cache_dir: Path) -> list[dict]:
    """Query Overture Maps buildings via DuckDB from S3 Parquet."""
    import duckdb

    cache_file = cache_dir / (
        f"overture_buildings_{bbox.min_lat:.4f}_{bbox.max_lat:.4f}"
        f"_{bbox.min_lon:.4f}_{bbox.max_lon:.4f}.json"
    )

    if cache_file.exists():
        log.info("Using cached Overture buildings")
        with open(cache_file) as f:
            return json.load(f)

    require_online("Overture buildings")
    log.info("Querying Overture Maps buildings (release %s)...", OVERTURE_RELEASE)

    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;")
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute("SET s3_region='us-west-2';")

    # Use bbox columns for efficient Parquet row-group pruning,
    # then extract coords from WKB geometry via spatial extension.
    query = f"""
        SELECT
            height,
            num_floors,
            ST_AsText(geometry) AS wkt
        FROM read_parquet('{OVERTURE_S3_PATH}', filename=true, hive_partitioning=1)
        WHERE bbox.xmin > {bbox.min_lon}
          AND bbox.xmax < {bbox.max_lon}
          AND bbox.ymin > {bbox.min_lat}
          AND bbox.ymax < {bbox.max_lat}
    """

    log.info("Running DuckDB query (this can take a few minutes on first run)...")
    result = con.execute(query).fetchall()
    con.close()
    log.info("Overture returned %d buildings", len(result))

    buildings = []
    for height, num_floors, wkt in result:
        coords = _parse_polygon_wkt(wkt)
        if not coords:
            continue

        if height is not None and height > 0:
            h = float(height)
        elif num_floors is not None and num_floors > 0:
            h = float(num_floors) * DEFAULT_FLOOR_HEIGHT
        else:
            h = DEFAULT_BUILDING_HEIGHT

        buildings.append({"coords": coords, "height": h})

    # Cache
    with open(cache_file, "w") as f:
        json.dump(buildings, f)

    return buildings


def _parse_polygon_wkt(wkt: str) -> list[tuple[float, float]] | None:
    """Extract exterior ring coords from a POLYGON WKT string.

    Returns list of (lon, lat) tuples, or None if not a polygon.
    """
    if not wkt or not wkt.startswith("POLYGON"):
        return None

    # Extract the first ring (exterior) from POLYGON((x y, x y, ...))
    try:
        # Strip "POLYGON ((" and find the first "))"
        inner = wkt.split("(", 2)[2]
        ring_str = inner.split(")")[0]
        coords = []
        for pair in ring_str.split(","):
            parts = pair.strip().split()
            coords.append((float(parts[0]), float(parts[1])))
        return coords
    except (IndexError, ValueError):
        return None


# ---------------------------------------------------------------------------
# OSM Overpass fallback
# ---------------------------------------------------------------------------



def _fetch_osm(bbox: BBox, cache_dir: Path) -> dict:
    """Building footprints from OSM Overpass, with each building's id and the
    tags its height can come from, and the power lines, supports and turbines
    that a LiDAR height must be kept clear of:
    {"buildings": [...], "structures": [Overpass elements]}."""

    cache_file = cache_dir / (
        f"osm_buildings_v4_{bbox.min_lat:.4f}_{bbox.max_lat:.4f}"
        f"_{bbox.min_lon:.4f}_{bbox.max_lon:.4f}.json"
    )

    if cache_file.exists():
        log.info("Using cached OSM buildings")
        with open(cache_file) as f:
            return json.load(f)

    log.info("Fetching buildings from OSM Overpass...")
    bbox_str = f"{bbox.min_lat},{bbox.min_lon},{bbox.max_lat},{bbox.max_lon}"
    query = f"""
    [out:json][timeout:120];
    (
      way["building"]({bbox_str});
      relation["building"]({bbox_str});
    );
    out body;
    >;
    out skel qt;
    nwr["power"]({bbox_str});
    out tags geom({bbox_str});
    relation["building"]({bbox_str});
    out geom;
    """
    out = parse_osm(overpass_query(query, timeout=180))
    log.info("OSM returned %d buildings", len(out["buildings"]))

    with open(cache_file, "w") as f:
        json.dump(out, f)

    return out


def parse_osm(osm_data: dict) -> dict:
    """The answer to _fetch_osm's query, as it is cached."""
    els = osm_data.get("elements", [])
    nodes = {el["id"]: (el["lon"], el["lat"]) for el in els if el["type"] == "node"}
    structures = [el for el in els if "power" in el.get("tags", {}) and (el["type"] == "node" or "geometry" in el)]
    buildings, seen = [], set()
    for el in els:
        tags = el.get("tags", {})
        if el["type"] != "way" or "building" not in tags or "nodes" not in el or el["id"] in seen:
            continue
        coords = [nodes[nid] for nid in el["nodes"] if nid in nodes]
        if len(coords) < 3:
            continue
        seen.add(el["id"])
        # Building *type* only (used for the receptors layer); never names.
        buildings.append({"osm": f"w{el['id']}", "coords": coords,
                          "tags": {k: tags[k] for k in ("height", "building:levels") if k in tags},
                          "kind": tags.get("building", "yes"),
                          "amenity": tags.get("amenity")})
    # Buildings mapped as relations: one block for each outer ring, less its courtyards.
    from ..osm_relations import building_polygons
    for el in els:
        tags = el.get("tags", {})
        if el["type"] != "relation" or "building" not in tags or not any(m.get("geometry") for m in el.get("members", [])):
            continue
        for i, rings in enumerate(building_polygons(el, seen)):
            buildings.append({"osm": f"r{el['id']}", "coords": rings[0], "holes": rings[1:], **({"part": True} if i else {}),
                              "tags": {k: tags[k] for k in ("height", "building:levels") if k in tags},
                              "kind": tags.get("building", "yes"), "amenity": tags.get("amenity"),
                              "members": [{"type": "way", "role": m.get("role"), "geometry": m["geometry"]} for m in el["members"] if m.get("geometry")]})
    return {"buildings": buildings, "structures": structures}


def _with_heights(bbox: BBox, osm: dict, cache_root: Path, measure: bool) -> tuple[list[dict], dict]:
    """Give each building its height and where it came from (building_heights.choose)."""
    from .. import regions
    from . import building_heights as BH
    got, why = None, None
    if not measure:
        why = "not asked for"
    elif regions.for_bbox(bbox).canopy_lidar != "srsp":
        why = "no LiDAR surface model for this region"
    else:
        els = [{"type": "way", "id": int(b["osm"][1:]), "tags": {"building": b["kind"]},
                "geometry": [{"lon": x, "lat": y} for x, y in b["coords"]]} for b in osm["buildings"] if b["osm"][0] == "w"]
        els += [{"type": "relation", "id": int(b["osm"][1:]), "tags": {"building": b["kind"]}, "members": b["members"]}
                for b in osm["buildings"] if b["osm"][0] == "r" and not b.get("part")]
        bb = dict(min_lat=bbox.min_lat, max_lat=bbox.max_lat, min_lon=bbox.min_lon, max_lon=bbox.max_lon)
        try:
            got = BH.measure(bb, els + osm["structures"], cache_root)
            why = None if got else "no LiDAR surface model here"
        except Exception as e:      # the build goes on, and says that the heights are estimates
            log.warning("Building heights could not be measured (%s)", e)
            why = f"LiDAR could not be read ({type(e).__name__})"
    M, counts, checks, data = (got or {}).get("buildings", {}), {}, {}, []
    for b in osm["buildings"]:
        m = M.get(b["osm"])
        h, src = BH.choose(b["tags"], m)
        rec = {**{k: v for k, v in b.items() if k != "members"}, "height": h, "height_source": src}
        if m:
            rec["lidar"] = {k: v for k, v in m.items() if k != "parts"}
            if "check" in m:
                rec["lidar_check"] = m["check"]
                checks[m["check"]] = checks.get(m["check"], 0) + 1
        if not b.get("part"):
            counts[src] = counts.get(src, 0) + 1
        data.append(rec)
        if src == "lidar" and not b.get("part"):          # a much taller part stands as a block of its own
            data += [{**rec, "coords": [tuple(c) for c in p["ring"]], "holes": [], "height": p["p90"], "part": True} for p in m.get("parts", [])]
    return data, {"sources": counts, "checks": checks, "programmes": (got or {}).get("programmes", {}), "not_measured": why}


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def fetch(bbox: BBox, cache_dir: Path = DEFAULT_CACHE, **kwargs) -> ProviderResult:
    """Fetch building footprints for bbox. Tries Overture Maps first, then OSM.

    Returns ProviderResult where:
      .data = list of {"coords": [(lon, lat), ...], "height": float,
              "height_source": "osm" | "lidar" | "storeys" | "assumed", ...}
      .source = "overture-maps" or "osm-overpass"
    """
    cache = Path(cache_dir) / "buildings"
    cache.mkdir(parents=True, exist_ok=True)

    prefer = kwargs.get("prefer", "osm")
    order = (["overture", "osm"] if prefer == "overture" else ["osm", "overture"])
    fetchers = {"osm": (_fetch_osm, "osm-overpass"),
                "overture": (_fetch_overture, "overture-maps")}
    errors = {}
    buildings = None
    for name in order:
        fn, source = fetchers[name]
        try:
            got = fn(bbox, cache)
            if name == "osm":
                buildings, heights = _with_heights(bbox, got, Path(cache_dir), kwargs.get("heights", "lidar") == "lidar")
            else:
                buildings, heights = got, {"sources": {"overture": len(got)}, "checks": {}, "programmes": {}, "not_measured": "Overture heights used"}
            break
        except Exception as e:  # try the next source
            log.warning("%s buildings failed (%s)", name, e)
            errors[name] = e
    if buildings is None:
        raise RuntimeError(f"All building sources failed: {errors}")

    return ProviderResult(
        data=buildings,
        source=source,
        cached=False,
        metadata={
            "count": len(buildings),
            "height_sources": heights,
            "heights": {
                "min": min((b["height"] for b in buildings), default=0),
                "max": max((b["height"] for b in buildings), default=0),
                "mean": (sum(b["height"] for b in buildings) / len(buildings))
                        if buildings else 0,
            },
        },
    )
