"""Protected areas and wetlands round a New York site (seven-layers brief, D):
PAD-US 4.1 (USGS), DEC's informational and previously mapped freshwater
wetlands, and the National Wetlands Inventory (USFWS). Sources:
docs/sources-stage0/D-nature.md. New York Natural Heritage Program rare-species
data is never requested.

PAD-US lists every public park and school field. Only land it gives GAP status
1 to 3 (managed for biodiversity, or protected from conversion with some uses)
is drawn as a protected area; the rest is counted in ``left_out``. A
conservation easement is never named: its name can be a landowner's.
"""
from __future__ import annotations

from . import DEFAULT_CACHE
from . import site_layers as S

PADUS = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Manager_Name_PADUS/FeatureServer/0"
DEC = "https://gisservices.dec.ny.gov/arcgis/rest/services/erm/erm_wetlands/MapServer/"
NWI = "https://fwspublicservices.wim.usgs.gov/wetlandsmapservice/rest/services/Wetlands/MapServer/0"
PAD_TEXT = "Protected areas: U.S. Geological Survey, Protected Areas Database of the United States (PAD-US) 4.1."
DEC_TEXT = "Freshwater wetlands: New York State Department of Environmental Conservation."
NWI_TEXT = "Wetlands inventory: U.S. Fish and Wildlife Service, National Wetlands Inventory."
GAP = {"1": "1: managed for biodiversity, natural disturbance allowed", "2": "2: managed for biodiversity, disturbance suppressed",
       "3": "3: permanently protected from conversion, some extraction or use allowed"}
FINE = {"maxAllowableOffset": 0.00002, "geometryPrecision": 6}
CAVEAT = ("DEC's informational wetlands are predicted locations. They do not decide what is regulated: DEC makes that decision for each site. "
          "A court annulled DEC's 2025 wetland regulations on 8 April 2026, and the wetlands mapped before 2025 count again; the appeal was not checked.")


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None) -> dict:
    S.guard_us(site)
    bb = site["properties"]["model_bbox"]
    c = S.client(cache_dir, "nature_ny_v1", "New York protected areas and wetlands", transport)
    env, near = S.lonlat_envelope(bb, S.SEARCH_M), S.lonlat_envelope(bb, S.APRON_M)
    geom = lambda f: S.valid(S.lonlat_to_app(S.valid(S.esri_shape(f)), bb))        # noqa: E731
    feats, sources, left = [], [], {}
    rows, _ = c.query(PADUS, env, in_sr=4326, out_sr=4326, extra={**FINE, "outFields": "OBJECTID,Unit_Nm,FeatClass,Des_Tp,Mang_Type,Mang_Name,GAP_Sts,Src_Date"})
    for f in rows:
        a = f["attributes"]
        gap = str(S.clean(a.get("GAP_Sts")) or "4")[0]
        if gap not in GAP:
            left["public land PAD-US gives no lasting protection from conversion (GAP status 4)"] = \
                left.get("public land PAD-US gives no lasting protection from conversion (GAP status 4)", 0) + 1
            continue
        easement = "easement" in (a.get("FeatClass") or "").lower()
        name = "Conservation easement" if easement else S.title(a.get("Unit_Nm"))
        feats.append({"type": "protected", "id": f"{name} {a['OBJECTID'] if easement else ''}".strip(), "name": name, "geom": geom(f),
                      "fields": [["Kind", S.clean(a.get("FeatClass"))], ["Protection (GAP status)", GAP[gap]]]})
    sources.append(S.source("U.S. Geological Survey", "PAD-US 4.1", PADUS, "US Government work, public domain", PAD_TEXT, n=len(rows), published="2025-03"))
    for t, layer, what in (("wetland_dec", 1, "Informational Freshwater Wetland Mapping"), ("wetland_old", 0, "Previously Mapped Freshwater Wetlands")):
        rows, _ = c.query(DEC + str(layer), env if t == "wetland_old" else near, in_sr=4326, out_sr=4326,
                          extra={**FINE, "outFields": "OBJECTID" if layer else "OBJECTID,WETID,CLASS"})
        for f in rows:
            a = f["attributes"]
            wid = S.clean(a.get("WETID")) or str(a["OBJECTID"])
            feats.append({"type": t, "id": wid, "name": f"Wetland {wid}" if layer == 0 else "Predicted wetland", "geom": geom(f),
                          "fields": [["DEC class", S.clean(a.get("CLASS"))]] if layer == 0 else []})
        sources.append(S.source("New York State Department of Environmental Conservation", what, DEC + str(layer), "no licence stated: to verify", DEC_TEXT, n=len(rows)))
    rows, _ = c.query(NWI, near, in_sr=4326, out_sr=4326, page=500, extra=FINE)
    for f in rows:
        a = {k.split(".")[-1]: v for k, v in f["attributes"].items()}
        feats.append({"type": "wetland_nwi", "id": str(a["OBJECTID"]), "name": S.clean(a.get("WETLAND_TYPE")) or "Wetland", "geom": geom(f),
                      "fields": [["NWI code", S.clean(a.get("ATTRIBUTE"))]]})
    sources.append(S.source("U.S. Fish and Wildlife Service", "National Wetlands Inventory", NWI, "US Government work: wording to verify", NWI_TEXT, n=len(rows)))
    types = ["protected", "wetland_old", "wetland_dec", "wetland_nwi"]
    out = S.section(site, bb, types, feats, arrows={"protected"})
    for a in out["areas"]:             # hundreds of small wetlands: the whole outline only of what is named
        if a["type"] in ("wetland_dec", "wetland_nwi"):
            a.pop("full", None)
    out["areas"] = [a for a in out["areas"] if a["clip"] or a.get("full")]
    out["searched_m"] = {"wetland_dec": S.APRON_M, "wetland_nwi": S.APRON_M}
    return {**out, "sources": sources, "left_out": left, "caveat": CAVEAT,
            "attribution": {"protected": PAD_TEXT, "wetland_old": DEC_TEXT, "wetland_dec": DEC_TEXT, "wetland_nwi": NWI_TEXT},
            "labels": {"DATA": ["protected areas (PAD-US)", "DEC's previously mapped wetlands", "National Wetlands Inventory outlines"],
                       "MODELLED": ["DEC informational wetlands (predicted)"],
                       "ASSUMED": [f"outlines simplified to {S.CLIP_TOLERANCE_M:g} m on the model"]}}
