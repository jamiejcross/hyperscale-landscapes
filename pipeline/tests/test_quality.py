"""Accuracy and age: every layer has a record, and unknown values stay unknown."""
import json

import pytest

from conftest import FIXTURE_BBOX, FIXTURES
from hyperscale_landscapes import quality
from hyperscale_landscapes.pipeline import BuildOptions, build
from hyperscale_landscapes.providers.lidar import PROGRAMME_CAPTURE

REG = quality.registry()
LAYERS = json.loads((quality.DATA / "layers.json").read_text())
CASES = json.loads((FIXTURES / "quality.json").read_text())       # also read by tests/web/quality.test.mjs


def test_every_layer_has_a_record():
    ids = [x["id"] for x in LAYERS["layers"]] + [s["id"] for x in LAYERS["layers"] for s in x.get("sublayers", [])] + [x["id"] for x in LAYERS["site_layers"]]
    ids += ["surroundings", "red_line", "trees", "woodland", "geology", "boreholes", "environment"]      # drawn, but not in layers.json
    assert not [i for i in ids if i not in REG["layers"]], "add a record to data/quality.json for each new layer"


@pytest.mark.parametrize("lid", REG["layers"])
def test_record_is_complete_and_sourced(lid):
    layer = REG["layers"][lid]
    for rec in [layer["record"], *layer.get("variants", {}).values()]:
        assert set(quality.FIELDS) <= set(rec) and rec["completeness_note"]
        for k in ("positional_accuracy", "vertical_accuracy"):          # no accuracy figure without the publisher's document
            assert (rec[f"{k}_m"] is None) == (rec[f"{k}_source"] is None)


def test_surveys_agree_with_the_provider():
    for k, s in REG["surveys"].items():
        assert s["captured"] == PROGRAMME_CAPTURE[k]["years"]
    shares = json.loads((quality.DATA / "survey_shares.json").read_text())["sites"]
    for sid, s in shares.items():
        assert sum(p for _, p in s["surveys"]) + s["filled_pct"] == pytest.approx(100, abs=0.1), sid


@pytest.mark.parametrize("c", CASES)
def test_rules(c):
    r = quality.records(REG, c["ctx"])
    assert {k: r[k] for k in c["records"]} == c["records"] and quality.survey_phrase(REG, c["ctx"]["programmes"]) == c["phrase"]


def test_manifest(offline_cache, tmp_path):
    m = build(BuildOptions(**FIXTURE_BBOX, elevation="srtm", labels=False, out_dir=str(tmp_path)))
    assert set(m["quality"]) == set(m["layers"]) and m["quality"]["terrain"]["captured"] == "Feb 2000"
    assert m["quality"]["roads"]["positional_accuracy_m"] is None and "LiDAR surveyed" not in m["attribution"]
