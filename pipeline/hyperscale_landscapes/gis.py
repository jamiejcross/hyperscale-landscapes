"""A GIS package for one Scottish site: the layers cleared in docs/gis-licences.md,
each under its own licence (JC, 23 Dec 2026).

    hyperscale gis --site larbert [--out DIR]

Writes ``<site>-gis.zip``: a GeoPackage of vector layers, the unexaggerated LiDAR
terrain as a Cloud Optimised GeoTIFF, two gridded layers, a styled QGIS project,
``metadata.xml`` (UK GEMINI elements, ISO 19139) and ``README.txt``. British
National Grid (EPSG:27700). A layer that is not in CLEARED is never written:
the README lists what is left out, and why.
"""
from __future__ import annotations

import base64
import gzip
import json
import sqlite3
import struct
import time
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

from .paths import data_dir
from .providers import DEFAULT_CACHE

OGL, ODBL, CCBY, CC0 = "Open Government Licence v3.0", "Open Database License 1.0", "CC BY 4.0", "CC0 1.0"
NCGL, NESO = "Non-Commercial Government Licence", "NESO Open Data Licence"
OSM_CREDIT = "© OpenStreetMap contributors, https://www.openstreetmap.org/copyright"
# layer -> (title, licence, evidence, colour). The only layers a package can hold.
CLEARED = {
    "site": ("Site pin (approximate) and model frame", CCBY, "REPORTED", "#d00000"),
    "buildings": ("Buildings, with heights", ODBL, "DATA", "#8a8a8a"),
    "roads": ("Roads and paths", ODBL, "DATA", "#444444"),
    "rail": ("Railways", ODBL, "DATA", "#222222"),
    "water": ("Water: areas and courses", ODBL, "DATA", "#5b8db8"),
    "power": ("Power", ODBL, "DATA", "#c77700"),
    "landcover": ("Land cover", ODBL, "DATA", "#c9d6b0"),
    "residues": ("Industrial residues", ODBL, "DATA", "#9c6b4e"),
    "receptors": ("Schools, care and community places", ODBL, "DATA", "#7a4fa0"),
    "exchanges": ("Telephone exchanges and data centres", ODBL, "DATA", "#2a7f7f"),
    "trees": ("Trees measured from LiDAR", OGL, "DATA", "#4c8a3f"),
    "nature": ("Nature and landscape designations", OGL, "DATA", "#3f8f5f"),
    "heritage": ("Heritage designations", OGL, "DATA", "#a0522d"),
    "deprivation": ("Deprivation, SIMD 2020v2", OGL, "DATA", "#b0b0d8"),
    "population": ("Population, mid-2024", OGL, "MODELLED", "#d8b0b0"),
    "councils": ("Community councils", OGL, "DATA", "#666699"),
    "grid_queue": ("Connection queue at nearby substations", f"{NESO}; positions {ODBL}", "DATA", "#c77700"),
    "peat": ("Carbon and peatland classes (non-commercial use only)", NCGL, "MODELLED", "#6b4a2b"),
    "dtm": ("Terrain, metres", OGL, "DATA", None),
    "surface_water": ("Surface-water flood extent", OGL, "MODELLED", None),
    "night_lights": ("Night lights", CC0, "DATA", None),
}
NATURE = ("sssi", "sac", "spa", "ramsar", "nnr", "nco", "nsa")
LEFT_OUT = [
    ("Application boundaries (red lines) and proposed building outlines", "drawn on Ordnance Survey data and used on screen for criticism and review; that does not extend to giving out the coordinates. The planning reference is given instead"),
    ("Geology (BGS 1:50,000)", "licensed to this project for non-commercial use, with nothing on record that lets it be passed on"),
    ("Boreholes, pits, shallow coal and mine plans", "terms not checked"),
    ("Local Nature Reserves, Ancient Woodland Inventory and National Forest Inventory", "licence wording not settled"),
    ("Water supply catchments (Scottish Water)", "the records disagree about the licence"),
    ("Industrial releases (SPRI), estimated emissions (NAEI)", "no licence statement confirmed"),
    ("Gigabit broadband (Ofcom), planning allocations", "licence not confirmed"),
    ("Figures reported by APRS", "used under a fair dealing exception for research"),
    ("Land beyond the model (Copernicus) and coastline (GSHHG)", "wording not checked, and not needed"),
    ("Terrain, trees and building heights from the 2025 national LiDAR programme", "the credit line is still to be confirmed"),
]


