"""The build pipeline: providers -> terrain, buildings, roads, water ->
multi-object 3MF (+ optional single-colour STL) + manifest.

``_build_core`` is ported from ElchoMaps' ``build()`` (PLAN.md D1) with
only mechanical changes: ``args`` became ``opts``, the cache moved out of
the output folder (D8), and the elevation and buildings providers take a
source preference.  Do not restructure the geometry stages without the
parity test (``tests/test_parity.py``) and the geometry tests passing.
"""
from __future__ import annotations

import json
import logging
import math
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import trimesh
from scipy.ndimage import distance_transform_edt, gaussian_filter, zoom
from shapely import contains_xy as shapely_contains_xy
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.validation import make_valid

from . import __version__
from . import provenance, quality
from .export.threemf import Part, export_3mf
from .geometry import checks
from .geometry.mesh import (clean_mesh, make_bilinear_sampler,
                            nudge_duplicate_vertices, safe_decimate,
                            separated_parts, slab_from_poly)
from .geometry.mesh import _rasterise_fast
from .providers import BBox, default_cache_dir
from .providers import buildings as bldg_provider
from .providers import coastline as coast_provider
from .providers import elevation as elev_provider
from .providers import roads as road_provider
from .providers import water as water_provider

log = logging.getLogger("hyperscale.build")

M_PER_DEG_LAT = 111_320.0

# Buildings whose footprint is >50 % inside the river shape grown by this
# buffer are dropped.  Keep it conservative: OSM river polygons are narrower
# than the real river, and a wide filter wipes out riverside buildings.
# Never above ~80 m (../CLAUDE.md); narrower suits canals.
RIVER_FILTER_BUFFER_M = 20.0
RIVER_FILTER_BUFFER_MAX_M = 80.0
SEA_RAISE_MM = 0.3          # the level sea sits this far above the sea floor in print

DEFAULT_COLOURS = {
    "land":      "#8B7355",
    "buildings": "#C8C8C8",
    "roads":     "#3A3A3A",
    "water":     "#4488CC",
}

_TOTAL_STAGES = 21


def _progress(stage: int, label: str):
    log.info("[%3d%%] %s", int(stage / _TOTAL_STAGES * 100), label)


def _tick(msg: str):
    if sys.stderr.isatty():
        print("\r" + msg, end="", file=sys.stderr, flush=True)


ROAD_FLUSH_MM = 0.02             # "flush": far under one printed layer; keeps the two surfaces from coinciding


@dataclass
class BuildOptions:
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float
    name: str = ""
    print_size: float = 150.0
    z_exag: float = 1.0             # true height by default (JC, 22 Dec 2026; was 2)
    river_exag: float = 0.6
    building_exag: float = 1.0      # PLAN.md D2: true height by default
    roads: str = "major-residential"
    base: float = 5.0
    building_heights: str = "lidar" # lidar (measured, where there is a survey) | osm (tags and estimates only)
    building_min: float = 0.0       # raise lower buildings to this height in metres, and say so; 0 = never
    road_raise: float = 0.0         # flush with the land (JC, 23 Dec 2026); one 0.2 mm layer is 4.3 m on the ground at 150 mm
    river_width: float = 45.0
    sea_level: float = 3.0
    no_buildings: bool = False
    max_buildings: int | None = None
    elevation: str = "auto"         # auto | lidar | copernicus | srtm
    buildings_source: str = "osm"   # osm | overture
    stl: bool = False               # also write the single-colour union STL
    bambu_metadata: bool = True
    force: bool = False
    out_dir: str = "output"
    cache_dir: str | None = None
    colours: dict = field(default_factory=lambda: dict(DEFAULT_COLOURS))
    # Phase 2
    preset: str = "power-and-place"  # see data/presets/
    features: bool = True             # power, rail, residues, receptors, land cover
    pegs: bool = True                 # pylons and wind turbines as pegs
    woodland: bool = False            # the tree canopy as one raised layer (LiDAR; Scotland)
    labels: bool = True               # engraved base labels
    viewer: bool = False              # also write the offline 3D viewer (HTML)
    all_layers: bool = False          # viewer: also trees, structures, geology, context, water, pollution
    site: str | None = None           # curated site id (its bundle supplies the viewer's layers)

    @property
    def bbox_id(self) -> str:
        return (f"{self.min_lat:.5f}_{self.max_lat:.5f}_"
                f"{self.min_lon:.5f}_{self.max_lon:.5f}")


def scale_text(terrain: float, buildings: float = 1.0) -> str:
    """What an output says about its vertical scale. The same rule as
    scaleText() in web/js/scene/caption.js; both are tested against
    pipeline/tests/fixtures/scale_text.json."""
    z, b = (math.floor(v * 100 + 0.5) / 100 for v in (terrain, buildings))
    if z == 1:
        return ("True vertical scale (×1, not exaggerated)" if b == 1
                else f"Terrain at true height; buildings ×{b:g}")
    if z < 1:
        return f"Height reduced to ×{z:g}; buildings ×{b:g}"
    return f"Height exaggerated ×{z:g}; " + ("buildings at true height" if b == 1 else f"buildings ×{b:g}")


def woodland_note(info: dict, opts: BuildOptions) -> str:
    """What a file says about its woodland layer, if it has one."""
    w = info.get("woodland")
    if not w:
        return ""
    return w["text"] + ("" if opts.z_exag == 1 and opts.building_exag == 1 else
                        ". Trees are at true height; the terrain is not" if opts.building_exag == 1 else f". Tree heights ×{opts.building_exag:g}")


def quality_records(r: dict, opts: BuildOptions, sources: dict, layers=()) -> dict:
    """Accuracy and age of each layer in this build (quality.py)."""
    from . import regions
    src = (r.get("building_heights") or {}).get("sources", {})
    n = sum(src.values())
    ctx = {"region": regions.for_bbox({"min_lat": opts.min_lat, "max_lat": opts.max_lat, "min_lon": opts.min_lon, "max_lon": opts.max_lon}).code,
           "terrain": sources["elevation"], "programmes": r.get("elevation_programmes"),
           "shares": quality.survey_shares(opts.site), "drawn": {"terrain": round(r["cell_m"], 1)},
           "assumed": {"buildings": round((src.get("storeys", 0) + src.get("assumed", 0)) / n, 3) if n else None}}
    return {k: v for k, v in quality.records(quality.registry(), ctx).items() if k in layers}


def exaggeration_note(opts: BuildOptions) -> str:
    """The disclosure that must accompany every export (models are evidence)."""
    return scale_text(opts.z_exag, opts.building_exag)


def building_heights_note(r: dict, opts: BuildOptions) -> str:
    """How the heights of the buildings in this build were found."""
    from .providers.building_heights import heights_text
    h = r.get("building_heights") or {}
    return heights_text(h.get("sources", {}), list(h.get("programmes", {}).values()), opts.building_min)


