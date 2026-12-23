"""The @10 detail section (detail.py, detail_osm.py): the ring's grid, its
features, how it is made to fit, and what it must leave alone."""
import copy
import gzip
import json
import random
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest

from hyperscale_landscapes import bake as B
from hyperscale_landscapes import context as C
from hyperscale_landscapes import detail as D
from hyperscale_landscapes import detail_osm as O
from hyperscale_landscapes.paths import data_dir

BB = {"min_lat": 56.08, "max_lat": 56.095, "min_lon": -3.27, "max_lon": -3.24}
SITES = data_dir() / "sites"


def curated():
    for s in json.loads((SITES / "index.json").read_text())["sites"]:
        if s.get("bundle"):
            yield s["id"], json.loads(gzip.decompress((SITES / s["bundle"]).read_bytes())), (SITES / s["bundle"]).stat().st_size


@pytest.mark.parametrize("W,H,w,h", [(3200.0, 1600.0, 800, 400), (3200.0, 1867.7, 800, 463), (1513.3, 2047.9, 379, 513)])
@pytest.mark.parametrize("pad", [800.0, 1500.0, 1750.0, 3000.0])
def test_ring_cells_line_up_with_the_models(W, H, w, h, pad):
    s = D.grid_spec(W, H, w, h, pad)
    assert s["dx"] == W / w and s["dy"] == H / h
    assert s["x0"] == pytest.approx(-s["pad_w"] * s["dx"]) and s["y_top"] == pytest.approx(H + s["pad_n"] * s["dy"])   # the corners fall on cell edges
    for k, cell in (("pad_w", s["dx"]), ("pad_e", s["dx"]), ("pad_n", s["dy"]), ("pad_s", s["dy"])):
        assert pad - 1e-6 <= s[k] * cell < pad + 3 * cell
    assert s["w"] % 2 == s["h"] % 2 == 0


def test_two_resolutions_meet_with_no_gap_or_overlap():
    w, h, W, H = 100, 61, 400.0, 244.0
    full = D.grid_spec(W, H, w, h, 2000.0)
    z = np.random.default_rng(2).normal(100, 5, (full["h"], full["w"]))
    s = D.elevation_sections(z, full, full, (w, h), True)
    n, f = s["elevation"], s["elevation_far"]
    assert f["dx_m"] == pytest.approx(2 * n["dx_m"]) and f["dy_m"] == pytest.approx(2 * n["dy_m"])
    k = f["hole"]                          # the far grid's hole is the near grid's outer edge
    assert f["x0_m"] + k["col0"] * f["dx_m"] == pytest.approx(n["x0_m"], abs=1e-3) and f["x0_m"] + k["col1"] * f["dx_m"] == pytest.approx(n["x0_m"] + n["w"] * n["dx_m"], abs=1e-3)
    assert f["y_top_m"] - k["row0"] * f["dy_m"] == pytest.approx(n["y_top_m"], abs=1e-3) and f["y_top_m"] - k["row1"] * f["dy_m"] == pytest.approx(n["y_top_m"] - n["h"] * n["dy_m"], abs=1e-3)
    assert -n["x0_m"] >= D.FAR_FROM_M - 1e-3
    coarse = C.decode_grid(f["data"], f["w"], f["h"])
    assert coarse[0, 0] == pytest.approx(z[:2, :2].mean(), abs=0.051) and coarse[-1, -1] == pytest.approx(z[-2:, -2:].mean(), abs=0.051)
    m = n["hole"]                          # the model's own cells
    assert (m["col1"] - m["col0"], m["row1"] - m["row0"]) == (w, h)
    assert n["x0_m"] + m["col0"] * n["dx_m"] == pytest.approx(0, abs=1e-3) and n["y_top_m"] - m["row1"] * n["dy_m"] == pytest.approx(0, abs=1e-3)


def test_a_narrower_ring_is_the_wider_one_cut_down():
    w, h, W, H = 50, 41, 200.0, 164.0
    full, narrow = D.grid_spec(W, H, w, h, 1200.0), D.grid_spec(W, H, w, h, 800.0)
    z = np.random.default_rng(3).normal(50, 5, (full["h"], full["w"]))
    a = D.elevation_sections(z, full, narrow, (w, h), False)["elevation"]
    dy, dx = full["pad_n"] - narrow["pad_n"], full["pad_w"] - narrow["pad_w"]
    assert C.decode_grid(a["data"], a["w"], a["h"])[0] == pytest.approx(z[dy, dx:dx + narrow["w"]], abs=0.051)