def _to_bng():
    from pyproj import Transformer
    return Transformer.from_crs(4326, 27700, always_xy=True).transform


def _shape(geometry: dict, f):
    import shapely
    g = shapely.transform(shapely.geometry.shape(geometry), lambda c: np.column_stack(f(c[:, 0], c[:, 1])))
    return g if g.is_valid else g.buffer(0) if g.area else g


def _rings(polys, f):
    """[[flat outer, flat hole, ...], ...] -> MultiPolygon through ``f(x, y)``."""
    from shapely.geometry import MultiPolygon, Polygon
    from shapely.ops import unary_union
    out = []
    for rings in polys:
        rr = [np.column_stack(f(np.asarray(r[0::2], float), np.asarray(r[1::2], float))) for r in rings if len(r) >= 6]
        if rr:
            p = Polygon(rr[0], rr[1:])
            out.append(p if p.is_valid else p.buffer(0))
    g = unary_union(out) if out else None
    return MultiPolygon([g]) if g is not None and g.geom_type == "Polygon" else g


def vectors(site: dict, bundle: dict, companion: dict | None) -> dict[str, list[tuple[object, dict]]]:
    """{layer: [(geometry in EPSG:27700, properties)]}, only layers in CLEARED."""
    from shapely.geometry import Point, box
    from .osm_relations import building_polygons
    from .providers import building_heights as BH, features
    from .providers.building_heights import lidar_credit
    bng, p, bb = _to_bng(), site["properties"], bundle["bbox"]
    mlon = 111_320.0 * np.cos(np.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    app = lambda x, y: bng(bb["min_lon"] + np.asarray(x) / mlon, bb["min_lat"] + np.asarray(y) / 111_320.0)
    fetched = bundle["fetched"]
    out: dict[str, list] = {}

    def add(layer, geom, source, date, **props):
        if geom is not None and not geom.is_empty:
            out.setdefault(layer, []).append((geom, {**props, "source": source, "date": date}))

    ref = (p.get("frame") or {}).get("planning_ref")
    common = dict(name=p["name"], council=p.get("local_authority"), planning_ref=ref)
    add("site", Point(*bng(*p["location"])), "APRS map pin", p["sources"][0].get("accessed"), what="pin: location approximate", **common)
    ring = [(bb["min_lon"], bb["min_lat"]), (bb["max_lon"], bb["min_lat"]), (bb["max_lon"], bb["max_lat"]), (bb["min_lon"], bb["max_lat"])]
    from shapely.geometry import Polygon
    add("site", Polygon([bng(*q) for q in ring]), "this project", fetched, what="model frame: not a site boundary", **common)

    sec = bundle.get("building_heights") or {}
    F, rows = sec.get("fields") or [], sec.get("rows") or {}
    els = bundle["osm"]["elements"]
    ways = {e["id"] for e in els if e["type"] == "way" and "building" in (e.get("tags") or {})}
    for e in els:
        t = e.get("tags") or {}
        i = f"{e['type'][0]}{e['id']}"
        if "building" in t:
            if e["type"] == "way":
                c = [(q["lon"], q["lat"]) for q in e.get("geometry") or [] if q]
                polys = [[c]] if len(c) >= 4 else []
            else:
                polys = building_polygons(e, ways)
            r = dict(zip(F, rows[i])) if i in rows else None
            m = None
            if r is not None:
                vals = rows[i]
                m = {"p90": vals[0] / 10, "med": vals[1] / 10, "n": vals[2], **({"check": sec["checks"][vals[4]]} if vals[4] else {})}
                m["programme"] = sec["programmes"][vals[3]]["id"]
            h, src = BH.choose({k: t[k] for k in ("height", "building:levels") if k in t}, m)
            survey = (m or {}).get("programme") if src == "lidar" else None
            held = survey == "national-lidar-programme"
            for q in polys:
                add("buildings", _shape({"type": "Polygon", "coordinates": q}, bng), "OpenStreetMap" + (f"; height: {lidar_credit(survey)}" if survey and not held else ""), fetched,
                    osm_id=i, building=t["building"], height_m=None if held else round(float(h), 1), height_from="left out: survey credit not settled" if held else src, survey=survey)
        elif "highway" in t and e["type"] == "way":
            add("roads", _line(e, bng), "OpenStreetMap", fetched, osm_id=i, highway=t["highway"], name=t.get("name"), access=t.get("access") or t.get("foot"))
        elif t.get("natural") == "water" or "water" in t or "waterway" in t:
            g = _area(e, bng) if "waterway" not in t else None
            add("water", g if g is not None else _line(e, bng), "OpenStreetMap", fetched, osm_id=i, kind=t.get("waterway") or t.get("water") or "water", name=t.get("name"))
    for f in features.parse(bundle["osm"]):
        if f["layer"] in CLEARED and f["layer"] not in ("water",):
            add(f["layer"], _shape(f["geometry"], bng), "OpenStreetMap", fetched, osm_id=f["osm"], kind=f["kind"], status=f["status"])

    T = (companion or {}).get("trees")
    prog = ((T or {}).get("crown_base") or {}).get("programme")
    if T and prog != "national-lidar-programme":
        from .eyelevel_trees import decode
        d = decode(T)
        E, N = app(d["x"], d["y"])
        for k in range(len(E)):
            add("trees", Point(E[k], N[k]), "Scottish Government LiDAR", T["survey_years"], height_m=float(d["h"][k]), crown_radius_m=float(d["crown_r"][k]),
                crown_base_m=float(d["base"][k]), crown_base_is="assumed" if d["assumed"][k] else "measured")

    def section(layer, key, types=None):
        s = bundle.get(key) or {}
        for a in s.get("areas") or []:
            if types is None or a["type"] in types:
                add(layer, _rings(a["full"], bng), (s["attribution"] or {}).get(a["type"]) if isinstance(s.get("attribution"), dict) else None, s["fetched"],
                    type=a["type"], ref=a["id"], name=a["name"], outline="simplified to 25 m")
        for a in s.get("points") or []:
            if types is None or a["type"] in types:
                add(layer, Point(*bng(*a["lonlat"])), s["attribution"][a["type"]] if isinstance(s.get("attribution"), dict) else "OpenStreetMap", s["fetched"],
                    type=a["type"], ref=a["id"], name=a["name"], outline="point")
    section("nature", "nature", NATURE)
    section("heritage", "heritage")
    section("exchanges", "connectivity", ("exchange", "dc"))
    c = bundle.get("community") or {}
    credit = {s["title"]: s["attribution"] for s in c.get("sources") or []}
    for a in c.get("areas") or []:
        add("councils", _rings(a["full"], bng), next((v for k, v in credit.items() if "Community Council" in k), None), c["fetched"], name=a["name"], outline="simplified to 25 m")
    for a in (c.get("deprivation") or {}).get("areas") or []:
        add("deprivation", _rings(a["full"], bng), next((v for k, v in credit.items() if "SIMD" in k), None), "2020", zone=a["id"], name=a["name"], rank=a["rank"], decile=a["decile"], outline="simplified to 25 m")
    for a in (c.get("population") or {}).get("areas") or []:
        if a.get("full"):
            add("population", _rings(a["full"], bng), next((v for k, v in credit.items() if "population" in k), None), "mid-2024", zone=a["id"], name=a["name"], people=a["people"], outline="simplified to 25 m")
    g = bundle.get("grid") or {}
    at = {q["id"]: q["lonlat"] for q in g.get("points") or [] if q.get("lonlat")}
    for q in g.get("queue") or []:
        for e in q["entries"] if q["id"] in at else []:       # no names: a scheme's name can be its customer's
            add("grid_queue", Point(*bng(*at[q["id"]])), "Supported by National Energy SO Open Data; position from OpenStreetMap", g["fetched"], substation=q["name"], mw=e["mw"], side=e["side"], kind=e["kind"],
                status=e["status"], connection_date=e["date"], register=e["register"])
    for q in (((bundle.get("nature") or {}).get("drapes") or {}).get("peat") or {}).get("classes") or []:
        add("peat", _rings(q["clip"], app), "Carbon and Peatland Map 2016: © SNH and JHI", "2016", soil_class=q["c"], outline="only inside the model frame")
    assert set(out) <= set(CLEARED)
    return out


def _line(e, f):
    from shapely.geometry import LineString, MultiLineString
    parts, cur = [], []
    for q in [*(e.get("geometry") or []), None]:
        if q:
            cur.append(f(q["lon"], q["lat"]))
        else:
            if len(cur) > 1:
                parts.append(cur)
            cur = []
    return None if not parts else LineString(parts[0]) if len(parts) == 1 else MultiLineString(parts)


def _area(e, f):
    from .osm_relations import building_polygons
    if e["type"] == "way":
        c = [(q["lon"], q["lat"]) for q in e.get("geometry") or [] if q]
        return _shape({"type": "Polygon", "coordinates": [c]}, f) if len(c) >= 4 and c[0] == c[-1] else None
    from shapely.ops import unary_union
    ps = [_shape({"type": "Polygon", "coordinates": q}, f) for q in building_polygons(e)]
    return unary_union(ps) if ps else None


# --------------------------------------------------------------------- files

def write_gpkg(path: Path, layers: dict[str, list]) -> None:
    """An OGC GeoPackage 1.3 written with sqlite3 alone."""
    from pyproj import CRS
    import shapely
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript("""PRAGMA application_id=1196444487; PRAGMA user_version=10300;
CREATE TABLE gpkg_spatial_ref_sys(srs_name TEXT NOT NULL,srs_id INTEGER PRIMARY KEY,organization TEXT NOT NULL,organization_coordsys_id INTEGER NOT NULL,definition TEXT NOT NULL,description TEXT);
CREATE TABLE gpkg_contents(table_name TEXT PRIMARY KEY,data_type TEXT NOT NULL,identifier TEXT UNIQUE,description TEXT DEFAULT '',last_change DATETIME NOT NULL,min_x DOUBLE,min_y DOUBLE,max_x DOUBLE,max_y DOUBLE,srs_id INTEGER);
CREATE TABLE gpkg_geometry_columns(table_name TEXT NOT NULL,column_name TEXT NOT NULL,geometry_type_name TEXT NOT NULL,srs_id INTEGER NOT NULL,z TINYINT NOT NULL,m TINYINT NOT NULL,PRIMARY KEY(table_name,column_name));""")
    for i, name, org, wkt in ((-1, "Undefined Cartesian", "NONE", "undefined"), (0, "Undefined geographic", "NONE", "undefined"),
                              (4326, "WGS 84", "EPSG", CRS(4326).to_wkt("WKT1_GDAL")), (27700, "OSGB36 / British National Grid", "EPSG", CRS(27700).to_wkt("WKT1_GDAL"))):
        db.execute("INSERT INTO gpkg_spatial_ref_sys VALUES(?,?,?,?,?,?)", (name, i, org, i, wkt, None))
    for name, rows in layers.items():
        title, licence, evidence, _ = CLEARED[name]
        cols = list(dict.fromkeys(k for _, p in rows for k in p)) + ["licence", "evidence"]
        kind = lambda k: next(("REAL" if isinstance(p[k], float) else "INTEGER" if isinstance(p[k], (int, np.integer)) else "TEXT" for _, p in rows if p.get(k) is not None), "TEXT")
        kinds = {k: kind(k) for k in cols}
        db.execute(f'CREATE TABLE "{name}"(fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, geom GEOMETRY' + "".join(f', "{k}" {v}' for k, v in kinds.items()) + ")")
        data = []
        for g, p in rows:
            a, b, c, d = g.bounds
            head = struct.pack("<2sBBidddd", b"GP", 0, 0b11, 27700, a, c, b, d)
            data.append((head + shapely.to_wkb(g, byte_order=1), *[p.get(k) for k in cols[:-2]], licence, evidence))
        db.executemany(f'INSERT INTO "{name}"(geom,{",".join(chr(34) + k + chr(34) for k in cols)}) VALUES({",".join("?" * (len(cols) + 1))})', data)
        B = np.array([g.bounds for g, _ in rows])
        types = {g.geom_type.replace("Multi", "") for g, _ in rows}
        db.execute("INSERT INTO gpkg_contents VALUES(?,?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'),?,?,?,?,27700)",
                   (name, "features", title, f"{title}. {licence}. {evidence}.", *map(float, (*B[:, :2].min(0), *B[:, 2:].max(0)))))
        db.execute("INSERT INTO gpkg_geometry_columns VALUES(?,?,?,27700,0,0)", (name, "geom", next(iter(types)).upper() if len(types) == 1 and all(not g.geom_type.startswith("Multi") for g, _ in rows) else "GEOMETRY"))
    db.commit()
    db.execute("VACUUM")
    db.close()


def _cog(path, a, transform, crs, nodata, **tags):
    import rasterio
    with rasterio.open(path, "w", driver="COG", width=a.shape[1], height=a.shape[0], count=1, dtype=a.dtype, crs=crs, transform=transform, nodata=nodata, compress="DEFLATE") as d:
        d.write(a, 1)
        d.update_tags(**tags)


def write_dtm(path: Path, bundle: dict, cache_dir: Path) -> dict | None:
    """2 m terrain on the survey's own grid, not from the print; surveys whose credit is not settled are left as gaps."""
    from rasterio.transform import from_origin
    from .providers import lidar
    from .providers.building_heights import lidar_credit
    bb, f = bundle["bbox"], _to_bng()
    X, Y = f(np.array([bb["min_lon"], bb["max_lon"]] * 2), np.array([bb["min_lat"]] * 2 + [bb["max_lat"]] * 2))
    box = (np.floor(X.min() / 2) * 2, np.floor(Y.min() / 2) * 2, np.ceil(X.max() / 2) * 2, np.ceil(Y.max() / 2) * 2)
    try:
        z, (e0, n1), used, src = lidar.read_surface(box, cache_dir, res_m=2.0)
    except RuntimeError:
        return None
    z = z.copy()
    z[src == lidar.PRIORITY.index("national-lidar-programme")] = np.nan
    used = [u for u in used if u != "national-lidar-programme"]
    if not np.isfinite(z).any():
        return None
    credit = " ".join(lidar_credit(u) for u in used)
    _cog(path, np.where(np.isfinite(z), np.round(z, 2), -9999).astype(np.float32), from_origin(e0, n1, 2, 2), "EPSG:27700", -9999, SOURCE=credit, LICENCE=OGL, UNITS="metres; no vertical exaggeration", EVIDENCE="DATA")
    return {"credit": credit, "surveyed": round(float(np.isfinite(z).mean()), 4)}


def write_grids(folder: Path, bundle: dict) -> dict:
    """Flood extent and night lights: kept on their own cells, in WGS 84."""
    from rasterio.transform import from_origin
    bb, out = bundle["bbox"], {}
    mlat = 111_320.0
    mlon = mlat * np.cos(np.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    s = (bundle.get("water") or {}).get("surface_water") or {}
    if s.get("grid"):
        g = s["grid"]
        from .providers.surface_water import rle_decode
        a = np.asarray(rle_decode(g["data"], g["w"], g["h"]), np.uint8)
        _cog(folder / "surface_water.tif", a.reshape(g["h"], g["w"]), from_origin(bb["min_lon"], bb["max_lat"], g["dx_m"] / mlon, g["dy_m"] / mlat), "EPSG:4326", 255,
             SOURCE=s["attribution"], LICENCE=OGL, VALUES=json.dumps(g["bits"]), EVIDENCE="MODELLED", CAPTION=s["caption"])
        out["surface_water"] = s["attribution"]
    L = ((bundle.get("night_lights") or {}).get("drapes") or {}).get("lights")
    if L:
        g = L["grid"]
        a = np.array(g["values"][-1], np.float32).reshape(g["h"], g["w"]) * g["scale"]
        _cog(folder / "night_lights.tif", a, from_origin(bb["min_lon"] + g["x0_m"] / mlon, bb["min_lat"] + g["y_top_m"] / mlat, g["dx_m"] / mlon, g["dy_m"] / mlat), "EPSG:4326", -1,
             SOURCE=bundle["night_lights"]["attribution"]["lights"], LICENCE=CC0, YEAR=str(g["years"][-1]), UNITS=L["unit"], EVIDENCE="DATA")
        out["night_lights"] = bundle["night_lights"]["attribution"]["lights"]
    return out


def write_qgz(path: Path, site_id: str, name: str, layers: dict, rasters: list[str], extent) -> None:
    """A small QGIS 3 project with relative paths: every layer, coloured, terrain at the bottom."""
    from pyproj import CRS
    srs = {c: f'<spatialrefsys nativeFormat="Wkt"><wkt>{escape(CRS(c).to_wkt())}</wkt><srid>{c[5:]}</srid><authid>{c}</authid><geographicflag>{str(CRS(c).is_geographic).lower()}</geographicflag></spatialrefsys>'
           for c in ("EPSG:27700", "EPSG:4326")}
    tree, maps, order = [], [], []

    def rgb(h):
        return ",".join(str(int(h[i:i + 2], 16)) for i in (1, 3, 5)) + ",255"

    for lid, rows in layers.items():
        title, licence, _, colour = CLEARED[lid]
        kinds = {g.geom_type.replace("Multi", "") for g, _ in rows}
        for geom, qg, sym, cls, props in (("Point", 0, "marker", "SimpleMarker", f'<Option type="QString" name="color" value="{rgb(colour)}"/><Option type="QString" name="size" value="1.6"/>'),
                                          ("LineString", 1, "line", "SimpleLine", f'<Option type="QString" name="line_color" value="{rgb(colour)}"/><Option type="QString" name="line_width" value="0.3"/>'),
                                          ("Polygon", 2, "fill", "SimpleFill", f'<Option type="QString" name="color" value="{rgb(colour)}"/><Option type="QString" name="outline_color" value="{rgb(colour)}"/><Option type="QString" name="style" value="{"solid" if lid in ("buildings", "water", "landcover") else "no"}"/>')):
            if geom not in kinds:
                continue
            i = f"{lid}_{geom.lower()}"
            src = f"./{site_id}.gpkg|layername={lid}|geometrytype={geom}" if len(kinds) > 1 else f"./{site_id}.gpkg|layername={lid}"
            label = title + ({"Point": " (points)", "LineString": " (lines)", "Polygon": " (areas)"}[geom] if len(kinds) > 1 else "")
            tree.append((qg, f'<layer-tree-layer id="{i}" name="{escape(label)}" checked="{"Qt::Checked" if lid in ("site", "buildings", "roads", "water", "rail") else "Qt::Unchecked"}" providerKey="ogr" source="{escape(src)}"/>'))
            maps.append(f'<maplayer type="vector" geometry="{geom.replace("String", "")}"><id>{i}</id><datasource>{escape(src)}</datasource><layername>{escape(label)}</layername><srs>{srs["EPSG:27700"]}</srs>'
                        f'<provider encoding="UTF-8">ogr</provider><abstract>{escape(licence)}</abstract><renderer-v2 type="singleSymbol"><symbols><symbol type="{sym}" name="0" alpha="1"><layer class="{cls}" enabled="1"><Option type="Map">{props}</Option></layer></symbol></symbols></renderer-v2></maplayer>')
            order.append((qg, i))
    for r in rasters:
        i = r.replace(".", "_")
        lid = "dtm" if r.endswith("_dtm.tif") else r[:-4]
        tree.append((3, f'<layer-tree-layer id="{i}" name="{escape(CLEARED[lid][0])}" checked="{"Qt::Checked" if lid == "dtm" else "Qt::Unchecked"}" providerKey="gdal" source="./{r}"/>'))
        maps.append(f'<maplayer type="raster"><id>{i}</id><datasource>./{r}</datasource><layername>{escape(CLEARED[lid][0])}</layername><srs>{srs["EPSG:27700" if lid == "dtm" else "EPSG:4326"]}</srs><provider>gdal</provider>'
                    + ('<pipe><rasterrenderer type="hillshade" band="1" azimuth="315" angle="45" zfactor="1" multidirection="0" opacity="1" alphaBand="-1"/></pipe>' if lid == "dtm" else "") + "</maplayer>")
        order.append((3, i))
    tree.sort(key=lambda t: t[0]); order.sort(key=lambda t: t[0])
    e = extent
    xml = (f'<!DOCTYPE qgis PUBLIC \'http://mrcc.com/qgis.dtd\' \'SYSTEM\'>\n<qgis version="3.34.0" projectname="{escape(name)}"><title>{escape(name)}</title>'
           f'<projectCrs>{srs["EPSG:27700"]}</projectCrs><layer-tree-group>{"".join(t for _, t in tree)}</layer-tree-group>'
           f'<mapcanvas name="theMapCanvas"><units>meters</units><extent><xmin>{e[0]}</xmin><ymin>{e[1]}</ymin><xmax>{e[2]}</xmax><ymax>{e[3]}</ymax></extent><destinationsrs>{srs["EPSG:27700"]}</destinationsrs></mapcanvas>'
           f'<projectlayers>{"".join(maps)}</projectlayers><layerorder>{"".join(f"<layer id={chr(34)}{i}{chr(34)}/>" for _, i in order)}</layerorder>'
           '<properties><Paths><Absolute type="bool">false</Absolute></Paths><SpatialRefSys><ProjectionsEnabled type="int">1</ProjectionsEnabled></SpatialRefSys></properties></qgis>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{site_id}.qgs", xml)


def metadata_xml(site_id: str, name: str, bb: dict, licences: list[str], today: str) -> str:
    cs = lambda v: f"<gco:CharacterString>{escape(v)}</gco:CharacterString>"
    code = lambda el, lst, v: f'<gmd:{el}><gmd:{lst} codeList="http://standards.iso.org/iso/19139/resources/gmxCodelists.xml#{lst}" codeListValue="{v}">{v}</gmd:{lst}></gmd:{el}>'
    party = f"<gmd:CI_ResponsibleParty><gmd:organisationName>{cs('Hyperscale Landscapes, University of Glasgow')}</gmd:organisationName>{code('role', 'CI_RoleCode', 'pointOfContact')}</gmd:CI_ResponsibleParty>"
    date = f"<gmd:date><gmd:CI_Date><gmd:date><gco:Date>{today}</gco:Date></gmd:date>{code('dateType', 'CI_DateTypeCode', 'creation')}</gmd:CI_Date></gmd:date>"
    dec = lambda k, v: f"<gmd:{k}><gco:Decimal>{v}</gco:Decimal></gmd:{k}>"
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<gmd:MD_Metadata xmlns:gmd="http://www.isotc211.org/2005/gmd" xmlns:gco="http://www.isotc211.org/2005/gco">'
            f"<gmd:fileIdentifier>{cs(str(uuid.uuid5(uuid.NAMESPACE_URL, f'hyperscale-landscapes/gis/{site_id}')))}</gmd:fileIdentifier>"
            + code("language", "LanguageCode", "eng") + code("hierarchyLevel", "MD_ScopeCode", "dataset") + f"<gmd:contact>{party}</gmd:contact><gmd:dateStamp><gco:Date>{today}</gco:Date></gmd:dateStamp>"
            f"<gmd:metadataStandardName>{cs('UK GEMINI')}</gmd:metadataStandardName><gmd:metadataStandardVersion>{cs('2.3')}</gmd:metadataStandardVersion>"
            f"<gmd:referenceSystemInfo><gmd:MD_ReferenceSystem><gmd:referenceSystemIdentifier><gmd:RS_Identifier><gmd:code>{cs('EPSG:27700')}</gmd:code></gmd:RS_Identifier></gmd:referenceSystemIdentifier></gmd:MD_ReferenceSystem></gmd:referenceSystemInfo>"
            f"<gmd:identificationInfo><gmd:MD_DataIdentification><gmd:citation><gmd:CI_Citation><gmd:title>{cs(f'{name}: map layers')}</gmd:title>{date}</gmd:CI_Citation></gmd:citation>"
            f"<gmd:abstract>{cs('Terrain, buildings, trees, infrastructure and designations around a proposed data centre site, gathered from open sources. Each layer keeps its own licence.')}</gmd:abstract>"
            f"<gmd:pointOfContact>{party}</gmd:pointOfContact>"
            f"<gmd:resourceConstraints><gmd:MD_LegalConstraints>{code('useConstraints', 'MD_RestrictionCode', 'license')}" + "".join(f"<gmd:otherConstraints>{cs(v)}</gmd:otherConstraints>" for v in licences) + "</gmd:MD_LegalConstraints></gmd:resourceConstraints>"
            + code("language", "LanguageCode", "eng") + "<gmd:topicCategory><gmd:MD_TopicCategoryCode>planningCadastre</gmd:MD_TopicCategoryCode></gmd:topicCategory>"
            f"<gmd:extent><gmd:EX_Extent><gmd:geographicElement><gmd:EX_GeographicBoundingBox>{dec('westBoundLongitude', bb['min_lon'])}{dec('eastBoundLongitude', bb['max_lon'])}{dec('southBoundLatitude', bb['min_lat'])}{dec('northBoundLatitude', bb['max_lat'])}</gmd:EX_GeographicBoundingBox></gmd:geographicElement></gmd:EX_Extent></gmd:extent>"
            f"</gmd:MD_DataIdentification></gmd:identificationInfo><gmd:dataQualityInfo><gmd:DQ_DataQuality><gmd:scope><gmd:DQ_Scope>{code('level', 'MD_ScopeCode', 'dataset')}</gmd:DQ_Scope></gmd:scope><gmd:lineage><gmd:LI_Lineage><gmd:statement>{cs('See README.txt and the source, date, licence and evidence fields of each layer.')}</gmd:statement></gmd:LI_Lineage></gmd:lineage></gmd:DQ_DataQuality></gmd:dataQualityInfo></gmd:MD_Metadata>\n")


def readme(name: str, site_id: str, layers: dict, grids: dict, dtm: dict | None, today: str, accuracy: float | None) -> str:
    rows = []
    for k in [*layers, *(["dtm"] if dtm else []), *grids]:
        title, licence, evidence, _ = CLEARED[k]
        n = f"{len(layers[k]):,} records" if k in layers else "grid"
        rows.append(f"- {title} ({k}): {n}. {licence}. {evidence}.")
    credits = list(dict.fromkeys(([OSM_CREDIT] if any(CLEARED[k][1] == ODBL for k in layers) else []) + ([dtm["credit"]] if dtm else [])
                                 + [str(p["source"]).removeprefix("OpenStreetMap; height: ") for v in layers.values() for _, p in v if p.get("source") and str(p["source"]) != "OpenStreetMap" and not str(p["source"]).startswith(("this project", "APRS", "Scottish Government LiDAR"))] + list(grids.values())))
    acc = f"about {accuracy:.0f} m" if accuracy else "not stated by the software"
    return "\n".join([
        f"{name}: map layers", f"Made on {today} by Hyperscale Landscapes, a non-commercial research project (University of Glasgow).", "",
        "OPEN IT", f"QGIS: open {site_id}.qgz. Other software: {site_id}.gpkg holds the vector layers, and each .tif is a grid.", "",
        "LICENCES", "There is no single licence for this package. Each layer keeps its own, given here and in its 'licence' field.",
        "The buildings layer adds measured heights to OpenStreetMap data, so it too is under the Open Database License: share any version you adapt under the same licence.",
        "The peat layer, where present, is for non-commercial use only.", "", "WHAT IS HERE", *rows, "",
        "DATA means published or measured; MODELLED means calculated; REPORTED means a figure or place given by someone else.", "",
        "CREDITS TO KEEP", *[f"- {c}" for c in credits], "", "LEFT OUT", *[f"- {a}: {b}." for a, b in LEFT_OUT], "",
        "COORDINATES", "British National Grid (EPSG:27700); the flood and night-light grids stay in WGS 84 (EPSG:4326), as their cells were made.",
        f"Positions published in latitude and longitude were converted without the Ordnance Survey correction grid: expected accuracy {acc}. The terrain is on the survey's own grid.",
        "Heights are metres above the ground or, for the terrain, as the survey gives them, with no vertical exaggeration.", *(
            [f"The terrain covers {100 * dtm['surveyed']:.1f}% of the area; gaps are left empty."] if dtm else ["No terrain grid: no survey with a settled credit line covers this area."]), "",
        "The site is marked with an approximate pin. For the application boundary, look up the planning reference in the council's register. The model frame is only the area drawn.",
        "Nothing here has been checked on the ground.", ""])


def build(site_id: str, out: Path, cache_dir: Path = DEFAULT_CACHE) -> Path:
    import tempfile
    from pyproj.transformer import TransformerGroup
    sites = data_dir() / "sites"
    site = json.loads((sites / f"{site_id}.geojson").read_text())
    if (site["properties"].get("region") or "GB-SCT") != "GB-SCT":
        raise SystemExit(f"{site_id}: GIS packages are for Scottish sites only")
    bundle = json.loads(gzip.decompress((sites / f"{site_id}.bundle.json.gz").read_bytes()))
    f = sites / f"{site_id}.eyelevel.json.gz"
    companion = json.loads(gzip.decompress(f.read_bytes())) if f.exists() else None
    layers, today, name = vectors(site, bundle, companion), time.strftime("%Y-%m-%d"), site["properties"]["name"]
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        accuracy = TransformerGroup(4326, 27700, always_xy=True).transformers[0].accuracy
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        write_gpkg(d / f"{site_id}.gpkg", layers)
        dtm = write_dtm(d / f"{site_id}_dtm.tif", bundle, cache_dir)
        grids = write_grids(d, bundle)
        rasters = ([f"{site_id}_dtm.tif"] if dtm else []) + [f"{k}.tif" for k in grids]
        write_qgz(d / f"{site_id}.qgz", site_id, name, layers, rasters, layers["site"][1][0].bounds)
        licences = sorted({CLEARED[k][1] for k in [*layers, *grids, *(["dtm"] if dtm else [])]})
        (d / "metadata.xml").write_text(metadata_xml(site_id, name, bundle["bbox"], licences, today))
        (d / "README.txt").write_text(readme(name, site_id, layers, grids, dtm, today, accuracy))
        z = out / f"{site_id}-gis.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(d.iterdir()):
                zf.write(p, f"{site_id}-gis/{p.name}")
    return z
