"""Does each model's frame hold the site? (docs/gis-quality.md, Stage 5)

    python tools/check_frames.py                 # table for every Scottish site
    python tools/check_frames.py --json
    python tools/check_frames.py --markdown

Compares the APRS map pin and the model frame with the application boundary
(red line), measured on the British National Grid (EPSG:27700). A report, not a
test: it always exits 0. It changes nothing and never sets last_verified.
"""
import json
import sys
from pathlib import Path

import numpy as np
from pyproj import Transformer
import shapely
from shapely.geometry import Point, Polygon, box, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
BNG = Transformer.from_crs(4326, 27700, always_xy=True).transform
BUFFERS_M = (250, 500, 1000)


def to_bng(geom):
    return shapely.transform(geom, lambda xy: np.column_stack(BNG(xy[:, 0], xy[:, 1])))


def frame_polygon(b, n=20):
    """The lat/lon frame on the National Grid, with enough points along each edge to follow its slight curve."""
    xs = [b["min_lon"] + (b["max_lon"] - b["min_lon"]) * i / n for i in range(n + 1)]
    ys = [b["min_lat"] + (b["max_lat"] - b["min_lat"]) * i / n for i in range(n + 1)]
    ring = [(x, ys[0]) for x in xs] + [(xs[-1], y) for y in ys] + [(x, ys[-1]) for x in xs[::-1]] + [(xs[0], y) for y in ys[::-1]]
    return to_bng(Polygon(ring))


def sites():
    for s in json.loads((ROOT / "data/sites/index.json").read_text())["sites"]:
        if s.get("region", "GB-SCT") == "GB-SCT":
            d = json.loads((ROOT / "data/sites" / s["file"]).read_text())
            yield s["id"], (d["features"][0] if "features" in d else d)["properties"]


def check(props):
    pin, frame = to_bng(Point(props["location"])), frame_polygon(props["model_bbox"])
    m = props.get("massing") or {}
    rows = [r for r in [m.get("red_line"), *(m.get("other_red_lines") or [])] if r and r.get("geometry")]
    e0, n0, e1, n1 = frame.bounds
    out = {"frame_km": [round((e1 - e0) / 1000, 1), round((n1 - n0) / 1000, 1)], "frame_basis": "pin", "red_lines": []}
    for r in rows:
        g = to_bng(shape(r["geometry"]))
        g = g if g.is_valid else g.buffer(0)
        out["red_lines"].append({"ref": r["ref"], "area_ha": round(g.area / 1e4, 1), "parts": len(getattr(g, "geoms", [g])),
                                 "pin_m": round(g.distance(pin)), "share_in_frame": round(g.intersection(frame).area / g.area, 4)})
    if rows:
        g = main_ground(to_bng(shape(rows[0]["geometry"])).buffer(0))
        out["main_ground_ha"] = round(g.area / 1e4, 1)
        a, b, c, d = g.bounds
        out["main_ground_km"] = [round((c - a) / 1000, 2), round((d - b) / 1000, 2)]
        out["main_ground_centre"] = [round((a + c) / 2), round((b + d) / 2)]
        out["frames_km"] = {str(k): [round((c - a + 2 * k) / 1000, 2), round((d - b + 2 * k) / 1000, 2)] for k in BUFFERS_M}
    return out


def geometry(props):
    """(pin, frame, red line or None) on the National Grid, for maps."""
    m = (props.get("massing") or {}).get("red_line")
    return to_bng(Point(props["location"])), frame_polygon(props["model_bbox"]), unary_union(to_bng(shape(m["geometry"])).buffer(0)) if m and m.get("geometry") else None


def main_ground(red, strip_m=60, least_ha=2):
    """The red line without strips narrower than ``strip_m`` (access roads, cable routes) and specks they leave."""
    g = red.buffer(-strip_m / 2).buffer(strip_m / 2 + 0.5).intersection(red)
    return unary_union([p for p in getattr(g, "geoms", [g]) if p.area >= least_ha * 1e4])


def site_frame(red, buffer_m):
    a, b, c, d = red.bounds
    return box(a - buffer_m, b - buffer_m, c + buffer_m, d + buffer_m)


def main():
    res = {sid: check(p) for sid, p in sites()}
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1))
        return
    md = "--markdown" in sys.argv
    rows = [("Site", "Reference", "Red line", "Pin", "Red line inside the model")]
    for sid, r in res.items():
        for x in r["red_lines"]:
            rows.append((sid, x["ref"], f"{x['area_ha']} ha" + (f", {x['parts']} parts" if x["parts"] > 1 else ""),
                         "inside" if x["pin_m"] == 0 else f"{x['pin_m']} m outside", f"{100 * x['share_in_frame']:.0f}%"))
    if md:
        rows.insert(1, ("---",) * 5)
        print("\n".join("| " + " | ".join(r) + " |" for r in rows))
    else:
        w = [max(len(r[i]) for r in rows) for i in range(5)]
        print("\n".join("  ".join(c.ljust(k) for c, k in zip(r, w)) for r in rows))
    print("\nNo red line on record (frame centred on the map pin): " + ", ".join(s for s, r in res.items() if not r["red_lines"]))


if __name__ == "__main__":
    main()
