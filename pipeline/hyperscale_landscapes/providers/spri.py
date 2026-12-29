"""Scottish Pollutant Release Inventory (SPRI) sites round a model, joined to
SEPA's authorised sites (docs/claude-code-prompt-pollution.md, Stage 1).

SPRI holds what operators of SEPA-regulated industrial sites REPORT each year:
releases to air, water and waste water, and off-site waste transfers. Only
releases above a pollutant's reporting threshold must be quantified ("ART");
"BRT" rows are below the threshold (a figure is optional), "NE" means not
emitted. A site that is missing, or a pollutant that is missing, is not a
zero. Radioactive releases are in MBq, not kg; waste transfers are in tonnes.

Sources (checked 2 Dec 2026):

  * the yearly "Scottish Pollutant Release Inventory <year> - Full data" Excel
    workbooks on SEPA's publications page (FILES). 2025 (released 17 Nov
    2026) is the latest; 2024 was published only as an interactive dashboard,
    with no full-data file, so it is recorded as a gap. Every return carries
    the site's British National Grid coordinates (SITE_X_COORD/SITE_Y_COORD),
    so no geocoding is needed. The workbooks carry no SEPA authorisation
    number: sites are keyed by SPRI's own NIC.
  * SEPA's authorised sites (ArcGIS REST, Open/Utility_and_Governmental_
    Services): the industrial, waste, water and radioactive-substances permit
    layers (PERMIT_LAYERS; ids found by name: 420, 416, 414 and 422 on 2 Dec
    2026), for the regime and the authorisation number. With no shared key,
    an SPRI site is joined to the nearest permit within JOIN_RADIUS_M
    (ASSUMED) whose holder shares at least NAME_MATCH of its words with the
    SPRI operator (place names and words such as "Limited" are ignored), or
    whose description shares at least two words with the SPRI site name.
    Nothing is joined by distance alone: a wrong regime is worse than none.
    Industrial permits (PPC Part A/B, EASR) in the area with no SPRI site
    joined to them are listed as "regulated, no SPRI return".

Pins are placed at SPRI's own coordinates ("spri_coordinates", REPORTED);
only a site with no usable coordinates falls back to its joined permit's
position ("authorised_site"). Nothing is placed by address geocoding.

    python -m hyperscale_landscapes.providers.spri larbert
    python -m hyperscale_landscapes.providers.spri --report       # all sites
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import defaultdict
from pathlib import Path

from . import DEFAULT_CACHE
from .arcgis import Client, bng_envelope, transformer
from .downloads import cached_file
from .xlsx import read_sheets, records

PUBLICATIONS = "https://beta.sepa.scot/topics/environmental-data-and-reporting/spri/spri-publications/"
MEDIA = "https://beta.sepa.scot/media/"
FILES = {     # year -> path under MEDIA (from the publications page, 2 Dec 2026)
    2025: "wkgnzp4a/scottish-pollutant-release-inventory-2025-full-data.xlsx",
    2023: "w1vdlsj2/scottish-pollutant-release-inventory-2023-full-data.xlsx",
    2022: "ljzjtkjx/scottish-pollutant-release-inventory-2022-full-data.xlsx",
    2021: "ncnpfgyn/scottish-pollutant-release-inventory-2021-full-data.xlsx",
    2020: "lugbgzfq/scottish-pollutant-release-inventory-2020-full-data.xlsx",
}
MISSING_YEARS = {2024: "published only as an interactive dashboard (https://shiny.data.gov.scot/sepa/spri/); "
                       "no full-data file"}
LATEST_YEAR = max(FILES)

PERMITS_SERVICE = "https://map.sepa.org.uk/server/rest/services/Open/Utility_and_Governmental_Services/MapServer"
PERMIT_LAYERS = ["Industrial Activities - Permit", "Waste - Permit", "Water - Permit",
                 "Radiactive Substances - Permit"]      # sic: SEPA's spelling
INDUSTRIAL_LAYER = PERMIT_LAYERS[0]

BUFFER_M = 2000.0           # ASSUMED: SPRI sites this far beyond the model edge are kept
JOIN_RADIUS_M = 500.0       # ASSUMED: furthest a permit can be from an SPRI site and still be joined by name
NAME_MATCH = 0.5            # ASSUMED: share of the shorter name's words (operator vs holder) that must be shared
CACHE_VERSION = "v1"
M_PER_DEG_LAT = 111_320.0   # as web/js/geo.js
LICENCE_STATUS = ("confirmed by JC, 20 Dec 2026: Open Government Licence (SEPA's SPRI ATOM feeds, 2018); the "
                  "workbooks carry no licence statement of their own")
PERMITS_LICENCE_STATUS = ("confirmed by JC, 20 Dec 2026: used with attribution; the service's copyright text is "
                          "'© Scottish Environment Protection Agency'")
RELEASE_COLUMNS = ["year", "medium", "pollutant", "flag", "quantity", "unit", "accidental_kg", "measurement"]
STOP = set("ltd limited plc llp the and site works plant scotland scottish group company uk holdings services "
           "facility energy road street estate park industrial unit".split())


# ---------------------------------------------------------------- workbooks

def _norm(h: str) -> str:
    return re.sub(r"[^A-Z0-9/]+", "_", (h or "").strip().upper()).strip("_")


def _num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def parse_workbook(sheets: dict, year: int) -> tuple[dict, list]:
    """One year's workbook -> ({nic: site}, [release rows as RELEASE_COLUMNS lists]).
    Header spellings differ between years (Returns/Sites, ART/BRT/NE/NA,
    TOTAL_RELEASE/TOTAL RELEASE, UNITS/Unit); all are normalised."""
    def recs(name):
        return [{_norm(k): v for k, v in r.items()} for r in records(sheets.get(name) or [])]
    sites = {}
    for r in recs("Returns") or recs("Sites"):
        nic = (r.get("NIC") or "").strip()
        if not nic:
            continue
        e, n = _num(r.get("SITE_X_COORD")), _num(r.get("SITE_Y_COORD"))
        ok = e is not None and n is not None and 0 < e < 700_000 and 500_000 < n < 1_250_000    # Scotland in BNG
        sites[nic] = {"nic": nic, "name": (r.get("SITE_NAME") or "").strip(), "address": (r.get("SITE_ADDRESS") or "").strip(),
                      "postcode": (r.get("SITE_POST_CODE") or "").strip(), "operator": (r.get("COMPANY_NAME") or "").strip(),
                      "company_no": (r.get("COMPANY_REGISTERED_NUMBER") or "").strip() or None,
                      "activity_code": (r.get("ACTIVITY_CODE") or "").strip(),
                      "activity": re.sub(r"\s+", " ", (r.get("ACTIVITY_CODE_DESCRIPTION") or "")).strip(),
                      "bng": [round(e, 1), round(n, 1)] if ok else None, "year": year}
    rows = []
    for r in recs("Pollutants"):
        flag_key = next((k for k in r if k.startswith("ART/BRT")), None)
        flag = (r.get(flag_key) or "").strip().upper() if flag_key else ""
        # 2020-21 spell the flags out
        flag = {"ABOVE REPORTING THRESHOLD": "ART", "BELOW REPORTING THRESHOLD": "BRT",
                "NOT EMITTED": "NE", "NOT APPLICABLE": "NA"}.get(flag, flag)
        if flag in ("NE", "NA"):
            continue                       # not emitted / not applicable: no release
        q = _num(r.get("TOTAL_RELEASE"))
        unit = (r.get("UNIT") or r.get("UNITS") or "").strip()
        unit = "MBq" if "becquerel" in unit.lower() else "kg" if unit.lower().startswith("kilo") else unit
        rows.append([r.get("NIC", "").strip(), year, (r.get("MEDIUM") or "").strip(), (r.get("POLLUTANT_NAME") or "").strip(),
                     flag or None, q, unit, _num(r.get("ACCIDENTAL_RELEASE")), (r.get("MEASUREMENT") or "").strip() or None])
    for r in recs("Waste"):
        q = _num(r.get("QUANTITY"))
        kind = f"{(r.get('WASTE_TYPE') or '').strip()} waste, {(r.get('TRANSFER_TYPE') or '').strip().lower()}".strip(", ")
        rows.append([r.get("NIC", "").strip(), year, "Waste transfer", kind, "ART", q, "tonnes", None,
                     (r.get("MEASUREMENT_CODE") or "").strip() or None])
    return sites, rows


def load_years(cache_dir: Path = DEFAULT_CACHE, years=None) -> dict:
    """{year: {"file": record, "sites": {...}, "rows": [...]}} for each year,
    downloading each workbook once into the cache."""
    out = {}
    for y in sorted(years or FILES):
        rec = cached_file(MEDIA + FILES[y], Path(cache_dir) / "spri" / f"spri-{y}-full-data.xlsx", "SEPA SPRI")
        sites, rows = parse_workbook(read_sheets(Path(cache_dir) / "spri" / rec["file"]), y)
        out[y] = {"file": {**rec, "page": PUBLICATIONS}, "sites": sites, "rows": rows}
    return out


# ---------------------------------------------------------------- frames

def app_frame(bb: dict):
    mlon = M_PER_DEG_LAT * math.cos(math.radians((bb["min_lat"] + bb["max_lat"]) / 2))
    W, H = (bb["max_lon"] - bb["min_lon"]) * mlon, (bb["max_lat"] - bb["min_lat"]) * M_PER_DEG_LAT

    def place(e: float, n: float) -> dict:
        lon, lat = transformer(27700, 4326).transform(e, n)
        x, y = (lon - bb["min_lon"]) * mlon, (lat - bb["min_lat"]) * M_PER_DEG_LAT
        dx, dy = max(0.0, -x, x - W), max(0.0, -y, y - H)
        return {"lonlat": [round(lon, 6), round(lat, 6)], "app": [round(x, 1), round(y, 1)],
                "in_bbox": dx == 0 and dy == 0, "outside_m": round(math.hypot(dx, dy), 1),
                "bearing_deg": round(math.degrees(math.atan2(x - W / 2, y - H / 2)) % 360, 1)}
    return place, W, H


def name_words(*texts: str) -> set:
    w = set()
    for t in texts:
        w |= {x for x in re.findall(r"[a-z0-9]+", (t or "").lower()) if len(x) >= 3 and x not in STOP}
    return w


def name_score(a: set, b: set) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def join_permits(spri_sites: list[dict], permits: list[dict]) -> dict:
    """{nic: (permit, distance_m, method)} for the SPRI sites that join a
    permit within JOIN_RADIUS_M: one whose holder matches the SPRI operator
    by name, else one whose description shares two or more words with the
    SPRI site name (less the words of its address); nearest first."""
    out = {}
    for s in spri_sites:
        if not s.get("bng"):
            continue
        # site-name words, less the place words of the SPRI address (street, town)
        op, sn = name_words(s["operator"]), name_words(s["name"]) - name_words(s.get("address", ""), s.get("postcode", ""))
        best = None
        for p in permits:
            d = math.hypot(p["bng"][0] - s["bng"][0], p["bng"][1] - s["bng"][1])
            if d > JOIN_RADIUS_M:
                continue
            by_op = name_score(op, name_words(p["holder"])) >= NAME_MATCH
            by_site = len(sn & name_words(p["description"])) >= 2
            if not (by_op or by_site):
                continue
            key = (by_op, by_site, -d)          # an operator match outranks a site-name match
            if best is None or key > best[0]:
                best = (key, p, d, "operator and site name" if by_op and by_site else "operator name" if by_op else "site name")
        if best:
            out[s["nic"]] = (best[1], round(best[2], 1), best[3])
    return out


# ---------------------------------------------------------------- permits

def _client(cache_dir: Path) -> Client:
    return Client(Path(cache_dir) / f"sepa_permits_{CACHE_VERSION}.jsonl", "SEPA authorised sites", max_in_flight=8)


def permit_layers(client: Client) -> list[dict]:
    """The permit layers, found by name (ids are never assumed)."""
    layers = {l.get("name"): l for l in client.get_json(PERMITS_SERVICE + "/layers?f=json").get("layers", [])}
    out = []
    for name in PERMIT_LAYERS:
        lyr = layers.get(name)
        if not lyr:
            raise RuntimeError(f"SEPA authorised sites: no layer named {name!r}")
        out.append({"id": lyr["id"], "name": name, "url": f"{PERMITS_SERVICE}/{lyr['id']}", "copyright": lyr.get("copyrightText")})
    return out


def permits_in(envelope, client: Client, layer: dict) -> list[dict]:
    feats, _ = client.query(layer["url"], envelope, extra={"outFields": "authorisation_no,authorisation_holder,"
                            "authorisation_activity,authorisation_level,authorisation_description,authorisation_status,"
                            "representative_ngr,easting,northing"})
    out = []
    for f in feats:
        a, g = f.get("attributes", {}), f.get("geometry") or {}
        e, n = g.get("x", a.get("easting")), g.get("y", a.get("northing"))
        if e is None or n is None:
            continue
        ngr = (a.get("representative_ngr") or "").strip()
        digits = len(re.sub(r"\D", "", ngr)) // 2
        out.append({"layer": layer["name"], "authorisation_no": a.get("authorisation_no"), "holder": (a.get("authorisation_holder") or "").strip(),
                    "level": a.get("authorisation_level"), "activity": a.get("authorisation_activity"),
                    "description": re.sub(r"\s+", " ", a.get("authorisation_description") or "").strip(),
                    "status": a.get("authorisation_status"), "ngr": ngr or None,
                    "ngr_precision_m": 10 ** (5 - digits) if 1 <= digits <= 5 else None,
                    "bng": [round(float(e), 1), round(float(n), 1)]})
    return out


DC_WORDS = re.compile(r"data\s*cent(re|er)|datacent", re.I)


# ---------------------------------------------------------------- the section

def section(site: dict, years: dict, client: Client, buffer_m: float = BUFFER_M) -> dict:
    """The bundle's pollution.spri section for one site."""
    bb = site["properties"]["model_bbox"]
    place, W, H = app_frame(bb)
    env = bng_envelope(bb, buffer_m + JOIN_RADIUS_M)
    inside_env = lambda e, n: env[0] <= e <= env[2] and env[1] <= n <= env[3]    # noqa: E731

    # the latest record of each SPRI site, and all its rows, within the search envelope
    latest, rows = {}, defaultdict(list)
    for y in sorted(years):
        for nic, s in years[y]["sites"].items():
            latest[nic] = s if s.get("bng") or nic not in latest else {**s, "bng": latest[nic]["bng"]}
        for r in years[y]["rows"]:
            rows[r[0]].append(r[1:])
    cands = [s for s in latest.values() if s.get("bng") and inside_env(*s["bng"])]

    layers = permit_layers(client)
    permits = [p for lyr in layers for p in permits_in(env, client, lyr)]
    joined = join_permits(cands, permits)

    sites, used = [], set()
    for s in sorted(cands, key=lambda s: s["nic"]):
        where = place(*s["bng"])
        if where["outside_m"] > buffer_m:
            continue
        j = joined.get(s["nic"])
        if j:
            used.add(j[0]["authorisation_no"])
        rs = sorted(rows.get(s["nic"], []), key=lambda r: (r[0], r[1], r[2]))
        sites.append({
            "nic": s["nic"], "name": s["name"], "operator": s["operator"], "company_no": s["company_no"],
            "address": s["address"], "postcode": s["postcode"],
            "activity_code": s["activity_code"], "activity": s["activity"],
            "regime": j[0]["level"] if j else None,
            "permit": {**{k: j[0][k] for k in ("layer", "authorisation_no", "holder", "level", "activity", "ngr", "ngr_precision_m")},
                       "distance_m": j[1], "join": j[2]} if j else None,
            "bng": s["bng"], **where,
            "location": {"method": "spri_coordinates", "label": "REPORTED", "year": s["year"]},
            "years_reported": sorted({r[0] for r in rs}),
            "releases": rs,
        })
    # permits in the area with no SPRI site joined to them
    no_spri = []
    for p in permits:
        if p["authorisation_no"] in used or p["layer"] != INDUSTRIAL_LAYER:
            continue
        where = place(*p["bng"])
        if where["outside_m"] > buffer_m:
            continue
        no_spri.append({**p, **where, "location": {"method": "authorised_site", "label": "REPORTED",
                                                    "note": "SEPA's representative grid reference"}})
    no_spri.sort(key=lambda p: p["authorisation_no"] or "")
    dc = [{k: p[k] for k in ("authorisation_no", "holder", "level", "activity", "description")}
          for p in permits if p["layer"] == INDUSTRIAL_LAYER and DC_WORDS.search(f"{p['holder']} {p['description']}")]
    methods = defaultdict(int)
    for s in sites:
        methods[s["location"]["method"]] += 1
    joins = defaultdict(int)
    for s in sites:
        joins[s["permit"]["join"] if s["permit"] else "not joined"] += 1
    return {
        "fetched": time.strftime("%Y-%m-%d"),
        "years": sorted(years), "latest_year": max(years), "missing_years": MISSING_YEARS,
        "files": {str(y): years[y]["file"] for y in sorted(years)},
        "buffer_m": buffer_m,
        "join": {"radius_m": JOIN_RADIUS_M, "name_match": NAME_MATCH,
                 "method": "no shared key: the nearest permit within the radius whose holder matches the SPRI operator "
                           "by name, or whose description shares two or more words with the SPRI site name; "
                           "never by distance alone", "counts": dict(joins)},
        "permits": {"service": PERMITS_SERVICE, "layers": [{"id": l["id"], "name": l["name"]} for l in layers],
                    "copyright": layers[0]["copyright"], "in_area": len(permits),
                    "industrial_in_area": sum(p["layer"] == INDUSTRIAL_LAYER for p in permits),
                    "licence_status": PERMITS_LICENCE_STATUS},
        "release_columns": RELEASE_COLUMNS[:],
        "sites": sites,
        "regulated_no_spri": no_spri,
        "data_centre_permits": dc,
        "counts": {"in_bbox": sum(s["in_bbox"] for s in sites), "in_buffer": sum(not s["in_bbox"] for s in sites),
                   "by_location_method": dict(methods), "regulated_no_spri": len(no_spri)},
        "units": {"default": "kg", "radioactive": "MBq", "waste transfer": "tonnes"},
        "caveat": "Reported by the operator to SEPA. Only releases above SPRI thresholds must be quantified; "
                  "a site or pollutant that is not listed is not a zero.",
        "attribution": "Scottish Pollutant Release Inventory and authorised sites: © SEPA",
        "licence_status": LICENCE_STATUS,
        "labels": {"REPORTED": ["site position (SPRI coordinates)", "operator", "activity", "regime and authorisation no. "
                                "(SEPA authorised sites)", "pollutant", "medium", "year", "quantity"],
                   "ASSUMED": [f"buffer: {buffer_m:g} m beyond the model edge",
                               f"permit join: within {JOIN_RADIUS_M:g} m, by operator or site name"]},
    }


