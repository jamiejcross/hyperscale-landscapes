"""Who lives round a Scottish site, and its community council (seven-layers
brief, C). Sources: docs/sources-stage0/C-community.md.

  * SIMD 2020v2 (Scottish Government), on 2011 data zones: the overall decile
    as a drape, with the overall and domain ranks as published. No composite
    of our own. The next SIMD is due on 28 January 2027 (EDITION below).
  * Mid-2024 population estimates (NRS), on 2022 data zones. The two sets of
    zones cannot be joined, so they stay apart.
  * Community council boundaries. The national file needs a Spatial Hub
    account, so it is read only from a copy the user has downloaded, named in
    COMMUNITY_COUNCILS_GEOJSON. North Ayrshire publishes its own. Elsewhere
    the section says the boundary is not here. Only the name, status, council
    and date are read: any contact field is dropped on reading.
"""
from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path

from . import DEFAULT_CACHE
from . import community as C
from . import site_layers as S
from .downloads import cached_file

SIMD = "https://maps.gov.scot/server/rest/services/ScotGov/PeopleSociety/MapServer/7"
ZONES_2022 = "https://maps.gov.scot/server/rest/services/ScotGov/StatisticalUnits/MapServer/10"
SAPE = "https://www.nrscotland.gov.uk/media/efyoyacy/sape-2024-22dz-data.xlsx"
SAPE_PAGE = "https://www.nrscotland.gov.uk/publications/small-area-population-estimates-mid-2024-2022-data-zones/"
N_AYRSHIRE = "https://www.maps.north-ayrshire.gov.uk/arcgis/rest/services/AGOL/Open_Data_Portal/MapServer/9"
SPATIAL_HUB = "https://data.spatialhub.scot/dataset/community_council_boundaries-is"
EDITION = {"name": "SIMD 2020v2", "zones": "2011 data zones", "of": 6976, "published": "2020-01-28", "revised": "2021-10-04"}
RANKS = {"incrankv2": "Income", "emprank": "Employment", "hlthrank": "Health", "edurank": "Education, skills and training",
         "gaccrank": "Access to services", "crimerank": "Crime", "houserank": "Housing"}
OGL = "Open Government Licence v3.0"
SIMD_TEXT = "Scottish Index of Multiple Deprivation 2020v2: Copyright Scottish Government, contains Ordnance Survey data © Crown copyright and database right 2021."
POP_TEXT = "Population: Copyright National Records of Scotland, contains Ordnance Survey data © Crown copyright and database right 2026."
CC_TEXT = {"na": "Community councils: North Ayrshire Council. Contains OS data © Crown copyright and database right 2017.",
           "hub": "Community councils: Improvement Service, Open Government Licence v3.0."}
ACTIVE = {"yes": "active", "active": "active", "1": "active", "y": "active", "no": "not active", "not active": "not active", "0": "not active", "n": "not active", "disbanded": "disbanded"}
NO_COUNCIL = "Community council boundary: not included for this site. The national file needs a free Spatial Hub account; the local authority keeps the list of community councils."


def population_2024(cache_dir) -> dict[str, int]:
    """{2022 data zone: people, mid-2024}, from the NRS workbook (9 MB, read once and kept)."""
    import xml.etree.ElementTree as ET
    d = Path(cache_dir) / "nrs"
    small = d / "sape-2024-persons.json"
    if small.exists():
        return json.loads(small.read_text())
    x = d / "sape-2024-22dz-data.xlsx"
    cached_file(SAPE, x, "NRS population estimates")
    out = parse_population(x, ET)
    tmp = small.with_suffix(f".{os.getpid()}.part")
    tmp.write_text(json.dumps(out))
    tmp.replace(small)
    return out


