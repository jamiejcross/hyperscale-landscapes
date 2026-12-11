"""DEC environmental quality layers with a fake ArcGIS transport: only records
inside the model are kept, shapes are clipped, owner fields are never
requested, and private persons and misplaced records are left out."""
import json
import urllib.parse

from hyperscale_landscapes.providers import dec_environment as E

BB = {"min_lat": 43.000, "max_lat": 43.014, "min_lon": -78.930, "max_lon": -78.890}
IN, OUT = {"x": -78.91, "y": 43.007}, {"x": -78.885, "y": 43.007}


def tank(no, name, owner="Corporate/Commercial/Other", geometry=IN):
    return {"attributes": {"PBSNO": no, "CBSNO": no, "SITENAME": name, "SITETYPE": "Other", "TOTANKS": 2, "TOTALCAPAC": 100,
                           "OWNERTYPED": owner, "SITESTATUS": "1", "EXPIRATION": None, "DETAIL_URL": "https://appfactory.dec.ny.gov/x"}, "geometry": geometry}


def run(tmp_path, answers):
    seen = []

    def transport(url):
        seen.append(url)
        layer = url.split("/rest/services/dil/")[1].split("/query")[0]
        return json.dumps({"features": answers.get(layer, [])})
    return E.fetch(BB, tmp_path, transport=transport), seen


def test_only_inside_and_no_private_persons(tmp_path):
    s, _ = run(tmp_path, {"dil_permits_and_regs/MapServer/22": [
        tank("1", "ACME FUEL INC"), tank("2", "BEYOND INC", geometry=OUT), tank("3", "A HOUSE", owner="Private Resident"), tank("4", "JO BLOGGS")],
        "dil_permits_and_regs/MapServer/24": [tank("7-000212", "CAMILLUS PARK POOL")]})
    by = {r["id"]: r for r in s["records"]}
    assert set(by) == {"1", "4"}
    assert by["1"]["name"] == "ACME FUEL INC" and by["1"]["link"]
    assert "withheld" in by["4"]["name"] and "link" not in by["4"]
    assert sum(sum(v.values()) for v in s["left_out"].values()) == 2


def test_personal_fields_are_never_requested(tmp_path):
    _, seen = run(tmp_path, {})
    assert len(seen) == len(E.LAYERS)
    for u in seen:
        cols = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["outFields"][0].upper().split(",")
        assert cols != ["*"]
        assert not [c for c in cols if c in ("OWNERNAME", "OWNNAME", "OWNER_NAME", "OWNERS", "OPERNAME", "PERMITEE_NAME", "SITEPHONE", "PHONE_NUMBER", "EMAIL")]


def test_lines_and_areas_are_clipped(tmp_path):
    a = {"SEG_ID": "1", "WATERBODY": "Creek", "WATERBODY_CATEGORY": "Impaired", "CYCLE_LAST_ASSESSED": 2022, "CLASS": "c", "DESCRIPT": "", "FACTSHEET": ""}
    p = {"GEOID": "9", "POV_EJ": 1, "MIN_EJ": 0}
    ring = [[-78.95, 43.005], [-78.95, 43.009], [-78.91, 43.009], [-78.91, 43.005], [-78.95, 43.005]]
    s, _ = run(tmp_path, {"dil_env_monitoring/MapServer/2": [{"attributes": a, "geometry": {"paths": [[[-78.95, 43.007], [-78.87, 43.007]]]}}],
                          "dil_pub_involvement/MapServer/0": [{"attributes": p, "geometry": {"rings": [ring]}}]})
    from hyperscale_landscapes.providers.water_supply import app_frame
    _, W, H = app_frame(BB)
    line, area = (next(r for r in s["records"] if r["kind"] == k) for k in ("waterbody", "ej_area"))
    assert line["lines"][0][0] == 0.0 and abs(line["lines"][0][2] - W) < 0.2
    assert min(area["area"][0][0][::2]) == 0.0


def test_consent_orders_name_organisations_only():
    assert E._respondent("Ms. Pat Person, Block Co., Inc.") == "Block Co., Inc."
    assert E._respondent("PAT PERSON") is None
