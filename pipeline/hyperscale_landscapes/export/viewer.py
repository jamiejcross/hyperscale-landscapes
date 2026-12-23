"""Offline viewer from a Python build: the same single-file HTML viewer the
web app downloads (web/viewer.html + web/js/viewer/main.js and the shared
scene/studio/caption modules), filled with the full-resolution meshes.

Needs a repository checkout (it reads web/) and Pillow (for the land-cover
drape).
"""
from __future__ import annotations

import base64
import gzip
import json
import re
import time
from pathlib import Path

import numpy as np

from ..paths import data_dir

# The modules packed into the viewer are read from the web app's exporter
# (web/js/export/viewer.js, `export const MODULES = {...}`), so the two builds
# cannot drift apart: a hand-kept copy here fell behind once and the Python
# viewer stopped loading.
_MODULES_BLOCK = re.compile(r"export const MODULES = \{(.*?)\n\};", re.S)
_MODULE_ROW = re.compile(r"""^\s*(?:'([^']+)'|"([^"]+)"|([A-Za-z_$][\w$]*))\s*:\s*['"]([^'"]+)['"]""", re.M)
_RELATIVE_IMPORT = re.compile(r"""(\bfrom\s*|\bimport\s*)(['"])(\.{1,2}/[^'"]+)\2""")


def modules(w: Path | None = None) -> dict[str, str]:
    """Import-map name -> file under web/, as the web app's exporter lists them."""
    w = w or web_dir()
    m = _MODULES_BLOCK.search((w / "js/export/viewer.js").read_text())
    if not m:
        raise RuntimeError("offline viewer: MODULES not found in web/js/export/viewer.js")
    rows = {(a or b or c): path for a, b, c, path in _MODULE_ROW.findall(m.group(1))}
    if "three" not in rows or "hl/scene" not in rows:
        raise RuntimeError("offline viewer: could not read MODULES from web/js/export/viewer.js")
    return rows


def rewrite(text: str, rel: str, key_of: dict[str, str]) -> str:
    """Point each relative import at its import-map name (relative imports
    cannot resolve from a data: URL). Same rule as rewrite() in the web
    exporter: an import of a file that is not packed is an error."""
    folder = rel.split("/")[:-1]

    def sub(m):
        kw, q, spec = m.groups()
        parts = list(folder)
        for seg in spec.split("/"):
            if seg == "..":
                parts.pop()
            elif seg != ".":
                parts.append(seg)
        key = key_of.get("/".join(parts))
        if key is None:
            raise RuntimeError(f"offline viewer: {rel} imports {spec}, which is not packed")
        return f"{kw}{q}{key}{q}"
    return _RELATIVE_IMPORT.sub(sub, text)

# Keep in step with LANDCOVER_COLOURS in web/js/scene/scene.js.
LANDCOVER_COLOURS = {
    "landuse:farmland": "#C9C08A", "landuse:meadow": "#B5C98A", "landuse:grass": "#B5C98A",
    "landuse:forest": "#6E8B5A", "natural:wood": "#6E8B5A", "natural:scrub": "#8FA06A",
    "natural:heath": "#A8937A", "natural:moor": "#A8937A", "natural:grassland": "#B5C98A",
    "natural:wetland": "#94A9A0", "landuse:residential": "#CFC6B8", "landuse:farmyard": "#C2B49A",
    "landuse:cemetery": "#A9B898", "landuse:allotments": "#B9C08A", "landuse:recreation_ground": "#B5C98A",
    "landuse:commercial": "#C8BFC0", "landuse:retail": "#C8BFC0", "landuse:railway": "#BDB5AA",
    "natural:bare_rock": "#B3ADA4", "natural:scree": "#B3ADA4",
}
LAND_BASE = "#BDB08E"


def web_dir() -> Path:
    d = data_dir().parent / "web"
    if not (d / "viewer.html").exists():
        raise FileNotFoundError("The offline viewer needs a repository checkout (web/viewer.html not found)")
    return d


def _width_m(opts) -> float:
    """The model's width in metres (web/js/geo.js makeProjection)."""
    import math
    mid = (opts.min_lat + opts.max_lat) / 2
    return (opts.max_lon - opts.min_lon) * 111_320.0 * math.cos(math.radians(mid))


def _data_url(text: str) -> str:
    return "data:text/javascript;base64," + base64.b64encode(text.encode()).decode()


