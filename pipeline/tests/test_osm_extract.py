"""Overpass queries answered from a downloaded extract (osm_extract.py). No extract and no osmium needed."""
import json

import pytest

from hyperscale_landscapes import context, detail_osm
from hyperscale_landscapes import osm_extract as X

BOX = (56.0, -3.1, 56.1, -3.0)
BB = {"min_lat": 56.04, "max_lat": 56.05, "min_lon": -3.06, "max_lon": -3.05}


def extract(nodes=(), ways=(), rels=(), members=()):
    x = X.Extract.__new__(X.Extract)
    x.path, x.base, x.rules = X.Path("a.osm.pbf"), "2026-12-21T00:00:00Z", {q: X.rules(q) for q in X.QUERIES}
    x.nodes = {i: {"tags": t, "p": p} for i, t, p in nodes}
    x.ways = {i: {"tags": t, "p": p, "b": X._bounds(p)} for i, t, p in ways}
    x.members = dict(members)
    x.rels = {i: {"tags": t, "members": m, "b": X._bounds([p for k in m for p in x.members[k[:2]]])} for i, t, m in rels}
    return x


def test_every_statement_of_both_queries_is_read():
    for q in X.QUERIES:
        text = (X.data_dir() / "overpass" / q).read_text()
        assert len(X.rules(q)) == text.count("({{bbox}});") - 1


def test_wanted_follows_the_query():
    web, ctx = X.rules("web.ql"), X.rules("context.ql")
    assert X.wanted("way", {"highway": "footway"}, web) and not X.wanted("way", {"highway": "footway"}, ctx)
    assert X.wanted("way", {"highway": "trunk_link"}, ctx)
    assert X.wanted("node", {"natural": "tree"}, web) and not X.wanted("way", {"natural": "tree"}, web)
    assert not X.wanted("relation", {"building": "yes"}, web)          # the query asks for building ways only
    assert not X.wanted("way", {"natural": "peak"}, web)


def test_geometry_is_cut_as_overpass_cuts_it():
    pts = [(56.05, -3.3), (56.05, -3.2), (56.05, -3.05), (56.05, -2.9), (56.05, -2.8)]
    assert X.shown(pts, BOX) == [False, True, True, True, False]
    assert X.shown([(56.05, -3.2), (56.05, -2.9)], BOX) == [True, True]          # passes through without a point inside
    assert X.shown([(56.05, -3.3), (56.2, -3.05)], BOX) == [False, False]        # its bounds touch the box, the line does not


def test_ask_answers_a_ring_query():
    road = [(56.05, -3.3), (56.05, -3.2), (56.05, -3.05)]
    x = extract(nodes=[(1, {"natural": "tree"}, (56.05, -3.05)), (2, {"natural": "tree"}, (57.0, -3.05))],
                ways=[(3, {"highway": "track"}, road), (4, {"building": "yes"}, [(57.0, -3.0), (57.1, -3.0)])],
                rels=[(5, {"natural": "water"}, [("w", 9, "outer")])], members={("w", 9): [(56.01, -3.01), (56.02, -3.02)]})
    q = detail_osm.tile_query(BOX, BOX)
    d = x.ask(q)
    assert d["osm3s"]["timestamp_osm_base"] == x.base
    by = {e["id"]: e for e in d["elements"]}
    assert set(by) == {1, 3, 5}
    assert by[3]["geometry"] == [None, {"lat": 56.05, "lon": -3.2}, {"lat": 56.05, "lon": -3.05}]
    assert by[3]["bounds"]["minlon"] == -3.2                                      # of the points given
    assert "members" not in by[5]                                                 # as Overpass's "out tags"
    full = x.ask("[out:json][timeout:180];rel(id:5);out geom;")["elements"][0]
    assert full["members"][0]["geometry"][0] == {"lat": 56.01, "lon": -3.01}
    with pytest.raises(RuntimeError):
        x.ask("[out:json];node[shop](1,2,3,4);out;")


def test_context_query_is_known():
    b = X.widest(BB)
    q = context.query(context.BBox(b[0], b[2], b[1], b[3]))
    assert extract(ways=[(7, {"building": "yes"}, [(56.045, -3.055), (56.046, -3.055)])]).ask(q)["elements"][0]["id"] == 7


