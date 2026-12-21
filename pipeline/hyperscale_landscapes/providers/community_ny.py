"""Who lives round a New York site, and its town (seven-layers brief, C).
Sources: docs/sources-stage0/C-community.md.

  * Disadvantaged Communities, Version 1.0 (2023), by 2019 census tract. New
    York adopted Version 2.0 in February 2025 and no open map file of it was
    found, so the layer says it is superseded wherever it shows.
  * Population by census block group (ACS 2020-2024), with margins of error.
  * Towns, cities and villages (Census Bureau). New York has no community
    councils. Reservations in the same Census layer are never read here: the
    Indigenous-territory rule has its own source (indigenous.py).

DEC's Potential Environmental Justice Areas are left out: DEC's conditions do
not allow secondary distribution.
"""
from __future__ import annotations

import json
import os
import urllib.parse
from pathlib import Path

from . import DEFAULT_CACHE
from . import community as C
from . import site_layers as S
from .downloads import cached_file

DAC = "https://data.ny.gov/resource/2e6c-s6fp.json"
ACS = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b01003.dat"
BLOCK_GROUPS = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_ACS2024/MapServer/10"
PLACES = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Places_CouSub_ConCity_SubMCD/MapServer/"
KINDS = {"43": ("town", "Town"), "25": ("town", "City"), "47": ("village", "Village")}     # Census legal/statistical area codes; nothing else is kept
PD = "US Government work, public domain"
DAC_TEXT = "Disadvantaged Communities 2023 (Version 1.0): NYSERDA and the Climate Justice Working Group, via data.ny.gov."
ACS_TEXT = "Population: U.S. Census Bureau, 2020–2024 American Community Survey 5-Year Estimates, table B01003."
TOWN_TEXT = "Municipal boundaries: U.S. Census Bureau."
DAC_NOTE = ("Version 1.0 (2023), superseded: New York adopted Version 2.0 on 11 February 2025, changing 593 of 5,411 tracts. No open map file of Version 2.0 was found, "
            "so do not read this as a tract's current status.")


def population_acs(cache_dir) -> dict[str, list[int]]:
    """{block group GEOID: [people, margin of error]} for New York State."""
    d = Path(cache_dir) / "census"
    small = d / "acs2024-b01003-ny.json"
    if small.exists():
        return json.loads(small.read_text())
    f = d / "acsdt5y2024-b01003.dat"
    cached_file(ACS, f, "American Community Survey")
    out = parse_acs(f.read_text().splitlines())
    if len(out) < 15000:
        raise RuntimeError(f"ACS file: only {len(out)} New York block groups read")
    tmp = small.with_suffix(f".{os.getpid()}.part")
    tmp.write_text(json.dumps(out))
    tmp.replace(small)
    return out


