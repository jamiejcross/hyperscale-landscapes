"""Data centres, telephone exchanges and broadband round a site (seven-layers
brief, E). Sources: docs/sources-stage0/E-connectivity.md.

  * Facilities within 25 km, from OpenStreetMap. "None" means none mapped.
  * Scotland: gigabit-capable broadband by 2022 output area (Ofcom, REPORTED).
    Ofcom gives no full-fibre figure for areas this small; the local
    authority's full-fibre figure goes in the caption.

PeeringDB, TeleGeography and FCC data are not used (DATA_LICENCES.md).
"""
from __future__ import annotations

import csv
import io
import struct
import zipfile
from pathlib import Path

from . import DEFAULT_CACHE
from . import network_osm as N
from . import site_layers as S
from .downloads import cached_file

OFCOM = ("https://www.ofcom.org.uk/siteassets/resources/documents/research-and-data/multi-sector/infrastructure-research/"
         "connected-nations-2026/202607-fixed-broadband-coverage.zip?v=429140")
AREAS = "https://www.nrscotland.gov.uk/media/uwdpx4hn/output-area-2022-mhw.zip"
OFCOM_TEXT = "Broadband: contains Ofcom data (Connected Nations 2026), Open Government Licence."
AREAS_TEXT = "Output areas: Copyright National Records of Scotland, contains Ordnance Survey data © Crown copyright and database right 2026."
GIGABIT, PREMISES, FULL_FIBRE = "Gigabit availability (% premises)", "All Premises", "Full Fibre availability (% premises)"
SAME_M = 300.0             # ASSUMED: buildings with one name or operator this close are one facility
BREAKS = (25, 50, 75, 95)  # ASSUMED class breaks, % of premises


def facilities(osm: dict, bb: dict) -> list[dict]:
    """Data centres and exchanges as section features, the buildings of one facility joined."""
    from shapely.geometry import Point
    out: list[dict] = []
    for e in sorted(osm["elements"], key=lambda e: e["id"]):
        t = e["tags"]
        kind = "exchange" if t.get("telecom") == "exchange" else "dc"
        name, op = S.clean(t.get("name")), S.clean(t.get("operator"))
        p = S.lonlat_to_app(Point(e["lon"], e["lat"]), bb)
        same = next((f for f in out if f["type"] == kind and f["geom"].distance(p) <= SAME_M and
                     ((name and name == f["osm_name"]) or (op and op == f["operator"] and (kind == "dc" or not name or not f["osm_name"])))), None)
        if same:
            same["buildings"] += 1
            continue
        label = name or (f"{op} data centre" if op and kind == "dc" else "Unnamed data centre" if kind == "dc" else "Unnamed exchange")
        if kind == "exchange" and name and "exchange" not in name.lower():
            label = f"{name} exchange"
        out.append({"type": kind, "id": e["id"], "name": label, "osm_name": name, "operator": op, "geom": p, "buildings": 1})
    for f in out:
        f["fields"] = [["Operator", f["operator"]], ["Buildings mapped", f["buildings"] if f["buildings"] > 1 else None]]
    return out


# ---------------------------------------------------------------- output areas (an Esri shapefile, read here: no new dependency)

def read_shapes(shp: bytes, dbf: bytes, box, code_field: str = "code") -> list[tuple[str, list]]:
    """[(code, rings)] of the polygons whose box meets (x0, y0, x1, y1)."""
    n, head, size = struct.unpack("<IHH", dbf[4:12])
    at = 1
    for i in range(32, head - 1, 32):
        if dbf[i:i + 11].split(b"\0")[0].decode() == code_field:
            width = dbf[i + 16]
            break
        at += dbf[i + 16]
    else:
        raise RuntimeError(f"no field {code_field}")
    out, pos, k = [], 100, 0
    while pos < len(shp):
        length = struct.unpack(">i", shp[pos + 4:pos + 8])[0] * 2
        body = pos + 8
        if struct.unpack("<i", shp[body:body + 4])[0] == 5:
            x0, y0, x1, y1 = struct.unpack("<4d", shp[body + 4:body + 36])
            if x1 >= box[0] and x0 <= box[2] and y1 >= box[1] and y0 <= box[3]:
                parts, points = struct.unpack("<2i", shp[body + 36:body + 44])
                starts = [*struct.unpack(f"<{parts}i", shp[body + 44:body + 44 + 4 * parts]), points]
                xy = struct.unpack(f"<{2 * points}d", shp[body + 44 + 4 * parts:body + 44 + 4 * parts + 16 * points])
                rings = [[(xy[2 * j], xy[2 * j + 1]) for j in range(a, b)] for a, b in zip(starts, starts[1:])]
                rec = dbf[head + k * size:head + (k + 1) * size]
                out.append((rec[at:at + width].decode().strip(), rings))
        pos, k = body + length, k + 1
    if k != n:
        raise RuntimeError(f"shapefile: {k} shapes, {n} records")
    return out