def way(i, pts, **tags):
    return {"type": "way", "id": i, "tags": tags, "geometry": [{"lat": a, "lon": b} for a, b in pts]}


INSIDE = [(56.085, -3.26), (56.086, -3.26), (56.086, -3.259), (56.085, -3.26)]
CROSSING = [(56.085, -3.25), (56.085, -3.23)]
OUTSIDE = [(56.10, -3.23), (56.101, -3.23), (56.101, -3.229), (56.10, -3.23)]


def test_what_lies_wholly_inside_the_model_is_dropped_and_the_rest_kept_whole():
    rel = lambda i, pts: {"type": "relation", "id": i, "tags": {"natural": "water"}, "members": [{"type": "way", "role": "outer", "geometry": [{"lat": a, "lon": b} for a, b in pts]}]}
    node = lambda i, a, b: {"type": "node", "id": i, "lat": a, "lon": b, "tags": {"power": "tower"}}
    els = [way(1, INSIDE, building="yes"), node(2, 56.085, -3.25), rel(3, INSIDE), way(4, CROSSING, highway="primary"), way(5, OUTSIDE, building="yes"), node(6, 56.10, -3.23), rel(7, OUTSIDE)]
    feats, dropped = D.prepare(els, BB)
    kept = D.decode_elements(D.osm_elements(feats, BB, (3000, 3000), False, False))
    assert dropped == 3 and [e["id"] for e in kept] == [4, 5, 6, 7]
    assert [(p["lat"], p["lon"]) for p in kept[0]["geometry"]] == CROSSING


def test_coding_round_trips_with_cuts():
    e = way(9, [(56.1, -3.2), (56.1000014, -3.2000026)], highway="track")
    e["geometry"] += [None, None, {"lat": 56.2, "lon": -3.1}, {"lat": 56.21, "lon": -3.11}]
    feats, _ = D.prepare([e], BB)
    (back,) = D.decode_elements(D.osm_elements(feats, BB, (90000, 90000), False, False))
    assert back["geometry"] == [{"lat": 56.1, "lon": -3.2}, {"lat": 56.100001, "lon": -3.200003}, None, {"lat": 56.2, "lon": -3.1}, {"lat": 56.21, "lon": -3.11}]


def test_thinning_spares_the_first_800_m():
    m = 1 / C.M_PER_DEG_LAT
    shed = lambda i, north: way(i, [(BB["max_lat"] + (north + a) * m, -3.25 + b * m) for a, b in ((0, 0), (3, 0), (3, 3), (0, 3), (0, 0))], building="yes")
    path = lambda i, north: way(i, [(BB["max_lat"] + north * m, -3.25), (BB["max_lat"] + north * m, -3.249)], highway="footway")
    feats, _ = D.prepare([shed(1, 500), shed(2, 900), path(3, 500), path(4, 900)], BB)
    assert [e["id"] for e in D.osm_elements(feats, BB, (3000, 3000), True, False)] == [1, 3]
    assert len(D.osm_elements(feats, BB, (3000, 3000), False, False)) == 4


def test_rounding_moves_far_points_by_under_a_metre_and_near_ones_not_at_all():
    m = 1 / C.M_PER_DEG_LAT
    ring = lambda north: [(BB["max_lat"] + (north + a) * m, -3.25 + b * m) for a, b in ((0, 0), (11.3, 0), (11.3, 17.7), (0, 17.7), (0, 0))]
    feats, _ = D.prepare([way(1, ring(500), building="yes"), way(2, ring(2000), building="yes")], BB)
    exact, moved = (D.decode_elements(D.osm_elements(feats, BB, (3000, 3000), False, False, r)) for r in (False, True))
    assert exact[0] == moved[0] and exact[1] != moved[1]
    for p, q in zip(exact[1]["geometry"], moved[1]["geometry"], strict=True):
        assert abs(p["lat"] - q["lat"]) < 5.1e-6 and abs(p["lon"] - q["lon"]) < 5.1e-6
    assert moved[1]["geometry"][0] == moved[1]["geometry"][-1]


