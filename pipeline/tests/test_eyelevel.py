"""Eye-level maths (brief, stage 1), on the fixture shared with tests/web/eyelevel.test.mjs."""
import json
from pathlib import Path

import numpy as np
import pytest

from hyperscale_landscapes import eyelevel_math as em

F = json.loads((Path(__file__).parent / "fixtures" / "eyelevel_cases.json").read_text())


def test_field_of_view():
    for c in F["hfov"]:
        assert em.hfov_from_lens(c["focal_mm"], c["sensor_mm"]) == pytest.approx(c["hfov"], abs=c["tol"])
    v = F["vfov"]
    assert em.vfov_from_hfov(v["hfov"], v["aspect"]) == pytest.approx(v["vfov"], abs=v["tol"])


def test_curvature_drop_at_1_5_and_10_km():
    for c in F["drop"]:
        assert em.curvature_drop(c["d"]) == pytest.approx(c["drop"], abs=c["tol"])


def test_camera_on_a_slope():
    s = F["slope"]
    for c in s["cases"]:
        cam = em.place_camera(c["x"], c["y"], lambda x, y: (s["a"] + s["bx"] * x + s["by"] * y, "test"), c["h"])
        assert (cam["ground_m"], cam["z"], cam["source"]) == (pytest.approx(c["ground"]), pytest.approx(c["z"]), "test")
    with pytest.raises(ValueError):
        em.place_camera(0, 0, lambda x, y: None)


def test_lens_height_needs_a_reason_outside_the_range():
    for c in F["lens_ok"]:
        assert em.check_lens(c["h"], c.get("reason")) == c["h"]
    for c in F["lens_errors"]:
        with pytest.raises(ValueError):
            em.check_lens(c["h"], c.get("reason"))


def test_distance_to_the_red_line():
    r = F["red_line"]
    for c in r["cases"]:
        d = em.distance_to_polygons(c["x"], c["y"], r["polys"])
        assert d["distance_m"] == pytest.approx(c["distance"]) and d["at"] == pytest.approx(c["at"]) and d["inside"] is c["inside"]


def test_visibility_over_a_ridge():
    r = F["ridge"]
    pts = [{"x": 0, "y": r["target_y"], "z": h} for h in r["heights"]]
    for c in r["cases"]:
        v = em.visibility(r["eye"], pts, lambda x, y: c["ridge"] if r["y0"] <= y <= r["y1"] else 0.0)
        assert v["fraction"] == pytest.approx(c["fraction"])
        assert (v["highest"] or {}).get("z") == c["highest"]


def test_sun_position():
    for c in F["sun"]:
        s = em.sun_position(*c["date"], c["utc_hours"], c["lat"], c["lon"])
        assert s["altitude"] == pytest.approx(c["altitude"], abs=c["tol"]), c["note"]
        assert s["azimuth"] == pytest.approx(c["azimuth"], abs=c["tol"] * 2), c["note"]


def test_wires_are_taken_out_of_the_surface_and_trees_stay():
    from hyperscale_landscapes.eyelevel import without_thin
    ground = np.full((40, 40), 50, np.float32)
    fine = np.full((80, 80), 50, np.float32)
    fine[:, 21:23] = 70                                  # a wire
    fine[40:48, 60:68] = 58                              # a tree inside the strip
    fine[:, 5] = 70                                      # thin, but outside it
    grid = fine.reshape(40, 2, 40, 2).mean(axis=(1, 3))
    strip = np.zeros((40, 40), bool)
    strip[:, 8:36] = True
    out, hit = without_thin(grid, ground, fine, strip)
    assert (out[:, 8:14] == 50).all()
    assert (out[20:24, 30:34] == 58).all()
    assert (out[:, 2] == 60).all() and not hit[:, :8].any()