def test_a_site_past_the_edge_is_refused(tmp_path, monkeypatch):
    poly = tmp_path / "a.poly"
    poly.write_text("none\n1\n   -3.2 55.9\n   -2.9 55.9\n   -2.9 56.2\n   -3.2 56.2\n   -3.2 55.9\nEND\nEND\n")
    assert X.outline_of(poly).bounds == (-3.2, 55.9, -2.9, 56.2)
    (tmp_path / "sites").mkdir()
    for i, w in (("near", -3.0), ("far", -5.0)):
        (tmp_path / "sites" / f"{i}.geojson").write_text(json.dumps({"properties": {"region": "GB-SCT", "model_bbox": {**BB, "min_lon": w, "max_lon": w + 0.2}}}))
    monkeypatch.setattr(X, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(X, "Extract", None)          # must not be reached
    assert X.fill(tmp_path / "a.osm.pbf", poly, ["near", "far"], tmp_path, log=lambda m: None) == ["near", "far"]


def test_relation_buildings_and_the_visibility_maps_queries():
    from hyperscale_landscapes.ztv import MAPPED
    a, far = [(56.01, -3.01), (56.02, -3.02)], [(57.0, -3.0), (57.1, -3.0)]
    x = extract(ways=[(1, {"building": "yes"}, a), (2, {"highway": "path", "foot": "yes"}, a), (3, {"highway": "path"}, a), (4, {"highway": "primary", "foot": "yes"}, a),
                      (5, {"designation": "core_path"}, a), (6, {"natural": "water"}, a), (7, {"building": "yes"}, far), (8, {"highway": "track", "access": "private"}, a)],
                rels=[(10, {"building": "yes"}, [("w", 90, "outer")]), (11, {"natural": "water"}, [("w", 90, "outer")]), (12, {"building": "yes"}, [("w", 91, "outer")])],
                members={("w", 90): a, ("w", 91): far})
    q = (X.data_dir() / "overpass" / X.RELATIONS).read_text().replace("{{bbox}}", "56.0,-3.1,56.1,-3.0")
    got = x.ask(q)["elements"]
    assert [e["id"] for e in got] == [10] and got[0]["members"][0]["geometry"][0] == {"lat": 56.01, "lon": -3.01}
    ask = lambda k: x.ask("[out:json][timeout:180][bbox:56.0,-3.1,56.1,-3.0];" + MAPPED[k])["elements"]      # noqa: E731
    assert [e["id"] for e in ask("buildings")] == [1] and ask("buildings")[0]["bounds"]["maxlat"] == 56.02
    assert [e["id"] for e in ask("paths")] == [2, 5]
    assert [(e["type"], e["id"]) for e in ask("water")] == [("way", 6), ("relation", 11)]
    with pytest.raises(RuntimeError):
        x.ask('[out:json][timeout:180][bbox:56.0,-3.1,56.1,-3.0];way["shop"];out;')


def test_two_extracts_that_meet_at_a_border():
    a, b = [(56.01, -3.01), (56.02, -3.02)], [(56.02, -3.02), (56.03, -3.03)]
    water = {"natural": "water"}
    north = extract(ways=[(1, {"highway": "path"}, a), (2, {"highway": "track"}, a)], rels=[(5, water, [("w", 9, "outer"), ("w", 10, "outer")])], members={("w", 9): a, ("w", 10): []})
    south = extract(ways=[(1, {"highway": "path"}, a + b[1:]), (3, {"highway": "track"}, b)], rels=[(5, water, [("w", 9, "outer"), ("w", 10, "outer")])], members={("w", 9): [], ("w", 10): b})
    x = X.Together([north, south])
    d = x.ask(detail_osm.tile_query(BOX, BOX))
    by = {e["id"]: e for e in d["elements"]}
    assert sorted(by) == [1, 2, 3, 5] and len(by[1]["geometry"]) == 3
    assert (by[5]["bounds"]["minlat"], by[5]["bounds"]["maxlat"]) == (56.01, 56.03)
    full = x.ask("[out:json][timeout:180];rel(id:5);out geom;")["elements"]
    assert len(full) == 1 and [len(m["geometry"]) for m in full[0]["members"]] == [2, 2]
