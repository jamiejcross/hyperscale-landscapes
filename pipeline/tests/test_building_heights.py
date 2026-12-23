"""Building heights measured from LiDAR (GIS quality brief, Stage 2), on small made-up grids."""
import json
from pathlib import Path

import numpy as np
import pytest
from rasterio.transform import from_origin
from shapely.geometry import Polygon, box

from hyperscale_landscapes.providers import building_heights as BH

CASES = json.loads((Path(__file__).parent / "fixtures" / "building_heights.json").read_text())
T = from_origin(0, 60, 1, 1)                     # a 60 m square at 1 m, row 0 north


def grid(fill=0.0):
    return np.full((60, 60), fill, np.float32)


def put(a, x0, y0, x1, y1, z):
    a[60 - y1:60 - y0, x0:x1] = z
    return a


@pytest.mark.parametrize("c", CASES["choose"], ids=lambda c: c["why"])
def test_order_of_sources(c):
    assert BH.choose(c["tags"], c["measured"]) == (c["h"], c["source"])


@pytest.mark.parametrize("c", CASES["text"], ids=lambda c: c["text"][:50] or "empty")
def test_wording(c):
    assert BH.heights_text(c["counts"], c["years"], c["raised"]) == c["text"]


def test_flat_roof():
    m = BH.measure_one(box(10, 10, 30, 30), put(grid(), 10, 10, 30, 30, 8.0), T)
    assert (m["p90"], m["med"], m["n"]) == (8.0, 8.0, 18 * 18) and "check" not in m


def test_walls_are_left_out():
    """An outline drawn 1 m too large takes in ground: shrinking it leaves the roof."""
    m = BH.measure_one(box(9, 9, 31, 31), put(grid(), 10, 10, 30, 30, 8.0), T)
    assert m["med"] == 8.0


def test_pitched_roof():
    a = grid()
    for i in range(10):                          # eaves 5 m, ridge 9.5 m, along the building
        put(a, 10, 10 + i, 40, 11 + i, 5 + 0.5 * i)
        put(a, 10, 29 - i, 40, 30 - i, 5 + 0.5 * i)
    m = BH.measure_one(box(10, 10, 40, 30), a, T)
    assert 9.0 <= m["p90"] <= 9.5 and 7.0 <= m["med"] <= 8.0 and "check" not in m


def test_no_building():
    m = BH.measure_one(box(10, 10, 30, 30), grid(0.1), T)
    assert m["check"] == BH.NO_ROOF and BH.choose({}, m) == (6.0, "assumed")


def test_tree_over_a_small_roof():
    a = put(put(grid(), 10, 10, 18, 18, 3.0), 10, 10, 13, 18, 12.0)
    m = BH.measure_one(box(10, 10, 18, 18), a, T)
    assert m["check"] == BH.TREE and m["med"] == 3.0


def test_part_much_taller():
    a = put(put(grid(), 5, 5, 45, 45, 13.0), 5, 5, 15, 45, 39.0)
    assert BH.measure_one(box(5, 5, 45, 45), a, T)["check"] == BH.UNEVEN


def test_courtyard():
    ring = Polygon([(10, 10), (40, 10), (40, 40), (10, 40)], [[(18, 18), (32, 18), (32, 32), (18, 32)]])
    a = put(put(grid(), 10, 10, 40, 40, 9.0), 18, 18, 32, 32, 0.0)
    m = BH.measure_one(ring, a, T)
    assert m["med"] == 9.0 and m["n"] < 900 - 196


def test_under_a_power_line():
    blocked = np.ones((60, 60), bool)
    m = BH.measure_one(box(10, 10, 30, 30), grid(30.0), T, blocked)
    assert m["check"] == BH.POWER_LINE and BH.choose({"building:levels": "2"}, m) == (6.0, "storeys")


