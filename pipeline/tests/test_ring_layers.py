"""The site layers across the detail ring (providers/ring_layers.py)."""
import gzip
import json

import pytest
from shapely.geometry import box

from hyperscale_landscapes.paths import data_dir
from hyperscale_landscapes.providers import ring_layers as R
from hyperscale_landscapes.providers.water_supply import app_frame, from_flat_rings

SITES = data_dir() / "sites"
BB = {"min_lat": 55.95, "max_lat": 55.965, "min_lon": -3.0, "max_lon": -2.975}


def bundles():
    for row in json.loads((SITES / "index.json").read_text())["sites"]:
        if row.get("bundle"):
            yield row["id"], json.loads(gzip.decompress((SITES / row["bundle"]).read_bytes()))


def test_classes_share_their_edges_and_reach_past_the_ring():
    r = (-1000.0, -1000.0, 1000.0, 1000.0)
    d = R.class_ring(r, [{"c": 1, "geom": box(-5000, -5000, 0, 5000)}, {"c": 4, "geom": box(0, -5000, 5000, 5000)}, {"c": 9, "geom": box(4000, 0, 5000, 100)}])
    assert [(k["c"], k["share"]) for k in d["classes"]] == [(1, 0.5), (4, 0.5)]
    a, b = (from_flat_rings(k["clip"]) for k in d["classes"])
    assert a.intersection(b).area == 0 and a.union(b).bounds == pytest.approx((-1060, -1060, 1060, 1060))


def test_no_ring_no_reach():
    assert R.reach({"bbox": BB}) is None
    _, W, H = app_frame(BB)
    assert R.margin(BB, (-3000, -2000, W + 2500, H + 2800)) == 3000


def test_every_scottish_site_with_a_ring_has_its_layers_across_it():
    for sid, b in bundles():
        if b.get("region") == "US-NY":
            continue
        r, simd, giga = R.reach(b), b["community"]["drapes"]["simd"], b["connectivity"]["drapes"]["gigabit"]
        if r is None:
            assert "ring" not in simd and "ring" not in giga, sid
            continue
        whole = box(*r)
        for d in (simd, giga):
            assert d["ring"]["reach_m"] == [round(v, 1) for v in r], sid          # baked for the ring the site has now
            assert {c["c"] for c in d["classes"] if c["share"] > 0.001} <= {c["c"] for c in d["ring"]["classes"]}, sid
            for c in d["ring"]["classes"]:
                assert from_flat_rings(c["clip"]).intersection(whole).area / whole.area == pytest.approx(c["share"], abs=0.004), (sid, c["c"])
        names = {a["name"] for a in b["community"]["ring_areas"]}
        assert {a["name"] for a in b["community"]["areas"] if a["clip"]} <= names, sid
        assert all(set(a) == {"type", "id", "name", "ring_ha", "clip"} for a in b["community"]["ring_areas"]), sid      # a name and a boundary, nothing about people


def test_night_lights_cover_every_ring():
    for sid, b in bundles():
        r, g = R.reach(b), b["night_lights"]["drapes"]["lights"]["grid"]
        if r:
            assert g["x0_m"] <= r[0] + 1 and g["y_top_m"] >= r[3] - 1, sid
            assert g["x0_m"] + g["w"] * g["dx_m"] >= r[2] - 1 and g["y_top_m"] - g["h"] * g["dy_m"] <= r[1] + 1, sid
