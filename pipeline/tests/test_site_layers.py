"""The seven context layers (docs/claude-code-prompt-seven-layers.md): the
shared section builder, the providers against canned replies, the rules on
what may be fetched, and every baked bundle."""
import gzip
import json
import math
import re
import urllib.parse
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point, box

from hyperscale_landscapes.paths import data_dir, load_site_layers
from hyperscale_landscapes.providers import heritage, heritage_ny, nature, nature_ny
from hyperscale_landscapes.providers import site_layers as S
from hyperscale_landscapes.providers.water_supply import app_frame, from_flat_rings

SITES = data_dir() / "sites"
BB = {"min_lat": 55.95, "max_lat": 55.965, "min_lon": -3.0, "max_lon": -2.975}
SITE = {"properties": {"id": "test", "model_bbox": BB, "location": [-2.9875, 55.9575]}}


def bundles():
    idx = json.loads((SITES / "index.json").read_text())
    for s in idx["sites"]:
        if s.get("bundle"):
            yield s["id"], json.loads(gzip.decompress((SITES / s["bundle"]).read_bytes()))


@pytest.fixture(scope="module")
def baked():
    return dict(bundles())


# ---------------------------------------------------------------- the section builder

def test_nearest_distance_and_bearing():
    _, W, H = app_frame(BB)
    red, measured = S.site_shape(SITE, BB)
    assert "pin" in measured and red.distance(Point(W / 2, H / 2)) < 1
    f = {"type": "a", "id": "1", "name": "East", "geom": box(W / 2 + 3000, H / 2 - 10, W / 2 + 3100, H / 2 + 10)}
    s = S.section(SITE, BB, ["a", "b"], [f])
    assert s["nearest"]["a"] == {"name": "East", "m": pytest.approx(3000, abs=1), "bearing": 90, "id": "1"}
    assert s["nearest"]["b"] is None, "none within the search distance is a result, not a gap"
    e = s["edge"][0]
    assert e["bearing"] == 90 and e["app"][0] == pytest.approx(W, abs=0.2) and e["app"][1] == pytest.approx(H / 2, abs=3)


def test_area_keeps_whole_outline_and_clips_the_drawing():
    _, W, H = app_frame(BB)
    g = box(W - 200, 100, W + 5000, 900)
    a = S.section(SITE, BB, ["a"], [{"type": "a", "id": "1", "name": "x", "geom": g}])["areas"][0]
    assert from_flat_rings(a["clip"]).area == pytest.approx(200 * 800, rel=1e-3)
    full = from_flat_rings(a["full"]).bounds                 # lon/lat, to 5 decimal places
    assert (full[2] - BB["min_lon"]) / (BB["max_lon"] - BB["min_lon"]) * W == pytest.approx(W + 5000, abs=2)
    assert a["extends"] and a["continues"]["app"][0] == pytest.approx(W, abs=0.2)


def test_simplification_stays_within_its_tolerance():
    _, W, H = app_frame(BB)
    t = np.linspace(0, 2 * math.pi, 400, endpoint=False)
    from shapely.geometry import Polygon
    g = Polygon(np.c_[W / 2 + 300 * np.cos(t), H / 2 + 300 * np.sin(t)])
    a = S.section(SITE, BB, ["a"], [{"type": "a", "id": "1", "name": "x", "geom": g}])["areas"][0]
    assert from_flat_rings(a["clip"]).hausdorff_distance(g) <= S.CLIP_TOLERANCE_M + 0.1


def test_parts_of_one_site_are_one_site():
    fs = [{"type": "a", "id": "7", "name": "x", "geom": box(i * 100, 0, i * 100 + 50, 50)} for i in range(3)]
    s = S.section(SITE, BB, ["a"], fs)
    assert s["counts"]["a"]["on_model"] == 1 and len(s["areas"]) == 1


def test_bng_lines_up_with_the_app_frame():
    """The corners of the model, sent out as BNG, come back to the app's own frame."""
    from pyproj import Transformer
    _, W, H = app_frame(BB)
    to = Transformer.from_crs(4326, 27700, always_xy=True)
    for lon, lat, x, y in ((BB["min_lon"], BB["min_lat"], 0, 0), (BB["max_lon"], BB["max_lat"], W, H)):
        p = S.bng_to_app(Point(*to.transform(lon, lat)), BB)
        assert math.hypot(p.x - x, p.y - y) < 0.05


# ---------------------------------------------------------------- fetching

