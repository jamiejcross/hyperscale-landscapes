"""Eye-level geometry (eye-level brief, stage 1): the Python mirror of
``web/js/scene/eyelevel-math.js``. Both are tested against the same fixture,
``pipeline/tests/fixtures/eyelevel_cases.json``.

Frame: the web app's local frame (metres east and north of the model bbox's
south-west corner), heights in metres above the terrain source's datum.
"""
from __future__ import annotations

import math

LENS_DEFAULT_M, LENS_MIN_M, LENS_MAX_M = 1.6, 1.5, 1.65    # TGN 06/19 Appendix 10
PLANAR_HFOV, PLANAR_ASPECT = 39.6, 1.5                      # 50 mm on full frame
# Earth curvature and refraction. The LI's TIN 09/19 could not be obtained, so
# these are the brief's fallback values: to confirm against TIN 09/19 (PLAN.md).
EARTH_R_M, REFRACTION_K = 6_371_000.0, 0.075


def check_lens(h: float = LENS_DEFAULT_M, reason: str | None = None) -> float:
    """The lens height, or ValueError: outside 1.5-1.65 m a reason must be stated."""
    if not (isinstance(h, (int, float)) and math.isfinite(h) and 0 < h <= 200):
        raise ValueError("lens height must be a number of metres above ground")
    if not LENS_MIN_M <= h <= LENS_MAX_M and not (reason or "").strip():
        raise ValueError(f"a lens height outside {LENS_MIN_M}-{LENS_MAX_M} m needs a stated reason")
    return float(h)


def hfov_from_lens(focal_mm: float, sensor_width_mm: float = 36.0) -> float:
    return math.degrees(2 * math.atan(sensor_width_mm / (2 * focal_mm)))


def vfov_from_hfov(hfov: float, aspect: float = PLANAR_ASPECT) -> float:
    return math.degrees(2 * math.atan(math.tan(math.radians(hfov) / 2) / aspect))


def curvature_drop(d: float, r: float = EARTH_R_M, k: float = REFRACTION_K) -> float:
    """How far a point d metres away appears lowered: d^2 / 2R x (1 - k)."""
    return d * d / (2 * r) * (1 - k)


def place_camera(x: float, y: float, ground, h: float = LENS_DEFAULT_M, reason: str | None = None) -> dict:
    """The camera at ground + lens height. ``ground(x, y)`` returns
    ``(height, source)`` from the best terrain there, or None off the data."""
    lens = check_lens(h, reason)
    g = ground(x, y)
    if g is None:
        raise ValueError("no terrain at this viewpoint")
    z, source = g
    return {"x": x, "y": y, "ground_m": z, "lens_m": lens, "z": z + lens, "source": source, "reason": reason}


def _inside(x, y, ring) -> bool:
    c, j = False, len(ring) - 1
    for i in range(len(ring)):
        (xi, yi), (xj, yj) = ring[i], ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def in_polygon(x, y, rings) -> bool:
    return _inside(x, y, rings[0]) and not any(_inside(x, y, h) for h in rings[1:])


def distance_to_polygons(x: float, y: float, polys) -> dict | None:
    """Distance to the nearest point of the polygons' edges, and whether the
    point stands inside one. polys: [[outer, *holes], ...] of [x, y] points."""
    best, at = math.inf, None
    for rings in polys:
        for r in rings:
            for i in range(len(r)):
                (ax, ay), (bx, by) = r[i], r[(i + 1) % len(r)]
                dx, dy = bx - ax, by - ay
                n = dx * dx + dy * dy
                t = 0.0 if n == 0 else min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / n))
                px, py = ax + t * dx, ay + t * dy
                d = math.hypot(px - x, py - y)
                if d < best:
                    best, at = d, [px, py]
    if at is None:
        return None
    return {"distance_m": best, "at": at, "inside": any(in_polygon(x, y, p) for p in polys)}


def ray_step(d: float) -> float:
    """The marching step at distance d: 1 m near the camera, growing to 60 m."""
    return min(60.0, max(1.0, d * 0.006))


def line_of_sight(eye, target, surface, start: float = 2.0, stop: float = 2.0) -> bool:
    """True when nothing in ``surface(x, y)`` (a height, or None off the data)
    rises above the straight line from eye to target, curvature allowed for."""
    dx, dy = target[0] - eye[0], target[1] - eye[1]
    dist = math.hypot(dx, dy)
    if dist <= start + stop:
        return True
    slope = (target[2] - curvature_drop(dist) - eye[2]) / dist
    d = start
    while d < dist - stop:
        s = surface(eye[0] + dx * d / dist, eye[1] + dy * d / dist)
        if s is not None and s - curvature_drop(d) > eye[2] + slope * d:
            return False
        d += ray_step(d)
    return True


def visibility(eye, points, surface) -> dict:
    """The share of the points in direct line of sight, and the highest
    visible one. points: dicts with x, y, z (and anything else, kept)."""
    seen = [p for p in points if line_of_sight(eye, (p["x"], p["y"], p["z"]), surface)]
    return {"total": len(points), "visible": len(seen), "fraction": len(seen) / len(points) if points else None,
            "highest": max(seen, key=lambda p: p["z"]) if seen else None}


def sun_position(year, month, day, utc_hours, lat, lon) -> dict:
    """Sun azimuth (degrees from true north) and altitude (degrees, no
    refraction), from the NOAA low-precision formulae (good to about 0.1 degree
    here). utc_hours is the time of day in UTC, decimal."""
    a = (14 - month) // 12
    y, m = year + 4800 - a, month + 12 * a - 3
    jdn = day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    t = (jdn - 0.5 + utc_hours / 24 - 2451545.0) / 36525
    rad = math.radians
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360
    mm = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    ec = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    c = (math.sin(rad(mm)) * (1.914602 - t * (0.004817 + 0.000014 * t))
         + math.sin(rad(2 * mm)) * (0.019993 - 0.000101 * t) + math.sin(rad(3 * mm)) * 0.000289)
    om = 125.04 - 1934.136 * t
    lam = l0 + c - 0.00569 - 0.00478 * math.sin(rad(om))
    eps = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60 + 0.00256 * math.cos(rad(om))
    dec = math.asin(math.sin(rad(eps)) * math.sin(rad(lam)))
    v = math.tan(rad(eps / 2)) ** 2
    eot = 4 * math.degrees(v * math.sin(2 * rad(l0)) - 2 * ec * math.sin(rad(mm))
                           + 4 * ec * v * math.sin(rad(mm)) * math.cos(2 * rad(l0))
                           - 0.5 * v * v * math.sin(4 * rad(l0)) - 1.25 * ec * ec * math.sin(2 * rad(mm)))
    ha = rad((utc_hours * 60 + eot + 4 * lon) / 4 - 180)
    p = rad(lat)
    alt = math.asin(math.sin(p) * math.sin(dec) + math.cos(p) * math.cos(dec) * math.cos(ha))
    az = math.atan2(math.sin(ha), math.cos(ha) * math.sin(p) - math.tan(dec) * math.cos(p))
    return {"azimuth": (math.degrees(az) + 180) % 360, "altitude": math.degrees(alt)}