def coverage(cache_dir) -> tuple[dict, dict]:
    """({output area: (premises, gigabit %)}, {LOCAL AUTHORITY: full fibre %}) for Scotland."""
    f = Path(cache_dir) / "ofcom" / "202607-fixed-broadband-coverage.zip"
    cached_file(OFCOM, f, "Ofcom Connected Nations")
    with zipfile.ZipFile(f) as z:
        def rows(end):
            name = next(n for n in z.namelist() if n.endswith(end))
            return csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))
        oa = {r["output_area"]: (int(float(r[PREMISES])), float(r[GIGABIT])) for r in rows("fixed_oa_coverage_r1.csv") if r["output_area"].startswith("S") and r[GIGABIT] not in ("", "N/A")}
        la = {r["laua_name"].upper(): float(r[FULL_FIBRE]) for r in rows("fixed_laua_coverage_r1.csv") if r["laua"].startswith("S")}
    return oa, la


def band(pct: float) -> int:
    return 1 + sum(pct >= b for b in BREAKS)


def gigabit(site: dict, bb: dict, cache_dir) -> tuple[dict, list, str]:
    oa, la = coverage(cache_dir)
    f = Path(cache_dir) / "nrs" / "output-area-2022-mhw.zip"
    cached_file(AREAS, f, "NRS output areas")
    env = S.bng_envelope(bb, 0)
    with zipfile.ZipFile(f) as z:
        shp, dbf = (z.read(next(n for n in z.namelist() if n.lower().endswith(e))) for e in (".shp", ".dbf"))
    feats, missing = [], 0
    for code, rings in read_shapes(shp, dbf, env):
        if code not in oa:
            missing += 1
            continue
        g = S.valid(S.bng_to_app(S.valid(S.esri_polygon(rings)), bb))
        feats.append({"c": band(oa[code][1]), "geom": g, "code": code, "premises": oa[code][0], "pct": oa[code][1]})
    from shapely.geometry import box
    _, W, H = S.app_frame(bb)
    slab = box(0, 0, W, H)
    feats = [f for f in feats if f["geom"].intersects(slab)]
    council = site["properties"].get("local_authority")
    ff = la.get((council or "").upper())
    note = "Gigabit-capable includes cable as well as full fibre; Ofcom gives no full-fibre figure for areas this small." + (
        f" Full fibre across {council}: {ff:.0f}% of premises." if ff is not None else "")
    drape = {"classes": S.class_drape(bb, feats), "note": note, "areas": [{"id": f["code"], "premises": f["premises"], "pct": f["pct"]} for f in feats], **({"no_figure": missing} if missing else {})}
    return drape, [S.source("Ofcom", "Connected Nations 2026, fixed broadband coverage (July 2026)", OFCOM, "Open Government Licence (version to verify)", OFCOM_TEXT, published="2026-12-01"),
                   S.source("National Records of Scotland", "2022 output area boundaries", AREAS, "Open Government Licence v3.0", AREAS_TEXT, n=len(feats))], f"{OFCOM_TEXT} {AREAS_TEXT}"


def fetch(site: dict, cache_dir=DEFAULT_CACHE, transport=None, osm=None) -> dict:
    ny = site["properties"].get("region") == "US-NY"
    if ny:
        S.guard_us(site)
    bb = site["properties"]["model_bbox"]
    osm = osm or N.fetch(site, "telecom", N.CONNECT_M, cache_dir)
    fs = facilities(osm, bb)
    out = S.section(site, bb, ["dc", "exchange"], fs, search_m=N.CONNECT_M)
    near = sorted(({"name": f["name"], "operator": f["operator"], "type": f["type"], "m": round(d), "bearing": round(b)}
                   for f in fs for d, b in [S.direction(S.site_shape(site, bb)[0], f["geom"])] if d <= N.CONNECT_M), key=lambda f: f["m"])
    caveat = "Data centres and exchanges are those volunteers have mapped in OpenStreetMap: none shown means none mapped. Fibre routes are hardly mapped at all, so they are left out."
    if ny:
        caveat += " Near Buffalo the 25 km circle reaches Canada."
    drapes, sources, text = {}, [N.source(osm, "Data centres and telephone exchanges", len(fs))], None
    if not ny:
        drapes["gigabit"], more, text = gigabit(site, bb, cache_dir)
        sources += more
    return {**out, "facilities": [f for f in near if f["type"] == "dc"], "exchanges": sum(f["type"] == "exchange" for f in near), "drapes": drapes, "sources": sources, "caveat": caveat,
            "attribution": {"dc": f"Data centres and exchanges: {N.TEXT}", "exchange": f"Data centres and exchanges: {N.TEXT}", **({"gigabit": text} if text else {})},
            "labels": {"DATA": ["data centres and exchanges (OpenStreetMap)"], "REPORTED": [] if ny else ["gigabit-capable coverage (operators' figures, published by Ofcom)"],
                       "ASSUMED": [f"{N.CONNECT_M // 1000} km search radius", f"buildings of one name or operator within {SAME_M:g} m counted as one facility"] + ([] if ny else ["class breaks at 25, 50, 75 and 95%"])}}


