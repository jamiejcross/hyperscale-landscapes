"""The electricity grid round a New York site: substations (OpenStreetMap) and
the NYISO interconnection queue. Sources: docs/sources-stage0/A-grid.md.

NYISO's workbook is © NYISO: facts only are kept (project, MW, county, queue
position, status, point of interconnection), cited to the workbook and its
date (JC, 3 December 2026). Utilities' hosting capacity maps are left out:
none states a licence to reuse them.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import DEFAULT_CACHE
from . import grid as G
from . import network_osm as N
from . import site_layers as S
from .downloads import cached_file
from .xlsx import read_sheets, records

WORKBOOK = "https://www.nyiso.com/documents/20142/1407078/NYISO-Interconnection-Queue.xlsx"
WORKBOOK_DATE = "2026-12-11"        # Last-Modified of the copy read
TEXT = "Connection queue: facts from the NYISO Interconnection Queue workbook, 11 December 2026."
SHEETS = {"Load Projects": ("demand", {"q": "Queue Number", "name": "Project: Project Name", "mw": "Peak MW load", "kind": "End-Use", "county": "County", "at": "Points of Interconnection", "status": "Project Status #", "date": "Last Updated Date"}),
          "Interconnection Queue": ("generation", {"q": "Queue Pos.", "name": "Project Name", "mw": "SP (MW)", "kind": "Type/ Fuel", "county": "County", "at": "Points of Interconnection", "status": "Project Status #", "date": "Last Updated Date"}),
          "Cluster Projects": ("generation", {"q": "Queue Pos.", "name": "Project Name", "mw": "SP (MW)", "kind": "Type/ Fuel", "county": "County", "at": "Points of Interconnection", "status": "Project Status #", "date": "Last Updated Date"})}
FUEL = {"S": "Solar", "W": "Wind", "OSW": "Offshore wind", "ES": "Energy storage", "CR": "Co-located solar and storage", "NG": "Natural gas", "H": "Hydro", "AC": "AC transmission", "DC": "DC transmission", "L": "Load", "NU": "Nuclear",
        "DAT": "Data centre", "DAT-AI": "Data centre (AI)", "DAT-CM": "Data centre (cryptocurrency)"}
NO_HEADROOM = "Spare capacity (headroom) is not shown: no utility here states a licence to reuse its hosting capacity map."
# The queue positions of each site's own project, from docs/us-ny-register.md
OWN = {"cayuga-lansing": ("0850", "1683", "1733"), "tonawanda-coke": ("1726",), "lysander": ("1736",), "ilion-remington": ("1735", "1740"), "kenwood-albany": ("1754",)}
# The counties within about 15 km of each site. Names such as "Reynolds" recur across the State, so an entry must also be in one of these.
COUNTIES = {"cayuga-lansing": ("Tompkins", "Cayuga", "Seneca"), "tonawanda-coke": ("Erie", "Niagara", "Niagara Falls"), "lysander": ("Onondaga", "Oswego", "Cayuga"),
            "ilion-remington": ("Herkimer", "Oneida", "Otsego"), "kenwood-albany": ("Albany", "Rensselaer", "Greene", "Columbia", "Schenectady", "Saratoga")}
GENERIC = {"valley", "campus", "state campus"}      # matched only at the start of a line's end
STATUS = {"1": "scoping meeting pending", "2": "feasibility study pending", "3": "feasibility study in progress", "4": "impact study pending", "5": "impact study in progress", "6": "impact study approved", "7": "facilities study pending",
          "8": "cost allocation rejected, next study pending", "9": "facilities study in progress", "10": "cost allocation accepted, agreement in progress", "11": "agreement completed", "12": "under construction", "13": "in service for test",
          "14": "in service", "15": "partly in service"}
CLUSTER = {"1": "validated, scoping meeting pending", "2": "customer engagement window", "3": "phase 1 decision period", "4": "phase 1 study", "5": "phase 2 decision period", "6": "phase 2 study", "7": "final decision period"}
# Substations the map leaves unnamed, named from the queue's own connection point
UNNAMED = {"cayuga-lansing": ("Milliken", "OpenStreetMap gives no name. Taken as Milliken, the connection point the queue names at the former Cayuga (Milliken) power station.")}


def queue_id(q) -> str:
    q = str(q).strip().lstrip("Q").split(".")[0]
    return q.zfill(4) if q.isdigit() else q


def date(v):
    v = S.clean(v)
    if not v or not re.fullmatch(r"\d{5}(\.0+)?", v):
        return None
    return (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(v)))).isoformat()


def read_queue(sheets: dict) -> list[dict]:
    sheets, out = {k.strip(): v for k, v in sheets.items()}, []
    for sheet, (side, cols) in SHEETS.items():
        rows = records(sheets[sheet])
        missing = set(cols.values()) - set(rows[0])
        if missing:
            raise RuntimeError(f"NYISO workbook, {sheet}: no column {sorted(missing)}")
        for r in rows:
            v = {k: S.clean(r.get(c)) for k, c in cols.items()}
            try:
                mw = float(v["mw"])
            except (TypeError, ValueError):
                continue                        # the status key at the foot of the sheet
            if not v["at"]:
                continue
            q, st = queue_id(v["q"]), (v["status"] or "").split(".")[0].rstrip("C")
            if st == "0":                       # withdrawn
                continue
            words = (CLUSTER if sheet.startswith("Cluster") else {}).get(st) or STATUS.get(st)
            out.append({"name": v["name"], "at": v["at"], "mw": round(mw, 1), "side": side, "kind": FUEL.get(v["kind"], v["kind"]) or ("Load" if side == "demand" else None), "q": q, "county": S.title(v["county"]) if v["county"] else None,
                        "status": words, "date": date(v["date"]), "built": st == "14", "register": sheet})
    return out


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None, osm=None, sheets=None) -> dict:
    S.guard_us(site)
    sid, bb = site["properties"]["id"], site["properties"]["model_bbox"]
    osm = osm or N.fetch(site, "power", N.GRID_M, cache_dir)
    names = {}
    if sid in UNNAMED:
        red, _ = S.site_shape(site, bb)
        bare = [s for s in G.substations(osm, bb) if not s["named"] and s["type"] == "high"]
        near = min(bare, key=lambda s: red.distance(s["geom"]), default=None)
        if near and red.distance(near["geom"]) < 1500:
            names[near["id"]] = UNNAMED[sid]
    subs = G.substations(osm, bb, names)
    if sheets is None:
        f = Path(cache_dir) / "nyiso" / "NYISO-Interconnection-Queue.xlsx"
        cached_file(WORKBOOK, f, "NYISO workbook")
        sheets = read_sheets(str(f))
    entries = read_queue(sheets)
    named = {}
    for s in sorted(subs, key=lambda s: s["kv"]):
        if s["named"] and s["kv"] >= 34 and len(G.norm(s["name"])) >= 4:
            named[G.norm(s["name"])] = s

    def place(e):            # a line between two substations: the first of them that is mapped here
        county = re.sub(r" county$", "", (e["county"] or "").lower())
        if not any(c.lower() in county for c in COUNTIES.get(sid, ())):
            return None
        at = f" {G.norm(e['at'])} "
        ends = [f"{G.norm(p)} " for p in re.split(r"\s*(?:[-,/&?]|\bto\b|\band\b)\s*", e["at"].lower())]
        hits = [(at.index(f" {n} "), s) for n, s in named.items() if f" {n} " in at and (n not in GENERIC or any(p.startswith(f"{n} ") for p in ends) or f"{n} " == at[1:])]
        return min(hits, key=lambda h: (-h[1]["kv"] // 100, h[0]))[1] if hits else None
    own = [e for e in entries if e["q"] in OWN.get(sid, ())]
    for e in own:
        e["own"] = True
    out = G.section(site, bb, subs, entries, place)
    return {**out, "supply": None, "register": "the NYISO interconnection queue", "unplaced": None, "site_match": [{k: e[k] for k in ("q", "name", "mw", "at", "status", "kind")} for e in own], "statement": NO_HEADROOM,
            "sources": [N.source(osm, "Substations", len(subs)), S.source("New York Independent System Operator", "NYISO Interconnection Queue workbook", WORKBOOK, "© NYISO: facts only (JC, 3 December 2026)", TEXT, published=WORKBOOK_DATE)],
            "attribution": {"high": f"{TEXT} Substations: {N.TEXT}", "primary": f"{TEXT} Substations: {N.TEXT}"},
            "labels": {"DATA": ["substation positions (OpenStreetMap)"], "REPORTED": ["queue MW, status and dates, as the workbook gives them"], "ASSUMED": [f"{N.GRID_M // 1000} km search radius", "queue entries placed by the name of the connection point"]}}
