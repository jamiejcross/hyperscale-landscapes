"""Nature designations round a Scottish site (seven-layers brief, D): SSSI, SAC,
SPA, Ramsar, NNR, LNR and Nature Conservation Orders, the Ancient Woodland
Inventory and the Carbon and Peatland Map 2016 from NatureScot's WFS, and
National Scenic Areas from the Scottish Government. Sources and licences:
docs/sources-stage0/D-nature.md.

Only the typenames below are ever asked for: the same server holds species
records, which are never fetched or mapped.
"""
from __future__ import annotations

from shapely.geometry import shape

from . import DEFAULT_CACHE
from . import site_layers as S

WFS = "https://ogc.nature.scot/geoserver/ows"
NSA = "https://maps.gov.scot/server/rest/services/ScotGov/ProtectedSites/MapServer/3"
OGL = "Open Government Licence v3.0"
OGL_TEXT = "Contains NatureScot information licensed under the Open Government Licence v3.0."
AWI_TEXT = "Ancient Woodland Inventory: Copyright NatureScot. Contains Ordnance Survey data © Crown copyright and database right 2026."
PEAT_TEXT = "Carbon and Peatland Map 2016: © SNH and JHI, Non-Commercial Government Licence."
# type: (typename, name field, id field, fields read, licence)
SITES = {
    "sssi": ("protectedareas:sssi", "SSSI", OGL), "sac": ("protectedareas:sac", "SAC", OGL), "spa": ("protectedareas:spa", "SPA", OGL),
    "ramsar": ("protectedareas:ramsar", "Ramsar site", OGL), "nnr": ("protectedareas:nnr", "National Nature Reserve", OGL),
    "lnr": ("protectedareas:lnr", "Local Nature Reserve", "OS OpenData licence (attribution wording to verify)"),
}
NCO = "administrative:nco"
AWI = "habitatsandspecies:awi"
PEAT = "renewables:carbonpeatlandmap2016"
TYPENAMES = [t for t, _, _ in SITES.values()] + [NCO, AWI, PEAT]
PEAT_CLASSES = [1, 2, 3, 4, 5]     # peat and carbon-rich soils; 0 is mineral soil, below 0 is unknown or not soil


def _geom(f, bb):
    return S.valid(S.bng_to_app(S.valid(shape(f["geometry"])), bb))


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None) -> dict:
    bb = site["properties"]["model_bbox"]
    c = S.client(cache_dir, "naturescot_v1", "NatureScot designations", transport)
    g = S.client(cache_dir, "scotgov_v1", "Scottish Government protected sites", transport)
    env, near = S.bng_envelope(bb, S.SEARCH_M), S.bng_envelope(bb, S.APRON_M)
    feats, sources = [], []
    for t, (typename, label, licence) in SITES.items():
        got = S.wfs(c, WFS, typename, env, ["PA_CODE", "NAME", "STATUS", "SITE_HA"])
        for f in got:
            p = f["properties"]
            feats.append({"type": t, "id": str(p["PA_CODE"]), "name": f"{S.clean(p['NAME'])} {label}", "geom": _geom(f, bb),
                          "fields": [["Status", S.clean(p.get("STATUS"))], ["Site code", str(p["PA_CODE"])],
                                     ["Whole site", f"{float(p['SITE_HA']):,.1f} ha" if p.get("SITE_HA") else None]],
                          "link": f"https://sitelink.nature.scot/site/{p['PA_CODE']}"})
        sources.append(S.source("NatureScot", typename, WFS, licence, OGL_TEXT, n=len(got)))
    got = S.wfs(c, WFS, NCO, env, ["NAME_OF_ORDER", "DATE_MADE", "AREA_HA"])
    for f in got:
        p = f["properties"]
        feats.append({"type": "nco", "id": S.clean(p["NAME_OF_ORDER"]), "name": S.clean(p["NAME_OF_ORDER"]),
                      "geom": _geom(f, bb), "fields": [["Order made", (S.clean(p.get("DATE_MADE")) or "").rstrip("Z") or None]]})
    sources.append(S.source("NatureScot", NCO, WFS, OGL, OGL_TEXT, n=len(got)))
    rows, _ = g.query(NSA, env, extra={"outFields": "nsacode,nsaname", "geometryPrecision": 1})
    for f in rows:
        a = f["attributes"]
        feats.append({"type": "nsa", "id": str(a["nsacode"]), "name": f"{S.clean(a['nsaname'])} National Scenic Area",
                      "geom": S.valid(S.bng_to_app(S.valid(S.esri_shape(f)), bb)), "fields": []})
    sources.append(S.source("Scottish Government", "National Scenic Areas", NSA, OGL,
                            "National Scenic Areas: © Scottish Government, contains Ordnance Survey data © Crown copyright and database right 2026.", n=len(rows)))
    got = S.wfs(c, WFS, AWI, env, ["WOOD_ID", "SITE_NAME", "ANTIQUITY", "HECTARE"])
    for f in got:
        p = f["properties"]
        feats.append({"type": "awi", "id": str(p["WOOD_ID"]), "name": S.title(p["SITE_NAME"]) if S.clean(p.get("SITE_NAME")) else "Unnamed woodland", "geom": _geom(f, bb),
                      "fields": [["Inventory class", S.clean(p.get("ANTIQUITY"))], ["Whole wood", f"{float(p['HECTARE']):,.1f} ha" if p.get("HECTARE") else None]]})
    sources.append(S.source("NatureScot", AWI, WFS, "OS OpenData licence", AWI_TEXT, n=len(got)))
    peat = S.wfs(c, WFS, PEAT, near, ["importance", "primary_la"])
    classed = [{"c": int(f["properties"]["importance"]), "geom": _geom(f, bb)} for f in peat]
    sources.append(S.source("NatureScot and the James Hutton Institute", PEAT, WFS, "Non-Commercial Government Licence", PEAT_TEXT,
                            published="2016-06-29", n=len(peat)))
    types = [*SITES, "nco", "nsa", "awi"]
    out = S.section(site, bb, types, feats, arrows=set(types) - {"awi"})
    out["drapes"] = {"peat": {"classes": S.class_drape(bb, [f for f in classed if f["c"] in PEAT_CLASSES]), "nonCommercial": True}}
    return {**out, "sources": sources,
            "attribution": {**{t: OGL_TEXT for t in types}, "nsa": sources[-3]["attribution"], "awi": AWI_TEXT, "peat": PEAT_TEXT},
            "labels": {"DATA": ["designation boundaries, names and codes", "ancient woodland outlines (NatureScot calls the inventory provisional)"],
                       "MODELLED": ["carbon and peatland classes (a predictive map, 2016)"],
                       "ASSUMED": [f"outlines simplified to {S.CLIP_TOLERANCE_M:g} m on the model and {S.FULL_TOLERANCE_M:g} m in full"]}}