def parse_population(path, ET) -> dict[str, int]:
    N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(path) as z:
        strings = ["".join(t.text or "" for t in si.iter(N + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        rid = next(s.get(R) for s in ET.fromstring(z.read("xl/workbook.xml")).iter(N + "sheet") if s.get("name") == "2024")
        target = next(r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")) if r.get("Id") == rid)
        out, head = {}, None
        with z.open("xl/" + target.lstrip("/").removeprefix("xl/")) as f:      # streamed: 74 MB of XML
            for _, r in ET.iterparse(f):
                if r.tag != N + "row":
                    continue
                v = {}
                for c in list(r)[:8]:
                    e = c.find(N + "v")
                    if e is not None:
                        v[re.sub(r"\d", "", c.get("r"))] = strings[int(e.text)] if c.get("t") == "s" else e.text
                r.clear()
                if head is None:
                    if v.get("A") == "Data zone code":
                        head = {h: k for k, h in v.items()}
                        if not {"Sex", "Total population"} <= set(head):
                            raise RuntimeError(f"NRS workbook: unexpected columns {sorted(head)}")
                elif v.get(head["Sex"]) == "Persons":
                    out[v["A"]] = int(float(v[head["Total population"]]))
    if len(out) < 7000:
        raise RuntimeError(f"NRS workbook: only {len(out)} data zones read")
    return out


def hub_councils(path: str, bb) -> list[dict]:
    """Community councils from a GeoJSON downloaded from the Spatial Hub, in
    lon/lat or BNG. Only cc_name, active, local_authority and sh_date_uploaded are read."""
    from shapely.geometry import shape
    out = []
    for i, f in enumerate(json.loads(Path(path).read_text())["features"]):
        if not f.get("geometry"):
            continue
        g, p = S.valid(shape(f["geometry"])), f["properties"]
        g = S.bng_to_app(g, bb) if abs(g.bounds[1]) > 90 else S.lonlat_to_app(g, bb)
        out.append(council(p.get("cc_name"), p.get("active"), g, f"hub-{i}", [["Local authority", S.clean(p.get("local_authority"))], ["Date on the record", S.clean(p.get("sh_date_uploaded"))]]))
    return out


def council(name, active, g, key, more=()) -> dict:
    name = re.sub(r"\s+Community Council$", "", S.title(name), flags=re.I)
    status = ACTIVE.get((S.clean(active) or "").lower(), "not stated")
    return {"type": "council", "id": key, "name": f"{name} Community Council", "geom": S.valid(g), "status": status, "fields": [["Status", status], *more]}


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None, population=None) -> dict:
    bb = site["properties"]["model_bbox"]
    c = S.client(cache_dir, "community_uk_v1", "Scottish statistics", transport)
    red, _ = S.site_shape(site, bb)
    geom = lambda f: S.valid(S.bng_to_app(S.valid(S.esri_shape(f)), bb))        # noqa: E731
    env, wide = S.bng_envelope(bb, S.APRON_M), S.bng_envelope(bb, S.SEARCH_M + 1000)

    # -- deprivation
    rows, _ = c.query(SIMD, env, extra={"outFields": "datazone,dzname,laname,rankv2,decilev2," + ",".join(RANKS), "geometryPrecision": 1})
    simd = [{"c": int(a["decilev2"]), "id": a["datazone"], "name": a["dzname"], "council": a["laname"], "rank": int(a["rankv2"]),
             "ranks": {RANKS[k]: a[k] for k in RANKS}, "geom": geom(f)} for f in rows for a in [f["attributes"]]]
    here = C.holding(red, simd)
    sources = [S.source("Scottish Government", f"{EDITION['name']} ({EDITION['zones']})", SIMD, OGL, SIMD_TEXT, n=len(rows), published=EDITION["published"], revised=EDITION["revised"])]

    # -- population
    pop = population if population is not None else population_2024(cache_dir)
    rows, _ = c.query(ZONES_2022, wide, extra={"outFields": "dzcode,dzname", "geometryPrecision": 1})
    zones = [{"id": a["dzcode"], "name": a["dzname"], "pop": pop[a["dzcode"]], "geom": geom(f)} for f in rows for a in [f["attributes"]]]
    sources += [S.source("National Records of Scotland", "Small area population estimates, mid-2024 (2022 data zones)", SAPE, OGL, POP_TEXT, published="2026-09-01", page=SAPE_PAGE),
                S.source("Scottish Government", "2022 data zone boundaries", ZONES_2022, "Open Government Licence v3.0 (from the ArcGIS Online item: to verify)", POP_TEXT, n=len(rows))]

    # -- community councils
    councils, how = [], None
    path = os.environ.get("COMMUNITY_COUNCILS_GEOJSON")
    if path:
        councils, how = hub_councils(path, bb), "hub"
        sources.append(S.source("Improvement Service", "Community Council Boundaries - Scotland", SPATIAL_HUB, OGL, CC_TEXT["hub"], n=len(councils)))
    elif here and here["council"] == "North Ayrshire":
        rows, _ = c.query(N_AYRSHIRE, S.bng_envelope(bb, S.SEARCH_M), extra={"outFields": "CC_NAME,ACTIVE,OBJECTID"})
        councils, how = [council(a["CC_NAME"], a["ACTIVE"], geom(f), str(a["OBJECTID"])) for f in rows for a in [f["attributes"]]], "na"
        sources.append(S.source("North Ayrshire Council", "Community Councils", N_AYRSHIRE, OGL, CC_TEXT["na"], n=len(rows)))
    mine = C.holding(red, councils)
    out = S.section(site, bb, ["council"] if how else [], councils, arrows=set())
    if mine:
        note = {"active": "", "not stated": " Its status is not stated."}.get(mine["status"], f" It is recorded as {mine['status']}.")
        statement = f"This site is in the area of {mine['name']}.{note}"
    elif how:
        statement = "The boundary data puts this site in no community council's area. The publisher warns of gaps between areas: ask the local authority."
    else:
        statement = NO_COUNCIL
    on = [z for z in simd if C.share_on_model(z["geom"], bb) > 0]
    return {**out, "statement": statement, "council": mine["name"] if mine else None,
            "deprivation": {"edition": EDITION["name"], "zones": EDITION["zones"], "of": EDITION["of"], "rank_note": "1 is the most deprived",
                            "site": here and {k: here[k] for k in ("id", "name", "council", "rank", "ranks")} | {"decile": here["c"]},
                            "areas": [{"id": z["id"], "name": z["name"], "council": z["council"], "rank": z["rank"], "decile": z["c"], "ranks": list(z["ranks"].values()),
                                       "share": C.share_on_model(z["geom"], bb), "full": C.outline(z["geom"], bb)} for z in sorted(simd, key=lambda z: z["rank"])],
                            "domains": list(RANKS.values())},
            "population": {"year": "mid-2024", "zones": "2022 data zones", "within": C.radii(red, zones), "method": "area weighted",
                           "areas": [{"id": z["id"], "name": z["name"], "people": z["pop"], "share": s} for z in zones for s in [C.share_on_model(z["geom"], bb)] if s > 0]},
            "drapes": {"simd": {"classes": S.class_drape(bb, on), "note": f"{EDITION['name']}, by {EDITION['zones'][:4]} data zone. A decile describes an area, not the people in it."}},
            "sources": sources, "attribution": {"simd": f"{SIMD_TEXT} {POP_TEXT}", **({"council": CC_TEXT[how]} if how else {})},
            "labels": {"DATA": ["deprivation ranks", "population of each data zone", "community council boundaries"], "MODELLED": ["population within a distance (area weighted)"],
                       "ASSUMED": ["the distances 1, 2 and 5 km"]}}
