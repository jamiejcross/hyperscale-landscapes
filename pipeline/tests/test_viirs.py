"""Night lights (providers/viirs.py): where the cells fall, who gets the
token, what is refused, and every baked section."""
import gzip
import hashlib
import json
import urllib.request

import numpy as np
import pytest

from hyperscale_landscapes.paths import data_dir
from hyperscale_landscapes.providers import viirs as V
from hyperscale_landscapes.providers.water_supply import app_frame

SITES = data_dir() / "sites"
BB = {"min_lat": 55.95, "max_lat": 55.965, "min_lon": -3.0, "max_lon": -2.975}
SITE = {"properties": {"id": "test", "model_bbox": BB, "location": [-2.9875, 55.9575]}}


def test_window_and_cell_positions():
    assert V.tile_of(-3, 56) == (17, 3) and V.tile_of(-76, 42.7) == (10, 4)
    r0, r1, c0, c1 = V.window(BB)
    west, north = V.cell_origin(BB, (r0, r1, c0, c1))
    assert west <= BB["min_lon"] - 0.05 and north >= BB["max_lat"] + 0.04
    X, Y = V.edges(BB, (r0, r1, c0, c1))
    _, W, H = app_frame(BB)
    assert X[1] - X[0] == pytest.approx(W / (0.025 * 240)) and Y[0] - Y[1] == pytest.approx(H / (0.015 * 240))
    i = np.searchsorted(X, W / 2) - 1                     # the middle of the model is in the cell its longitude says
    assert west + i / 240 <= -2.9875 < west + (i + 1) / 240


def fake(tmp_path, monkeypatch, bright):
    win = V.window(BB)
    shape = (win[1] - win[0], win[3] - win[2])
    folder = tmp_path / "viirs"
    folder.mkdir()
    (folder / "granules_h17v03.json").write_text(json.dumps({str(y): {"url": "x", "file": f"{y}.h5", "md5": "", "produced": ""} for y in bright}))
    for y, v in bright.items():
        rad = np.full(shape, 0.0, np.float32)
        rad[0, 0] = V.FILL
        hit, _ = V.at_site(SITE, BB, win)
        rad[hit] = v
        np.savez_compressed(folder / f"{y}_h17v03_{'_'.join(map(str, win))}.npz", radiance=rad, num=np.full(shape, 50), quality=np.zeros(shape, np.uint8), source=f"{y}.h5", produced="", md5="")
    monkeypatch.setattr(V, "download", lambda *a: pytest.fail("fetched"))
    return V.fetch(SITE, tmp_path)


def test_section_from_cached_cuts(tmp_path, monkeypatch):
    s = fake(tmp_path, monkeypatch, {2012: 4.0, 2025: 10.0})
    L, d = s["lights"], s["drapes"]["lights"]
    assert L["cells"] == 1 and "pin" in L["basis"]
    assert (L["first"], L["last"], L["change_pct"]) == ({"year": 2012, "value": 4.0}, {"year": 2025, "value": 10.0}, 150)
    assert L["brightest"]["value"] == 10.0 and L["brightest"]["m"] < 400
    assert d["grid"]["years"] == [2012, 2025] and len(d["grid"]["values"][0]) == d["grid"]["w"] * d["grid"]["h"]
    assert {c["c"] for c in d["classes"]} == {0, 5} and sum(c["share"] for c in d["classes"]) == pytest.approx(1, abs=1e-3)
    assert "blooming" in d["note"] and s["sources"][0]["licence"] == "CC0 1.0"


def test_no_percentage_from_a_value_under_the_threshold(tmp_path, monkeypatch):
    assert fake(tmp_path, monkeypatch, {2012: 0.0, 2025: 10.0})["lights"]["change_pct"] is None


def test_the_token_is_needed_and_goes_to_nasa_only(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "require_online", lambda label: None)
    monkeypatch.delenv("EARTHDATA_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="EARTHDATA_TOKEN"):
        V.download({"url": f"https://{V.HOST}/a.h5", "file": "a.h5", "md5": ""}, tmp_path / "a")
    req = urllib.request.Request(f"https://{V.HOST}/a.h5", headers={"Authorization": "Bearer secret"})
    on = V._NasaOnly().redirect_request(req, None, 302, "", {}, "https://elsewhere.example/a.h5")
    assert "Authorization" not in on.headers and "secret" not in str(on.header_items())
    assert V._NasaOnly().redirect_request(req, None, 302, "", {}, f"https://{V.HOST}/b.h5").headers["Authorization"] == "Bearer secret"


def test_a_file_that_fails_its_checksum_is_refused(tmp_path, monkeypatch):
    import io
    monkeypatch.setattr(V, "require_online", lambda label: None)
    monkeypatch.setenv("EARTHDATA_TOKEN", "x")

    class Opener:
        def open(self, req, timeout=None):
            return io.BytesIO(b"abc")
    monkeypatch.setattr(V.urllib.request, "build_opener", lambda *a: Opener())
    V.download({"url": "https://x/a.h5", "file": "a.h5", "md5": hashlib.md5(b"abc").hexdigest()}, tmp_path / "a")
    with pytest.raises(RuntimeError, match="checksum"):
        V.download({"url": "https://x/a.h5", "file": "a.h5", "md5": "0"}, tmp_path / "a")


def test_nothing_is_fetched_for_a_tier_a_site(monkeypatch):
    from hyperscale_landscapes import indigenous
    monkeypatch.setattr(indigenous, "is_tier_a", lambda p: True)
    monkeypatch.setattr(V, "granules", lambda *a: pytest.fail("fetched"))
    s = json.loads((SITES / "cayuga-lansing.geojson").read_text())
    with pytest.raises(RuntimeError, match="Tier A"):
        V.fetch(s)


def test_every_baked_section():
    for row in json.loads((SITES / "index.json").read_text())["sites"]:
        if not row.get("bundle"):
            continue
        s = json.loads(gzip.decompress((SITES / row["bundle"]).read_bytes())).get("night_lights")
        if not s:
            continue
        g = s["drapes"]["lights"]["grid"]          # tenths of a nW; the highest is the Mossmorran flare in 2019, 2,774 nW
        assert g["years"] == list(range(2012, g["years"][-1] + 1)) and g["years"][-1] >= 2025, row["id"]
        assert all(len(v) == g["w"] * g["h"] and all(x is None or 0 <= x < 100_000 for x in v) for v in g["values"]), row["id"]
        assert s["lights"]["last"]["value"] is not None and s["lights"]["first"]["value"] is not None, row["id"]
        assert s["lights"]["brightest"]["m"] <= 5000 and "VNP46A4" in s["attribution"]["lights"], row["id"]
