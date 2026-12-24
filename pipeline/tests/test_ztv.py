"""The visibility map (docs/ztv-method.md, Tests) on made-up ground."""
import math

import numpy as np
import pytest
from shapely.geometry import box

from hyperscale_landscapes import ztv as Z
from hyperscale_landscapes.eyelevel_math import curvature_drop, line_of_sight

N, RES, REACH = 401, 5.0, 1000.0
ORG = (0.0, N * RES)
MID = N * RES / 2
flat = lambda v=0.0: np.full((N, N), v, np.float32)
xs = (np.arange(N) + 0.5) * RES

HAVE = {"larbert", "auchtertool-cato", "south-gyle", "chapelcross", "greenock", "ravenscraig"}
ANYWHERE = {"westerhill", "duns", "coldstream"}      # a height and a boundary, but no layout


def dist():
    x, y = np.meshgrid(xs, ORG[1] - xs)
    return np.hypot(x - MID, y - MID)


def test_flat_ground_is_all_visible():
    seen = Z.sweep(flat(), flat(1.6), ORG, [(MID, MID, 20.0)], reach=REACH)
    d = dist()
    assert seen[(d < REACH - 10) & (d > 10)].all() and not seen[d > REACH + 5].any()


def test_one_ridge_hides_what_geometry_says():
    """A 15 m wall 200 m away hides ground from a 20 m roof until 200 x (20 - 1.6) / (20 - 15) = 736 m."""
    g = flat()
    c = int((MID + 200) / RES)
    g[:, c] = 15.0
    seen = Z.sweep(g, g + 1.6, ORG, [(MID, MID, 20.0)], reach=REACH)
    row = seen[N // 2]
    first = next(i for i in range(c + 1, N) if row[i])
    assert xs[first] - MID == pytest.approx((xs[c] - MID) * 18.4 / 5, abs=12)
    assert not row[c + 3:first].any() and row[: N // 2 - 2].any() and row[:20][xs[:20] > MID - REACH + 5].all()


def test_curvature_hides_the_foot_at_10_km():
    """On flat ground an eye at ground level loses the lowest 6.67 m of a target 10 km away."""
    n, res = 2101, 10.0
    g = np.zeros((5, n), np.float32)
    assert curvature_drop(10_000) == pytest.approx(6.675, abs=0.001)
    # seen from the eye the ground between bulges by at most d1 x d2 / 2R', so a target at h is seen from ground level only past h = d^2/2R'
    look = lambda h: Z.sweep(g, g, (0.0, 25.0), [(5.0, 12.5, h)], reach=10_010, res=res)[2, 1000]
    assert look(6.9) and not look(6.4)


def test_agrees_with_the_eye_level_sight_line():
    """The same answer as eyelevel_math.line_of_sight on rough ground."""
    from scipy.ndimage import gaussian_filter, map_coordinates
    rng = np.random.default_rng(3)
    g = gaussian_filter(rng.normal(size=(N, N)), 12).astype(np.float32)
    g *= 12 / g.std()
    top = float(g[N // 2, N // 2]) + 25
    seen = Z.sweep(g, g + 1.6, ORG, [(MID, MID, top)], reach=REACH)
    at = lambda x, y: float(map_coordinates(g, [[(ORG[1] - y) / RES - 0.5], [x / RES - 0.5]], order=1)[0])
    same = total = 0
    for r, c in rng.integers(20, N - 20, (400, 2)):
        x, y = xs[c], ORG[1] - xs[r]
        if not 30 < math.hypot(x - MID, y - MID) < REACH - 10:
            continue
        total += 1
        same += bool(seen[r, c]) == line_of_sight((x, y, float(g[r, c]) + 1.6), (MID, MID, top), at, start=7.5)
    assert 0.2 < seen[dist() < REACH].mean() < 0.95 and total > 200 and same / total > 0.98


def test_roof_points():
    p = Z.roof_points(box(0, 0, 100, 50))
    assert len(p) == 2 * 4 + 2 * 2 + 1 and [50, 25] in p.tolist()


def test_only_sites_with_a_stated_height():
    assert Z.targets({"properties": {"massing": {"buildings": [{"name": "x", "height_m": None, "geometry": {}}]}}}) == []


def _site(**massing):
    from pyproj import Transformer
    back = Transformer.from_crs(27700, 4326, always_xy=True).transform
    # a 300 m square with a 20 m wide access strip running 400 m east of it
    ring = [(0, 0), (300, 0), (300, 100), (700, 100), (700, 120), (300, 120), (300, 300), (0, 300), (0, 0)]
    red = {"type": "Polygon", "coordinates": [[back(285000 + x, 683000 + y) for x, y in ring]]}
    return {"properties": {"massing": {"buildings": [], "red_line": {"geometry": red}, "extent": {"height_m": 15}, **massing}}}


def test_anywhere_needs_a_height_a_boundary_and_no_layout():
    assert Z.anywhere(_site())["height_m"] == 15
    assert Z.anywhere(_site(extent={})) is None and Z.anywhere(_site(red_line=None)) is None
    assert Z.anywhere(_site(extent={"height_m": 15, "layout_note": "published, not yet traced"})) is None


def test_anywhere_tests_the_whole_site_but_not_its_access_strip():
    a = Z.anywhere(_site())
    assert a["geom"].area == pytest.approx(300 * 300 + 400 * 20, rel=0.01)
    assert a["wide"].area == pytest.approx(300 * 300, rel=0.02)
    p = Z.boundary_points(a["wide"]) - [285000, 683000]
    assert len(p) == pytest.approx(36 + 24, abs=4)                      # a 50 m grid, and every 50 m of the edge
    assert p[:, 0].min() < 2 and 298 < p[:, 0].max() < 315


def test_wires_are_not_a_wall():
    from pyproj import Transformer
    back = Transformer.from_crs(27700, 4326, always_xy=True).transform
    way = lambda kind, y: {"tags": {"power": kind}, "geometry": [dict(zip(("lon", "lat"), back(285000 + x, 683000 - y))) for x in (0, 500)]}
    m = Z.wire_mask([way("line", 100), way("minor_line", 300), way("cable", 400)], (100, 100), (285000.0, 683000.0))
    rows = np.flatnonzero(m[:, 50])
    assert set(range(17, 23)) <= set(rows) and set(range(59, 61)) <= set(rows)
    assert not m[25:57].any() and not m[63:].any()
    assert Z.wire_mask([way("cable", 400)], (100, 100), (285000.0, 683000.0)) is None


def test_wires_go_and_trees_beside_them_stay():
    ground = np.full((20, 20), 50, np.float32)
    fine = np.full((100, 100), 50, np.float32)
    fine[:, 20] = fine[:, 26:29] = 70                    # two wires, 1 m and 3 m across
    fine[40:48, 60:66] = 58                              # a tree
    top = Z.solid_top(fine, ground)
    assert (top[:, 4:6] == 50).all()
    assert top[8, 12] == top[9, 12] == 58
    bare = np.full((100, 100), np.nan, np.float32)
    assert np.isnan(Z.solid_top(bare, ground)).all()


def test_counts_of_buildings_and_paths():
    from pyproj import Transformer
    ll = Transformer.from_crs(27700, 4326, always_xy=True).transform
    e0, n1 = 285000.0, 684000.0
    v = np.zeros((200, 200), np.uint8)              # 1 km square: the west half sees one building
    v[:, :100] = 1
    v[150:, :100] = 254                             # and its south end is under trees
    r = {"origin": (e0, n1), "near": np.ones((200, 200), bool), "layers": {("screened", "stated"): v}}

    def building(e, n):
        (x0, y0), (x1, y1) = ll(e - 5, n - 5), ll(e + 5, n + 5)
        return {"bounds": {"minlon": x0, "minlat": y0, "maxlon": x1, "maxlat": y1}}

    path = [dict(zip(("lon", "lat"), ll(285100 + d, 683800))) for d in (0, 800)]      # 400 m in each half
    osm = {"base": "test", "buildings": [building(285200, 683700), building(285800, 683700), building(285200, 683100)], "paths": [{"geometry": path}]}
    out = Z.counts(r, osm)
    got = out["screened_stated"]
    assert out["mapped_buildings"] == 3 and got["mapped_buildings"] == 1
    assert out["public_path_km"] == pytest.approx(0.8, abs=0.05) and got["public_path_km"] == pytest.approx(0.4, abs=0.05)


@pytest.mark.parametrize("site", sorted(HAVE | ANYWHERE))
def test_screen_layer_in_the_bundle(site):
    import gzip
    import json
    raw = (Z.data_dir() / "sites" / f"{site}.bundle.json.gz").read_bytes()
    assert len(raw) < 5_000_000
    v = json.loads(gzip.decompress(raw))["visibility"]
    share = {k: {c["c"]: c["share"] for c in d["classes"]} for k, d in v["drapes"].items()}
    assert set(share) == {"bare", "screened"} and 9 not in share["bare"] and share["screened"][9] > 0
    seen = {k: sum(x for c, x in d.items() if c not in (Z.NONE_SEEN, 9)) for k, d in share.items()}
    assert 0 < seen["screened"] < seen["bare"] <= 1
    for d in v["drapes"].values():
        assert {c["c"] for c in d["classes"]} <= {c["c"] for c in d["legend"]}
        x0, y0, x1, y1 = d["raster"]["app"]
        assert min(-x0, -y0) >= 2700 and (Z.data_dir() / "sites" / d["raster"]["file"]).stat().st_size == d["raster"]["bytes"] < 1_000_000


def test_picture_lies_where_the_map_does():
    """A cell of the National Grid map comes back at its own place in the model's frame."""
    from PIL import Image
    ring = Z.ring_box({"bbox": {"min_lat": 56.0, "max_lat": 56.01, "min_lon": -3.8, "max_lon": -3.78}, "detail": {"elevation": {"x0_m": -500, "y_top_m": 1600, "w": 200, "h": 210, "dx_m": 10, "dy_m": 10}}})
    e, n = (float(v) for v in ring["to_bng"](302.5, 807.5))
    org = (math.floor(e / 5) * 5 - 2000.0, math.floor(n / 5) * 5 + 2005.0)
    v = np.zeros((900, 900), np.uint8)
    v[401 - 1:401 + 1, 400 - 1:400 + 2] = 1
    v[:, :100] = 255
    lay = {(k, "stated"): v for k in ("bare", "screened")}
    r = {"site": "t", "origin": org, "ground": v, "layers": lay, "targets": [{"kind": "building"}]}
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        Z.section(r, {"bbox": {"min_lat": 56.0, "max_lat": 56.01, "min_lon": -3.8, "max_lon": -3.78}, "detail": {"elevation": {"x0_m": -500, "y_top_m": 1600, "w": 200, "h": 210, "dx_m": 10, "dy_m": 10}}}, {}, "2020", Path(d))
        k = np.array(Image.open(Path(d) / "t.visibility.bare.png"))
    rows, cols = np.nonzero(k == 1)
    assert abs(cols.mean() * 5 + 2.5 - 500 - 302.5) < 8 and abs(1600 - (rows.mean() * 5 + 2.5) - 807.5) < 8


def test_every_scottish_site_with_a_height_and_an_outline_or_boundary_has_the_layer_and_no_other():
    import gzip
    import json
    have = {p.name.split(".")[0] for p in (Z.data_dir() / "sites").glob("*.bundle.json.gz") if "visibility" in json.loads(gzip.decompress(p.read_bytes()))}
    could = {p.stem for p in (Z.data_dir() / "sites").glob("*.geojson") if "properties" in (d := json.loads(p.read_text())) and d["properties"].get("region", "GB-SCT") == "GB-SCT" and (Z.targets(d) or Z.anywhere(d))}
    assert have == could == HAVE | ANYWHERE
