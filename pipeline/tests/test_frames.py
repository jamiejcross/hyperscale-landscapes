"""Model frames against application boundaries (tools/check_frames.py)."""
import json
import sys

import pytest

from hyperscale_landscapes.paths import data_dir

pytest.importorskip("pyproj")
sys.path.insert(0, str(data_dir().parent / "tools"))
import check_frames as C  # noqa: E402

SITES = dict(C.sites())


def test_the_measured_table():
    """The figures in docs/gis-quality.md, Stage 5."""
    r = {s: C.check(p)["red_lines"][0] for s, p in SITES.items() if C.check(p)["red_lines"]}
    assert len(r) == 9
    assert r["chapelcross"]["pin_m"] == pytest.approx(540, abs=5) and r["greenock"]["pin_m"] == pytest.approx(7, abs=2)
    assert r["duns"]["share_in_frame"] == pytest.approx(0.72, abs=0.01)
    assert all(v["share_in_frame"] > 0.999 for s, v in r.items() if s != "duns" and SITES[s]["frame"]["basis"] == "red line")
    assert all(v["share_in_frame"] > 0.999 for s, v in r.items() if s not in ("ravenscraig", "duns"))


def test_main_ground_leaves_out_access_strips():
    red = C.geometry(SITES["duns"])[2]
    assert red.area / 1e4 == pytest.approx(148, abs=1) and C.main_ground(red).area / 1e4 == pytest.approx(87, abs=1)


@pytest.mark.parametrize("sid", SITES)
def test_frame_record_matches_the_check(sid):
    f, red = SITES[sid]["frame"], C.check(SITES[sid])["red_lines"]
    assert f["basis"] in ("pin", "red line") and f["planning_ref"] == (red[0]["ref"] if red else None)
    assert f["red_line_in_frame"] == (pytest.approx(red[0]["share_in_frame"], abs=0.006) if red else None)
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((data_dir() / "sites/schema.json").read_text())
    jsonschema.validate(json.loads((data_dir() / f"sites/{sid}.geojson").read_text()), schema)
