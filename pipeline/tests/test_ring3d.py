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
        assert note["full"]["bytes"] == f.stat().st_size < 2_500_000
        assert every["buildings"] == pack["buildings"] and every["trees"]["every"] and "every" not in pack["trees"]
        assert note["full"]["trees"] == every["trees"]["count"] > note["trees"]
        if "model_trees" in note["full"]:
            m, r = every["model_trees"], every["trees"]
            assert (m["count"], m["estimated"], r["estimated"]) == tuple(note["full"][k] for k in ("model_trees", "model_estimated", "estimated"))
            for part, t in ((m, decode_trees(m)), (r, decode_trees(r))):
                assert part["sources"][-1] == "estimated" and sum(np.array(t["source"]) == len(part["sources"]) - 1) == part["estimated"]
                assert part["canopy_covered_pct"]["measured"] < part["canopy_covered_pct"]["with_estimated"]
            t = decode_trees(m)
            assert min(t["x"]) >= 0 and max(t["x"]) <= W + 0.1 and max(t["y"]) <= H + 0.1
            assert m["count"] - m["estimated"] >= b["props"]["trees"]["count"]


def test_crowns_found_in_tiles_are_those_found_at_once():
    from hyperscale_landscapes.eyelevel_trees import crowns
    y, x = np.mgrid[0:120, 0:120]
    tops = np.array([[20, 20], [20, 60], [60, 61], [95, 30], [100, 100]])
    chm = np.max([12 - 0.8 * np.hypot(y - r, x - c) for r, c in tops], 0).clip(0).astype(np.float32)
    assert (R.crown_labels(chm, tops[:, 0], tops[:, 1], 2.5, tiles=2, workers=1) == crowns(chm, tops[:, 0], tops[:, 1], 2.5)).all()


def test_estimated_trees_stand_only_on_bare_canopy_at_its_height():
    chm = np.zeros((40, 40), np.float32)
    chm[0:10, 0:10] = 8
    covered = R.discs(np.array([2.0]), np.array([2.0]), np.array([2.0]), chm.shape)
    r, c, h, crown = R.fill(chm, (chm >= 4) & ~covered, np.zeros(chm.shape), bands=[(800.0, 5)])
    assert len(r) == 4 and set(h) == {8.0}                             # one per 5 m cell of the canopy, none on open ground
    assert max(r) < 10 and max(c) < 10 and max(crown) == pytest.approx(R.FILL_WIDER * (25 / np.pi) ** 0.5)


def test_canopy_that_is_not_lidar_is_recorded_and_credited_once():
    from hyperscale_landscapes.providers.canopy import META_CITATION
    sec = {"trees": {"attribution": "Trees: LiDAR."}, "model_trees": {"attribution": "Trees: LiDAR."}}
    R.note_fallback(sec, {"sources": {"fallback": None}, "pct_fallback": 0.0})
    assert "canopy_fallback_pct" not in sec["trees"]
    for _ in range(2):
        R.note_fallback(sec, {"sources": {"fallback": META_CITATION}, "pct_fallback": 49.29})
    assert all(t["canopy_fallback_pct"] == 49.29 and t["attribution"].count(META_CITATION) == 1 for t in sec.values())


def test_the_bundle_gives_the_same_share_as_its_files():
    sites = data_dir() / "sites"
    for f in sites.glob("*.ring3d.json.gz"):
        site = f.name.split(".")[0]
        load = lambda n: json.loads(gzip.decompress((sites / n).read_bytes()))
        note = load(f"{site}.bundle.json.gz")["ring3d"]
        files = [f.name] + ([note["full"]["file"]] if "full" in note else [])
        assert {load(n)["trees"].get("canopy_fallback_pct") for n in files} == {note.get("canopy_fallback_pct")}, site
