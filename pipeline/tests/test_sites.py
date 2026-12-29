import base64
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "sites"
PERSONAL = re.compile(r"(email|phone|telephone|mobile|address|objector|resident_name)", re.I)


def test_index_points_at_real_files():
    idx = json.loads((DATA / "index.json").read_text())
    for s in idx["sites"]:
        assert (DATA / s["file"]).exists(), s["id"]


def test_no_personal_data_fields():
    for f in DATA.glob("*.geojson"):
        keys = json.dumps(json.loads(f.read_text())).split('"')
        bad = [k for k in keys if PERSONAL.fullmatch(k)]
        assert not bad, f"{f.name}: personal-data fields {bad}"


def test_auchtertool_has_no_invented_footprint():
    f = json.loads((DATA / "auchtertool-cato.geojson").read_text())
    assert f["geometry"] is None        # no footprint until sourced (JC, 23 Nov 2026)


def test_curated_bundles_are_small_and_valid():
    import gzip
    idx = json.loads((DATA / "index.json").read_text())
    for s in idx["sites"]:
        if not s.get("bundle"):
            continue
        p = DATA / s["bundle"]
        assert p.stat().st_size < 5_000_000, s["id"]
        b = json.loads(gzip.decompress(p.read_bytes()))
        assert b["schema"] in ("hyperscale-landscapes/site-bundle@2", "hyperscale-landscapes/site-bundle@3",
                               "hyperscale-landscapes/site-bundle@4", "hyperscale-landscapes/site-bundle@5",
                               "hyperscale-landscapes/site-bundle@6", "hyperscale-landscapes/site-bundle@7",
                               "hyperscale-landscapes/site-bundle@8", "hyperscale-landscapes/site-bundle@9",
                               "hyperscale-landscapes/site-bundle@10",
                               "hyperscale-landscapes/site-bundle@11")
        if b.get("region") == "US-NY":   # @7: US sections under their own keys, nothing Scottish
            check_us_bundle(b, s["id"])
            continue
        if "context" in b:   # @4: the context grid is complete and snapped to the model edges
            e = b["context"]["elevation"]
            assert e["registration"] == "vertex" and len(e["data"]) * 3 // 4 >= e["w"] * e["h"] * 2, s["id"]
            assert e["w"] == e["model_cells_x"] + 2 * e["pad_cells_x"] + 1 and e["h"] == e["model_cells_y"] + 2 * e["pad_cells_y"] + 1
            assert abs(e["x0_m"] + e["pad_cells_x"] * e["dx_m"]) < 0.001 + e["pad_cells_x"] * 5e-5, s["id"]   # dx_m is given to 0.1 mm
            assert b["context"]["label"] == "CONTEXT" and b["context"]["osm"]["elements"] is not None
            assert "Copernicus" in e["attribution"]
        if b["schema"][-2:] in ("@3", "@4", "@5", "@6"):   # props and subsurface present and well formed
            t = b["props"]["trees"]
            assert t["record"] == "<HHHBBB" and len(t["data"]) * 3 // 4 >= 9 * t["count"], s["id"]
            assert b["subsurface"]["nonCommercial"] is True
            assert "British Geological Survey" in b["subsurface"]["attribution"]
        if "water" in b:   # @5: SEPA grid decodes to the full model area; sources credited
            from hyperscale_landscapes.providers.surface_water import rle_decode
            sw, sc = b["water"]["surface_water"], b["water"]["supply_catchments"]
            g = sw["grid"]
            assert rle_decode(g["data"], g["w"], g["h"]).shape == (g["h"], g["w"]), s["id"]
            assert "SEPA" in sw["attribution"] and "Crown copyright" in sw["attribution"]
            assert sc["in_any"] == bool(sc["catchments"]) and (sc["in_any"] or sc["note"])
            assert sc["source"]["licence_status"].startswith("confirmed by JC")
        if "pollution" in b:   # @6: SPRI (REPORTED) and NAEI (MODELLED), kept apart; licences flagged
            from hyperscale_landscapes.providers.naei import dequantise
            sp, na = b["pollution"]["spri"], b["pollution"]["naei"]
            assert sp["licence_status"].startswith("confirmed by JC") and na["licence_status"].startswith("confirmed by JC")
            assert set(sp["labels"]) == {"REPORTED", "ASSUMED"} and "MODELLED" in na["labels"]
            for st in sp["sites"]:
                assert st["location"]["method"] in ("spri_coordinates", "authorised_site") and st["outside_m"] <= sp["buffer_m"]
                assert all(len(r) == len(sp["release_columns"]) for r in st["releases"])
            for code, p in na["pollutants"].items():
                g = p["grid"]
                assert len(g["data"]) == len(g["model_share"]) == g["w"] * g["h"], (s["id"], code)
                assert (g["origin_bng"][0] + 50_000) % 1000 == 0 and (g["origin_bng"][1] + 50_000) % 1000 == 0
                v = dequantise(__import__("numpy").array(g["data"], dtype="uint16"), g["scale"], g["offset"], g["nodata"])
                assert v.shape == (g["w"] * g["h"],)
        assert b["osm"]["elements"]
        L = b["elevation"].get("lidar")
        assert L or b["elevation"].get("tiles"), s["id"]
        if L:   # LiDAR grid: complete, credited, and any gap fill recorded
            assert len(L["data"]) * 3 // 4 >= L["w"] * L["h"] * 2
            assert "Open Government Licence" in L["attribution"]
            assert not (L["gap_fraction"] or L.get("gap_interpolated")) or "no LiDAR survey" in L["attribution"]
        # A bundle must cover exactly the site's model area (the app ignores
        # mismatched bundles and falls back to live requests).
        site = json.loads((DATA / s["file"]).read_text())["properties"]
        assert b.get("bbox") == site["model_bbox"], f"{s['id']}: bundle needs re-baking"