def landcover_drape(features, bbox, width_px=2048):
    """Land-cover colours as a JPEG data URL covering the model area, north up."""
    from io import BytesIO
    from PIL import Image, ImageDraw
    import math
    mid = (bbox["min_lat"] + bbox["max_lat"]) / 2
    w_m = (bbox["max_lon"] - bbox["min_lon"]) * 111_320 * math.cos(math.radians(mid))
    h_m = (bbox["max_lat"] - bbox["min_lat"]) * 111_320
    H = max(1, round(width_px * h_m / w_m))
    img = Image.new("RGB", (width_px, H), LAND_BASE)
    d = ImageDraw.Draw(img)
    px = lambda lon, lat: ((lon - bbox["min_lon"]) / (bbox["max_lon"] - bbox["min_lon"]) * width_px,  # noqa: E731
                           (bbox["max_lat"] - lat) / (bbox["max_lat"] - bbox["min_lat"]) * H)
    order = ["landuse:residential", "landuse:farmland", "landuse:meadow", "landuse:grass"]
    fs = [f for f in features if f["layer"] == "landcover" and f["kind"] in LANDCOVER_COLOURS]
    fs.sort(key=lambda f: -order.index(f["kind"]) if f["kind"] in order else 1)
    for f in fs:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
        for rings in polys:
            d.polygon([px(*p) for p in rings[0]], fill=LANDCOVER_COLOURS[f["kind"]])
            for hole in rings[1:]:
                d.polygon([px(*p) for p in hole], fill=LAND_BASE)
    buf = BytesIO(); img.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _on(v) -> bool:
    """JavaScript truthiness (an empty object or list counts), so that these
    rules agree with web/js/data/sections.js on every bundle."""
    return isinstance(v, (dict, list)) or v not in (None, False, 0, "")


def scot_water(bundle: dict) -> bool:
    w = bundle.get("water")
    return _on(w) and isinstance(w, dict) and (_on(w.get("supply_catchments")) or _on(w.get("surface_water")))


def scot_pollution(bundle: dict) -> bool:
    p = bundle.get("pollution")
    return _on(p) and isinstance(p, dict) and (_on(p.get("spri")) or _on(p.get("naei")))


def us_records(bundle: dict) -> dict | None:
    """A New York bundle's records for the pins, as web/js/data/sections.js usRecords."""
    if bundle.get("region") != "US-NY":
        return None
    p = bundle.get("pollution") or {}
    pol = {k: p[k] for k in ("tri", "nei", "eia860") if _on(p.get(k))}
    reg = bundle.get("regulatory")
    env = bundle.get("environment")
    if not pol and not _on(reg) and not _on(env):
        return None
    return {"region": bundle["region"], "bbox": bundle.get("bbox"), "pollution": pol, **({"regulatory": reg} if _on(reg) else {}),
            **({"environment": env} if _on(env) else {})}


SITE_SECTIONS = ("nature", "heritage", "community", "grid", "connectivity", "night_lights", "historic_maps", "visibility")


def site_sections(bundle: dict) -> dict | None:
    """The site layers' sections, as web/js/scene/site-layers-math.js siteSections."""
    return {k: bundle[k] for k in SITE_SECTIONS if _on(bundle.get(k))} or None


def embed_images(sections: dict) -> dict:
    """The sections with each drape's picture file put inside, as web/js/data/sections.js embedImages."""
    out = json.loads(json.dumps(sections))
    for s in out.values():
        for d in (s.get("drapes") or {}).values():
            if isinstance(d, dict) and d.get("image"):
                d["image"]["data"] = "data:image/jpeg;base64," + base64.b64encode((data_dir() / "sites" / d["image"]["file"]).read_bytes()).decode()
            if isinstance(d, dict) and d.get("raster"):
                d["raster"]["data"] = "data:image/png;base64," + base64.b64encode((data_dir() / "sites" / d["raster"]["file"]).read_bytes()).decode()
    return out


def screen_sections(bundle: dict | None) -> list[str]:
    """The bundle sections packed for the viewer, as web/js/data/sections.js screenSections."""
    if not bundle:
        return []
    return [k for k, on in (("props", _on(bundle.get("props"))), ("subsurface", _on(bundle.get("subsurface"))),
                            ("water", scot_water(bundle)), ("pollution", scot_pollution(bundle)),
                            ("records", us_records(bundle) is not None), ("sites", site_sections(bundle) is not None),
                            ("context", _on(bundle.get("context")))) if on]


