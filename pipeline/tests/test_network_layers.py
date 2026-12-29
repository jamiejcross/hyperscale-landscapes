"""Grid, connectivity and historic maps (seven-layers brief, A, E and B)."""
import json
import struct

import pytest
from shapely.geometry import box

from hyperscale_landscapes.paths import data_dir
from hyperscale_landscapes.providers import connectivity as C
from hyperscale_landscapes.providers import grid as G
from hyperscale_landscapes.providers import grid_ny as NY
from hyperscale_landscapes.providers import grid_uk as UK
from hyperscale_landscapes.providers import historic_maps as H
from hyperscale_landscapes.providers import network_osm as N
import test_site_layers
from test_site_layers import BB, SITE

baked = test_site_layers.baked      # the shared fixture; assigned, because pyflakes reads an imported one as unused


def el(i, lon, lat, **tags):
    return {"id": i, "lon": lon, "lat": lat, "tags": tags}


def test_connection_point_names_match_across_registers():
    assert G.norm("Wishaw 400/275kV") == G.norm("WISHAW GSP") == G.norm("Wishaw substation") == "wishaw"
    assert G.norm("Newarthill 275/33kV") != G.norm("Wishaw 33kV")


def test_small_and_railway_substations_are_left_out():
    osm = {"elements": [el("w1", -2.99, 55.957, power="substation", voltage="275000;132000", name="A"), el("w2", -2.99, 55.957, power="substation", voltage="11000"),
                        el("w3", -2.99, 55.957, power="substation", voltage="33000"), el("w4", -2.99, 55.957, power="substation", voltage="25000;132000", substation="traction")]}
    assert [(s["id"], s["type"], s["kv"]) for s in G.substations(osm, BB)] == [("w1", "high", 275), ("w3", "primary", 33)]


def test_demand_and_generation_are_never_added():
    e = [{"name": "load", "mw": 100, "side": "demand"}, {"name": "wind", "mw": 40, "side": "generation"}, {"name": "old", "mw": 9, "side": "generation", "built": True}]
    t = G.totals(e)
    assert (t["demand"]["mw"], t["generation"]["mw"], t["entries"], t["waiting"]) == (100, 40, 3, 2)
    assert not {"mw", "total_mw"} & set(t)


def ny_row(sheet, **v):
    return {NY.SHEETS[sheet][1][k]: x for k, x in v.items()}


def test_nyiso_withdrawn_projects_are_dropped_and_names_need_their_county(monkeypatch):
    monkeypatch.setattr(NY, "records", lambda rows: rows)
    base = dict(q="0850", name="A", mw="50", kind="DAT", county="Tompkins", at="Milliken 115kV", status="4", date="45000")
    rows = [base, {**base, "q": "2", "status": "0"}, {**base, "q": "3", "county": "Franklin"}, {**base, "q": "4", "status": "14.0"}, {**base, "q": "5", "at": "Pleasant Valley - Todd Hill"}]
    got = NY.read_queue({"Load Projects": [ny_row("Load Projects", **r) for r in rows], "Interconnection Queue": [ny_row("Interconnection Queue", **{**base, "mw": "n/a"})], "Cluster Projects": [ny_row("Cluster Projects", **{**base, "q": "9", "status": "4C"})]})
    assert [e["q"] for e in got] == ["0850", "0003", "0004", "0005", "0009"]
    assert got[0]["status"] == "impact study pending" and got[2]["built"] and got[4]["status"] == "phase 1 study"
    # the same entries placed by fetch(): only Tompkins entries at a named substation
    site = {"properties": {**SITE["properties"], "id": "cayuga-lansing", "region": "US-NY"}}
    monkeypatch.setattr(NY.S, "guard_us", lambda s: None)
    monkeypatch.setattr(NY, "read_queue", lambda s: got)
    osm = {"base": "2026-12-21", "elements": [el("w1", -2.99, 55.957, power="substation", voltage="115000", name="Milliken"), el("w2", -2.98, 55.957, power="substation", voltage="115000", name="Valley Station")]}
    q = NY.fetch(site, osm=osm, sheets={})["queue"]
    assert [(g["name"], sorted(e["q"] for e in g["entries"])) for g in q] == [("Milliken", ["0004", "0009", "0850"])]


def test_neso_register_must_be_whole():
    d = {"result": {"fields": [{"id": n[0]} for n in UK.COLUMNS.values()], "records": [], "total": 5}}
    with pytest.raises(RuntimeError, match="0 of 5 rows"):
        UK.read_register(d, "TEC")
    d["result"]["fields"].pop()
    with pytest.raises(RuntimeError, match="no column"):
        UK.read_register(d, "TEC")