def test_wfs_pages_until_all_are_read(tmp_path):
    seen = []

    def reply(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        seen.append(q)
        i, n = int(q["startIndex"]), int(q["count"])
        return json.dumps({"numberMatched": 5, "features": [{"id": k} for k in range(i, min(5, i + n))]})
    c = S.client(tmp_path, "t", "test", reply)
    got = S.wfs(c, "https://x/ows", "protectedareas:sssi", (0, 0, 1, 1), ["PA_CODE"], page=2)
    assert [f["id"] for f in got] == [0, 1, 2, 3, 4] and [q["startIndex"] for q in seen] == ["0", "2", "4"]
    assert all(q["cql_filter"].startswith("INTERSECTS(") for q in seen)


def test_a_cut_short_reply_splits_the_box(tmp_path):
    pts = [(10, 10), (90, 10), (10, 90), (90, 90), (55, 55)]

    def reply(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        x0, y0, x1, y1 = map(float, q["geometry"].split(","))
        rows = [{"attributes": {"DES_REF": i}, "geometry": {"x": x, "y": y}} for i, (x, y) in enumerate(pts) if x0 <= x <= x1 and y0 <= y <= y1]
        return json.dumps({"features": rows[:2], **({"exceededTransferLimit": True} if len(rows) > 2 else {})})
    got = S.query_unpaged(S.client(tmp_path, "t", "test", reply), "https://x/0", (0, 0, 100, 100), "DES_REF", "DES_REF")
    assert sorted(r["attributes"]["DES_REF"] for r in got) == [0, 1, 2, 3, 4]


def test_only_the_open_datasets_are_ever_named():
    """NatureScot's server also holds species records and HES's the Canmore
    folder: neither may be asked for."""
    assert all(re.match(r"^(protectedareas:(sssi|sac|spa|ramsar|nnr|lnr)|administrative:nco|habitatsandspecies:awi|renewables:carbonpeatlandmap2016)$", t)
               for t in nature.TYPENAMES)
    assert all(p.split("/")[0] in ("Listed_Buildings", "Scheduled_Monuments", "Gardens_and_Designed_Landscapes", "Battlefields_Inventory_Boundary",
                                   "World_Heritage_Sites", "Conservation_Areas") for p, _, _ in heritage.LAYERS.values())


# ---------------------------------------------------------------- New York rules

def test_restricted_and_archaeological_listings_are_withheld():
    assert "NOT LIKE '%Restricted%'" in heritage_ny.WHERE
    for name in ("Smith Archeological Site", "Old Burial Ground", "Seneca Village Site", "Rural Cemetery"):
        assert heritage_ny.withheld({"RESNAME": name, "ResType": "district"}), name
    assert heritage_ny.withheld({"RESNAME": "Anything", "ResType": "site"})
    assert not heritage_ny.withheld({"RESNAME": "Remington Stables", "ResType": "building"})


@pytest.mark.parametrize("mod", [nature_ny, heritage_ny])
def test_a_tier_a_site_fetches_nothing(mod, tmp_path, monkeypatch):
    from hyperscale_landscapes import indigenous
    monkeypatch.setattr(indigenous, "is_tier_a", lambda p: True)
    with pytest.raises(SystemExit, match="Tier A"):
        mod.fetch(SITE, tmp_path, transport=lambda url: pytest.fail("a request was made"))


def test_a_conservation_easement_is_never_named(tmp_path):
    ring = [[-2.99, 55.955], [-2.98, 55.96], [-2.98, 55.955], [-2.99, 55.955]]

    def reply(url):
        f = [{"attributes": {"OBJECTID": 9, "Unit_Nm": "J. Doe Farm", "FeatClass": "Easement", "GAP_Sts": "2"}, "geometry": {"rings": [ring]}}] if "PADUS" in url else []
        assert "EsmtHldr" not in url and "Comments" not in url
        return json.dumps({"features": f})
    s = {"properties": {**SITE["properties"], "dev_only": True, "indigenous_context": {"tier_final": "C"}}}
    out = nature_ny.fetch(s, tmp_path, transport=reply)
    assert "Doe" not in json.dumps(out) and out["areas"][0]["name"] == "Conservation easement"


# ---------------------------------------------------------------- the registry and the bundles

def test_registry_rows_are_complete():
    rows = load_site_layers()
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert r["print"] is False and r["label"] in ("DATA", "REPORTED", "MODELLED") and "JC" in r["why_status"], r["id"]
        assert (r["kind"] == "drape") == ("drape" in r) and r["why"].endswith("Screen only."), r["id"]


def test_every_bundle_has_its_site_layers(baked):
    reg = load_site_layers()
    for sid, b in baked.items():
        region = b.get("region") or "GB-SCT"
        for sec in ("nature", "heritage", "community"):
            s = b[sec]
            types = [t["id"] for r in reg if r["section"] == sec and r["region"] == region and r["kind"] != "drape" for t in r["types"]]
            if sec == "community" and not s["nearest"]:      # no open council boundaries here: it says so
                assert "not included" in s["statement"], sid
                types = []
            assert set(types) == set(s["nearest"]) == set(s["counts"]), (sid, sec)
            assert all(t in s["attribution"] for t in types), (sid, sec)
            assert all(x["licence"] and x["retrieved"] and x["service"].startswith("https://") for x in s["sources"]), sid
            _, W, H = app_frame(b["bbox"])
            for a in s["areas"]:
                for ring in (r for poly in a["clip"] for r in poly):
                    assert min(ring) >= -0.2 and max(ring[::2]) <= W + 0.2 and max(ring[1::2]) <= H + 0.2, (sid, a["name"])
            for t, n in s["nearest"].items():
                assert n is None or (0 <= n["m"] <= s["search_m"] and 0 <= n["bearing"] <= 360), (sid, t)


def test_no_people_or_withheld_places_in_the_bundles(baked):
    for sid, b in baked.items():
        for sec in ("nature", "heritage", "community", "grid", "connectivity"):
            t = json.dumps(b.get(sec) or {})
            assert not re.search(r"[\w.]+@[\w.]+\.\w+", t), (sid, sec, "an email address")
            assert not re.search(r"\"(owner|customer_name|contact|phone|address_line)", t, re.I), (sid, sec)
        if b.get("region") == "US-NY":
            names = [x["name"] for x in b["heritage"]["areas"] + b["heritage"]["points"] + b["heritage"]["edge"]]
            assert not [n for n in names if heritage_ny.WITHHOLD.search(n)], sid
