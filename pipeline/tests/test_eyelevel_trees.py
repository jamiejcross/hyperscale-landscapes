"""Crown widths, crown bases and the packed tree record (GIS quality brief, stage 8a)."""
import numpy as np
import pytest

from hyperscale_landscapes import eyelevel_trees as T


def cone(shape, row, col, top, slope):
    r, c = np.indices(shape)
    return np.maximum(0, top - slope * np.hypot(r - row, c - col))


def test_crowns_do_not_run_into_a_neighbour():
    pytest.importorskip("scipy")
    chm = np.maximum(cone((40, 60), 20, 18, 15, 1.2), cone((40, 60), 20, 40, 9, 1.0))
    lab = T.crowns(chm, [20, 20], [18, 40], 2.0)
    assert lab[20, 18] == 1 and lab[20, 40] == 2 and lab[20, 24] == 1 and lab[20, 36] == 2
    assert set(np.unique(lab)) == {0, 1, 2} and lab[0, 0] == 0
    r, clamped = T.crown_radii(lab, 2, 1.0)
    assert clamped <= 1 and r[0] > r[1] > 4


def test_crown_radius_is_that_of_a_circle_of_the_same_area_and_is_clamped():
    r, clamped = T.crown_radii(np.array([[1] * 50, [2] + [0] * 49]), 2, 1.0)
    assert r[0] == pytest.approx(np.sqrt(50 / np.pi)) and r[1] == T.R_MIN_M and clamped == 1


def test_base_is_the_fifth_percentile_of_returns_over_a_metre():
    H = T.BaseHistogram([20.0, 10.0, 10.0])
    H.add(np.ones(105, int), np.r_[np.full(5, 0.4), np.linspace(4, 19.9, 100)])     # ground returns are ignored
    H.add(np.full(100, 2), np.full(100, 8.0))                                       # too high: held to the limit
    H.add(np.array([3, 3, 3]), np.array([5.0, 6.0, 30.0]))                          # too few; one stray
    base, assumed, share, n = H.result()
    assert base[0] == pytest.approx(4.7, abs=0.2) and base[1] == pytest.approx(T.BASE_MAX * 10) and share[1] == pytest.approx(0.8)
    assert list(assumed) == [False, False, True] and base[2] == pytest.approx(T.BASE_ASSUMED * 10)
    assert H.strays == 1 and list(n) == [100, 100, 2]


def test_record_round_trip():
    d = T.decode(T.encode([10.04, 3000.0], [5.0, 1.0], [12.3, 30.0], [4.5, 9.0], [2.1, 8.0], [1, 3], np.array([True, False])))
    assert list(d["x"]) == [3000.0, 10.0] and list(d["type"]) == [3, 1] and list(d["assumed"]) == [False, True] and d["base"][1] == pytest.approx(2.1)


def test_tile_names_and_the_licence_exception():
    assert T.tile_name(284720, 683836) == "NS8483" and T.tile_name(320907, 690445) == "NT2090"
    out = T.measure_bases(np.zeros((2, 2), int), [5.0], None, None, "phase-2")
    assert "OGL" in out["info"]["note"] and out["hist"].result()[1].all()