def test_small_and_missing():
    a = put(grid(), 10, 10, 13, 13, 2.5)
    assert BH.measure_one(box(10, 10, 13, 13), a, T)["n"] == 9          # too small to shrink: the whole outline
    assert BH.measure_one(box(10, 10, 30, 30), grid(np.nan), T) is None  # no survey here
    assert BH.measure_one(box(100, 100, 120, 120), a, T) is None         # outside the grid


def _way(i, pts, **tags):
    return {"type": "way", "id": i, "tags": {"building": "yes", **tags}, "geometry": pts}


def test_outlines():
    P = lambda *c: [None if p is None else {"lon": p[0], "lat": p[1]} for p in c]
    same = lambda xs, ys: (xs, ys)
    sq = P((0, 0), (10, 0), (10, 10), (0, 10), (0, 0))
    assert BH.outline(_way(1, sq), same).area == 100
    assert BH.outline(_way(1, [sq[0], None, *sq[1:]]), same).area == 100    # null points are dropped
    assert BH.outline(_way(1, P((0, 0), (10, 0))), same) is None
    rel = {"type": "relation", "id": 2, "tags": {"building": "yes"}, "members": [   # an outer ring in two ways, and a courtyard
        {"role": "outer", "geometry": P((0, 0), (10, 0), (10, 10))}, {"role": "outer", "geometry": P((10, 10), (0, 10), (0, 0))},
        {"role": "inner", "geometry": P((2, 2), (4, 2), (4, 4), (2, 4), (2, 2))}]}
    assert BH.outline(rel, same).area == 96


def test_missing_surface_model(monkeypatch, tmp_path):
    def none(*a, **k):
        raise RuntimeError("no tiles")
    monkeypatch.setattr(BH.lidar, "read_surface", none)
    bb = dict(min_lat=56.0, max_lat=56.001, min_lon=-3.0, max_lon=-2.999)
    assert BH.measure(bb, [], tmp_path) is None and BH.section(None) is None


def test_fixture_build(offline_cache, tmp_path):
    """The whole path offline: ids, measured heights, the caption and the manifest,
    and the bundle's section for the browser holding the same heights."""
    from conftest import FIXTURE_BBOX
    from hyperscale_landscapes.pipeline import BuildOptions, build
    from hyperscale_landscapes.providers import BBox, buildings
    r = buildings.fetch(BBox(*(FIXTURE_BBOX[k] for k in ("min_lat", "max_lat", "min_lon", "max_lon"))), offline_cache)
    assert len(r.data) == 16 and all(b["osm"].startswith("w") for b in r.data)
    n = r.metadata["height_sources"]["sources"]
    assert n["lidar"] >= 14 and sum(n.values()) == 16
    m = build(BuildOptions(**FIXTURE_BBOX, elevation="srtm", out_dir=str(tmp_path)))
    h = m["building_heights"]
    assert "measured by LiDAR (2020–2021)" in h["text"] and sum(h["sources"].values()) == sum(m["layers"][k].get("count", 0) for k in ("buildings", "receptors") if k in m["layers"])
    assert "Building heights: Scottish Government LiDAR" in m["attribution"]
    off = buildings.fetch(BBox(*(FIXTURE_BBOX[k] for k in ("min_lat", "max_lat", "min_lon", "max_lon"))), offline_cache, heights="osm")
    assert "lidar" not in off.metadata["height_sources"]["sources"]


