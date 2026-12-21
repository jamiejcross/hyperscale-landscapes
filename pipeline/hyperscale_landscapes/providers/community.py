"""Shared parts of the community layer (seven-layers brief, C): population
within set distances of a site, from small-area statistics.

People data is aggregate only: official statistics by data zone or census
block group. No household points, names or addresses.
"""
from __future__ import annotations

import math

RADII_M = (1000, 2000, 5000)      # ASSUMED: the brief's distances


def radii(red, zones: list[dict]) -> list[dict]:
    """People within each distance of the site, from zones {"geom", "pop",
    "moe"?} by area weighting: a zone half inside counts half its people. It
    supposes people are spread evenly over each zone, which is wrong most of
    all where zones are large, so the range is given too: the zones wholly
    inside (``low``) and every zone touched (``high``)."""
    out = []
    for r in RADII_M:
        disc = red.buffer(r, quad_segs=32)
        total = low = high = var = n = 0
        for z in zones:
            g = z["geom"]
            if not g.area or not g.intersects(disc):
                continue
            w = min(1.0, g.intersection(disc).area / g.area)
            if w < 1e-6:
                continue
            total, high, n = total + w * z["pop"], high + z["pop"], n + 1
            low += z["pop"] if w > 0.999 else 0
            var += (w * z.get("moe", 0)) ** 2
        out.append({"m": r, "people": round(total), "low": low, "high": high, "zones": n, **({"moe": round(math.sqrt(var))} if var else {})})
    return out


def holding(red, zones: list[dict]) -> dict | None:
    """The zone the middle of the site stands in."""
    p = red.centroid
    return next((z for z in zones if z["geom"].covers(p)), None)


def outline(g, bb) -> list:
    """A zone's whole outline, lon/lat, simplified as the other layers' are."""
    import numpy as np
    from shapely import transform

    from .site_layers import FULL_TOLERANCE_M
    from .water_supply import _polygonal, app_frame, flat_rings
    _, W, H = app_frame(bb)
    ll = transform(g.simplify(FULL_TOLERANCE_M, preserve_topology=True), lambda c: np.column_stack(
        (bb["min_lon"] + c[:, 0] / W * (bb["max_lon"] - bb["min_lon"]), bb["min_lat"] + c[:, 1] / H * (bb["max_lat"] - bb["min_lat"]))))
    return flat_rings(_polygonal(ll), 5)


def share_on_model(g, bb) -> float:
    from shapely.geometry import box

    from .water_supply import app_frame
    _, W, H = app_frame(bb)
    return round(g.intersection(box(0, 0, W, H)).area / g.area, 4) if g.area else 0.0
