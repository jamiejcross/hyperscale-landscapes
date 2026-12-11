"""New York State DEC "Environmental Quality Layers" on a New York model
(screen only): the layers of that group in DEC's DECinfo Locator map that have
a record inside the model area. No buffer: unlike the other record layers,
nothing beyond the model is kept, and lines and areas are clipped to it.

Source: the map services behind https://gisservices.dec.ny.gov/gis/dil/
(``dil_env_monitoring``, ``dil_permits_and_regs``, ``dil_cleanup``,
``dil_pub_involvement``, ``dil_legal_info``; DATA_LICENCES.md "US providers").

Evidence class REGULATORY: a record says that a permit, registration, listing,
plan or assessment exists. It is not a measurement.

Not read (NOT_READ below): layers already drawn from other DEC sources
(remediation sites and boundaries; regulated wells), private water wells,
municipal stormwater areas, and every owner, operator, contact and phone
field. Some layers' site names can be a person's: those are kept only when
plainly an organisation's, and tanks registered to a private resident and
consent orders against an individual are dropped.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import time
from pathlib import Path

from . import DEFAULT_CACHE
from .arcgis import Client, esri_polygon, rings_of
from .dec_minerals import organisation
from .water_supply import _polygonal, app_frame, flat_rings, lonlat_to_app

PORTAL = "https://gisservices.dec.ny.gov/gis/dil/"
BASE = "https://gisservices.dec.ny.gov/arcgis/rest/services/dil/"
TOLERANCE_M = 1.0
ATTRIBUTION = "Environmental quality: New York State Department of Environmental Conservation, DECinfo Locator"
CAVEAT = ("A DEC record that a permit, registration, listing, plan or assessment exists: not a measurement. "
          "Positions are as DEC gives them and can be a mailing address or the middle of a site.")
WITHHELD = "name withheld: may be a private person"
# Records DEC's own address places in another town, so their position is wrong.
MISPLACED = {"7-000212": "DEC's address is in Camillus, Onondaga County",
             "AQUATECH": "DEC's address is in Beacon, Dutchess County"}
NOT_READ = [
    "remediation sites and boundaries, and regulated wells: already drawn from other DEC sources",
    "water wells: can mark private homes",
    "municipal stormwater (MS4) areas: municipal boundaries covering most of a model",
    "owner, operator, contact and phone fields: may be private persons",
]
# Names that are plainly a business or institution, beyond dec_minerals.ORG.
BUSINESS = re.compile(r"\b(AUTO\w*|SHOPS?|FARMS|FARMERS|TRUCK\w*|EXPRESS|EXP|MART|CITGO|FASTRAC|CENTER|TERMINAL|PLANT|POOL|TIRE|"
                      r"RECYCL\w*|TRANSPORT\w*|RENTAL|U-HAUL|STOP|CONCRETE|FABCON|FREIGHT|NEWS|LUMBER|PARISH|CONVENT|POST OFFICE|"
                      r"TELEPHONE|STATION|MARINA|REHABILITATION|READYMIX|CARRIERS|MILLS?|MOLASSES|SYSTEMS?|FEED|CAMPUS|STEEL|"
                      r"REFINING|REMINGTON|REMARMS|3M|NRG\S*|NYSTA|BORDER PATROL|SIVACO|POP|FOOD|BRAKE|WASTE|DIV|MAINTENANCE|"
                      r"ENVIRONMENTAL|TANKS|AMERICAN|TERM)\b", re.I)


def _date(ms):
    try:
        return (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=float(ms))).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def _clean(v):
    s = re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""
    return None if s.lower() in ("", "na", "n/a", "none", "not found", "null") else s


def _int(v):
    try:
        return f"{round(float(v)):,}"
    except (TypeError, ValueError):
        return None


def _site_name(v):
    n = _clean(v)
    return n if n and (organisation(n) or BUSINESS.search(n)) else None


def _respondent(v):
    """A consent order's respondent, only when an organisation; a named contact before it is dropped."""
    n = _clean(re.sub(r"^\s*(?:Mr|Ms|Mrs|Dr)\.?\s+[^,]+,\s*", "", v or ""))
    return n if n and organisation(n) else None


def _link(*vs):
    for v in vs:
        s = _clean(v)
        if s and re.match(r"https?://[\w.-]*\bny\.gov/\S+$", s):
            return s.replace("http://", "https://")
    return None


