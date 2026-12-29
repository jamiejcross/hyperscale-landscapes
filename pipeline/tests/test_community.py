"""The community layer (seven-layers brief, C): aggregate statistics only."""
import json

import pytest
from shapely.geometry import Point, box

from hyperscale_landscapes.providers import community as C
from hyperscale_landscapes.providers import community_ny as NY
from hyperscale_landscapes.providers import community_uk as UK
import test_site_layers
from test_site_layers import BB

baked = test_site_layers.baked      # the shared fixture; assigned, because pyflakes reads an imported one as unused


def test_area_weighting_and_its_range():
    red = Point(0, 0)
    zones = [{"geom": box(-500, -500, 500, 500), "pop": 100, "moe": 10}, {"geom": box(900, -50, 1100, 50), "pop": 40, "moe": 5}, {"geom": box(9000, 0, 9100, 100), "pop": 7}]
    one, two, five = C.radii(red, zones)
    assert one["people"] == pytest.approx(100 + 20, abs=1) and (one["low"], one["high"]) == (100, 140)
    assert two["people"] == five["people"] == 140 and one["moe"] == pytest.approx((100 + 6.25) ** 0.5, abs=1)


def test_a_councils_contact_details_are_dropped(tmp_path):
    w, s = BB["min_lon"], BB["min_lat"]
    f = {"features": [{"geometry": {"type": "Polygon", "coordinates": [[[w, s], [w + .01, s], [w + .01, s + .01], [w, s]]]},
                       "properties": {"cc_name": "SEATON", "active": "Yes", "url": "https://x/contact", "secretary": "A Person", "email": "a@b.com", "local_authority": "East Lothian"}}]}
    p = tmp_path / "cc.geojson"
    p.write_text(json.dumps(f))
    (c,) = UK.hub_councils(str(p), BB)
    assert c["name"] == "Seaton Community Council" and c["status"] == "active"
    assert not any(x in str({k: v for k, v in c.items() if k != "geom"}) for x in ("Person", "a@b.com", "https"))
    assert UK.council("X", "Disbanded", c["geom"], "1")["status"] == "disbanded" and UK.council("X", " ", c["geom"], "1")["status"] == "not stated"


def test_acs_reads_new_york_block_groups_only():
    got = NY.parse_acs(["GEO_ID|B01003_E001|B01003_M001", "1500000US361090023001|718|165", "1500000US340010001001|5|1", "0400000US36|1|1", "1500000US361090023002|0|-555555555"])
    assert got == {"361090023001": [718, 165], "361090023002": [0, 0]}
    with pytest.raises(RuntimeError, match="unexpected columns"):
        NY.parse_acs(["GEO_ID|SOMETHING|ELSE"])


def test_reservations_are_not_read_as_towns():
    assert set(NY.KINDS) == {"43", "25", "47"}, "towns, cities and villages; a reservation has its own code"


def test_baked_statistics_are_whole_areas(baked):
    for sid, b in baked.items():
        c = b["community"]
        w = [r["people"] for r in c["population"]["within"]]
        assert w == sorted(w) and all(r["low"] <= r["people"] + 1 and r["people"] <= r["high"] + 1 for r in c["population"]["within"]), sid
        shares = sum(z["share"] for d in c["drapes"].values() for z in d["classes"])
        assert shares <= 1.005, sid
        if "dac" in c["drapes"]:
            assert "superseded" in c["deprivation"]["edition"] and "superseded" in c["drapes"]["dac"]["note"], sid
        else:
            assert all(1 <= z["rank"] <= 6976 and z["decile"] == min(10, -(-z["rank"] * 10 // 6976)) for z in c["deprivation"]["areas"]), sid
