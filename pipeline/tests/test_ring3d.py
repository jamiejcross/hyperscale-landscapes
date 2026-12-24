"""Buildings and trees in 3D across the detail ring (ring3d.py; trial)."""
import gzip
import json

import numpy as np
import pytest

from hyperscale_landscapes import ring3d as R
from hyperscale_landscapes.bake import app_projection, decode_trees
from hyperscale_landscapes.paths import data_dir

FILES = sorted((data_dir() / "sites").glob("*.ring3d.json.gz"))


def test_distance_is_from_the_models_edge():
    d = R.distance(np.array([50.0, -30.0, 110.0, 103.0]), np.array([20.0, 20.0, 20.0, 44.0]), 100, 40)
    assert d.tolist() == [0, 30, 10, 5]


def test_thinning_keeps_the_tallest_and_widens_what_stands_for_several():
    x, y = np.array([1.0, 2.0, 3.0, 21.0, 5.0]), np.array([1.0, 2.0, 3.0, 1.0, 5.0])
    h, crown = np.array([5.0, 9.0, 7.0, 4.0, 20.0]), np.full(5, 2.0)
    keep, count, drawn = R.thin(x, y, h, crown, np.array([1.0, 1.0, 1.0, 1.0, 0.0]), bands=[(10.0, 10.0), (float("inf"), 20.0)])
    assert keep.tolist() == [1, 3]                    # one in each cell; the tree inside the model (distance 0) is the model's
    assert count.tolist() == [3, 1]
    assert drawn == pytest.approx([2 * 3 ** 0.5, 2.0])
    keep, count, drawn = R.thin(x, y, h, crown, np.array([1.0, 1.0, 1.0, 1.0, 0.0]), bands=R.EVERY)
    assert keep.tolist() == [0, 1, 2, 3] and set(count) == {1} and set(drawn) == {2.0}     # the full file: all of them, as measured
    _, n, wide = R.thin(np.full(50, 1.0), np.full(50, 1.0), np.arange(50.0), np.full(50, 2.0), np.full(50, 900.0))
    assert n.tolist() == [50] and wide == pytest.approx([R.WIDEST * 15])


def test_a_top_beside_a_tower_and_nearly_as_tall_is_left_out():
    from shapely.geometry import box
    x, y, h = np.array([13.0, 13.0, 30.0, 53.0]), np.full(4, 5.0), np.array([25.0, 12.0, 25.0, 9.0])
    # beside the tower and as tall; beside it but a lower tree; far away; beside a low building
    assert R.tower_edges(x, y, h, [box(0, 0, 10, 10), box(40, 0, 50, 10)], [30.0, 10.0]).tolist() == [True, False, False, False]


def test_a_building_on_the_edge_is_cut_back_to_the_part_outside():
    from shapely.geometry import box
    (piece,), = [R.cut_outside(box(-10, 5, 10, 15), 100, 40)]
    assert min(p[0] for p in piece[0]) == -10 and max(p[0] for p in piece[0]) == 0
    assert R.cut_outside(box(5, 5, 10, 15), 100, 40) == []


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_the_baked_file_matches_its_bundle(path):
    pack = json.loads(gzip.decompress(path.read_bytes()))
    b = json.loads(gzip.decompress((path.parent / f"{pack['site']}.bundle.json.gz").read_bytes()))
    note = b["ring3d"]
    assert (note["file"], note["bytes"]) == (path.name, path.stat().st_size) and note["label"] == pack["label"] == "CONTEXT"
    assert note["bytes"] < 1_000_000
    ids = {f"{e['t']}{e['id']}" for e in b["detail"]["osm"]["elements"] if "building" in e["tags"]}
    assert set(pack["buildings"]["rows"]) <= ids and len(pack["buildings"]["rows"]) == note["buildings"]
    t, (_, W, H) = decode_trees(pack["trees"]), app_projection(b["bbox"])
    d = R.distance(np.array(t["x"]) + pack["trees"]["x0_m"], np.array(t["y"]) + pack["trees"]["y0_m"], W, H)
    assert len(d) == note["trees"] and d.min() >= 0 and d.max() < 1.5 * b["detail"]["pad_m"]
    assert (d == 0).mean() < 0.001                   # none on the model, but for rounding at its edge
    assert max(t["h"]) < 45
    if "full" in note:
        f = path.with_name(note["full"]["file"])
        every = json.loads(gzip.decompress(f.read_bytes()))
        assert note["full"]["bytes"] == f.stat().st_size < 1_000_000
        assert every["buildings"] == pack["buildings"] and every["trees"]["every"] and "every" not in pack["trees"]
        assert note["full"]["trees"] == every["trees"]["count"] == every["trees"]["stands_for"] > note["trees"]
