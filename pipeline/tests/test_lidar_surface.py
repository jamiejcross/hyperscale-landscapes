"""The LiDAR surface files: nested grids, shared edges and heights."""
import base64

import numpy as np

from hyperscale_landscapes import lidar_surface as L


def test_grids_nest_on_shared_lines():
    f = L.nested((3215.0, 1660.0), 3000.0, (-9000.0, -9500.0, 11000.0, 10500.0))
    assert [g["w"] > 0 for g in f] == [True] * 3
    for a, b in zip(f, f[1:]):
        for lo, d in ((a["x0_m"] - b["x0_m"], b["dx_m"]), (b["y_top_m"] - a["y_top_m"], b["dy_m"])):
            assert lo >= 0 and abs(lo / d - round(lo / d)) < 1e-6
    x, y = L.vertices(f[0])
    assert abs(x[-1] - 3215) < 1e-6 and abs(y[-1]) < 1e-6
    x, y = L.vertices(f[2])
    assert x[0] <= -9000 and x[-1] >= 11000 and y[0] >= 10500 and y[-1] <= -9500


def test_edges_follow_the_wider_grid():
    f = L.nested((300.0, 300.0), 90.0, None)
    rng = np.random.default_rng(1)
    outer, z = rng.random((f[1]["h"], f[1]["w"])) * 20, rng.random((f[0]["h"], f[0]["w"])) * 20
    j = L.join_edges(z, f[0], outer, f[1])
    k = round(f[1]["dx_m"] / f[0]["dx_m"])
    c = round((f[0]["x0_m"] - f[1]["x0_m"]) / f[1]["dx_m"])
    r = round((f[1]["y_top_m"] - f[0]["y_top_m"]) / f[1]["dy_m"])
    assert np.allclose(j[0, ::k], outer[r, c:c + (f[0]["w"] - 1) // k + 1])
    assert np.allclose(j[0, 1], (j[0, 0] + j[0, k]) / 2 if k == 2 else j[0, 1])
    assert np.array_equal(j[1:-1, 1:-1], z[1:-1, 1:-1])


def test_heights_keep_gaps():
    z = np.array([[1.04, np.nan, 3.0], [np.nan, -2.5, 0.0]])
    d = np.frombuffer(base64.b64decode(L.encode_heights(z)), "<i2").reshape(2, 3).cumsum(axis=1)
    assert d.tolist() == [[10, L.GAP_DM, 30], [L.GAP_DM, -25, 0]]


def test_flat_ground_is_evenly_shaded():
    s = L.shade(np.zeros((20, 20)), 5.0)
    assert np.ptp(s) < 1e-6 and 0.7 < s[0, 0] < 0.85
