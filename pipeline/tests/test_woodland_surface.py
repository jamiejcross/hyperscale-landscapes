"""The woodland layer: what is kept for a print, and the solid it makes."""
import base64
import json

import numpy as np
import pytest

from conftest import FIXTURE_BBOX, FIXTURES
from hyperscale_landscapes.pipeline import BuildOptions, build
from hyperscale_landscapes.providers import woodland_surface as W

CASES = json.loads((FIXTURES / "woodland.json").read_text())     # also read by tests/web/woodland.test.mjs


@pytest.mark.parametrize("c", CASES, ids=[c["name"] for c in CASES])
def test_what_is_kept(c):
    m, z, facts = W.printable(np.array(c["z_dm"]).reshape(c["h"], c["w"]) / 10, 8.0, c["mm_per_m"])
    assert "".join(map(str, m.astype(int).ravel())) == c["mask"] and facts == c["facts"]
    assert z.min() >= W.NOT_TREE_M


def test_rules():
    by = {c["name"]: c for c in CASES}
    assert "1" not in by["a hedge and two trees are too small"]["mask"]
    assert by["a wood with a small gap"]["mask"][5 * 18 + 5] == "1"
    assert by["a large clearing stays open"]["mask"][5 * 18 + 8] == "0"
    assert by["mixed, 250 mm"]["facts"]["dropped_ha"] <= by["mixed, 150 mm"]["facts"]["dropped_ha"]


def test_wording():
    f = {"printed_ha": 44.3, "dropped_ha": 8.6}
    assert W.text(f, ["2020-2021"], 0) == "Woodland: 44.3 ha of tree canopy at its average height, from LiDAR surveyed 2020–2021; 8.6 ha too small to print is left out"
    assert "1.4% MODELLED (Meta/WRI)" in W.text(f, ["2020-2021"], 1.4) and "LiDAR" not in W.text(f, [], 100.0)


def _section(h_m=12.0):
    z = np.zeros((84, 78), np.uint8); z[20:60, 20:60] = round(h_m / W.STEP_M)
    return {"w": 78, "h": 84, "step_m": W.STEP_M, "cell_m": 8.0, "smoothed_m": 10, "min_height_m": 2.5, "evidence": "DATA", "pct_modelled": 0.0,
            "programmes": ["phase-5"], "years": ["2020-2021"], "modelled_dates": [], "canopy_ha": 10.0, "attribution": "test credit",
            "data": base64.b64encode(z.tobytes()).decode()}


def test_build(offline_cache, tmp_path, monkeypatch):
    """Watertight and support-free with the layer on, always in its own green; and everything else unchanged."""
    import trimesh
    monkeypatch.setattr(W, "load", lambda *a, **k: _section())
    opts = dict(**FIXTURE_BBOX, elevation="srtm", labels=False)
    off = build(BuildOptions(**opts, out_dir=str(tmp_path / "off")))
    on = build(BuildOptions(**opts, woodland=True, stl=True, out_dir=str(tmp_path / "on")))
    green = build(BuildOptions(**opts, preset="woodland", out_dir=str(tmp_path / "green")))
    assert off["woodland"] is None and "woodland" not in off["layers"]
    assert on["layers"]["woodland"]["watertight"] and on["union"]["watertight"] and on["stats"]["support_free"]
    for k, v in off["layers"].items():
        assert on["layers"][k] == v, k
    assert on["print_objects"]["Woodland"]["colour"] == "#4F7A3A" and "woodland" not in on["print_objects"]["Land"]["layers"] and green["print_objects"]["Woodland"]["faces"] == on["layers"]["woodland"]["faces"]
    assert on["woodland"]["years"] == ["2020-2021"] and "test credit" in on["attribution"]
    g = trimesh.load(green["outputs"]["3mf"]).geometry["Woodland"]
    k = on["world"]["scale_mm_per_m"]
    land = trimesh.load(off["outputs"]["3mf"]).geometry["Land"]
    top = g.vertices[g.vertices[:, 2] == g.vertices[:, 2].max()][0]
    ground = land.vertices[np.argmin(((land.vertices[:, :2] - top[:2]) ** 2).sum(1) - land.vertices[:, 2] * 1e-6)][2]
    assert (top[2] - ground) / k == pytest.approx(12.0, abs=2.5)