def fetch(site: dict, cache_dir: Path = DEFAULT_CACHE, years: dict | None = None) -> dict:
    return section(site, years or load_years(cache_dir), _client(cache_dir))


def top_pollutants(sec: dict, medium: str, n: int = 3, year: int | None = None) -> list[tuple[str, float]]:
    """The n pollutants with the largest reported mass (kg) to a medium in a
    year (default: the latest), summed over the section's sites."""
    year = year or sec["latest_year"]
    tot = defaultdict(float)
    for s in sec["sites"]:
        for y, m, p, flag, q, unit, *_ in s["releases"]:
            if y == year and m == medium and unit == "kg" and q is not None and flag == "ART":
                tot[p] += q
    return sorted(tot.items(), key=lambda kv: -kv[1])[:n]


def _main(argv):
    from ..paths import data_dir
    sites = data_dir() / "sites"
    ids = [a for a in argv if not a.startswith("--")] or sorted(p.name[:-8] for p in sites.glob("*.geojson"))
    years = load_years()
    for sid in ids:
        s = fetch(json.loads((sites / f"{sid}.geojson").read_text()), years=years)
        print(sid, s["counts"], s["join"]["counts"], [d["holder"] for d in s["data_centre_permits"]],
              "air", top_pollutants(s, "Air"), "water", top_pollutants(s, "Water"), flush=True)


if __name__ == "__main__":
    import sys
    _main(sys.argv[1:])