# Each layer: (kind, group, service, layer id, fields read, record builder). A
# builder returns {id, name, fields: [[label, value], ...], link?, category?} or
# a string (the reason the record is left out).
def _water(a):
    return {"id": a["SEG_ID"], "name": _clean(a["WATERBODY"]), "category": _clean(a["WATERBODY_CATEGORY"]) or "Unassessed",
            "fields": [["Assessment", _clean(a["WATERBODY_CATEGORY"])], ["Last assessed", _clean(a["CYCLE_LAST_ASSESSED"])],
                       ["Water class (DEC code)", (_clean(a["CLASS"]) or "").upper()], ["Segment", _clean(a["DESCRIPT"])]],
            "link": _link(a["FACTSHEET"])}


def _plan(a):
    return {"id": f"{a['NAME']} {a['PLAN_TYPE']}", "name": _clean(a["NAME"]),
            "fields": [["Plan", _clean(a["PLAN_TYPE"])], ["Pollutant", _clean(a["POLLUTANT"])],
                       ["Year", str(int(a["PLAN_YEAR"])) if a.get("PLAN_YEAR") else None]], "link": _link(a["TMDL_DOCUM"])}


def _bio(a):
    return {"id": a["SITEID"], "name": _clean(a["STREAM"]),
            "fields": [["Assessment", _clean(a["MOST_RECENT_ASSESSMENT"])], ["Sampled", _date(a["MOST_RECENT_DATE"])]],
            "link": _link(a["FACT_SHEET"])}


def _air(a):
    return {"id": a["APPL_ID"], "name": _clean(a["FACILITY_NAME"]), "fields": [["DEC ID", _clean(a["APPL_ID"])]],
            "link": _link(a["WEB_PERMIT_URL"])}


def _study(a):
    return {"id": a["LOC_NAME"], "name": _clean(a["LOC_NAME"]), "fields": [], "link": _link(a["LOC_URL"])}


def _tanks(number, capacity):
    def build(a):
        n = _clean(a[number])
        if n in MISPLACED or (_clean(a["SITENAME"]) or "") in MISPLACED:
            return "position wrong: DEC's address is in another town"
        if "private resident" in (a.get("OWNERTYPED") or "").lower():
            return "registered to a private resident"
        name = _site_name(a["SITENAME"])
        return {"id": n, "name": name or WITHHELD,
                "fields": [["Tanks listed", _int(a["TOTANKS"])], ["Capacity", f"{_int(a['TOTALCAPAC'])} gallons" if capacity and a.get("TOTALCAPAC") else None],
                           ["Site type", _clean(a["SITETYPE"])], ["Registration to", _date(a.get("EXPIRATION"))],
                           ["DEC number", n], ["Status (DEC code)", _clean(a.get("SITESTATUS") or a.get("SITESTAT"))]],
                # DEC's page for a site can name people: no link where the name is withheld
                "link": _link(a["DETAIL_URL"]) if name else None}
    return build


def _waste(a):
    return {"id": a["ACTIVITY_NUMBER"], "name": _clean(a["FACILITY_NAME"]).replace(";", ","), "fields": [["Activity", _clean(a["ACTIVITY_DESC"])],
            ["Authorization to", _date(a.get("EXPIRATION_DATE"))], ["DEC number", _clean(a["ACTIVITY_NUMBER"])]],
            "link": _link(a.get("CURRENT_ANNUAL_REPORT"))}


def _old_landfill(a):
    return {"id": str(a["ID"]), "name": _clean(a["FACILITY_NAME"]), "fields": [["Also known as", _clean(a["ALTERNATIVE_FACILITY_NAMES"])],
            ["Inactive site registry", _clean(a["NYS_INACT_LIST"])]], "link": _link(a["REPORT_LINK"])}


def _spdes(a):
    return {"id": a["SPDES_PERMIT_NUM"], "name": _clean(a["DISTRICT_NAME"]), "fields": [["Permit", _clean(a["SPDES_PERMIT_NUM"])],
            ["Discharges to", _clean(a["RECEIVING_WATER"])], ["Permit to", _clean(a["PERMIT_EXP_DATE"])],
            ["Position marks", (_clean(a["REF_DESC"]) or "").capitalize()]], "link": _link(a["DETAIL_URL"])}


def _msgp(a):
    return {"id": a["SPDES_ID"], "name": _clean(a["FACILITY"]), "fields": [["Permit", _clean(a["SPDES_ID"])], ["Status", _clean(a["STATUS"])],
            ["Activity", _clean(a["SIC_DESC"])]], "link": _link(a["DOC_FOLDER"])}