def parse_acs(lines) -> dict[str, list[int]]:
    if lines[0].split("|")[:3] != ["GEO_ID", "B01003_E001", "B01003_M001"]:
        raise RuntimeError(f"ACS file: unexpected columns {lines[0]}")
    out = {}
    for ln in lines[1:]:
        g, e, m = ln.split("|")[:3]
        if g.startswith("1500000US36"):
            out[g[9:]] = [int(e), max(0, int(m or 0))]          # a negative margin is a Census code for "none"
    return out


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None, population=None) -> dict:
    from shapely.geometry import shape
    S.guard_us(site)
    bb = site["properties"]["model_bbox"]
    c = S.client(cache_dir, "community_ny_v1", "New York statistics", transport)
    red, _ = S.site_shape(site, bb)
    geom = lambda f: S.valid(S.lonlat_to_app(S.valid(S.esri_shape(f)), bb))        # noqa: E731
    w, s, e, n = S.lonlat_envelope(bb, S.APRON_M)
    far = S.lonlat_envelope(bb, S.SEARCH_M + 1000)

    q = {"$select": "geoid,dac_designation,county,city_town,percentile_rank_combined,the_geom", "$limit": 5000, "$order": "geoid",
         "$where": f"intersects(the_geom,'POLYGON(({w:.6f} {s:.6f},{e:.6f} {s:.6f},{e:.6f} {n:.6f},{w:.6f} {n:.6f},{w:.6f} {s:.6f}))')"}
    rows = c.get_json(DAC + "?" + urllib.parse.urlencode(q))
    dac = [{"c": 1 if r["dac_designation"].startswith("Designated") else 2, "id": r["geoid"], "name": f"Census tract {r['geoid'][5:9].lstrip('0')}{'.' + r['geoid'][9:] if r['geoid'][9:] != '00' else ''}, {S.clean(r.get('county')) or ''} County",
            "rank": r.get("percentile_rank_combined"), "geom": S.valid(S.lonlat_to_app(S.valid(shape(r["the_geom"])), bb))} for r in rows]
    here = C.holding(red, dac)
    sources = [S.source("NYSERDA, via data.ny.gov", "Final Disadvantaged Communities (DAC) 2023, Version 1.0", DAC, "OPEN-NY Terms of Use", DAC_TEXT, n=len(rows), published="2023-10-11", superseded="2025-02-11")]

    pop = population if population is not None else population_acs(cache_dir)
    rows, _ = c.query(BLOCK_GROUPS, far, in_sr=4326, out_sr=4326, extra={"outFields": "GEOID,NAME", "geometryPrecision": 6})
    zones = [{"id": g, "name": f["attributes"]["NAME"], "pop": pop[g][0], "moe": pop[g][1], "geom": geom(f)} for f in rows for g in [f["attributes"]["GEOID"]] if g in pop]
    sources += [S.source("U.S. Census Bureau", "American Community Survey 2020–2024, table B01003", ACS, PD, ACS_TEXT, published="2026-01-29"),
                S.source("U.S. Census Bureau", "Block groups, ACS 2024", BLOCK_GROUPS, PD, ACS_TEXT, n=len(rows))]

    towns = {}
    for layer in (1, 4):
        rows, _ = c.query(PLACES + str(layer), S.lonlat_envelope(bb, S.SEARCH_M), in_sr=4326, out_sr=4326, extra={"outFields": "GEOID,BASENAME,LSADC", "geometryPrecision": 6})
        kept = 0
        for f in rows:
            a = f["attributes"]
            t, word = KINDS.get(str(a["LSADC"]), (None, None))
            name = t and f"{word} of {a['BASENAME']}"
            if not t or name in towns:          # a city is in both layers
                continue
            towns[name], kept = {"type": t, "id": str(a["GEOID"]), "name": name, "geom": geom(f), "fields": []}, kept + 1
        sources.append(S.source("U.S. Census Bureau", "County subdivisions" if layer == 1 else "Incorporated places", PLACES + str(layer), PD, TOWN_TEXT, n=kept))
    towns = list(towns.values())
    town, village = (C.holding(red, [t for t in towns if t["type"] == k]) for k in ("town", "village"))
    statement = (f"This site is in the {town['name']}" + (f" and the {village['name']}" if village else "") + ".") if town else "The site is in no town or city in the Census boundaries."
    out = S.section(site, bb, ["town", "village"], towns, arrows=set())
    on = [z for z in dac if C.share_on_model(z["geom"], bb) > 0]
    return {**out, "statement": statement, "council": town["name"] if town else None,
            "deprivation": {"edition": "Disadvantaged Communities, Version 1.0 (2023), superseded", "zones": "2019 census tracts",
                            "site": here and {"id": here["id"], "name": here["name"], "designated": here["c"] == 1},
                            "areas": [{"id": z["id"], "name": z["name"], "designated": z["c"] == 1, "percentile": z["rank"], "share": C.share_on_model(z["geom"], bb), "full": C.outline(z["geom"], bb)} for z in dac]},
            "population": {"year": "2020–2024 average", "zones": "census block groups", "within": C.radii(red, zones), "method": "area weighted",
                           "areas": [{"id": z["id"], "name": z["name"], "people": z["pop"], "moe": z["moe"], "share": s} for z in zones for s in [C.share_on_model(z["geom"], bb)] if s > 0]},
            "drapes": {"dac": {"classes": S.class_drape(bb, on), "note": DAC_NOTE}},
            "sources": sources, "attribution": {"dac": f"{DAC_TEXT} {ACS_TEXT}", "town": TOWN_TEXT, "village": TOWN_TEXT},
            "labels": {"DATA": ["Disadvantaged Community designations, Version 1.0", "population of each block group", "municipal boundaries"],
                       "MODELLED": ["population within a distance (area weighted)"], "ASSUMED": ["the distances 1, 2 and 5 km"]}}
