"""Heritage designations round a Scottish site (seven-layers brief, G), from
Historic Environment Scotland's designations service. Sources and licence:
docs/sources-stage0/G-heritage.md. The CANMORE folder on the same server is
never read: only the services named below are.
"""
from __future__ import annotations

from . import DEFAULT_CACHE
from . import site_layers as S

BASE = "https://inspire.hes.scot/arcgis/rest/services/HES/"
OGL = "Open Government Licence v3.0"
TEXT = ("Contains Historic Environment Scotland and OS data © Historic Environment Scotland and Crown Copyright and database right 2026, "
        "licensed under the Open Government Licence v3.0.")
COMMON = "DES_REF,DES_TITLE,LINK"
# type: (service/layer, fields, in SR, words after the name)
LAYERS = {
    "listed": ("Listed_Buildings/MapServer/0", COMMON + ",CATEGORY,DESIGNATED", 27700),
    "monument": ("Scheduled_Monuments/MapServer/0", COMMON + ",CATEGORY,DESIGNATED", 27700),
    "garden": ("Gardens_and_Designed_Landscapes/MapServer/0", COMMON + ",DESIGNATED", 27700),
    "battlefield": ("Battlefields_Inventory_Boundary/MapServer/0", COMMON + ",DESIGNATED", 27700),
    "whs": ("World_Heritage_Sites/MapServer/0", COMMON, 27700),
    "conservation": ("Conservation_Areas/MapServer/0", COMMON + ",DESIGNATED,LOCAL_AUTH", 27700),
}


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None) -> dict:
    bb = site["properties"]["model_bbox"]
    c = S.client(cache_dir, "hes_v1", "Historic Environment Scotland designations", transport)
    env = S.bng_envelope(bb, S.SEARCH_M)
    feats, sources = [], []
    for t, (path, fields, sr) in LAYERS.items():
        rows = S.query_unpaged(c, BASE + path, env, fields, "DES_REF", sr, extra={"geometryPrecision": 1})
        for f in rows:
            a = f["attributes"]
            g = S.esri_shape(f)
            if g.is_empty:
                continue
            link = S.clean(a.get("LINK"))
            cat = (S.clean(a.get("CATEGORY")) or "").upper() if t == "listed" else None
            feats.append({"type": t, "id": str(a["DES_REF"]), "name": S.title(a["DES_TITLE"]), "geom": S.valid(S.bng_to_app(S.valid(g), bb)),
                          **({"category": cat} if cat in ("A", "B", "C") else {}),
                          "fields": [["Category", cat or S.clean(a.get("CATEGORY"))], ["Designated", S.year_or_date(a.get("DESIGNATED"))],
                                     ["Reference", str(a["DES_REF"])], ["Compiled by", S.clean(a.get("LOCAL_AUTH")) if t == "conservation" else None]],
                          **({"link": link} if link and link.startswith("https://") else {})})
        sources.append(S.source("Historic Environment Scotland", path.split("/")[0].replace("_", " "), BASE + path, OGL, TEXT, n=len(rows)))
    out = S.section(site, bb, list(LAYERS), feats, arrows=set(LAYERS) - {"listed"})
    out["points"] = [p for p in out["points"] if p["in_bbox"]]      # listed buildings beyond the model are counted, not drawn
    return {**out, "sources": sources, "attribution": {t: TEXT for t in LAYERS},
            "caveat": "Conservation areas are compiled by Historic Environment Scotland from councils and may not be current: ask the council.",
            "labels": {"DATA": ["designation positions, outlines, names, categories and dates"],
                       "ASSUMED": [f"outlines simplified to {S.CLIP_TOLERANCE_M:g} m on the model and {S.FULL_TOLERANCE_M:g} m in full"]}}