def test_the_fit_takes_each_step_in_order_and_stops_at_the_first_that_fits():
    noise = lambda n: "".join(random.Random(n).choices("0123456789abcdef", k=n))
    size = lambda w, steps: int(400 * w / 3000) - 60 * len(steps)
    build = lambda w, steps: {"w": w, "x": noise(100 * max(1, size(w, steps)))}
    got = []
    for limit_at in ((3000.0, 0), (3000.0, 1), (3000.0, 2), (3000.0, 3), (3000.0, 4), (2750.0, 4), (2500.0, 4)):
        sec = build(limit_at[0], D.STEPS[:limit_at[1]])
        out, tried = D.fit(build, 3000.0, D.gz_size(sec), log=lambda m: None)
        assert (tried[-1]["pad_m"], len(tried[-1]["steps"])) == limit_at and out == sec
        got.append(len(tried))
    assert got == [1, 2, 3, 4, 5, 6, 7]
    with pytest.raises(D.RingTooBig):
        D.fit(build, 3000.0, 10, log=lambda m: None)
    assert [w for w, _ in D.attempts(3000.0)][-1] == D.PAD_MIN_M


def test_the_width_a_site_may_ask_for():
    assert D.asked_pad({}) == 3000 and D.asked_pad({"detail_pad_m": 0}) == 0 and D.asked_pad({"detail_pad_m": 900}) == 900
    assert D.asked_pad({"detail_pad_m": 900}, 1500) == 1500
    for v in (100, 3500):
        with pytest.raises(SystemExit):
            D.asked_pad({"detail_pad_m": v})


def test_tiles_split_on_a_time_out_only():
    asked = []

    def ask(q, timeout=0, rounds=1):
        asked.append(q)
        if len(asked) == 1:
            raise RuntimeError("HTTP 504 Gateway Timeout")
        return {"elements": [], "osm3s": {"timestamp_osm_base": "2026-12-22T00:00:00Z"}}
    with tempfile.TemporaryDirectory() as t:
        O.fetch_tile((56.0, -3.2, 56.02, -3.1), (56.0, -3.2, 56.02, -3.1), Path(t), ask)
    assert len(asked) == 3                                # the tile, then its two halves

    def refuse(q, timeout=0, rounds=1):
        asked.append(q)
        raise RuntimeError("HTTP Error 429: Too Many Requests")
    asked.clear()
    with tempfile.TemporaryDirectory() as t, pytest.raises(RuntimeError):
        O.fetch_tile((56.0, -3.2, 56.02, -3.1), (56.0, -3.2, 56.02, -3.1), Path(t), refuse)
    assert len(asked) == 1                                # a refusal is never answered with more requests


def us_site(tier):
    s = json.loads((SITES / "cayuga-lansing.geojson").read_text())
    s = copy.deepcopy(s)
    if tier:
        s["properties"]["indigenous_tier"] = tier
    return s


def test_no_ring_is_fetched_or_drawn_round_a_tier_a_site(monkeypatch):
    from hyperscale_landscapes import indigenous
    monkeypatch.setattr(indigenous, "is_tier_a", lambda p: True)
    monkeypatch.setattr(D, "fetch_grid", lambda *a, **k: pytest.fail("fetched"))
    monkeypatch.setattr(D, "ring_osm", lambda *a, **k: pytest.fail("fetched"))
    s = us_site(None)
    assert D.detail_section(s, {"bbox": s["properties"]["model_bbox"], "elevation": {"lidar": {"w": 800, "h": 400}}}, 0, "cayuga-lansing") is None


def test_new_york_features_go_through_the_indigenous_rule(monkeypatch):
    from hyperscale_landscapes import indigenous
    seen = []
    monkeypatch.setattr(D.detail_osm, "fetch", lambda bb, c=None: {"elements": [way(1, OUTSIDE, historic="archaeological_site"), way(2, OUTSIDE, building="yes")], "box": (56, -3.3, 56.2, -3.1), "base": None})
    monkeypatch.setattr(D.detail_osm, "cached_query", lambda q, c=None: {"elements": []})
    monkeypatch.setattr(indigenous, "for_bake", lambda props, sid, els: (seen.append(sid) or els[1:], 1, None))
    out = D.ring_osm(us_site(None), "cayuga-lansing")
    assert seen == ["cayuga-lansing"] and out["dropped_cultural"] == 1 and [e["id"] for e in out["elements"]] == [2]


def test_the_prints_water_outlines_are_kept_when_the_context_widens():
    cut = {"type": "way", "id": 1, "tags": {"natural": "water"}, "geometry": [{"lat": 1, "lon": 1}, None]}
    old = {"type": "way", "id": 1, "tags": {"natural": "water"}, "geometry": [{"lat": 1, "lon": 1}, {"lat": 2, "lon": 2}]}
    b = {"osm": {"elements": [cut, {"type": "way", "id": 2, "tags": {"natural": "water"}, "geometry": [{"lat": 1, "lon": 1}]}]},
         "context": {"osm": {"elements": [old, {**old, "id": 2}, {**old, "id": 3}]}}}
    assert B.model_outlines(b) == [old]
    b["context"]["osm"] = {"elements": [], "outlines": [old]}
    assert B.model_outlines(b) == [old]                   # carried on from one bake to the next


