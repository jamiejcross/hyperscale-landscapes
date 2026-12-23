"""End-to-end build on cached fixture data, with the network forbidden."""
import json
import zipfile

from conftest import FIXTURE_BBOX
from hyperscale_landscapes.pipeline import BuildOptions, build


def test_fixture_build(offline_cache, tmp_path):
    m = build(BuildOptions(**FIXTURE_BBOX, elevation="srtm", stl=True,
                           cache_dir=str(offline_cache), out_dir=str(tmp_path)))
    o = m["objects"]
    assert o["land"]["watertight"] is True
    assert o["buildings"]["count"] >= 10
    assert o["water"]["count"] >= 1
    assert o["roads"]["count"] >= 1
    for k in ("buildings", "roads", "water"):
        assert o[k]["watertight"] in (True, None), k
    assert m["stats"]["support_free"]
    assert m["stats"]["overhang_faces"] < 50
    assert m["union"]["watertight"] is True
    assert "OpenStreetMap" in m["attribution"]
    assert m["disclosure"] == "True vertical scale (×1, not exaggerated)"
    assert m["provenance"]["elevation"]["id"] == "srtm-30m"
    with zipfile.ZipFile(m["outputs"]["3mf"]) as z:
        assert "Metadata/model_settings.config" in z.namelist()
    # print footprint: longest edge is the requested print size
    assert json.loads((tmp_path / f"manifest_{BuildOptions(**FIXTURE_BBOX).bbox_id}.json")
                      .read_text())["options"]["print_size"] == 150.0


def test_presets(offline_cache, tmp_path):
    """Every preset fits its slot budget, and the default build is watertight
    and support-free, with no data-centre block or recess."""
    m = build(BuildOptions(**FIXTURE_BBOX, elevation="srtm", preset="power-and-place",
                           cache_dir=str(offline_cache), out_dir=str(tmp_path / "a")))
    assert len(m["print_objects"]) <= 4
    assert all(o["watertight"] in (True, None) for o in m["print_objects"].values())
    assert m["layers"]["terrain"]["watertight"] is True
    assert m["stats"]["support_free"]
    assert m["base_label"]["lines"]
    with zipfile.ZipFile(m["outputs"]["3mf"]) as z:
        model = z.read("3D/3dmodel.model").decode()
    assert "Proposed data centre" not in model
    assert m["outputs"]["features_geojson"]

    for preset, limit in (("residues", 4), ("classic", 4), ("full", 8)):
        mm = build(BuildOptions(**FIXTURE_BBOX, elevation="srtm", preset=preset, labels=False,
                                cache_dir=str(offline_cache), out_dir=str(tmp_path / preset)))
        assert len(mm["print_objects"]) <= limit, preset

    single = build(BuildOptions(**FIXTURE_BBOX, elevation="srtm", preset="single-colour",
                                labels=False, cache_dir=str(offline_cache),
                                out_dir=str(tmp_path / "single")))
    assert single["outputs"]["3mf"] is None and single["union"]["watertight"] is True


