"""The GIS package: only cleared layers, on the National Grid, readable (docs/gis-licences.md)."""
import gzip
import json
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import pytest
import shapely

from hyperscale_landscapes import gis as G

SITES = Path(__file__).resolve().parents[2] / "data/sites"


@pytest.fixture(scope="module", params=["larbert", "westerhill", "hunterston"])
def package(request, tmp_path_factory):
    sid = request.param
    mp = pytest.MonkeyPatch()
    mp.setattr(G, "write_dtm", lambda *a: None)          # reads the survey over the network
    z = G.build(sid, tmp_path_factory.mktemp(sid))
    mp.undo()
    with zipfile.ZipFile(z) as f:
        f.extractall(z.parent)
    return sid, z.parent / f"{sid}-gis"


def tables(d, sid):
    db = sqlite3.connect(d / f"{sid}.gpkg")
    return db, [r[0] for r in db.execute("SELECT table_name FROM gpkg_contents")]


def test_only_cleared_layers(package):
    sid, d = package
    db, names = tables(d, sid)
    assert set(names) <= set(G.CLEARED) and {"site", "buildings", "roads"} <= set(names)
    assert {p.name for p in d.iterdir()} <= {f"{sid}.gpkg", f"{sid}.qgz", "metadata.xml", "README.txt", "surface_water.tif", "night_lights.tif"}
    for t in names:
        assert db.execute(f'SELECT DISTINCT licence FROM "{t}"').fetchall() == [(G.CLEARED[t][1],)]
        assert db.execute(f'SELECT count(*) FROM "{t}" WHERE source IS NULL OR date IS NULL').fetchone()[0] == 0, t


def test_the_red_line_and_the_proposal_are_nowhere(package):
    sid, d = package
    p = json.loads((SITES / f"{sid}.geojson").read_text())["properties"]
    red = ((p.get("massing") or {}).get("red_line") or {}).get("geometry")
    if not red:
        pytest.skip("no red line on record")
    f = G._to_bng()
    pts = {tuple(np.round(f(*c), 0)) for c in shapely.get_coordinates(shapely.geometry.shape(red))}
    db, names = tables(d, sid)
    for t in ("site", "exchanges", "residues"):
        if t in names:
            for (g,) in db.execute(f'SELECT geom FROM "{t}"'):
                got = {tuple(np.round(c, 0)) for c in shapely.get_coordinates(shapely.from_wkb(g[40:]))}
                assert len(got & pts) < 3, t
    if "nature" in names:
        assert not {r[0] for r in db.execute("SELECT DISTINCT type FROM nature")} & {"lnr", "awi"}


def test_positions_and_names(package):
    """Known points land where the source puts them, and a connection's customer is not named."""
    sid, d = package
    db, names = tables(d, sid)
    b = json.loads(gzip.decompress((SITES / f"{sid}.bundle.json.gz").read_bytes()))
    ways = {f"w{e['id']}": e for e in b["osm"]["elements"] if e["type"] == "way" and "building" in (e.get("tags") or {})}
    f = G._to_bng()
    rows = db.execute("SELECT osm_id, geom FROM buildings WHERE osm_id LIKE 'w%' LIMIT 3").fetchall()
    assert len(rows) == 3
    for i, g in rows:
        q = ways[i]["geometry"][0]
        assert shapely.from_wkb(g[40:]).distance(shapely.Point(*f(q["lon"], q["lat"]))) < 0.01
    if "grid_queue" in names:
        cols = [r[1] for r in db.execute("PRAGMA table_info(grid_queue)")]
        assert "name" not in cols


def test_metadata_readme_and_project(package):
    sid, d = package
    ET.parse(d / "metadata.xml")
    text = (d / "README.txt").read_text()
    assert "no single licence" in text and all(a in text for a, _ in G.LEFT_OUT)
    with zipfile.ZipFile(d / f"{sid}.qgz") as z:
        x = ET.fromstring(z.read(f"{sid}.qgs").split(b"\n", 1)[1])
    src = [e.text for e in x.iter("datasource")]
    assert src and all(s.startswith("./") and (d / s[2:].split("|")[0]).exists() for s in src)


def test_new_york_is_refused(tmp_path):
    with pytest.raises(SystemExit):
        G.build("cayuga-lansing", tmp_path)