def write_viewer(path, *, layer_meshes: dict, opts, preset: dict, features,
                 sources_text: str, disclosure: str, report: dict, building_heights: str = "",
                 heights=None, relief_min_m: float | None = None, bundle: dict | None = None,
                 screen: dict | None = None, vectors: dict | None = None, water_fill=None) -> int:
    """`heights`: the terrain top as a print-mm grid (row 0 north), needed to
    place the screen layers. `bundle`: a site or area bundle whose screen
    sections (props, subsurface, context, water, pollution) are packed as the
    web app packs them. `screen`: screen-only meshes in print mm (the
    electricity groups, line strips and pegs); `vectors`: the painted looks'
    line work (geometry/vectors.py); `water_fill`: the water's fill level on
    the height grid (NaN off the water), which the painted looks need to draw
    water. All as web/js/geom/model.js makes them."""
    from ..paths import load_layers, load_site_layers
    layers_meta = load_layers()
    parts, layout, ids, offset = [], {}, [], 0

    def add(key, arr, typ):
        nonlocal offset
        if offset % 4:      # typed arrays must start on a multiple of their element size
            pad = 4 - offset % 4
            parts.append(bytes(pad)); offset += pad
        b = arr.tobytes() if hasattr(arr, "tobytes") else arr
        layout[key] = [offset, len(b), typ]; parts.append(b); offset += len(b)

    def add_json(key, obj):
        add(key, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode(), "json")

    for lid, m in layer_meshes.items():
        if m is None or not len(m.faces):
            continue
        ids.append(lid)
        add(f"{lid}_p", np.asarray(m.vertices, dtype=np.float32), "float32")
        add(f"{lid}_i", np.asarray(m.faces, dtype=np.uint32), "uint32")

    screen_ids = []
    for sid, m in (screen or {}).items():
        if m is None or not len(m.faces):
            continue
        screen_ids.append(sid)
        add(f"screen:{sid}_p", np.asarray(m.vertices, dtype=np.float32), "float32")
        add(f"screen:{sid}_i", np.asarray(m.faces, dtype=np.uint32), "uint32")
    if vectors:
        add_json("vectors", vectors)

    terrain = layer_meshes["terrain"]
    ext = np.asarray(terrain.vertices).max(axis=0)
    grid = {"Wmm": float(ext[0]), "Hmm": float(ext[1])}
    if heights is not None:
        ny, nx = heights.shape
        grid.update(mmPerM=float(ext[0]) / _width_m(opts), nx=int(nx), ny=int(ny),
                    dx=float(ext[0]) / (nx - 1), dy=float(ext[1]) / (ny - 1))
        add("heights", np.ascontiguousarray(heights, dtype=np.float32), "float32")
        if water_fill is not None and vectors:
            add("waterFill", np.ascontiguousarray(water_fill, dtype=np.float32), "float32")
    if bundle:
        if heights is None:
            raise ValueError("offline viewer: a bundle's layers need the height grid")
        bb = bundle["bbox"]
        S = screen_sections(bundle)
        if "props" in S:
            add_json("props", bundle["props"])
        if "subsurface" in S:
            add_json("subsurface", bundle["subsurface"])
        # Scottish water and pollution sections (screen_sections); a New York
        # bundle's records go in their own section, drawn as record pins.
        if "water" in S:
            add_json("water", {"section": bundle["water"], "layers": layers_meta["water"].get("sublayers")})
        if "pollution" in S:
            breaks = data_dir() / "naei_breaks.json"
            add_json("pollution", {"section": bundle["pollution"], "layers": layers_meta["pollution"].get("sublayers"),
                                   "breaks": json.loads(breaks.read_text()) if breaks.exists() else None})
        if "records" in S:
            add_json("records", us_records(bundle))
        if "sites" in S:
            add_json("sites", {"sections": embed_images(site_sections(bundle)), "registry": load_site_layers()})
        if "context" in S:
            add_json("context", {**bundle["context"], "model_bbox": bb})
    geom = base64.b64encode(gzip.compress(b"".join(parts), 9)).decode()
    name = opts.name or "Terrain model"
    lt = time.localtime(); date = f"{lt.tm_mday} {time.strftime('%B %Y', lt)}"
    from .. import regions
    reg = regions.for_bbox({"min_lat": opts.min_lat, "max_lat": opts.max_lat,
                            "min_lon": opts.min_lon, "max_lon": opts.max_lon})
    if reg.units == "us":
        date = time.strftime(reg.date_format, lt)          # "December 2, 2026"
    caption = {"title": name, "disclosure": disclosure, "sources": sources_text,
               "footer": f"Made {date} with Hyperscale Landscapes",
               "top": f"{name} · {disclosure} · {sources_text.split(';')[0]} and others · {date}"}
    if building_heights:
        caption["heights"] = f"{building_heights}."
    strings = web_dir() / "data/i18n/en-GB.json"
    text = json.loads(strings.read_text()) if strings.exists() else {}
    colours = {k: v["colour_screen"] for k, v in layers_meta.items()}
    if layers_meta.get("rail", {}).get("colour_screen_disused"):
        colours["railDisused"] = layers_meta["rail"]["colour_screen_disused"]
    legend = []
    for lid in ["terrain", "water", "buildings", "roads", "rail", "power", "residues", "receptors"]:
        if lid == "power" and screen_ids:
            # The print's Power layer is the electricity rows on screen, as in
            # the web app (app.js electricityRows): a group with features in
            # the model, or generation / transmission with turbines / pylons
            # among the bundle's 3D props.
            from ..geometry.layers import power_group
            n = {}
            for f in features or []:
                if f["layer"] == "power":
                    n[power_group(f["kind"])] = n.get(power_group(f["kind"]), 0) + 1
            P = (bundle or {}).get("props") or {}
            P_ = layers_meta["power"]
            for g in ("generation", "storage", "substations", "transmission"):
                if n.get(g) or (g == "generation" and P.get("turbines")) or (g == "transmission" and P.get("supports")):
                    legend.append({"id": g, "swatch": "power", "name": text.get(f"layer.{g}", g),
                                   "colour": P_["colour_screen"],
                                   "why": f"{text.get(f'layer.{g}.why', P_['why'])} {text.get('layer.power.print', '')}".strip()})
        elif lid in ids:
            legend.append({"id": lid, "name": layers_meta[lid]["name"], "colour": layers_meta[lid]["colour_screen"],
                           "why": layers_meta[lid]["why"]})
    print_colours = {l: o["colour"] for o in preset["objects"] for l in o["layers"]}
    bb = {"min_lat": opts.min_lat, "max_lat": opts.max_lat, "min_lon": opts.min_lon, "max_lon": opts.max_lon}
    D = {
        "schema": "hyperscale-landscapes/viewer@1", "layers": ids, "screen": screen_ids, "layout": layout, "geom": geom,
        "grid": grid,
        "relief": ({"base": opts.base, "zExag": opts.z_exag, "minM": relief_min_m}
                   if heights is not None and relief_min_m is not None else None),
        "colours": colours, "printColours": print_colours,
        "legend": legend,
        "caption": caption, "zExag": opts.z_exag,
        "sub": (f"{opts.min_lat:.3f}–{opts.max_lat:.3f}°N, {abs(opts.max_lon):.3f}–{abs(opts.min_lon):.3f}°W · "
                f"from the {opts.print_size:g} mm print model (full resolution)"),
        "slug": "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-") or "terrain",
        "alt": (f"Oblique 3D view of a terrain model of {name}. {disclosure}. "
                f"Shows {report.get('buildings', 0)} buildings."),
        "drape": landcover_drape(features or [], bb),
        "drapeKind": "landcover",
    }
    w = web_dir()
    # Interface strings (legend notes, layer names) as the web app packs them;
    # the viewer falls back to the key for any string missing here.
    D["text"] = text
    mods = modules(w)
    key_of = {rel: spec for spec, rel in mods.items()}
    imports = {spec: _data_url(rewrite((w / rel).read_text(), rel, key_of)) for spec, rel in mods.items()}
    html = (w / "viewer.html").read_text()
    faces = "".join(
        '@font-face{font-family:"Inter";font-weight:%d;src:url(data:font/woff2;base64,%s) format("woff2")}'
        % (wt, base64.b64encode((w / f"vendor/fonts/inter-latin-{wt}.woff2").read_bytes()).decode())
        for wt in (400, 700))
    html = html.replace("<!--FONTS-->", f"<style>{faces}</style>")
    html = html.replace("<!--IMPORTMAP-->", f'<script type="importmap">{json.dumps({"imports": imports})}</script>')
    html = html.replace("<!--DATA-->", '<script id="terrain-data" type="application/json">'
                        + json.dumps(D, ensure_ascii=False).replace("<", "\\u003c") + "</script>")
    html = html.replace("<!--MAIN-->", '<script type="module">\n' + (w / "js/viewer/main.js").read_text() + "\n</script>")
    Path(path).write_text(html, encoding="utf-8")
    return Path(path).stat().st_size
