"""Accuracy and age: one record per layer (docs/gis-quality.md, Stage 4).

data/quality.json holds what each publisher states, data/survey_shares.json how
much of each site comes from each LiDAR survey. ``records`` joins them with what
is known about one model. The browser does the same in web/js/quality.js; both
are tested against pipeline/tests/fixtures/quality.json. null means "not stated".
"""
from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
FIELDS = ("captured", "source_resolution_m", "source_scale", "drawn_resolution_m", "positional_accuracy_m",
          "positional_accuracy_source", "vertical_accuracy_m", "vertical_accuracy_source", "vertical_datum",
          "vertical_datum_source", "completeness_note", "assumed_share")


def registry() -> dict:
    return json.loads((DATA / "quality.json").read_text())


def survey_shares(site_id: str | None) -> dict | None:
    return json.loads((DATA / "survey_shares.json").read_text())["sites"].get(site_id) if site_id else None


def _dash(years: str) -> str:
    return years.replace("-", "–")


def survey_phrase(reg: dict, programmes: list[str] | None) -> str:
    """For captions: "LiDAR surveyed 2020–2021"."""
    known = [reg["surveys"][p] for p in programmes or [] if p in reg["surveys"]]
    years = list(dict.fromkeys(_dash(s["captured"]) + (" (to verify)" if s.get("to_verify") else "") for s in known))
    if not years:
        return ""
    return "LiDAR surveyed " + (years[0] if len(years) == 1 else ", ".join(years[:-1]) + " and " + years[-1])


def _pct(v: float) -> str:
    return "under 0.1%" if 0 < v < 0.1 else f"{int(v * 10 + 0.5) / 10:g}%"


def _terrain(reg: dict, ctx: dict) -> dict:
    kind = ctx.get("terrain") or ""
    v = reg["layers"]["terrain"].get("variants", {})
    key = next((k for k in v if kind.startswith(k)), None)
    rec = dict(v[key] if key else reg["layers"]["terrain"]["record"])
    if key == "scottish-lidar":
        sh = ctx.get("shares")
        rows = sh["surveys"] if sh else [[p, None] for p in ctx.get("programmes") or []]
        rows = [(reg["surveys"][p], pct) for p, pct in rows if p in reg["surveys"]]
        rec["captured"] = "; ".join(_dash(s["captured"]) + (" (to verify)" if s.get("to_verify") else "")
                                    + ("" if pct is None or len(rows) == 1 and not sh["filled_pct"] else f": {_pct(pct)} of the area") for s, pct in rows) or None
        res = sorted({s["source_resolution_m"] for s, _ in rows if s["source_resolution_m"]})
        rec["source_resolution_m"] = res[0] if len(res) == 1 else (f"{res[0]:g} to {res[-1]:g}" if res else None)
        if sh and sh["filled_pct"]:
            rec["completeness_note"] += f" {_pct(sh['filled_pct'])} has no survey and is filled from {sh.get('filled_from', 'Copernicus satellite radar')}. " + sh.get("filled_note", "")
            rec["completeness_note"] = rec["completeness_note"].strip()
    return rec


def records(reg: dict, ctx: dict) -> dict:
    """``ctx``: region, terrain (source id), programmes, shares, drawn {layer: m}, assumed {layer: share 0-1}."""
    out = {}
    for lid, layer in reg["layers"].items():
        rec = _terrain(reg, ctx) if lid == "terrain" else dict(layer.get("variants", {}).get(ctx.get("region")) or layer["record"])
        if (ctx.get("drawn") or {}).get(lid) is not None:
            rec["drawn_resolution_m"] = ctx["drawn"][lid]
        if (ctx.get("assumed") or {}).get(lid) is not None:
            rec["assumed_share"] = ctx["assumed"][lid]
        out[lid] = {"name": layer["name"], **rec}
    return out