def test_no_customer_or_address_reaches_a_grid_section(baked):
    for sid, b in baked.items():
        g = b["grid"]
        assert (g.get("demand_listed") is False) == (b.get("region") != "US-NY"), "a register without demand must not read as no demand"
        assert g["headroom"] is None and "headroom" in g["statement"], sid
        for q in g["queue"]:
            for e in q["entries"]:
                assert not {"customer", "address", "postcode", "contact", "mpan"} & {k.lower() for k in e}, sid
        assert g["totals"]["entries"] == sum(len(q["entries"]) for q in g["queue"]), sid
        assert all(q["m"] <= N.GRID_M for q in g["queue"]), sid


def test_overpass_time_out_inside_a_good_reply_is_an_error():
    with pytest.raises(RuntimeError, match="timed out"):
        N.region("GB-SCT", "power", ask=lambda q: {"remark": "runtime error: Query timed out", "elements": []})
    d = N.region("GB-SCT", "power", ask=lambda q: {"osm3s": {"timestamp_osm_base": "2026-12-21"}, "elements": [{"type": "way", "id": 1, "center": {"lat": 56, "lon": -3}, "tags": {"power": "substation", "contact:phone": "1"}}]})
    assert d["elements"] == [{"id": "w1", "lon": -3, "lat": 56, "tags": {"power": "substation"}}]


def test_one_facilitys_buildings_count_once():
    dc = dict(telecom="data_center", name="DV1", operator="X")
    fs = C.facilities({"elements": [el("w1", -2.99, 55.957, **dc), el("w2", -2.991, 55.957, **dc), el("w3", -2.95, 55.957, **dc), el("w4", -2.99, 55.957, telecom="exchange", name="Seaton")]}, BB)
    assert [(f["name"], f["buildings"]) for f in fs] == [("DV1", 2), ("DV1", 1), ("Seaton exchange", 1)]


def test_shapefile_reader_and_bands():
    ring = [(0., 0.), (0., 10.), (10., 10.), (0., 0.)]
    body = struct.pack("<i4d2i1i", 5, 0, 0, 10, 10, 1, 4, 0) + b"".join(struct.pack("<2d", *p) for p in ring)
    shp = b"\0" * 100 + struct.pack(">2i", 1, len(body) // 2) + body
    dbf = struct.pack("<4xIHH20x", 1, 65, 10) + b"code".ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([9]) + b"\0" * 15 + b"\r" + b" S00000001"
    assert C.read_shapes(shp, dbf, (5, 5, 6, 6)) == [("S00000001", [ring])]
    assert C.read_shapes(shp, dbf, (50, 50, 60, 60)) == []
    assert [C.band(p) for p in (0, 24.9, 25, 75, 95, 100)] == [1, 1, 2, 4, 5, 5]


def test_earliest_sheets_first_and_reprints_last():
    r = lambda scan, date, w, e, scale="62500", imprint="": dict(westbc=str(w), eastbc=str(e), southbc="0", northbc="1", map_scale=scale, date_on_map=str(date), imprint_year=imprint, scan_id=scan, geotiff_url="u", map_name=scan, survey_year="1890")      # noqa: E731
    got = H.sheets([r("late", 1950, 0, 2), r("b", 1897, 1, 2), r("a2", 1894, 0, 1, imprint="1910"), r("a", 1894, 0, 1), r("coarse", 1880, 0, 2, scale="250000")], box(0.5, 0.2, 1.1, 0.8))
    assert [(s["scan"], s["share"]) for s in got] == [("a", 0.833), ("b", 0.167)]


def test_historic_picture_covers_model_and_apron(baked):
    seen = 0
    for sid, b in baked.items():
        if b.get("region") != "US-NY":
            assert "historic_maps" not in b
            continue
        i, bb = b["historic_maps"]["drapes"]["usgs"]["image"], b["bbox"]
        assert (data_dir() / "sites" / i["file"]).stat().st_size == i["bytes"] < 1_000_000, sid
        assert i["bounds"]["min_lon"] < bb["min_lon"] and i["bounds"]["max_lat"] > bb["max_lat"] and i["app"][0] == pytest.approx(-1600, abs=5) == pytest.approx(i["app"][1], abs=5), sid
        assert sum(s["share"] for s in i["sheets"]) == pytest.approx(1, abs=0.01) and all(s["surveyed"] for s in i["sheets"]), sid
        seen += 1
    assert seen == 5


def test_drape_note_says_what_ofcom_does_not_publish(baked):
    d = [b["connectivity"]["drapes"]["gigabit"] for b in baked.values() if b.get("region") != "US-NY"]
    assert len(d) == 27 and all("no full-fibre figure" in x["note"] and "Full fibre across" in x["note"] for x in d)
    assert "premises" in json.dumps(d[0]["areas"][0])