def test_offline_viewer(offline_cache, tmp_path):
    """The Python build writes the same single-file viewer as the web app,
    with every script inlined (no external requests)."""
    import base64
    import gzip
    import re
    m = build(BuildOptions(**FIXTURE_BBOX, elevation="srtm", viewer=True, labels=False,
                           name="Fixture", cache_dir=str(offline_cache), out_dir=str(tmp_path)))
    html = open(m["outputs"]["viewer"], encoding="utf-8").read()
    for placeholder in ("<!--IMPORTMAP-->", "<!--DATA-->", "<!--MAIN-->"):
        assert placeholder not in html
    # no external scripts, styles or fetches
    assert not re.search(r'<script[^>]+src=|<link[^>]+href="http', html)
    imports = json.loads(re.search(r'<script type="importmap">(.*?)</script>', html, re.S).group(1))["imports"]
    assert set(imports) >= {"three", "hl/scene", "hl/studio", "hl/caption"}
    # every bare module the viewer's code asks for is packed (the Python list
    # once fell behind the web app's and the viewer stopped at "Loading")
    from hyperscale_landscapes.export.viewer import modules, web_dir
    assert set(imports) == set(modules())
    bare = re.compile(r"""\b(?:from|import)\s*['"]([^'"./][^'"]*)['"]""")
    asked = set(bare.findall((web_dir() / "js/viewer/main.js").read_text()))
    for v in imports.values():
        asked |= set(bare.findall(base64.b64decode(v.split(",", 1)[1]).decode()))
    assert asked <= set(imports), f"not packed: {sorted(asked - set(imports))}"
    # no relative import is left: it could not resolve from a data: URL
    for v in imports.values():
        assert not re.search(r"""\b(?:from|import)\s*['"]\.{1,2}/""", base64.b64decode(v.split(",", 1)[1]).decode())
    assert all(v.startswith("data:text/javascript;base64,") for v in imports.values())
    D = json.loads(re.search(r'<script id="terrain-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    raw = gzip.decompress(base64.b64decode(D["geom"]))
    assert len(raw) == max(o + n for o, n, _ in D["layout"].values())
    assert "terrain" in D["layers"] and D["caption"]["disclosure"].startswith("True vertical scale")
    assert "OpenStreetMap" in D["caption"]["sources"]
    assert D["drape"].startswith("data:image/jpeg;base64,")


def test_offline_viewer_all_layers(offline_cache, tmp_path, monkeypatch):
    """With all_layers the viewer carries the height grid and the bundle's
    screen sections, packed as the web app packs them."""
    import base64
    import gzip
    import re
    from hyperscale_landscapes import pipeline
    bb = {k: FIXTURE_BBOX[k] for k in ("min_lat", "max_lat", "min_lon", "max_lon")}
    fake = {"bbox": bb, "props": {"trees": {"count": 0}, "turbines": [], "supports": [], "lines": []},
            "water": {"supply_catchments": {}}, "pollution": {"spri": {}, "naei": {}}, "context": {"pad_m": 1600}}
    monkeypatch.setattr(pipeline, "_screen_bundle", lambda opts, out_dir: fake)
    m = build(BuildOptions(**FIXTURE_BBOX, elevation="srtm", viewer=True, all_layers=True, labels=False,
                           name="Fixture", cache_dir=str(offline_cache), out_dir=str(tmp_path)))
    html = open(m["outputs"]["viewer"], encoding="utf-8").read()
    D = json.loads(re.search(r'<script id="terrain-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    raw = gzip.decompress(base64.b64decode(D["geom"]))
    g = D["grid"]
    assert {"mmPerM", "nx", "ny", "dx", "dy"} <= set(g)
    o, n, t = D["layout"]["heights"]
    assert t == "float32" and o % 4 == 0 and n == g["nx"] * g["ny"] * 4
    assert abs(g["dx"] * (g["nx"] - 1) - g["Wmm"]) < 1e-6
    for k in ("props", "water", "pollution", "context"):
        o, n, t = D["layout"][k]
        assert t == "json"
        json.loads(raw[o:o + n])
    o, n, _ = D["layout"]["context"]
    assert json.loads(raw[o:o + n])["model_bbox"] == bb
    o, n, _ = D["layout"]["water"]
    assert set(json.loads(raw[o:o + n])) == {"section", "layers"}
    assert D["relief"]["zExag"] == 1
    for v in D["layout"].values():     # every typed array is aligned to its element size
        assert v[2] == "json" or v[0] % 4 == 0
    # the painted looks' line work and the screen-only electricity meshes, as
    # the web app packs them (without them the viewer showed the print's
    # power strips and pylon pegs under the 3D pylons)
    o, n, _ = D["layout"]["vectors"]
    vec = json.loads(raw[o:o + n])
    assert {"roads", "rail", "powerLines", "footprints", "powerPoints", "lakes", "waterways"} <= set(vec)
    assert vec["roads"] and vec["footprints"]
    # print mm, in the model's frame (footprints are clipped to it; roads run
    # on past the edge, as in the web app)
    xs = [x for f in vec["footprints"] for x in f["rings"][0][0::2]]
    ys = [y for f in vec["footprints"] for y in f["rings"][0][1::2]]
    assert -0.5 < min(xs) and max(xs) < g["Wmm"] + 0.5 and -0.5 < min(ys) and max(ys) < g["Hmm"] + 0.5
    for sid in D["screen"]:
        assert f"screen:{sid}_p" in D["layout"] and f"screen:{sid}_i" in D["layout"]
    assert set(D["screen"]) <= {"powerGen", "powerStore", "powerSubs", "powerGrid", "powerLines", "genPegs", "gridPegs"}
    o, n, t = D["layout"]["waterFill"]      # painted water needs it (else the sea shows as land)
    assert t == "float32" and n == g["nx"] * g["ny"] * 4
    rows = [L["id"] for L in D["legend"]]
    if D["screen"]:
        assert "power" not in rows        # the electricity rows stand in for it
        assert set(rows) & {"generation", "storage", "substations", "transmission"}


# ---- New York (US-NY brief, Stage 4) ----

def test_us_fixture_build(offline_cache_us, tmp_path):
    """A New York area builds offline from the US fixture cache: 3DEP
    elevation, watertight and support-free, with a US date and a scale bar in
    feet or miles engraved on the base, and no OS credit."""
    import re
    from conftest import US_FIXTURE_BBOX
    m = build(BuildOptions(**US_FIXTURE_BBOX, cache_dir=str(offline_cache_us), out_dir=str(tmp_path)))
    assert m["provenance"]["elevation"]["id"] == "usgs-3dep-s1m"
    assert m["layers"]["terrain"]["watertight"] is True
    assert all(o["watertight"] in (True, None) for o in m["print_objects"].values())
    assert m["stats"]["support_free"] and m["stats"]["overhang_faces"] < 50
    assert "3D Elevation Program" in m["attribution"] and "OpenStreetMap" in m["attribution"]
    assert "Ordnance Survey" not in m["attribution"] and "OS data" not in m["attribution"]
    lines = " ".join(m["base_label"]["lines"])
    assert re.search(r"Made (January|February|March|April|May|June|July|August|September|October|November|December) "
                     r"\d{1,2}, \d{4} with", lines), lines
    # 0.3048 m per foot: the bar is a round length in feet or miles
    ft = m["base_label"]["scale_bar_m"] / 0.3048
    assert abs(ft - round(ft)) < 1e-6 and round(ft) in (50, 100, 200, 500, 1000, 2000, 2640, 5280, 10560)


def test_us_viewer_parity(offline_cache_us, tmp_path, monkeypatch):
    """Browser and Python agree on a New York bundle: the offline viewer packs
    the sections the web app draws (web/js/data/sections.js), run in Node on
    every bundle in data/sites, and the viewer's date is a US date."""
    import gzip
    import re
    import shutil
    import subprocess
    import pytest
    from conftest import US_FIXTURE_BBOX
    from hyperscale_landscapes import pipeline
    from hyperscale_landscapes.export.viewer import screen_sections, web_dir
    from hyperscale_landscapes.paths import data_dir

    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    files = sorted((data_dir() / "sites").glob("*.bundle.json.gz"))
    js = ("import { screenSections } from %s;\n"
          "import fs from 'node:fs'; import zlib from 'node:zlib';\n"
          "const out = {};\n"
          "for (const f of JSON.parse(process.argv[1])) out[f] = screenSections(JSON.parse(zlib.gunzipSync(fs.readFileSync(f))));\n"
          "console.log(JSON.stringify(out));\n") % json.dumps((web_dir() / "js/data/sections.js").as_uri())
    r = subprocess.run([node, "--input-type=module", "-e", js, json.dumps([str(f) for f in files])],
                       capture_output=True, text=True, check=True)
    browser = json.loads(r.stdout)
    bundles = {str(f): json.loads(gzip.decompress(f.read_bytes())) for f in files}
    for f, b in bundles.items():
        assert screen_sections(b) == browser[f], f
    us = [b for b in bundles.values() if b.get("region") == "US-NY" and b.get("props")]
    assert us, "no baked New York bundle"
    assert "water" not in screen_sections(us[0]) and "pollution" not in screen_sections(us[0])
    assert "records" in screen_sections(us[0])                     # the US records travel as one section

    # the viewer built for a New York area packs exactly those sections
    bb = {k: US_FIXTURE_BBOX[k] for k in ("min_lat", "max_lat", "min_lon", "max_lon")}
    fake = {**{k: us[0][k] for k in ("props", "subsurface", "water", "pollution", "context", "region")}, "bbox": bb}
    monkeypatch.setattr(pipeline, "_screen_bundle", lambda opts, out_dir: fake)
    m = build(BuildOptions(**US_FIXTURE_BBOX, viewer=True, all_layers=True, labels=False, name="Kenwood fixture",
                           cache_dir=str(offline_cache_us), out_dir=str(tmp_path)))
    html = open(m["outputs"]["viewer"], encoding="utf-8").read()
    D = json.loads(re.search(r'<script id="terrain-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    packed = [k for k in ("props", "subsurface", "water", "pollution", "records", "context") if k in D["layout"]]
    assert packed == screen_sections(fake)
    assert re.search(r"Made [A-Z][a-z]+ \d{1,2}, \d{4} with", D["caption"]["footer"])
