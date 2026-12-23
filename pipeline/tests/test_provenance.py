import json
from pathlib import Path

from hyperscale_landscapes import cli, provenance
from hyperscale_landscapes.pipeline import BuildOptions, exaggeration_note, scale_text


def test_lookup_prefixes():
    assert provenance.lookup("scottish-lidar-phase-3")["licence"] == "OGL-UK-3.0"
    assert provenance.lookup("gshhg-h")["licence"] == "LGPL-3.0"
    assert provenance.lookup("osm-coastline")["licence"] == "ODbL-1.0"


def test_attribution_deduplicates():
    line = provenance.attribution_line({"roads": "osm-overpass",
                                        "water": "osm-overpass",
                                        "elevation": "srtm-30m"})
    assert line.count("OpenStreetMap") == 1 and "SRTM" in line


def test_exaggeration_is_always_disclosed():
    o = BuildOptions(0, 1, 0, 1)
    assert exaggeration_note(o) == "True vertical scale (×1, not exaggerated)"
    o.z_exag = 2
    assert exaggeration_note(o) == "Height exaggerated ×2; buildings at true height"
    o.building_exag = 2
    assert "buildings ×2" in exaggeration_note(o)


def test_scale_text_follows_the_shared_table():
    """The web app's scaleText() reads the same table (tests/web/scale-text.test.mjs)."""
    cases = json.loads((Path(__file__).parent / "fixtures" / "scale_text.json").read_text(encoding="utf-8"))["cases"]
    assert len(cases) >= 5
    for z, b, text in cases:
        assert scale_text(z, b) == text, (z, b)
        assert "exaggerated ×1;" not in text


def test_terrain_is_at_true_height_unless_asked(monkeypatch):
    """The default is ×1 in the options and on the command line."""
    assert BuildOptions(0, 1, 0, 1).z_exag == 1.0
    seen = []

    def stop(opts):
        seen.append(opts)
        raise SystemExit(0)
    monkeypatch.setattr(cli, "build", stop)
    box = ["build", "--min_lat", "56.0", "--max_lat", "56.01", "--min_lon", "-3.01", "--max_lon", "-3.0"]
    for extra, want in ([], 1.0), (["--z_exag", "2"], 2.0):
        try:
            cli.main(box + extra)
        except SystemExit:
            pass
        assert seen[-1].z_exag == want