def test_every_baked_ring_keeps_to_its_size():
    """Each ring compressed again, several at a time: about 5 s each, and gzip runs outside Python's lock."""
    def size(row):
        return row[0], D.gz_size({**row[1]["detail"], "bytes_gzipped": 0, "fit": []})
    with ThreadPoolExecutor() as pool:
        got = dict(pool.map(size, [r for r in curated() if r[1].get("detail")]))
    assert got and {i: n for i, n in got.items() if n > D.DETAIL_MAX_BYTES} == {}


def test_every_baked_ring_keeps_to_its_limits():
    for sid, b, size in curated():
        assert size < 5_000_000, sid
        d = b.get("detail")
        if not d:
            continue
        L, E, c = b["elevation"]["lidar"], d["elevation"], b["context"]
        assert d["label"] == "CONTEXT", sid
        assert D.PAD_MIN_M <= d["pad_m"] <= D.DETAIL_PAD_MAX_M, sid
        assert (E["hole"]["col1"] - E["hole"]["col0"], E["hole"]["row1"] - E["hole"]["row0"]) == (L["w"], L["h"]), sid
        assert c["pad_m"] >= d["pad_m"] + D.APRON_BEYOND_M and c["pad_plain_m"] <= c["pad_m"] and "offset_ring_m" in c["elevation"], sid
        assert d["thinning"] == list(D.STEPS[:len(d["thinning"])]), sid
        # the ring's first cells run on from the model's last ones
        z, m, h = C.decode_grid(E["data"], E["w"], E["h"]), C.decode_grid(L["data"], L["w"], L["h"]), E["hole"]
        step = np.abs(np.concatenate([z[h["row0"]:h["row1"], h["col0"] - 1] - m[:, 0], z[h["row0"] - 1, h["col0"]:h["col1"]] - m[0]]))
        inner = np.abs(np.concatenate([m[:, 1] - m[:, 0], m[1] - m[0]]))
        assert np.median(step) < max(0.5, 2 * np.median(inner)), sid
        if sid == "auchtertool-cato":
            assert np.mean(step < 0.5) > 0.75 and np.median(step) < 0.25, sid     # (the ground's own slope, and the model grid's half-cell offset, make the rest)


def test_a_bundle_with_and_without_a_ring_fits_the_schema():
    import jsonschema
    schema = json.loads((SITES / "bundle.schema.json").read_text())
    old = {"schema": "hyperscale-landscapes/site-bundle@7", "site": "x", "bbox": BB, "osm": {"elements": []}, "elevation": {}, "query": "web-v2", "fetched": "2026-12-03", "attribution": "x"}
    jsonschema.validate(old, schema)
    done = {b["schema"][-2:]: b for _, b, _ in curated() if b.get("detail")}
    for b in done.values():
        jsonschema.validate(b, schema)
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({**b, "detail": {**b["detail"], "pad_m": 3500}}, schema)


@pytest.mark.parametrize("filled, ok", [(0.0, True), (20.0, False)])
def test_a_coastal_ring_is_judged_on_its_land(tmp_path, monkeypatch, filled, ok):
    """Under half surveyed: fine where the rest is sea, refused where it is land. The model's own rule is unchanged."""
    from hyperscale_landscapes.providers import BBox, elevation as E
    z = np.full((10, 10), np.nan)
    z[:, :4] = 5.0
    monkeypatch.setattr(E, "_fetch_scottish_lidar", lambda *a, **k: (z.copy(), {}, ["phase-1"]))
    monkeypatch.setattr(E, "_fill_gaps", lambda e, *a, **k: (np.where(np.isnan(e), filled, e), 0.6, "copernicus-30m"))
    monkeypatch.setattr(E, "_fill_small_gaps", lambda e, *a, **k: (e, 0.0))       # these ten cells stand for a wide area
    bb = BBox(57.2, 57.25, -2.1, -2.0)
    if ok:
        assert E.fetch(bb, tmp_path, prefer="lidar", sea_ok=True, force=True).metadata["gap_fraction"] == 0.6
    else:
        with pytest.raises(RuntimeError, match="40% of the land"):
            E.fetch(bb, tmp_path, prefer="lidar", sea_ok=True, force=True)
    with pytest.raises(RuntimeError, match="40% of the area"):
        E.fetch(bb, tmp_path, prefer="lidar", force=True)