def _withdrawal(a):
    return {"id": a["RPT_ID"], "name": _clean(a["FACILITY_NAME"]), "fields": [["Use", _clean(a["CATEGORY"])], ["Source", _clean(a["WWTYPE"])]],
            "link": _link(a["PDF_LINK"])}


def _dam(a):
    n = _clean(a["NAME_ONE"])
    return {"id": a["STATE_ID"], "name": n if n and not n.startswith("(") else f"Dam {a['STATE_ID']}",
            "fields": [["Stream", _clean(a["RIVER_STREAM_NAME"])], ["Hazard class (DEC code)", _clean(a["HAZARD_CODE"])],
                       ["Purpose", _clean(a["PURPOSES"])], ["Built", str(int(a["YEARBUILT"])) if a.get("YEARBUILT") else None]]}


def _easement(a):
    return {"id": a["PROGNO"], "name": f"Environmental easement, site {a['PROGNO']}", "fields": [["Remediation site", _clean(a["PROGNO"])],
            ["Acres", f"{a['ACREAGE']:.2f}" if a.get("ACREAGE") else None], ["DEC's note", _clean(a["NOTES"])]], "link": _link(a["LINK_DEEDS"])}


def _cap(a):
    return {"id": a["PROGNO"], "name": _clean(a["SITENAME"]), "fields": [["Type", _clean(a["SHORTDESCR"])], ["Contaminants", _clean(a["CONTAMINAN"])],
            ["Description", _clean(a["CAPDESCRIP"])]], "link": _link(a["DOCUMENTS"])}


def _peja(a):
    met = [t for k, t in (("POV_EJ", "household income"), ("MIN_EJ", "minority population")) if a.get(k)]
    return {"id": a["GEOID"], "name": f"Census block group {a['GEOID']}", "fields": [["Threshold met", " and ".join(met)]]}


def _hearing(a):
    return {"id": str(a["CASE_ID"]), "name": organisation(a["CASE_NAME"]) or WITHHELD, "fields": [["Type", _clean(a["CASE_TYPE"])], ["Status", _clean(a["STATUS"])]],
            "link": _link(a["CASE_OVERVIEW_LINK"])} if organisation(a["CASE_NAME"]) else "names an individual"


def _order(a):
    n = _respondent(a["RESPONDENT"])
    if not n:
        return "names an individual"
    return {"id": a["DEC_CASE_NUM"], "name": n, "fields": [["Case", _clean(a["DEC_CASE_NUM"])], ["Date", _date(a["DATE_ADDRESSED"])],
            ["Position marks", "an address on the order, which can be the respondent's office"]], "link": _link(a["PDF_URL"])}