def test_heights_read_back_from_the_3mf(offline_cache, tmp_path, monkeypatch):
    """Buildings of 4, 8 and 20 m on flat ground stand 4, 8 and 20 m tall in the
    print file; the browser's half is in tests/web/building-height.test.mjs."""
    import trimesh
    from conftest import FIXTURE_BBOX
    from hyperscale_landscapes import pipeline
    from hyperscale_landscapes.providers import ProviderResult
    lat, lon = 56.0990, -3.2610
    three = [{"osm": f"w{i}", "coords": [(lon + dx, lat), (lon + dx + 3e-4, lat), (lon + dx + 3e-4, lat + 2e-4), (lon + dx, lat + 2e-4), (lon + dx, lat)],
              "kind": "yes", "amenity": None, "height": h, "height_source": "lidar"} for i, (dx, h) in enumerate([(-2e-3, 4.0), (0, 8.0), (2e-3, 20.0)])]
    monkeypatch.setattr(pipeline.bldg_provider, "fetch", lambda *a, **k: ProviderResult(three, "osm-overpass", False, {}))
    real = pipeline.elev_provider.fetch

    def flat(*a, **k):
        r = real(*a, **k)
        r.data["elev"] = np.full_like(r.data["elev"], 100.0)
        return r
    monkeypatch.setattr(pipeline.elev_provider, "fetch", flat)
    m = pipeline.build(pipeline.BuildOptions(**FIXTURE_BBOX, elevation="srtm", preset="classic", out_dir=str(tmp_path)))
    scene = trimesh.load(m["outputs"]["3mf"])
    got = sorted(round((b.bounds[1][2] - b.bounds[0][2]) / m["world"]["scale_mm_per_m"], 1)
                 for g in scene.geometry.values() for b in g.split(only_watertight=False) if len(b.faces) == 12)
    assert len(got) == 3
    # each block also goes 10 m into the ground, and spans the slope under it
    slope = got[0] - 10 - 4.0
    assert 0 <= slope < 3 and got[1] - got[0] == pytest.approx(4.0, abs=2) and got[2] - got[1] == pytest.approx(12.0, abs=2)


def test_a_large_taller_part_is_a_block_of_its_own():
    """A 30 m hall on a 10 m building: the rest keeps 10 m and the hall's outline comes back."""
    a = put(put(grid(), 5, 5, 55, 45, 10.0), 10, 10, 25, 25, 30.0)
    m = BH.measure_one(box(5, 5, 55, 45), a, T)
    assert m["check"] == BH.UNEVEN and m["p90"] == 10.0 and [p["p90"] for p in m["parts"]] == [30.0]
    assert m["parts"][0]["geom"].symmetric_difference(box(10, 10, 25, 25)).area < 80


def test_a_small_taller_part_is_left_out():
    """A tree or a mast over a larger building: the building keeps its median."""
    a = put(put(grid(), 10, 10, 25, 20, 4.0), 10, 10, 13, 20, 18.0)
    m = BH.measure_one(box(10, 10, 25, 20), a, T)
    assert m["check"] == BH.UNEVEN and "parts" not in m and m["p90"] == m["med"] == 4.0


def test_buildings_mapped_as_relations():
    """The same cases as tests/web/relations.test.mjs."""
    from hyperscale_landscapes.osm_relations import building_polygons
    for c in json.loads((Path(__file__).parent / "fixtures" / "building_relations.json").read_text())["cases"]:
        got = building_polygons(c["relation"], set(c["drawn"]))
        assert [[len(r) for r in p] for p in got] == c["points"], c["why"]


def test_relations_are_kept_with_their_courtyards():
    from hyperscale_landscapes.providers.buildings import parse_osm
    c = json.loads((Path(__file__).parent / "fixtures" / "building_relations.json").read_text())["cases"][0]["relation"]
    b, = parse_osm({"elements": [{**c, "tags": {"building": "yes"}}, c | {"members": [{"role": "outer"}]}]})["buildings"]
    assert b["osm"] == f"r{c['id']}" and len(b["holes"]) == 1


def test_a_building_mostly_missing_from_the_survey_is_not_split():
    a = put(put(grid(), 5, 5, 55, 45, 10.0), 10, 10, 25, 25, 30.0)
    a[:, 26:] = np.nan
    m = BH.measure_one(box(5, 5, 55, 45), a, T)
    assert m["check"] == BH.PARTIAL and "parts" not in m and m["p90"] == 30.0
