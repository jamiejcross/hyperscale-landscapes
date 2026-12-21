"""The electricity grid round a Scottish site: substations (OpenStreetMap),
the connection queue (NESO's TEC and Embedded registers) and, in SP Energy
Networks' area, the supply point that feeds the site and last year's demand
offers. Sources: docs/sources-stage0/A-grid.md.

Not here: headroom (the operators' figures need a sign-in, or state no
licence) and transmission demand (NESO keeps no public register of it). The
layer says so. The registers' customer names are not kept.
"""
from __future__ import annotations

from . import DEFAULT_CACHE
from . import grid as G
from . import network_osm as N
from . import site_layers as S

NESO = "https://api.neso.energy/api/3/action/datastore_search?resource_id={}&limit=10000"
TEC, EMBEDDED = "17becbab-e3e8-473f-b303-3806f43a6a10", "68b6f3a1-e1bf-403b-9062-0269fc758d77"
SPEN = "https://spenergynetworks.opendatasoft.com/api/explore/v2.1/catalog/datasets/{}/exports/{}"
AREAS, OFFERS = SPEN.format("spd-dfes-substation-polygons-gsp", "geojson"), SPEN.format("spd-ltds-appendix-6-connection-activity-table-6", "json")
NESO_TEXT = "Connection queue: Supported by National Energy SO Open Data."
SPEN_TEXT = "Supply areas and connection offers: contains SP Energy Networks data, CC BY 4.0."
# NESO renames two columns on 29 December 2026: either name is read, anything else stops the bake
COLUMNS = {"name": ("Project Name",), "site": ("Connection Site",), "stage": ("Stage",), "connected": ("MW Connected",), "mw": ("Cumulative Total Capacity (MW)", "MW Cumulative Total Capacity"),
           "from": ("MW Effective From",), "status": ("Project Status",), "host": ("HOST TO",), "kind": ("Plant Type",), "id": ("Project ID",), "gate": ("Gate",)}
HOSTS = ("SPT", "SHET")
NO_DEMAND = "Large new demand, such as data centres, is not in these registers: the system operator keeps no public list of it."
NO_HEADROOM = "Spare capacity (headroom) is not shown: the network operators' figures need an account, or state no licence."


def read_register(d: dict, name: str) -> list[dict]:
    """One entry per project (its stages kept), from a NESO datastore reply."""
    r = d["result"]
    have = {f["id"] for f in r["fields"]}
    col = {}
    for k, names in COLUMNS.items():
        col[k] = next((n for n in names if n in have), None)
        if col[k] is None:
            raise RuntimeError(f"NESO {name}: no column {' or '.join(names)}; found {sorted(have)}")
    if len(r["records"]) < r["total"]:
        raise RuntimeError(f"NESO {name}: {len(r['records'])} of {r['total']} rows")
    by: dict = {}
    for row in r["records"]:
        v = {k: row.get(c) for k, c in col.items()}
        if v["host"] in HOSTS:
            by.setdefault(v["id"], []).append(v)
    out = []
    for rows in by.values():
        rows.sort(key=lambda v: v["mw"] or 0)
        top = rows[-1]
        gate = {"1": "Gate 1", "2": "Gate 2"}.get(str(top["gate"] or "").split(".")[0], "not stated")
        out.append({"name": S.clean(top["name"]), "at": S.clean(top["site"]), "mw": float(top["mw"] or 0), "side": "generation", "kind": S.clean(top["kind"]), "status": S.clean(top["status"]), "date": S.clean(top["from"]),
                    "gate": gate, "built": top["status"] == "Built", "register": name,
                    **({"stages": [{"mw": float(v["mw"] or 0), "date": S.clean(v["from"]), "status": S.clean(v["status"])} for v in rows]} if len(rows) > 1 else {})})
    return out


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None, osm=None) -> dict:
    from shapely.geometry import shape
    bb = site["properties"]["model_bbox"]
    c = S.client(cache_dir, "grid_uk_v1", "grid registers", transport)
    osm = osm or N.fetch(site, "power", N.GRID_M, cache_dir)
    subs = G.substations(osm, bb)
    entries = read_register(c.get_json(NESO.format(TEC)), "TEC register") + read_register(c.get_json(NESO.format(EMBEDDED)), "Embedded Register")
    named: dict = {}
    for s in sorted(subs, key=lambda s: s["kv"]):          # of two with one name, the higher voltage
        if s["named"]:
            named[G.norm(s["name"])] = s
    out = G.section(site, bb, subs, entries, lambda e: named.get(G.norm(e["at"])))
    red, _ = S.site_shape(site, bb)
    supply = None
    for f in c.get_json(AREAS)["features"]:
        if f.get("geometry") and S.valid(S.lonlat_to_app(shape(f["geometry"]), bb)).covers(red.centroid):
            gsp = f["properties"]["gsp"]
            rows = [r for r in c.get_json(OFFERS) if r["grid_supply_point"] == gsp]
            sub = named.get(G.norm(gsp))
            where = S.direction(red, sub["geom"]) if sub else None
            num = lambda k: sum(r.get(k) or 0 for r in rows)        # noqa: E731
            supply = {"name": S.title(gsp), "operator": "SP Energy Networks", **({"m": round(where[0]), "bearing": round(where[1])} if where else {}),
                      "offers": {"demand": {"number": int(num("demand_total_number_received_in_previous_year")), "mw": round(num("demand_total_capacity_received_in_previous_year"), 1)}} if rows else None}
            break
    sources = [N.source(osm, "Substations", len(subs)),
               S.source("National Energy System Operator", "Transmission Entry Capacity (TEC) register", NESO.format(TEC), "NESO Open Data Licence", NESO_TEXT, published="2026-12-17"),
               S.source("National Energy System Operator", "Embedded Register (Scotland)", NESO.format(EMBEDDED), "NESO Open Data Licence", NESO_TEXT, published="2026-12-17")]
    if supply:
        sources += [S.source("SP Energy Networks", "Grid supply point areas (DFES)", AREAS, "CC BY 4.0", SPEN_TEXT, published="2026-05-20"),
                    S.source("SP Energy Networks", "LTDS Appendix 6: connection activity", OFFERS, "CC BY 4.0", SPEN_TEXT, published="2026-11-30")]
    text = f"{NESO_TEXT} {SPEN_TEXT if supply else ''} Substations: {N.TEXT}".replace("  ", " ")
    return {**out, "supply": supply, "register": "NESO's TEC and Embedded registers", "unplaced": len(entries) - out["totals"]["entries"], "site_match": [], "demand_listed": False, "statement": f"{NO_DEMAND} {NO_HEADROOM}",
            "sources": sources, "attribution": {"high": text, "primary": text},
            "labels": {"DATA": ["substation positions (OpenStreetMap)", "supply areas"], "REPORTED": ["queue MW, status and dates, as the registers give them"], "ASSUMED": [f"{N.GRID_M // 1000} km search radius", "queue entries placed by the name of the connection point"]}}