PWL = "SEG_ID,WATERBODY,WATERBODY_CATEGORY,CYCLE_LAST_ASSESSED,CLASS,DESCRIPT,FACTSHEET"
AIR = "APPL_ID,FACILITY_NAME,WEB_PERMIT_URL"
SW = "ACTIVITY_NUMBER,FACILITY_NAME,ACTIVITY_DESC,EXPIRATION_DATE,CURRENT_ANNUAL_REPORT"
BULK = "SITENAME,SITETYPE,TOTANKS,TOTALCAPAC,OWNERTYPED,SITESTATUS,EXPIRATION,DETAIL_URL"
CAP = "PROGNO,SITENAME,SHORTDESCR,CONTAMINAN,CAPDESCRIP,DOCUMENTS"
MON, REG, CLN = "dil_env_monitoring", "dil_permits_and_regs", "dil_cleanup"
LAYERS = [
    ("waterbody", "water", MON, 0, "Priority Waterbody List - Lakes", PWL, _water),
    ("waterbody", "water", MON, 1, "Priority Waterbody List - Estuaries", PWL, _water),
    ("waterbody", "water", MON, 2, "Priority Waterbody List -Streams", PWL, _water),
    ("plan", "water", MON, 4, "Clean Water Plans", "NAME,PLAN_TYPE,PLAN_YEAR,POLLUTANT,TMDL_DOCUM", _plan),
    ("biology", "water", MON, 9, "Aquatic Biological Monitoring", "SITEID,STREAM,MOST_RECENT_ASSESSMENT,MOST_RECENT_DATE,FACT_SHEET", _bio),
    ("air_title_v", "air", REG, 4, "Air Permits Title V", AIR, _air),
    ("air_state", "air", REG, 5, "Air Permits State", AIR, _air),
    ("air_registration", "air", REG, 3, "Air Facility Registrations", AIR, _air),
    ("air_study", "air", MON, 7, "Community Air Quality Screening Reports", "LOC_NAME,LOC_URL", _study),
    ("petroleum", "storage", REG, 22, "Petroleum Bulk Storage Facility", "PBSNO," + BULK, _tanks("PBSNO", True)),
    ("chemical", "storage", REG, 24, "Chemical Bulk Storage Facility", "CBSNO," + BULK, _tanks("CBSNO", False)),
    ("major_oil", "storage", REG, 23, "Major Oil Storage Facility", "MOSFNO,SITENAME,SITETYPE,TOTANKS,TOTALCAPAC,SITESTAT,DETAIL_URL", _tanks("MOSFNO", True)),
    ("landfill", "waste", REG, 8, "Active Landfills - Permits", "ACTIVITY_NUMBER,FACILITY_NAME,ACTIVITY_DESC,CURRENT_ANNUAL_REPORT", _waste),
    ("old_landfill", "waste", REG, 12, "Inactive Solid Waste Landfills", "ID,FACILITY_NAME,ALTERNATIVE_FACILITY_NAMES,NYS_INACT_LIST,REPORT_LINK", _old_landfill),
    ("transfer", "waste", REG, 10, "Regulated Transfer Facilities", SW, _waste),
    ("debris", "waste", REG, 13, "Construction and Demolition Debris Handling and Recovery Facilities", SW, _waste),
    ("recyclables", "waste", REG, 15, "Recyclables Handling and Recovery Facilities", SW, _waste),
    ("vehicles", "waste", REG, 16, "Vehicle Dismantling Facilities", SW, _waste),
    ("scrap", "waste", REG, 17, "Scrap Metal Processors", SW, _waste),
    ("wastewater", "permits", REG, 19, "Wastewater Facility (SPDES)", "SPDES_PERMIT_NUM,DISTRICT_NAME,RECEIVING_WATER,PERMIT_EXP_DATE,REF_DESC,DETAIL_URL", _spdes),
    ("stormwater", "permits", REG, 21, "Multi-Sector General Permits (MSGP)", "SPDES_ID,FACILITY,STATUS,SIC_DESC,DOC_FOLDER", _msgp),
    ("withdrawal", "permits", REG, 28, "Water Withdrawal Annual Reports", "RPT_ID,FACILITY_NAME,CATEGORY,WWTYPE,PDF_LINK", _withdrawal),
    ("dam", "permits", REG, 30, "Dams", "STATE_ID,NAME_ONE,RIVER_STREAM_NAME,HAZARD_CODE,PURPOSES,YEARBUILT", _dam),
    ("easement", "cleanup", CLN, 0, "Environmental Easements", "PROGNO,ACREAGE,NOTES,LINK_DEEDS", _easement),
    ("sediment_cap", "cleanup", CLN, 5, "Sediment Caps", CAP, _cap),
    ("sediment_cap", "cleanup", CLN, 6, "Sediment Caps", CAP, _cap),
    ("ej_area", "public", "dil_pub_involvement", 0, "Potential Environmental Justice Area (PEJA) Communities", "GEOID,POV_EJ,MIN_EJ", _peja),
    ("hearing", "public", "dil_legal_info", 0, "DEC Hearings", "CASE_ID,CASE_NAME,CASE_TYPE,STATUS,CASE_OVERVIEW_LINK", _hearing),
    ("consent_order", "public", "dil_legal_info", 1, "Orders of Consent", "DEC_CASE_NUM,RESPONDENT,DATE_ADDRESSED,PDF_URL", _order),
]


def _shape(f, bb, slab):
    """The feature clipped to the model, in the app frame (metres)."""
    from shapely.geometry import MultiLineString, Point
    g = f.get("geometry") or {}
    if "x" in g:
        s = Point(g["x"], g["y"])
    elif "paths" in g:
        s = MultiLineString([p for p in g["paths"] if len(p) > 1])
    else:
        s = esri_polygon(rings_of(f))
    if s.is_empty:
        return s
    s = lonlat_to_app(s, bb)
    return s.intersection(slab) if s.geom_type.endswith("Point") else s.buffer(0).intersection(slab) if "Polygon" in s.geom_type else s.intersection(slab)


def _lines(g):
    if g.geom_type == "LineString":
        return [g]
    return [x for x in getattr(g, "geoms", []) if x.geom_type == "LineString"]