def _build_core(opts, out_dir: Path, cache_dir: Path, hook=None):

    bbox = BBox(opts.min_lat, opts.max_lat, opts.min_lon, opts.max_lon)

    sources = {}  # track provenance for manifest

    # ---- 1. Fetch elevation via provider ----
    _progress(1, "Fetching elevation")
    elev_result = elev_provider.fetch(bbox, cache_dir, force=opts.force,
                                      prefer=opts.elevation)
    elev_raw = elev_result.data["elev"]
    extent = elev_result.data["extent"]
    sources["elevation"] = elev_result.source
    programmes = elev_result.metadata.get("programmes")
    log.info("Elevation source: %s, shape: %s", elev_result.source, elev_raw.shape)

    north, south = extent["north"], extent["south"]
    west, east = extent["west"], extent["east"]

    # ---- 1a. Regrid elevation to EXACTLY the requested bbox ----
    # Elevation sources may return a slightly larger extent (Copernicus
    # window padding, SRTM tile-crop margins).  Every other provider
    # fetches on the requested bbox, and the terrain footprint defines the
    # print outline — any mismatch leaves sea/roads stopping short of the
    # print edge.  Resample onto the requested bbox so all layers agree.
    if (abs(north - opts.max_lat) > 1e-9 or abs(south - opts.min_lat) > 1e-9 or
            abs(west - opts.min_lon) > 1e-9 or abs(east - opts.max_lon) > 1e-9):
        from scipy.ndimage import map_coordinates
        n_r, n_c = elev_raw.shape
        out_r = max(2, int(round((opts.max_lat - opts.min_lat) /
                                 max(north - south, 1e-12) * (n_r - 1))) + 1)
        out_c = max(2, int(round((opts.max_lon - opts.min_lon) /
                                 max(east - west, 1e-12) * (n_c - 1))) + 1)
        lats = np.linspace(opts.max_lat, opts.min_lat, out_r)
        lons = np.linspace(opts.min_lon, opts.max_lon, out_c)
        rr = (north - lats) / max(north - south, 1e-12) * (n_r - 1)
        cc = (lons - west) / max(east - west, 1e-12) * (n_c - 1)
        RR, CC = np.meshgrid(rr, cc, indexing="ij")
        elev_raw = map_coordinates(elev_raw.astype(np.float64), [RR, CC],
                                   order=1, mode="nearest").astype(np.float32)
        log.info("Regridded elevation from extent %.5f..%.5fN %.5f..%.5fE "
                 "to exact bbox: %s", south, north, west, east, elev_raw.shape)
        north, south = opts.max_lat, opts.min_lat
        west, east = opts.min_lon, opts.max_lon

    # ---- 1b. Downsample high-res elevation to print resolution ----
    # A 3D print can resolve ~0.2 mm; finer grids only add processing time
    # and file size.  Convert that to world metres for this bbox and never
    # build a grid finer than the print can show (floor of 2 m).
    mid_lat_approx = (north + south) / 2
    width_m_approx = (east - west) * M_PER_DEG_LAT * math.cos(math.radians(mid_lat_approx))
    height_m_approx = (north - south) * M_PER_DEG_LAT
    PRINT_RES_MM = 0.2
    TARGET_CELL_M = max(
        2.0, max(width_m_approx, height_m_approx) * PRINT_RES_MM / opts.print_size)
    log.info("Print-resolution cell target: %.2f m", TARGET_CELL_M)
    raw_cell_approx = width_m_approx / max(elev_raw.shape[1] - 1, 1)
    if raw_cell_approx < TARGET_CELL_M * 0.9:
        downsample = TARGET_CELL_M / raw_cell_approx
        new_shape = (int(elev_raw.shape[0] / downsample),
                     int(elev_raw.shape[1] / downsample))
        log.info("Downsampling LIDAR from %.2f m (shape %s) → ~%.1f m (shape %s)",
                 raw_cell_approx, elev_raw.shape, TARGET_CELL_M, new_shape)
        elev_raw = zoom(elev_raw.astype(float), 1.0 / downsample, order=3)
        log.info("Downsampled grid: %s", elev_raw.shape)

    # ---- 2. Fetch coastline via provider ----
    _progress(2, "Fetching coastline")
    coast_result = coast_provider.fetch(bbox, cache_dir, force=opts.force)
    sea_polys_ll = coast_result.data  # shapely Polygons in lat/lon
    sources["coastline"] = coast_result.source
    log.info("Coastline source: %s, %d sea polygons",
             coast_result.source, len(sea_polys_ll))

    # ---- 3. Fetch buildings via provider ----
    _progress(3, "Fetching buildings")
    if opts.no_buildings:
        buildings_in = []
        sources["buildings"] = "disabled"
        height_meta = {}
    else:
        bldg_result = bldg_provider.fetch(bbox, cache_dir, prefer=opts.buildings_source, heights=opts.building_heights)
        buildings_in = bldg_result.data
        sources["buildings"] = bldg_result.source
        height_meta = bldg_result.metadata.get("height_sources", {})
        if height_meta.get("sources", {}).get("lidar"):
            sources["building_heights"] = "scottish-lidar-buildings"
        if opts.max_buildings and len(buildings_in) > opts.max_buildings:
            log.info("Capping buildings at %d (fetched %d)", opts.max_buildings, len(buildings_in))
            buildings_in = buildings_in[:opts.max_buildings]
        log.info("Buildings source: %s, count: %d",
                 bldg_result.source, len(buildings_in))

    # ---- 4. Fetch roads via provider ----
    _progress(4, "Fetching roads")
    road_result = road_provider.fetch(bbox, cache_dir, roads_profile=opts.roads)
    roads_in = road_result.data
    sources["roads"] = road_result.source
    log.info("Roads source: %s, count: %d", road_result.source, len(roads_in))

    # ---- 5. Fetch inland water via provider ----
    _progress(5, "Fetching water")
    water_result = water_provider.fetch(bbox, cache_dir)
    waterways = water_result.data["waterways"]
    water_polys_in = water_result.data["water_polys"]
    tidal_polys_in = water_result.data.get("tidal_polys", [])
    sources["water"] = water_result.source
    log.info("Water source: %s, %d waterways, %d water polys, %d tidal polys",
             water_result.source, len(waterways), len(water_polys_in),
             len(tidal_polys_in))

    # ---- 6. Set up coordinate system ----
    _progress(6, "Setting up coordinates")
    mid_lat = (north + south) / 2
    M_PER_DEG_LON = M_PER_DEG_LAT * math.cos(math.radians(mid_lat))
    WIDTH_M = (east - west) * M_PER_DEG_LON
    HEIGHT_M = (north - south) * M_PER_DEG_LAT

    def project(lon, lat):
        return ((lon - west) * M_PER_DEG_LON,
                (lat - south) * M_PER_DEG_LAT)

    def project_arr(coords):
        """Vectorised projection of an iterable of (lon, lat) pairs."""
        c = np.asarray(coords, dtype=np.float64).reshape(-1, 2)
        out = np.empty_like(c)
        out[:, 0] = (c[:, 0] - west) * M_PER_DEG_LON
        out[:, 1] = (c[:, 1] - south) * M_PER_DEG_LAT
        return out

    log.info("Bbox in metres: %.0f x %.0f", WIDTH_M, HEIGHT_M)

    # ---- 7. Upsample elevation grid (adaptive, print-resolution capped) ----
    _progress(7, "Processing elevation grid")
    # Upsample coarse sources (SRTM/Copernicus) for smooth meshes, but never
    # beyond what the print can resolve — finer grids just cost time/memory.
    raw_cell_m = WIDTH_M / max(elev_raw.shape[1] - 1, 1)
    upsample_factor = int(np.clip(round(raw_cell_m / TARGET_CELL_M), 1, 3))
    sigma = {1: 0.3, 2: 0.4, 3: 0.6}[upsample_factor]
    log.info("Raw cell %.2f m, target %.2f m → upsample %d×, sigma %.1f",
             raw_cell_m, TARGET_CELL_M, upsample_factor, sigma)
    if upsample_factor > 1:
        elev_grid = zoom(gaussian_filter(elev_raw, sigma=sigma), upsample_factor, order=3)
    else:
        elev_grid = gaussian_filter(elev_raw.astype(float), sigma=sigma)
    n_rows, n_cols = elev_grid.shape
    xs_grid = np.linspace(0, WIDTH_M, n_cols)
    ys_grid = np.linspace(HEIGHT_M, 0, n_rows)
    cell_m = (WIDTH_M / (n_cols - 1) + HEIGHT_M / (n_rows - 1)) / 2
    log.info("Upsampled grid: %s, cell %.2f m", elev_grid.shape, cell_m)

    TERRAIN_BBOX = Polygon([(0, 0), (WIDTH_M, 0), (WIDTH_M, HEIGHT_M), (0, HEIGHT_M)])

    # ---- 7b. Sea mask from coastline provider polygons ----
    _progress(8, "Building sea mask")
    # The coastline provider delivers clean sea polygons in lat/lon.
    # Project them to local coords and rasterise.
    sea_polys = []
    for sp_ll in sea_polys_ll:
        # Project polygon coords
        try:
            ext_xy = project_arr(list(sp_ll.exterior.coords))
            holes_xy = [project_arr(list(hole.coords))
                        for hole in sp_ll.interiors]
            projected = Polygon(ext_xy, holes_xy)
            if not projected.is_valid:
                projected = make_valid(projected)
            clipped = projected.intersection(TERRAIN_BBOX)
            if not clipped.is_empty:
                if clipped.geom_type == "Polygon":
                    sea_polys.append(clipped)
                elif clipped.geom_type == "MultiPolygon":
                    sea_polys.extend(clipped.geoms)
        except Exception as e:
            log.warning("Skipping sea polygon projection: %s", e)

    sea_mask = np.zeros(elev_grid.shape, dtype=bool)
    if sea_polys:
        sea_shape = unary_union(sea_polys)
        sea_mask = _rasterise_fast(sea_shape, elev_grid.shape, xs_grid, ys_grid)
        log.info("Sea mask: %d/%d cells (%.1f%%)",
                 sea_mask.sum(), sea_mask.size, 100 * sea_mask.mean())

    # Add tidal polygons (wetland+tidal, mud flats) to sea_polys
    for tp in tidal_polys_in:
        xy = project_arr(tp["coords"])
        if len(xy) < 4:
            continue
        poly = Polygon(xy)
        if not poly.is_valid:
            poly = make_valid(poly)
        if poly.is_empty:
            continue
        clipped = poly.intersection(TERRAIN_BBOX)
        if clipped.is_empty:
            continue
        if clipped.geom_type == "MultiPolygon":
            sea_polys.extend(p for p in clipped.geoms if p.area > 10)
        elif clipped.geom_type == "Polygon" and clipped.area > 10:
            sea_polys.append(clipped)
    if tidal_polys_in:
        log.info("Added tidal polygons: %d ways -> %d total sea polygons",
                 len(tidal_polys_in), len(sea_polys))
        # Re-rasterise sea mask if tidal polys added new geometry
        if sea_polys:
            sea_shape = unary_union(sea_polys)
            sea_mask = _rasterise_fast(sea_shape, elev_grid.shape, xs_grid, ys_grid)

    if sea_mask.sum() == 0 and opts.sea_level > 0:
        sea_mask = elev_grid <= opts.sea_level
        if sea_mask.sum() > 0:
            log.info("SRTM sea-level fallback: %d/%d cells", sea_mask.sum(), sea_mask.size)

    n_sea = sea_mask.sum()
    elev_pre_sea = elev_grid.copy()
    if n_sea > 0:
        elev_grid[sea_mask] = 0.0
        coast_band = distance_transform_edt(~sea_mask) * cell_m
        blend_width_m = 30.0
        blend = np.clip(coast_band / blend_width_m, 0, 1)
        elev_blended = gaussian_filter(elev_grid, sigma=2.0)
        elev_grid = np.where(blend < 1.0,
                             blend * elev_grid + (1 - blend) * elev_blended,
                             elev_grid)
        log.info("Sea flattening applied: %d cells -> 0 m", n_sea)

    # ---- 8. Build river shape ----
    _progress(9, "Building river shape")
    river_centerlines = []
    for wl in waterways:
        if wl["type"] in ("river", "canal"):
            xy = project_arr(wl["coords"])
            if len(xy) >= 2:
                river_centerlines.append(LineString(xy))
    river_buffer = (unary_union([line.buffer(opts.river_width, cap_style=1, join_style=1)
                                 for line in river_centerlines])
                    if river_centerlines else None)

    osm_water = []
    for wp in water_polys_in:
        coords = wp["coords"]
        # Strip closing coordinate if present
        if len(coords) >= 4 and coords[0] == coords[-1]:
            coords = coords[:-1]
        if len(coords) < 3:
            continue
        xy = project_arr(coords)
        p = Polygon(xy)
        if not p.is_valid:
            p = make_valid(p)
        if p.is_empty:
            continue
        if p.geom_type == "Polygon":
            osm_water.append(p)
        elif p.geom_type == "MultiPolygon":
            osm_water.extend(p.geoms)

    river_parts = []
    if river_buffer is not None and not river_buffer.is_empty:
        river_parts.append(river_buffer)
    river_parts.extend(osm_water)
    river_shape = (unary_union(river_parts).intersection(TERRAIN_BBOX)
                   if river_parts else None)
    river_polys = ([river_shape] if river_shape and river_shape.geom_type == "Polygon"
                   else list(river_shape.geoms) if river_shape else [])
    log.info("River: %d polygon(s), %.0f m²",
             len(river_polys), sum(p.area for p in river_polys if p))

    river_filter = (river_shape.buffer(RIVER_FILTER_BUFFER_M, cap_style=2, join_style=2)
                    if river_shape else None)

    # ---- 8b. Rasterise river mask ----
    _progress(10, "Rasterising river mask")
    log.info("Rasterising river mask...")
    river_union = unary_union(river_polys) if river_polys else None
    river_mask = (_rasterise_fast(river_union, elev_grid.shape, xs_grid, ys_grid)
                  if river_union and not river_union.is_empty
                  else np.zeros(elev_grid.shape, dtype=bool))
    log.info("River cells: %d/%d (%.1f%%)",
             river_mask.sum(), river_mask.size, 100 * river_mask.mean())

    # ---- 8c. Valley + river carve ----
    _progress(11, "Carving valley")
    dist_in = distance_transform_edt(river_mask) * cell_m
    dist_out = distance_transform_edt(~river_mask) * cell_m

    VALLEY_RADIUS_M = 100.0
    VALLEY_DEPTH_M = 3.0
    valley_ramp = 1.0 - np.clip(dist_out / VALLEY_RADIUS_M, 0, 1)
    valley = 0.5 * (1 - np.cos(np.pi * valley_ramp)) * VALLEY_DEPTH_M

    RIVER_TAPER_M = 30.0
    RIVER_DEPTH_M = 7.0
    river_ramp = np.clip(dist_in / RIVER_TAPER_M, 0, 1)
    river_extra = 0.5 * (1 - np.cos(np.pi * river_ramp)) * RIVER_DEPTH_M
    river_extra[~river_mask] = 0.0
    elev_carved = elev_grid - valley - river_extra

    elev_smooth = gaussian_filter(elev_carved, sigma=1.0)
    elev_natural = gaussian_filter(elev_grid, sigma=1.0)
    depth_below = np.maximum(0, elev_natural - elev_smooth)

    elev_base = (elev_natural - elev_natural.min()) * opts.z_exag
    elev_carved_raw = elev_base - depth_below * opts.z_exag * opts.river_exag
    z_offset = elev_carved_raw.min()
    elev_z = elev_carved_raw - z_offset

    elev_natural_presea = gaussian_filter(elev_pre_sea, sigma=1.0)
    elev_water_base = (elev_natural_presea - elev_natural.min()) * opts.z_exag
    elev_water_z = elev_water_base - z_offset
    if n_sea > 0:
        # The sea is level: LiDAR over open water is noise (survey-pass
        # stripes, here down to -0.3 m), and following it let the sea floor
        # (flattened to 0 m above) show through the water as dark streaks.
        # Same rule as the web builder: sea at sea level, 0.3 mm proud of
        # the floor in print (MM.raise.water in web/js/geom/model.js).
        world_to_mm = opts.print_size / max(WIDTH_M, HEIGHT_M)
        sea_level_z = (0.0 - elev_natural.min()) * opts.z_exag - z_offset
        elev_water_z = np.where(sea_mask, sea_level_z + SEA_RAISE_MM / world_to_mm, elev_water_z)

    log.info("Elevation z range (units): %.2f–%.2f", elev_z.min(), elev_z.max())
    max_carve_depth = (elev_water_z - elev_z).max()
    log.info("Max water carving depth: %.2f units", max_carve_depth)

    # ---- 9. Sample elevation functions (vectorised) ----
    _progress(12, "Setting up elevation samplers")
    sample_elev = make_bilinear_sampler(elev_z, WIDTH_M, HEIGHT_M)
    sample_water_elev = make_bilinear_sampler(elev_water_z, WIDTH_M, HEIGHT_M)


    # ---- 10. Terrain solid with thick base ----
    _progress(13, "Building terrain mesh")
    WORLD_TO_MM = opts.print_size / max(WIDTH_M, HEIGHT_M)
    BASE_BOTTOM = -(opts.base / WORLD_TO_MM)
    log.info("Base thickness %.1f mm -> BASE_BOTTOM = %.2f units", opts.base, BASE_BOTTOM)

    xs = np.linspace(0, WIDTH_M, n_cols)
    ys = np.linspace(HEIGHT_M, 0, n_rows)
    xx, yy = np.meshgrid(xs, ys)
    top_v = np.stack([xx.ravel(), yy.ravel(), elev_z.ravel()], axis=1)
    bot_v = np.stack([xx.ravel(), yy.ravel(),
                      np.full(xx.size, BASE_BOTTOM)], axis=1)
    all_v = np.vstack([top_v, bot_v])
    NTOP = top_v.shape[0]

    # Vectorised face generation — no per-cell Python loops.
    rr, cc = np.meshgrid(np.arange(n_rows - 1), np.arange(n_cols - 1),
                         indexing="ij")
    rr = rr.ravel(); cc = cc.ravel()
    a = rr * n_cols + cc            # ti(r, c)
    b = (rr + 1) * n_cols + cc      # ti(r+1, c)
    d = rr * n_cols + cc + 1        # ti(r, c+1)
    e = (rr + 1) * n_cols + cc + 1  # ti(r+1, c+1)
    top_f = np.concatenate([np.column_stack([a, e, b]),
                            np.column_stack([a, d, e])])
    bot_f = np.concatenate([np.column_stack([a, b, e]),
                            np.column_stack([a, e, d])]) + NTOP

    def _wall(idx_t, idx_b, flip):
        tL, tR = idx_t[:-1], idx_t[1:]
        bL, bR = idx_b[:-1], idx_b[1:]
        if flip:
            return np.concatenate([np.column_stack([tR, tL, bL]),
                                   np.column_stack([tR, bL, bR])])
        return np.concatenate([np.column_stack([tL, tR, bR]),
                               np.column_stack([tL, bR, bL])])

    cols_idx = np.arange(n_cols)
    rows_idx = np.arange(n_rows)
    south_t = (n_rows - 1) * n_cols + cols_idx
    north_t = cols_idx
    west_t = rows_idx * n_cols
    east_t = rows_idx * n_cols + (n_cols - 1)
    walls = [
        _wall(south_t, south_t + NTOP, flip=True),    # r = n_rows-1
        _wall(north_t, north_t + NTOP, flip=False),   # r = 0
        _wall(west_t, west_t + NTOP, flip=False),     # c = 0 (tN,tS,bS / tN,bS,bN)
        _wall(east_t, east_t + NTOP, flip=True),      # c = n_cols-1
    ]
    faces = np.vstack([top_f, bot_f] + walls)
    terrain = trimesh.Trimesh(vertices=all_v, faces=faces, process=False)
    # Faces are constructed with consistent outward winding; a volume-sign
    # check replaces the expensive fix_winding graph traversal.
    if terrain.volume < 0:
        terrain.invert()
    log.info("Terrain (pre-decimate): watertight=%s, faces=%d",
             terrain.is_watertight, len(terrain.faces))

    # Decimate terrain — halve face count; flat areas collapse, detail preserved.
    # safe_decimate reverts automatically if decimation breaks watertightness.
    terrain = safe_decimate(terrain, max(len(terrain.faces) // 2, 1000), "Terrain")

    # ---- 11. Buildings ----
    _progress(14, "Extruding buildings")
    log.info("Extruding %d buildings...", len(buildings_in))
    bld_meshes = []
    bld_info = []   # (footprint polygon, source record) per kept building
    filtered_river = 0
    filtered_outside = 0
    skipped = 0
    BUILDING_BURY = 8.0
    BUILDING_SAFETY = 2.0
    WORLD_TO_MM_B = opts.print_size / max(WIDTH_M, HEIGHT_M)
    BLDG_SEP_M = 0.05 / WORLD_TO_MM_B  # ~0.05 mm at print scale

    river_filter_prep = (prep(river_filter)
                         if river_filter and not river_filter.is_empty else None)
    n_bld_total = len(buildings_in)
    for bi_idx, b in enumerate(buildings_in):
        if bi_idx % 200 == 0:
            _tick(f"  Buildings: {bi_idx}/{n_bld_total}")
        coords = b["coords"]
        # Strip closing coord if present
        if len(coords) >= 4 and coords[0] == coords[-1]:
            coords = coords[:-1]
        coords_xy = project_arr(coords)
        poly = Polygon(coords_xy, [project_arr(h) for h in b.get("holes") or []])
        if not poly.is_valid:
            poly = make_valid(poly)
            if poly.geom_type == "MultiPolygon":
                poly = max(poly.geoms, key=lambda g: g.area)
            elif poly.geom_type != "Polygon":
                skipped += 1; continue
        if poly.area < 4.0:
            skipped += 1; continue
        # Drop collinear/near-duplicate vertices (5 cm tolerance) — these
        # produce zero-area triangles in the extruded mesh, which slicers
        # flag as errors.
        simplified = poly.simplify(0.05, preserve_topology=True)
        if simplified.geom_type == "Polygon" and not simplified.is_empty:
            poly = simplified
        # Shrink by ~half print resolution: terraced buildings share
        # party-wall vertices exactly, which collapse to identical
        # coordinates at the .3MF's export precision and weld into
        # non-manifold edges in the slicer.
        shrunk = poly.buffer(-BLDG_SEP_M)
        if shrunk.geom_type == "MultiPolygon" and not shrunk.is_empty:
            shrunk = max(shrunk.geoms, key=lambda g: g.area)
        if shrunk.geom_type == "Polygon" and not shrunk.is_empty:
            poly = shrunk
        poly = poly.intersection(TERRAIN_BBOX)
        if poly.is_empty:
            filtered_outside += 1; continue
        if poly.geom_type == "MultiPolygon":
            poly = max(poly.geoms, key=lambda g: g.area)
        if poly.geom_type != "Polygon" or poly.area < 4.0:
            filtered_outside += 1; continue
        if river_filter_prep is not None and river_filter_prep.intersects(poly):
            try:
                inter = poly.intersection(river_filter)
                if not inter.is_empty and inter.area / poly.area > 0.5:
                    filtered_river += 1; continue
            except Exception:
                pass
        minx, miny, maxx, maxy = poly.bounds
        gx = minx + np.array([0.0, 0.5, 1.0]) * (maxx - minx)
        gy = miny + np.array([0.0, 0.5, 1.0]) * (maxy - miny)
        gxx, gyy = np.meshgrid(gx, gy)
        gmask = shapely_contains_xy(poly, gxx.ravel(), gyy.ravel())
        sample_pts = np.vstack([
            [[poly.centroid.x, poly.centroid.y]],
            np.column_stack([gxx.ravel()[gmask], gyy.ravel()[gmask]]),
        ])
        es = sample_elev(sample_pts)
        base_z = float(es.min()); top_terr = float(es.max())
        # Building heights use their own exaggeration (default 1 = true
        # scale).  Multiplying by z_exag made buildings look twice as tall
        # as their footprints suggest on a 2x-exaggerated terrain.
        height = max(b["height"] * opts.building_exag, opts.building_min)
        extrude_h = (top_terr - base_z) + height + BUILDING_BURY + BUILDING_SAFETY
        try:
            bm = trimesh.creation.extrude_polygon(poly, extrude_h)
        except Exception:
            skipped += 1; continue
        # Sink the safety margin below ground: roof sits at exactly
        # top_terr + height instead of poking SAFETY units higher.
        bm.apply_translation([0, 0, base_z - BUILDING_BURY - BUILDING_SAFETY])
        if bm.volume < 0:
            bm.invert()
        # Per-building hygiene: drop zero-area faces, and reject any shell
        # that is not watertight — one leaky building would otherwise mark
        # the whole Buildings object as broken in the slicer.
        bm.update_faces(bm.nondegenerate_faces())
        if not bm.is_watertight:
            skipped += 1; continue
        bld_meshes.append(bm)
        bld_info.append((poly, b))

    _tick(f"  Buildings: {n_bld_total}/{n_bld_total}")
    log.info("Buildings: %d kept; %d in river; %d outside; %d invalid",
             len(bld_meshes), filtered_river, filtered_outside, skipped)

    # ---- 12. Roads ----
    _progress(15, "Building roads")
    ROAD_VISIBLE = max(opts.road_raise, ROAD_FLUSH_MM) / WORLD_TO_MM
    ROAD_BURY = 3.0 / WORLD_TO_MM
    # Interior Steiner-point spacing and boundary simplification, both in
    # world metres but pinned to print resolution: points denser than
    # ~0.3 mm on the print add faces without adding visible detail, and
    # vertices closer than ~0.05 mm collapse to identical coordinates in
    # the exported file.
    INTERIOR_SPACING = max(2.0, cell_m * 0.6, 0.3 / WORLD_TO_MM)
    SIMPLIFY_TOL_M = 0.05 / WORLD_TO_MM
    log.info("Building %d roads (top +%.1f u = %.1f mm above, buried %.1f u below)",
             len(roads_in), ROAD_VISIBLE, opts.road_raise, ROAD_BURY)

    # Union all road strips into ONE clean network first, then build slabs
    # from the non-overlapping parts.  This eliminates the hundreds of
    # mutually intersecting shells that triggered slicer warnings, and
    # cuts the face count substantially (shared junctions meshed once).
    road_meshes = []
    road_network = None
    road_skipped = 0
    strips = []
    for rd in roads_in:
        if len(rd["coords"]) < 2:
            road_skipped += 1; continue
        coords_xy = project_arr(rd["coords"])
        strips.append(LineString(coords_xy).buffer(rd["width"] / 2.0,
                                                   cap_style=2, join_style=2))
    if strips:
        log.info("  Unioning %d road strips...", len(strips))
        road_network = unary_union(strips).intersection(TERRAIN_BBOX)
        if river_shape and not river_shape.is_empty:
            road_network = road_network.difference(river_shape)
        road_network = make_valid(road_network)
        road_parts = separated_parts(road_network, simplify_tol=SIMPLIFY_TOL_M)
        log.info("  Road network: %d non-overlapping part(s)", len(road_parts))
        for pi, part in enumerate(road_parts):
            if pi % 20 == 0:
                _tick(f"  Road parts: {pi}/{len(road_parts)}")
            sl = slab_from_poly(part, sample_elev,
                                ROAD_VISIBLE, ROAD_BURY, INTERIOR_SPACING,
                                max_seg=max(4.0, INTERIOR_SPACING))
            if sl is not None:
                road_meshes.append(sl)
            else:
                road_skipped += 1
        _tick(f"  Road parts: {len(road_parts)}/{len(road_parts)}")
    log.info("Built %d road slab(s) (%d skipped)", len(road_meshes), road_skipped)

    # ---- 13. Water bodies ----
    _progress(16, "Building water bodies")
    log.info("Building water bodies...")
    water_meshes = []
    water_skipped = 0

    # 13a. River polygons — terrain-relative water in carved valley
    # Erode inward so water doesn't reach the bank edge (where carved
    # terrain equals bank height).  Then use carved terrain as reference
    # so water always sits inside the channel.
    RIVER_INSET_M = 10.0  # pull water edge 10 m back from the BANKS only
    RIVER_WATER_TOP = 0.3 / WORLD_TO_MM   # 0.3 mm above water surface
    RIVER_WATER_DEPTH = 2.0 / WORLD_TO_MM  # 2.0 mm below water surface

    # River/lake water SURFACE: the lowest carved level within roughly a
    # channel radius (minimum filter), lightly smoothed.  Draping water
    # directly on carved terrain let it climb the banks and hillsides
    # wherever the fixed-width river buffer or a tributary overlapped
    # rising ground — visible as water stripes up the hillside in
    # mountainous areas.  With the min-filtered surface, water sits at
    # channel-bottom level and is naturally buried (deeply, on steep
    # ground) wherever its polygon overlaps a slope.
    from scipy.ndimage import minimum_filter
    WATER_LEVEL_RADIUS_M = opts.river_width + 30.0
    mf_size = max(3, int(round(2 * WATER_LEVEL_RADIUS_M / cell_m)) | 1)
    elev_river_surface = gaussian_filter(
        minimum_filter(elev_z, size=mf_size), sigma=1.0)
    sample_river_surface = make_bilinear_sampler(
        elev_river_surface, WIDTH_M, HEIGHT_M)
    # Inset must apply only along the banks — eroding with buffer(-d) also
    # pulled the water back from the bbox edge, leaving a dry strip at the
    # edge of the print.  Subtract a buffered copy of the NON-river area
    # instead, so edges that coincide with the print boundary stay put.
    river_bank_buf = None
    if river_shape and not river_shape.is_empty:
        river_bank_buf = (TERRAIN_BBOX.difference(river_shape)
                          .buffer(RIVER_INSET_M))
    for wp in river_polys:
        if wp is None or wp.is_empty:
            water_skipped += 1; continue
        wp_clipped = wp.intersection(TERRAIN_BBOX)
        if wp_clipped.is_empty:
            water_skipped += 1; continue
        wp_eroded = (wp_clipped.difference(river_bank_buf)
                     if river_bank_buf is not None
                     else wp_clipped.buffer(-RIVER_INSET_M))
        if wp_eroded.is_empty:
            water_skipped += 1; continue
        for part in separated_parts(wp_eroded, simplify_tol=SIMPLIFY_TOL_M):
            if part.geom_type != "Polygon" or part.area < 4.0:
                continue
            # Top AND bottom follow the min-filtered water surface, not the
            # carved terrain — keeps water level in the channel.
            sl = slab_from_poly(part, sample_river_surface,
                                RIVER_WATER_TOP, RIVER_WATER_DEPTH,
                                INTERIOR_SPACING,
                                max_seg=max(4.0, INTERIOR_SPACING))
            if sl is not None:
                water_meshes.append(sl)
            else:
                water_skipped += 1

    log.info("River water: %d slab(s)", len(water_meshes))

    # 13b. Sea polygons — void-fill in carved sea shelf
    SEA_INSET_M = 8.0
    sea_mesh_count = 0
    if sea_polys:
        # Erode only along the COASTLINE: subtract buffered land instead of
        # shrinking the whole polygon, so the sea still reaches the print
        # edge where the bbox boundary is open water.
        land_buf = (TERRAIN_BBOX.difference(unary_union(sea_polys))
                    .buffer(SEA_INSET_M))
        for wp in sea_polys:
            if wp is None or wp.is_empty:
                water_skipped += 1; continue
            wp_clipped = wp.intersection(TERRAIN_BBOX)
            if wp_clipped.is_empty:
                water_skipped += 1; continue
            wp_eroded = wp_clipped.difference(land_buf)
            if wp_eroded.is_empty:
                water_skipped += 1; continue
            for part in separated_parts(wp_eroded, simplify_tol=SIMPLIFY_TOL_M):
                if part.geom_type != "Polygon" or part.area < 4.0:
                    continue
                sl = slab_from_poly(part, sample_water_elev,
                                    0, 0, INTERIOR_SPACING,
                                    bottom_elev_fn=sample_elev,
                                    bottom_offset=0,
                                    min_thickness=0.2 / WORLD_TO_MM,
                                    max_seg=max(4.0, INTERIOR_SPACING))
                if sl is not None:
                    water_meshes.append(sl)
                    sea_mesh_count += 1
                else:
                    water_skipped += 1

    log.info("Sea water: %d slab(s)", sea_mesh_count)
    log.info("Total water: %d slab(s) (%d skipped)", len(water_meshes), water_skipped)

    # ---- 13c. Extra layers and labels (Phase 2 hook) ----
    # Everything here is built in the same world units as the core layers,
    # so it is scaled and translated identically below.
    extra_layers: dict[str, list] = {}
    separate: dict[str, trimesh.Trimesh] = {}
    hook_info: dict = {}
    screen_src: dict = {}
    if hook is not None:
        ctx = dict(opts=opts, bbox=bbox, cache_dir=cache_dir,
                   project_arr=project_arr, sample_elev=sample_elev,
                   terrain_bbox=TERRAIN_BBOX, river_shape=river_shape,
                   road_network=road_network, world_to_mm=WORLD_TO_MM,
                   interior_spacing=INTERIOR_SPACING, simplify_tol=SIMPLIFY_TOL_M,
                   width_m=WIDTH_M, height_m=HEIGHT_M, base_bottom=BASE_BOTTOM,
                   elev_z=elev_z, elev_water_z=elev_water_z, cell_m=cell_m,
                   west=west, south=south, m_per_deg_lon=M_PER_DEG_LON,
                   sources=sources, n_sea=len(sea_polys),
                   roads_in=roads_in, waterways=waterways, water_polys_in=water_polys_in)
        res = hook(ctx, terrain=terrain, bld_meshes=bld_meshes, bld_info=bld_info,
                   road_meshes=road_meshes, water_meshes=water_meshes)
        terrain = res.get("terrain", terrain)
        bld_meshes = res.get("bld_meshes", bld_meshes)
        road_meshes = res.get("road_meshes", road_meshes)
        water_meshes = res.get("water_meshes", water_meshes)
        extra_layers = res.get("layers", {})
        separate = res.get("separate", {})
        hook_info = res.get("info", {})
        screen_src = res.get("screen") or {}

    # ---- 14. Concatenate per-type meshes ----
    _progress(17, "Assembling final mesh")

    def _cat(meshes):
        meshes = [m for m in meshes if m is not None and len(m.faces)]
        return trimesh.util.concatenate(meshes) if meshes else trimesh.Trimesh()

    buildings_mesh = _cat(bld_meshes)
    # Buildings are already clean per-shell (validated at creation).
    # No global vertex-merge or decimation: both can open closed bodies,
    # and the face count is small relative to the terrain.
    roads_mesh = clean_mesh(_cat(road_meshes), "Roads", merge=False)
    water_mesh = clean_mesh(_cat(water_meshes), "Water", merge=False)
    layer_meshes = {"terrain": terrain, "buildings": buildings_mesh,
                    "roads": roads_mesh, "water": water_mesh}
    for name, meshes in extra_layers.items():
        layer_meshes[name] = clean_mesh(_cat(meshes), name, merge=False)
    # Screen-only meshes for the viewer (never printed, never in the plate size)
    screen_meshes = {k: _cat(v) for k, v in (screen_src.get("meshes") or {}).items()}
    screen_meshes = {k: m for k, m in screen_meshes.items() if len(m.faces)}

    # ---- 15. Scale to print size ----
    _progress(18, "Scaling to print size")
    # The print outline is set by the core layers only; anything in
    # `separate` is transformed with them but never widens the plate.
    core = [m for m in (terrain, buildings_mesh, roads_mesh, water_mesh)
            if len(m.vertices) > 0]
    all_verts = np.vstack([m.vertices for m in core])
    global_ext = all_verts.max(axis=0) - all_verts.min(axis=0)
    scale = opts.print_size / max(global_ext[0], global_ext[1])
    everything = [m for m in list(layer_meshes.values()) + list(separate.values())
                  + list(screen_meshes.values()) if len(m.vertices) > 0]
    for m in everything:
        m.apply_scale(scale)
    origin = np.vstack([m.vertices for m in core]).min(axis=0)
    for m in everything:
        m.apply_translation(-origin)
        trimesh.repair.fix_normals(m)

    # Final dedupe in print-mm space: no two shells may share a vertex
    # position at export precision, or position-welding importers create
    # non-manifold edges.
    for name in list(layer_meshes):
        if name != "terrain":
            layer_meshes[name] = nudge_duplicate_vertices(layer_meshes[name], name)

    log.info("Scaled to print size: scale=%.6f", scale)

    screen_vectors = None
    if screen_src.get("features") is not None:
        from .geometry.vectors import screen_vectors as _vectors
        o2 = origin[:2]
        screen_vectors = _vectors(features=screen_src["features"], roads=roads_in, waterways=waterways,
                                  water_polys=water_polys_in, footprints=screen_src.get("footprints", []),
                                  project=project_arr, to_mm=lambda xy: np.asarray(xy) * scale - o2,
                                  mm_per_m=float(scale))
    for name, m in layer_meshes.items():
        if len(m.vertices) > 0:
            log.info("  %s: %d verts, %d faces, extents %s",
                     name, len(m.vertices), len(m.faces), m.extents)

    counts = {"buildings": len(bld_meshes) - sum(bool(b.get("part") and not b.get("receptor")) for _, b in bld_info), "roads": len(road_meshes),
              "water": len(water_meshes)}
    # Where the heights of the buildings in the model came from (not those left out).
    drawn, no_roof = {}, []
    for _, b in bld_info:
        if b.get("part"):          # the taller part of a building already counted
            continue
        s = b.get("height_source", "overture")
        drawn[s] = drawn.get(s, 0) + 1
        if b.get("lidar_check") == "no roof found":
            no_roof.append(b["osm"])
    for name, meshes in extra_layers.items():
        counts[name] = len([m for m in meshes if m is not None and len(m.faces)])
    return {
        "sources": sources, "bbox": bbox,
        "layers": layer_meshes, "separate": separate, "info": hook_info,
        "screen": screen_meshes, "vectors": screen_vectors,
        "terrain": layer_meshes["terrain"], "buildings": layer_meshes["buildings"],
        "roads": layer_meshes["roads"], "water": layer_meshes["water"],
        "counts": counts,
        "elevation_programmes": programmes,
        "building_heights": {**height_meta, "sources": drawn, "no_roof_found": no_roof} if height_meta else None,
        "filtered": {"buildings_in_river": filtered_river,
                     "buildings_outside": filtered_outside,
                     "buildings_invalid": skipped},
        "scale_mm_per_m": float(scale),
        "origin_mm": [float(x) for x in origin],
        "width_m": float(WIDTH_M), "height_m": float(HEIGHT_M),
        "elevation_range_m": [float(elev_grid.min()), float(elev_grid.max())],
        "cell_m": float(cell_m),
        "n_sea": len(sea_polys),
        # the terrain top as the web model's height grid (print mm, row 0 north)
        # for placing the viewer's screen layers; and what turns it back into
        # metres (web/js/app.js reliefOf)
        "heights_mm": (elev_z * scale - origin[2]).astype(np.float32),
        # Screen only (web/js/geom/model.js waterFill): the level each water
        # cell fills to (the water surface, or the ground where higher), NaN
        # off the water. The viewer's painted looks draw water on it.
        "water_fill_mm": np.where(river_mask | sea_mask,
                                  np.maximum(elev_z, elev_water_z) * scale - origin[2],
                                  np.nan).astype(np.float32),
        "relief_min_m": float(elev_natural.min() + z_offset / opts.z_exag),
    }


def _screen_bundle(opts: BuildOptions, out_dir: Path) -> dict:
    """The screen layers for the viewer: a curated site's own bundle when it
    covers exactly this area, else an area bundle baked into out_dir."""
    import gzip
    from .area import area_bundle
    from .paths import data_dir
    bb = {"min_lat": opts.min_lat, "max_lat": opts.max_lat, "min_lon": opts.min_lon, "max_lon": opts.max_lon}
    if opts.site:
        f = data_dir() / "sites" / f"{opts.site}.bundle.json.gz"
        if f.exists():
            b = json.loads(gzip.decompress(f.read_bytes()))
            if b.get("bbox") == bb:
                log.info("Viewer layers from the site bundle %s", f.name)
                return b
    b, path = area_bundle(bb, opts.name, out_dir, force=opts.force)
    log.info("Viewer layers from the area bundle %s", path)
    return b


def _phase2_hook(ctx, *, terrain, bld_meshes, bld_info, road_meshes, water_meshes):
    """New layers and the base labels (Phase 2)."""
    from .geometry import labels as lbl
    from .geometry.layers import build_layers
    from .geometry.union import subtract
    from .providers import features as feat_provider

    opts = ctx["opts"]
    info: dict = {}
    layers: dict = {}
    separate: dict = {}
    w2mm = ctx["world_to_mm"]

    if opts.features:
        _progress(16, "Fetching power, rail, residues and receptors")
        fr = feat_provider.fetch(ctx["bbox"], ctx["cache_dir"], force=opts.force)
        ctx["sources"]["features"] = fr.source
        info["feature_list"] = fr.data
        layers, bld_meshes, linfo = build_layers(ctx, fr.data, bld_meshes, bld_info,
                                                 pegs=opts.pegs, screen=opts.viewer)
        screen = linfo.pop("screen", None)
        if screen is not None:
            screen["features"] = fr.data
        info.update(linfo)
    occupied = info.pop("occupied", None)

    # ---- Woodland canopy (only when asked for, or when the preset has a colour for it) ----
    if opts.woodland:
        from shapely.ops import unary_union
        from .geometry.layers import woodland_slabs
        from .providers import woodland_surface as wood
        bb = {"min_lat": opts.min_lat, "max_lat": opts.max_lat, "min_lon": opts.min_lon, "max_lon": opts.max_lon}
        sec = wood.load(bb, opts.site, ctx["cache_dir"])
        if sec is None:
            log.warning("Woodland: no canopy data for this area; the layer is left out")
        else:
            if occupied is None:
                occupied = unary_union([g for g in [ctx["river_shape"], ctx["road_network"], *(p for p, _ in bld_info)] if g is not None])
            area, height, facts = wood.shape_and_height(sec, ctx["width_m"], ctx["height_m"], w2mm)
            layers["woodland"] = woodland_slabs(ctx, area, height, occupied, opts.building_exag)
            info["woodland"] = {"text": wood.text(facts, sec["years"], sec["pct_modelled"]), **facts,
                                **{k: sec[k] for k in ("evidence", "pct_modelled", "programmes", "years", "modelled_dates", "smoothed_m", "min_height_m", "attribution")}}

    # ---- Engraved base labels ----
    if opts.labels:
        plate_w = ctx["width_m"] * w2mm
        plate_h = ctx["height_m"] * w2mm
        attrib = provenance.attribution_line(
            {k: v for k, v in ctx["sources"].items()
             if not (k == "coastline" and not ctx.get("n_sea"))}, short=True)
        spec = [(opts.name or "Terrain model", lbl.NAME_MM),
                (exaggeration_note(opts), lbl.TEXT_MM),
                *([(f"Buildings under {opts.building_min:g} m raised to {opts.building_min:g} m", lbl.TEXT_MM)] if opts.building_min else []),
                (attrib, lbl.TEXT_MM)]
        # The region's date and scale-bar units; Scotland's engraving is unchanged.
        from . import regions
        reg = regions.for_bbox({"min_lat": opts.min_lat, "max_lat": opts.max_lat,
                                "min_lon": opts.min_lon, "max_lon": opts.max_lon})
        made = time.strftime('%d %b %Y') if reg.units == "metric" else time.strftime(reg.date_format)
        spec.append((f"Made {made} with Hyperscale Landscapes", lbl.TEXT_MM))
        label_mm, report = lbl.layout(spec, plate_w, plate_h, w2mm, ctx["width_m"], units=reg.units)
        cutter = lbl.engrave_cutter(label_mm, w2mm, ctx["base_bottom"])
        if cutter is not None:
            terrain = subtract(terrain, cutter)
        info["base_label"] = report

    return {"terrain": terrain, "bld_meshes": bld_meshes, "road_meshes": road_meshes,
            "water_meshes": water_meshes, "layers": layers, "separate": separate,
            "screen": screen if opts.features else None,
            "info": info}


def _pause_heights(meshes: dict, base_mm: float) -> list[dict]:
    """Suggested filament-change heights for single-extruder colour."""
    out = [{"z_mm": round(base_mm, 2), "change_to": "land",
            "why": "top of the solid base"}]
    for key, label in (("water", "water"), ("roads", "roads")):
        m = meshes.get(key)
        if m is None or not len(m.faces):
            continue
        tops = m.triangles_center[m.face_normals[:, 2] > 0.9][:, 2]
        if len(tops):
            out.append({"z_mm": round(float(np.median(tops)), 2), "change_to": label,
                        "why": f"median height of the {label} surfaces"})
    return sorted(out, key=lambda d: d["z_mm"])


def _features_geojson(feature_list, path: Path, attribution: str):
    fc = {"type": "FeatureCollection",
          "attribution": attribution,
          "features": [{"type": "Feature", "geometry": f["geometry"],
                        "properties": {"layer": f["layer"], "kind": f["kind"],
                                       "status": f["status"], "osm": f["osm"],
                                       **f["tags"]}} for f in feature_list]}
    path.write_text(json.dumps(fc, ensure_ascii=False))


def build(opts: BuildOptions) -> dict:
    """Run the full build and return the manifest (also written to disk)."""
    from .paths import load_preset

    t_start = time.time()
    out_dir = Path(opts.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = Path(opts.cache_dir) if opts.cache_dir else default_cache_dir()
    cache_dir.mkdir(parents=True, exist_ok=True)
    preset = load_preset(opts.preset)
    if any("woodland" in o["layers"] for o in preset["objects"]) and not preset.get("single"):
        opts.woodland = True

    r = _build_core(opts, out_dir, cache_dir, hook=_phase2_hook)
    meshes = r["layers"]
    # Woodland is always printed in green (JC, 23 Dec 2026): a set without a colour for it gives way to one that has.
    if "woodland" in meshes and not preset.get("single") and not any("woodland" in o["layers"] for o in preset["objects"]):
        preset = load_preset("woodland")
    terrain = meshes["terrain"]
    sources = r["sources"]
    info = r["info"]
    attrib_sources = {k: v for k, v in sources.items()
                      if not (k == "coastline" and not r.get("n_sea"))}
    attribution = "; ".join(t for t in (provenance.attribution_line(attrib_sources), quality.survey_phrase(quality.registry(), r["elevation_programmes"]), (info.get("woodland") or {}).get("attribution")) if t)
    title = opts.name or f"Terrain {opts.bbox_id}"

    # ---- Group layers into print objects by preset ----
    _progress(19, "Exporting 3MF")
    legacy = {"terrain": "land"}
    parts = []
    objects = {}
    for obj in preset["objects"]:
        ls = list(obj["layers"])
        ms = [meshes[l] for l in ls if l in meshes and len(meshes[l].faces)]
        colour = obj["colour"]
        if preset["id"] == "classic":   # honour --colour_* for the classic layout
            key = legacy.get(obj["layers"][0], obj["layers"][0])
            colour = (opts.colours or {}).get(key, colour)
        mesh = trimesh.util.concatenate(ms) if ms else trimesh.Trimesh()
        parts.append(Part(obj["name"], mesh, colour, obj["slot"]))
        objects[obj["name"]] = {
            "slot": obj["slot"], "colour": colour, "layers": ls,
            "faces": int(len(mesh.faces)),
            "watertight": bool(mesh.is_watertight) if len(mesh.faces) else None}

    meta = {"Designer": "Hyperscale Landscapes " + __version__,
            "Description": ". ".join(t for t in (exaggeration_note(opts), building_heights_note(r, opts), woodland_note(info, opts)) if t),
            "Copyright": attribution,
            "LicenseTerms": "Map data ODbL 1.0; see manifest for all sources",
            "CreationDate": time.strftime("%Y-%m-%d")}
    out_3mf = None
    if not preset.get("single"):
        out_3mf = out_dir / f"terrain_{opts.bbox_id}.3mf"
        export_3mf(out_3mf, parts, title=title, bambu=opts.bambu_metadata,
                   metadata=meta)

    # ---- Single-colour union STL (preset or --stl) ----
    union_stats = None
    out_stl = None
    if opts.stl or preset.get("single"):
        from .geometry.union import union_solids
        _progress(19, "Boolean union for single-colour STL")
        single = load_preset("single-colour")["objects"][0]["layers"]
        extras = [meshes[l] for l in [*single, "woodland"] if l != "terrain" and l in meshes]
        merged, union_stats = union_solids(terrain, extras)
        out_stl = out_dir / f"terrain_{opts.bbox_id}.stl"
        merged.export(str(out_stl))

    # ---- Features sidecar for the viewer and artefacts ----
    out_geojson = None
    if info.get("feature_list") is not None:
        out_geojson = out_dir / f"features_{opts.bbox_id}.geojson"
        _features_geojson(info["feature_list"], out_geojson, attribution)

    # ---- Offline viewer (same file the web app downloads) ----
    out_viewer = None
    if opts.viewer:
        from .export.viewer import write_viewer
        out_viewer = out_dir / f"viewer_{opts.bbox_id}.html"
        bundle = None
        if opts.all_layers:
            bundle = _screen_bundle(opts, out_dir)
        size = write_viewer(out_viewer, layer_meshes={k: v for k, v in meshes.items() if k != "woodland"},   # on screen, single trees
                            opts=opts, preset=preset,
                            features=info.get("feature_list"), sources_text=attribution,
                            disclosure=exaggeration_note(opts), building_heights=building_heights_note(r, opts),
                            report={"buildings": r["counts"].get("buildings", 0)},
                            heights=r["heights_mm"], relief_min_m=r["relief_min_m"], bundle=bundle,
                            screen=r.get("screen"), vectors=r.get("vectors"),
                            water_fill=r.get("water_fill_mm"))
        log.info("Viewer -> %s (%.1f MB)", out_viewer, size / 1e6)

    # ---- Printability check (land is the structural body) ----
    _progress(20, "Checking printability")
    n_oh, a_oh = checks.overhangs(terrain)
    log.info("Overhang faces: %d, area: %.2f mm² -> %s", n_oh, a_oh,
             "OK, print without supports" if checks.support_free(n_oh, a_oh)
             else "inspect in slicer")
    # Only the land body is checked: every other layer is a draped slab or peg
    # whose underside is buried in the terrain, so its downward faces never
    # print as overhangs.

    # ---- Manifest ----
    _progress(21, "Writing manifest")
    layer_stats = {}
    for k, m in meshes.items():
        layer_stats[k] = {"faces": int(len(m.faces)), "vertices": int(len(m.vertices)),
                          "watertight": bool(m.is_watertight) if len(m.faces) else None}
        if k in r["counts"]:
            layer_stats[k]["count"] = r["counts"][k]
    manifest = {
        "schema": "hyperscale-landscapes/manifest@3",
        "generator": f"hyperscale-landscapes {__version__}",
        "name": opts.name or None,
        "preset": preset["id"],
        "outputs": {"3mf": str(out_3mf) if out_3mf else None,
                    "stl": str(out_stl) if out_stl else None,
                    "features_geojson": str(out_geojson) if out_geojson else None,
                    "viewer": str(out_viewer) if out_viewer else None},
        "bbox": {"min_lat": opts.min_lat, "max_lat": opts.max_lat,
                 "min_lon": opts.min_lon, "max_lon": opts.max_lon},
        "options": {k: v for k, v in asdict(opts).items()
                    if k not in ("min_lat", "max_lat", "min_lon", "max_lon",
                                 "out_dir", "cache_dir", "force")},
        "disclosure": exaggeration_note(opts),
        "building_heights": {"text": building_heights_note(r, opts), **r["building_heights"]} if r.get("building_heights") else None,
        "woodland": info.get("woodland"),
        "quality": quality_records(r, opts, sources, layers=layer_stats),
        "attribution": attribution,
        "provenance": {layer: provenance.lookup(src) for layer, src in sources.items()},
        "world": {"width_m": r["width_m"], "height_m": r["height_m"],
                  "cell_m": r["cell_m"], "scale_mm_per_m": r["scale_mm_per_m"],
                  "elevation_range_m": r["elevation_range_m"]},
        "print_objects": objects,
        "layers": layer_stats,
        # Backwards-compatible view (manifest@2 consumers)
        "objects": {"land": layer_stats["terrain"], "buildings": layer_stats["buildings"],
                    "roads": layer_stats["roads"], "water": layer_stats["water"]},
        "features": info.get("features", {}),
        "receptor_buildings": info.get("receptor_buildings"),
        "base_label": info.get("base_label"),
        "pause_heights_mm": _pause_heights(meshes, opts.base),
        "filtered": r["filtered"],
        "union": union_stats,
        "stats": {
            "total_vertices": sum(o["vertices"] for o in layer_stats.values()),
            "total_faces": sum(o["faces"] for o in layer_stats.values()),
            "terrain_watertight": bool(terrain.is_watertight),
            "overhang_faces": n_oh,
            "overhang_area_mm2": round(a_oh, 4),
            "support_free": checks.support_free(n_oh, a_oh),
            "build_seconds": round(time.time() - t_start, 1),
        },
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    manifest_path = out_dir / f"manifest_{opts.bbox_id}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    log.info("Manifest -> %s", manifest_path)
    return manifest