def _site_files():
    """The curated site files (data/sites also holds the data-centre FeatureCollections)."""
    return [DATA / s["file"] for s in json.loads((DATA / "index.json").read_text())["sites"]]


def test_every_site_validates_against_the_schema():
    import jsonschema
    schema = json.loads((DATA / "schema.json").read_text())
    for f in _site_files():
        jsonschema.validate(json.loads(f.read_text()), schema)


def test_every_site_has_a_source_and_a_sane_extent():
    for f in _site_files():
        p = json.loads(f.read_text())["properties"]
        assert p["sources"] and all(s["url"].startswith("http") for s in p["sources"]), f.name
        bb = p["model_bbox"]
        assert bb["min_lat"] < bb["max_lat"] and bb["min_lon"] < bb["max_lon"], f.name
        if "location" in p:
            lon, lat = p["location"]
            assert bb["min_lon"] < lon < bb["max_lon"] and bb["min_lat"] < lat < bb["max_lat"], f.name


def check_us_bundle(b: dict, sid: str):
    # the bundle's dev_only follows its site record; a public one has cleared the release gate
    rec = json.loads((DATA / f"{sid}.geojson").read_text())["properties"]
    assert b["schema"].endswith(("@7", "@8", "@9", "@10")) and b["dev_only"] is bool(rec.get("dev_only")), sid
    assert set(b["water"]) == {"hydrography"}, sid
    assert set(b["pollution"]) == {"tri", "nei", "eia860"}, sid
    assert b["pollution"]["tri"]["evidence"] == "REPORTED" and b["pollution"]["nei"]["evidence"] == "INVENTORY"
    assert b["pollution"]["nei"]["gridded"] is False
    assert b["subsurface"]["nonCommercial"] is False and "1:250,000" in b["subsurface"]["caption"]
    assert all(u["layer"] == "bedrock" for u in b["subsurface"]["walls"]["units"])
    assert b["landcover"]["evidence"] == "MODELLED"
    n = b["imagery"]["naip"]
    assert n["screen_only"] and base64.b64decode(n["data"])[:3] == b"\xff\xd8\xff", sid
    assert "contact_log" not in json.dumps(b.get("indigenous")), sid
    assert not {"remediation", "parcels", "wells", "mines"} & set(b), sid      # only under regulatory; no parcels
    r = b["regulatory"]                                                        # DEC records (REGULATORY), apart
    assert r["remediation"]["evidence"] == r["minerals"]["evidence"] == "REGULATORY", sid
    for x in r["remediation"]["sites"] + r["minerals"]["wells"] + r["minerals"]["orphaned_wells"] + r["minerals"]["mines"]:
        assert len(x["app"]) == 2 and "bearing_deg" in x and x["outside_m"] <= 2000, sid
    for m in r["minerals"]["mines"]:                                           # private persons never named
        assert m["permittee"] or m.get("permittee_note"), sid
    assert all(bd["kind"] == "remediation site boundary" for bd in r["remediation"]["boundaries"]), sid
    e = b["context"]["elevation"]
    assert e["registration"] == "vertex" and "Copernicus" in e["attribution"]
    assert "3D Elevation Program" in b["elevation"]["lidar"]["attribution"], sid