def _flat(line):
    return [round(v, 1) for xy in line.simplify(TOLERANCE_M).coords for v in xy]


def fetch(bb: dict, cache_dir: Path = DEFAULT_CACHE, transport=None) -> dict:
    from shapely.geometry import box
    to_xy, W, H = app_frame(bb)
    slab = box(0, 0, W, H)
    today = time.strftime("%Y-%m-%d")
    client = Client(Path(cache_dir) / "dec" / f"environment_{today}.jsonl", "DEC environmental quality", fetch=transport)
    env = (bb["min_lon"], bb["min_lat"], bb["max_lon"], bb["max_lat"])
    lonlat = lambda x, y: [round(bb["min_lon"] + x / W * (bb["max_lon"] - bb["min_lon"]), 6),
                           round(bb["min_lat"] + y / H * (bb["max_lat"] - bb["min_lat"]), 6)]
    records, sources, left_out = {}, [], {}
    for kind, group, service, n, title, fields, build in LAYERS:
        url = f"{BASE}{service}/MapServer/{n}"
        # the client's query asks for every field; here only the named ones are ever requested
        feats, _ = client.query(url, env, in_sr=4326, out_sr=4326, extra={"outFields": fields})
        kept = 0
        for f in feats:
            g = _shape(f, bb, slab)
            if g.is_empty:
                continue
            lines = _lines(g)
            poly = _polygonal(g)
            if not lines and g.geom_type != "Point" and poly.area < 1.0:
                continue
            r = build(f["attributes"])
            if isinstance(r, str):
                left_out.setdefault(r, {}).setdefault(title, 0)
                left_out[r][title] += 1
                continue
            rec = {"group": group, "kind": kind, "id": _clean(r["id"]), "name": r["name"],
                   **({"category": r["category"]} if r.get("category") else {}),
                   "fields": [[k, v] for k, v in r["fields"] if v], **({"link": r["link"]} if r.get("link") else {})}
            if g.geom_type == "Point":
                at = g
            elif lines:
                longest = max(lines, key=lambda s: s.length)
                at = longest.interpolate(0.5, normalized=True)
                rec["lines"] = [v for v in (_flat(s) for s in lines) if len(v) >= 4]
            else:
                whole = poly.area > 0.99 * slab.area
                at = slab.centroid if whole else max(getattr(poly, "geoms", [poly]), key=lambda p: p.area).representative_point()
                if whole:
                    rec["covers_model"] = True
                else:
                    rec["area"] = flat_rings(_polygonal(poly.simplify(TOLERANCE_M, preserve_topology=True)), 1)
            rec.update({"app": [round(at.x, 1), round(at.y, 1)], "lonlat": lonlat(at.x, at.y), "in_bbox": True, "evidence": "REGULATORY"})
            # One facility listed for several activities, or a cap given as both
            # an outline and a point: one record.
            key = (kind, rec["name"], *rec["app"]) if group == "waste" else (kind, re.sub(r"[\W_]+", "", rec["id"]))
            old = records.get(key)
            if old is None:
                records[key] = rec
            elif group == "waste":
                have = {tuple(x) for x in old["fields"]}
                old["fields"] += [x for x in rec["fields"] if x[0] == "Activity" and tuple(x) not in have]
            elif "area" in old and "area" in rec:
                old["area"] += rec["area"]
            elif "area" in rec:
                records[key] = rec
            kept += 1
        sources.append({"layer": title, "kind": kind, "service": url, "features": kept})
    out = sorted(records.values(), key=lambda r: ([x[0] for x in LAYERS].index(r["kind"]), str(r["id"])))
    counts = {}
    for r in out:
        counts[r["group"]] = counts.get(r["group"], 0) + 1
    return {
        "fetched": today, "evidence": "REGULATORY", "portal": PORTAL, "portal_group": "Environmental Quality Layers",
        "sources": [s for s in sources if s["features"]], "checked_empty": [s["layer"] for s in sources if not s["features"]],
        "records": out, "counts": counts, "left_out": left_out, "not_read": NOT_READ,
        "licence": "used under DEC's licensing conditions (JC, 11 Dec 2026)",
        "caveat": CAVEAT, "attribution": ATTRIBUTION,
        "labels": {"REGULATORY": ["record, position, line and area, as DEC gives them"],
                   "ASSUMED": ["a line or area's pin: drawn at a point on it"]},
    }