def test_sites_near_the_border_still_get_the_scottish_survey(tmp_path, monkeypatch):
    """Chapelcross is south of the rough line for Scotland; its model and its ring both use the survey."""
    from hyperscale_landscapes.providers import BBox, elevation as E
    boxes = []

    def fake(bbox, *a, **k):
        boxes.append(bbox.min_lat)
        raise RuntimeError("stop")
    monkeypatch.setattr(E, "_fetch_scottish_lidar", fake)
    bb = {"min_lat": 55.01395, "max_lat": 55.02833, "min_lon": -3.25206, "max_lon": -3.20193}
    with pytest.raises(RuntimeError, match="stop"):
        E.fetch(BBox(**bb), tmp_path, prefer="survey")
    with pytest.raises(RuntimeError, match="stop"):
        D.fetch_grid(bb, D.grid_spec(3200, 1600, 800, 400, 3000), tmp_path)
    assert boxes[0] == 55.01395 and boxes[1] < 55


def test_the_wider_context_keeps_only_what_a_view_can_show():
    bb = {"min_lat": 56.0, "max_lat": 56.02, "min_lon": -3.05, "max_lon": -3.0}
    _, W, H = C.projection(bb)
    plain = C.padded_bbox(bb, C.grid_spec(W, H, 1600))
    ring = D.spec_box(bb, D.grid_spec(W, H, 800, 556, 3000))
    m = 1 / C.M_PER_DEG_LAT

    def way(i, lat, size, **tags):
        a = [(lat, -3.02), (lat + size * m, -3.02), (lat + size * m, -3.02 + 1.8 * size * m), (lat, -3.02 + 1.8 * size * m), (lat, -3.02)]
        return {"type": "way", "id": i, "tags": tags, "geometry": [{"lat": p, "lon": q} for p, q in a]}
    near, mid, past = 56.02 + 500 * m, 56.02 + 2400 * m, 56.02 + 3600 * m
    els = [way(1, near, 8, building="yes"),            # in the plain apron: kept, whatever its size
           way(2, mid, 40, building="yes"),            # drawn by the ring, hidden without it: left out
           way(3, past, 40, building="yes"), way(4, past, 8, building="yes"),       # beyond the ring: the large one only
           way(5, past, 8, natural="water"),
           way(6, 56.02 + 2900 * m, 400, landuse="forest"),                           # crosses the ring's edge
           {"type": "node", "id": 7, "lat": mid, "lon": -3.02, "tags": {"place": "village"}}]      # names are drawn in both
    assert [e["id"] for e in C.seen_with_ring(els, bb, plain, ring)] == [1, 3, 5, 6, 7]


def test_a_ring_that_leaves_too_little_room_is_fitted_again(monkeypatch):
    rooms, noise = [], "".join(random.Random(1).choices("abcdefghijklmnopqrstuvwxyz0123456789", k=1_400_000))

    def section(site, rest, rest_bytes, *a, **k):
        rooms.append(rest_bytes)
        return {"bytes_gzipped": min(3_500_000, 5_000_000 - rest_bytes - D.MARGIN_BYTES)}
    monkeypatch.setattr(D, "detail_section", section)
    monkeypatch.setattr(B, "add_context", lambda b, s: b.update(context={"osm": {}, "pad": noise}) or b)
    out = B.add_ring({"osm": {}, "other": noise}, {}, "x")
    assert len(rooms) == 2 and rooms[1] > rooms[0]
    assert out["detail"]["bytes_gzipped"] + D.gz_size({k: v for k, v in out.items() if k != "detail"}) <= 5_000_000


def test_small_gaps_are_drawn_level_with_the_ground_around_them():
    """No mound where the survey has a hole: a slope carries on across it; a large gap is left for the wider dataset."""
    from hyperscale_landscapes.providers import elevation as E
    slope = np.tile(np.arange(300.0), (300, 1)) / 10
    z = slope.copy()
    z[100:140, 100:150] = np.nan                     # 0.8 ha at 2 m
    z[0:10, 0:10] = np.nan                           # in the corner of the area
    z[160:300, 160:300] = np.nan                     # 7.8 ha
    got, share = E._fill_small_gaps(z, 2.0)
    assert np.abs(got - slope)[100:140, 100:150].max() < 0.01
    assert np.nanmin(got[:10, :10]) >= 0 and np.nanmax(got[:10, :10]) <= 1.0
    assert np.isnan(got[160:, 160:]).all() and share == pytest.approx(2100 / 90000)
    assert "level with the surveyed ground" in E.gap_text({"gap_interpolated": share}) and E.gap_text({}) == ""
