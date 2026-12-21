"""National Register of Historic Places round a New York site (seven-layers
brief, G; National Park Service). Source: docs/sources-stage0/G-heritage.md.

Never requested: a listing whose address is restricted, and any New York SHPO
archaeological layer. Dropped after the query and only counted, never named: a
listing that is or may be an archaeological, burial or Native American place.
Where the site's tier is B, no listing is kept at all (DATA_LICENCES.md, the
tiered rule, 3).
"""
from __future__ import annotations

import re

from .. import indigenous
from . import DEFAULT_CACHE
from . import site_layers as S

BASE = "https://mapservices.nps.gov/arcgis/rest/services/cultural_resources/nrhp_locations/MapServer/"
TEXT = "National Register of Historic Places: National Park Service."
WHERE = "Address IS NULL OR Address NOT LIKE '%Restricted%'"
FIELDS = "NRIS_Refnum,RESNAME,ResType,City,County,CertDate,Is_NHL,BND_TYPE"
WITHHOLD = re.compile(r"\b(arch(a)?eolog\w*|burial\w*|mounds?|cemeter\w*|graves?|graveyards?|indian\w*|native|village site|longhouse|council|sacred|"
                      r"ossuary|petroglyph\w*|earthworks?|prehistoric|precontact|haudenosaunee|iroquois|seneca|cayuga|onondaga|oneida|mohawk|"
                      r"tuscarora|mohican|munsee|lenape)\b", re.I)


def withheld(a: dict) -> bool:
    return (S.clean(a.get("ResType")) or "").lower() == "site" or bool(WITHHOLD.search(a.get("RESNAME") or ""))


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None) -> dict:
    S.guard_us(site)
    bb = site["properties"]["model_bbox"]
    c = S.client(cache_dir, "nrhp_v1", "National Register of Historic Places", transport)
    env, feats, sources, left = S.lonlat_envelope(bb, S.SEARCH_M), {}, [], {}
    tier_b = indigenous.site_tier(site["properties"]) == "B"
    for layer in (1, 0):                         # outlines first: a listing with both is drawn once
        rows, _ = c.query(f"{BASE}{layer}", env, in_sr=4326, out_sr=4326, extra={"where": WHERE, "outFields": FIELDS, "geometryPrecision": 6})
        for f in rows:
            a, ref = f["attributes"], str(f["attributes"]["NRIS_Refnum"])
            if tier_b or withheld(a):
                left.setdefault("may be an archaeological, burial or Native American place", set()).add(ref)
                continue
            g = S.valid(S.lonlat_to_app(S.valid(S.esri_shape(f)), bb))
            if ref in feats or g.is_empty:
                continue
            feats[ref] = {"type": "nrhp", "id": ref, "name": S.title(a["RESNAME"]), "geom": g,
                          "fields": [["Kind", S.clean(a.get("ResType"))], ["Listed", S.year_or_date(a.get("CertDate")) if str(a.get("CertDate") or "").lstrip("-").isdigit() else S.clean(a.get("CertDate"))],
                                     ["National Historic Landmark", "yes" if (S.clean(a.get("Is_NHL")) or "").upper() in ("Y", "YES", "X", "TRUE") else None],
                                     ["Reference", ref], ["Position", "approximate, drawn from the nomination"]]}
        sources.append(S.source("National Park Service", f"nrhp_locations layer {layer}", f"{BASE}{layer}", "US Government work: no licence stated by the service",
                                TEXT, n=len(rows)))
    out = S.section(site, bb, ["nrhp"], list(feats.values()))
    out["points"] = [p for p in out["points"] if p["in_bbox"]]
    return {**out, "sources": sources, "attribution": {"nrhp": TEXT}, "left_out": {k: len(v) for k, v in left.items()},
            "caveat": "Positions are approximate. A property not shown may still be eligible for the Register.",
            "labels": {"DATA": ["listed properties: names, dates and approximate positions"]}}
