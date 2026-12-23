"""Answer the project's Overpass queries from a downloaded OpenStreetMap extract.

For when the public Overpass servers are full. An extract (.osm.pbf, from
download.geofabrik.de) is read once; everything the queries could want near
the named sites is kept, and ``Extract.ask(query)`` then returns what Overpass
would for web.ql, context.ql, building_relations.ql, ``rel(id:...);out geom`` and
the visibility map's three queries (ztv.MAPPED). A site that reaches
over the edge of the extract is refused, not answered in part.

    python -m hyperscale_landscapes.osm_extract scotland.osm.pbf scotland.poly larbert plean

fills the caches that ``bake --detail`` reads. Needs ``osmium`` (pyosmium),
which nothing else here uses.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .paths import data_dir
from .providers import DEFAULT_CACHE

QUERIES = ("web.ql", "context.ql")
STATEMENT = re.compile(r'^\s*(way|node|nwr)\["([^"]+)"(?:(~|=)"([^"]*)")?\]\(\{\{bbox\}\}\);', re.M)


RELATIONS = "building_relations.ql"


def ways_and_water() -> dict:
    """What each of ztv.MAPPED's queries keeps, as a test of (type, tags)."""
    from .ztv import PATHS
    path = re.compile(f"^({PATHS})$").search
    return {"buildings": lambda k, t: k == "way" and "building" in t,
            "paths": lambda k, t: k == "way" and bool(
                path(t.get("highway", "")) and (t.get("foot") in ("yes", "designated", "permissive") or t.get("access") in ("yes", "permissive"))
                or DESIGNATED(t.get("designation", ""))),
            "water": lambda k, t: k in ("way", "relation") and t.get("natural") == "water"}


DESIGNATED = re.compile("core_path|public_footpath|public_bridleway").search


def rules(name: str) -> list[tuple]:
    """(types, key, test) for each statement of a query file."""
    text = (data_dir() / "overpass" / name).read_text()
    out = []
    for kind, key, op, value in STATEMENT.findall(text):
        test = re.compile(value).search if op == "~" else value.__eq__ if op == "=" else (lambda v: True)
        out.append((("node", "way", "relation") if kind == "nwr" else (kind,), key, test))
    if len(out) != text.count("({{bbox}});") - 1:          # the last is the "out" line
        raise RuntimeError(f"{name} has a statement this reader does not know")
    return out


def wanted(kind: str, tags: dict, rs) -> bool:
    return any(kind in types and key in tags and test(tags[key]) for types, key, test in rs)


def _crosses(p, q, box) -> bool:
    """Does the segment p-q (lat, lon) touch the box (south, west, north, east)?"""
    s, w, n, e = box
    t0, t1 = 0.0, 1.0
    for a, d, lo, hi in ((p[0], q[0] - p[0], s, n), (p[1], q[1] - p[1], w, e)):
        if d == 0:
            if not lo <= a <= hi:
                return False
            continue
        u, v = (lo - a) / d, (hi - a) / d
        t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
    return t0 <= t1


def _in(p, box) -> bool:
    return box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]


def shown(pts: list, box) -> list[bool]:
    """Overpass's geom(bbox): a point is given if it, or a line to a neighbour, touches the box."""
    keep = [_in(p, box) for p in pts]
    for i, (p, q) in enumerate(zip(pts, pts[1:])):
        if not (keep[i] and keep[i + 1]) and _crosses(p, q, box):
            keep[i] = keep[i + 1] = True
    return keep


def _touches(b, box) -> bool:
    return b[0] <= box[2] and b[2] >= box[0] and b[1] <= box[3] and b[3] >= box[1]


def _bounds(pts) -> tuple:
    la, lo = [p[0] for p in pts], [p[1] for p in pts]
    return min(la), min(lo), max(la), max(lo)


class Extract:
    def __init__(self, pbf: Path, boxes: list[tuple]):
        import osmium
        from osmium.filter import EntityFilter, IdFilter, KeyFilter
        from osmium.osm import NODE, RELATION, WAY
        self.path, self.rules = Path(pbf), {q: rules(q) for q in QUERIES}
        every = [r for rs in self.rules.values() for r in rs] + [(("relation",), "building", lambda v: True), (("way",), "designation", DESIGNATED)]
        keys = sorted({k for _, k, _ in every})
        self.base = osmium.io.Reader(str(pbf)).header().get("osmosis_replication_timestamp")
        near = lambda b: any(_touches(b, x) for x in boxes)      # noqa: E731
        self.nodes, self.ways, self.rels, self.members = {}, {}, {}, {}
        # relations first, for their members' ids
        for o in osmium.FileProcessor(str(pbf), RELATION).with_filter(KeyFilter(*keys)):
            tags = dict(o.tags)
            if wanted("relation", tags, every):
                self.rels[o.id] = {"tags": tags, "members": [(m.type, m.ref, m.role) for m in o.members]}
        way_ids = {r for v in self.rels.values() for t, r, _ in v["members"] if t == "w"}
        node_ids = {r for v in self.rels.values() for t, r, _ in v["members"] if t == "n"}
        pts = lambda w: [(n.lat, n.lon) for n in w.nodes if n.location.valid()]      # noqa: E731
        def pass_(which, flt):                            # (one read of the file, with node positions)
            return osmium.FileProcessor(str(pbf), NODE | WAY).with_locations().with_filter(EntityFilter(which)).with_filter(flt)
        for o in pass_(NODE | WAY, KeyFilter(*keys)):
            if o.is_node():
                p = (o.location.lat, o.location.lon)
                if any(_in(p, b) for b in boxes) and wanted("node", tags := dict(o.tags), every):
                    self.nodes[o.id] = {"tags": tags, "p": p}
            else:
                if wanted("way", tags := dict(o.tags), every) and (p := pts(o)) and near(_bounds(p)):
                    self.ways[o.id] = {"tags": tags, "p": p}
        for o in pass_(WAY, IdFilter(way_ids)):
            self.members[("w", o.id)] = pts(o)
        for o in osmium.FileProcessor(str(pbf), NODE).with_filter(IdFilter(node_ids)):
            self.members[("n", o.id)] = [(o.location.lat, o.location.lon)]
        for r in self.rels.values():
            have = [self.members[(t, i)] for t, i, _ in r["members"] if self.members.get((t, i))]
            r["b"] = _bounds([p for g in have for p in g]) if have else None
        self.rels = {i: r for i, r in self.rels.items() if r["b"] and near(r["b"])}
        used = {(t, i) for r in self.rels.values() for t, i, _ in r["members"]}
        self.members = {k: v for k, v in self.members.items() if k in used}
        for w in self.ways.values():
            w["b"] = _bounds(w["p"]) if w["p"] else None

    def ask(self, q: str) -> dict:
        ids = re.search(r"rel\(id:([\d,]+)\);out geom;", q)
        els = self._outlines([int(i) for i in ids[1].split(",")]) if ids else self._mapped(q) if "[bbox:" in q else self._query(q)
        return {"osm3s": {"timestamp_osm_base": self.base}, "via": self.path.name, "elements": els}

    def _outlines(self, ids) -> list[dict]:
        geom = lambda t, i: [{"lat": round(a, 7), "lon": round(o, 7)} for a, o in self.members.get((t, i), [])]      # noqa: E731
        return [{"type": "relation", "id": i, "tags": self.rels[i]["tags"],
                 "members": [{"type": "way", "ref": r, "role": role, "geometry": geom("w", r)} for t, r, role in self.rels[i]["members"] if t == "w"]}
                for i in ids if i in self.rels]

    def _reaches(self, i: int, box) -> bool:
        """A relation is found by a box when one of its members touches it."""
        r = self.rels[i]
        return _touches(r["b"], box) and any(any(shown(self.members.get((t, m)) or [], box)) for t, m, _ in r["members"])

    def _mapped(self, q: str) -> list[dict]:
        from .ztv import MAPPED
        head, box = re.match(r"\[out:json\]\[timeout:\d+\]\[bbox:([-\d.,]+)\];", q), None
        name = next((k for k, v in MAPPED.items() if head and q[head.end():] == v), None)
        if not name:
            raise RuntimeError("not a query this extract can answer")
        box, keep = tuple(float(v) for v in head[1].split(",")), ways_and_water()[name]
        pt = lambda p: {"lat": round(p[0], 7), "lon": round(p[1], 7)}      # noqa: E731
        out = []
        for i, w in self.ways.items():
            if w["b"] and _touches(w["b"], box) and keep("way", w["tags"]) and any(shown(w["p"], box)):
                e = {"type": "way", "id": i, "bounds": dict(zip(("minlat", "minlon", "maxlat", "maxlon"), (round(v, 7) for v in w["b"])))}
                out.append(e if name == "buildings" else {**e, "tags": w["tags"], "geometry": [pt(p) for p in w["p"]]})
        return out + self._outlines([i for i, r in self.rels.items() if keep("relation", r["tags"]) and self._reaches(i, box)])

    def _query(self, q: str) -> list[dict]:
        boxes = [tuple(float(v) for v in b.split(",")) for b in re.findall(r"\((-?[\d.]+(?:,-?[\d.]+){3})\)", q)]
        body = re.sub(r"\(-?[\d.]+(?:,-?[\d.]+){3}\)", "({{bbox}})", q)
        if body.strip() == (data_dir() / "overpass" / RELATIONS).read_text().strip():
            return self._outlines([i for i, r in self.rels.items() if "building" in r["tags"] and self._reaches(i, boxes[0])])
        name = next((n for n in QUERIES if (data_dir() / "overpass" / n).read_text().strip() == body.strip()), None)
        if not name or len(set(boxes[:-1])) != 1:
            raise RuntimeError("not a query this extract can answer")
        rs, box, geom = self.rules[name], boxes[0], boxes[-1]
        r7, out = lambda v: round(v, 7), []      # noqa: E731
        bounds = lambda b: dict(zip(("minlat", "minlon", "maxlat", "maxlon"), map(r7, b)))      # noqa: E731
        for i, n in self.nodes.items():
            if _in(n["p"], box) and wanted("node", n["tags"], rs):
                out.append({"type": "node", "id": i, "lat": r7(n["p"][0]), "lon": r7(n["p"][1]), "tags": n["tags"]})
        for i, w in self.ways.items():
            if w["b"] and _touches(w["b"], box) and wanted("way", w["tags"], rs) and any(shown(w["p"], box)):
                on = shown(w["p"], geom)
                out.append({"type": "way", "id": i, "bounds": bounds(_bounds([p for p, k in zip(w["p"], on) if k] or w["p"])), "tags": w["tags"],
                            "geometry": [{"lat": r7(p[0]), "lon": r7(p[1])} if k else None for p, k in zip(w["p"], on)]})
        for i, r in self.rels.items():
            if wanted("relation", r["tags"], rs) and self._reaches(i, box):
                out.append({"type": "relation", "id": i, "bounds": bounds(r["b"]), "tags": r["tags"]})
        return out


class Together:
    """Two or more extracts that meet at a border, answered as one. A way in both is taken
    where it has more of its points; a relation gets the members either file holds."""
    def __init__(self, parts: list):
        self.parts, self.base = parts, min(x.base for x in parts)

    def ask(self, q: str) -> dict:
        by: dict = {}
        points = lambda e: sum(p is not None for p in e.get("geometry") or [])      # noqa: E731
        for x in self.parts:
            for e in x.ask(q)["elements"]:
                k, had = (e["type"], e["id"]), by.get((e["type"], e["id"]))
                if had is None or (e["type"] == "way" and points(e) > points(had)):
                    by[k] = e
                elif e["type"] == "relation" and "members" in e:
                    got = {(m["type"], m["ref"], m["role"]): m for m in had["members"]}
                    for m in e["members"]:
                        i = (m["type"], m["ref"], m["role"])
                        if i not in got or len(m["geometry"]) > len(got[i]["geometry"]):
                            got[i] = m
                    by[k] = {**had, "members": list(got.values())}
                elif e["type"] == "relation" and "bounds" in e:
                    a, b = had["bounds"], e["bounds"]
                    by[k] = {**had, "bounds": {n: (min if n.startswith("min") else max)(a[n], b[n]) for n in a}}
        return {"osm3s": {"timestamp_osm_base": self.base}, "via": ", ".join(x.path.name for x in self.parts), "elements": [by[k] for k in sorted(by)]}


def outline_of(poly: Path):
    """The extract's own boundary, from Geofabrik's .poly file."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    add, cut = [], []
    for ring in re.split(r"\nEND", Path(poly).read_text().split("\n", 1)[1]):
        lines = ring.strip().splitlines()
        if len(lines) > 3:
            (cut if lines[0].startswith("!") else add).append(Polygon([tuple(map(float, ln.split())) for ln in lines[1:]]))
    return unary_union(add).difference(unary_union(cut)) if cut else unary_union(add)


def widest(bb: dict) -> tuple:
    """(south, west, north, east) of everything asked for round a site."""
    from . import context, detail
    _, W, H = context.projection(bb)
    b = context.padded_bbox(bb, context.grid_spec(W, H, detail.DETAIL_PAD_MAX_M + detail.APRON_BEYOND_M))
    return b.min_lat, b.min_lon, b.max_lat, b.max_lon


def fill(pbf: Path, poly: Path, site_ids: list[str], cache_dir=DEFAULT_CACHE, log=print) -> list[str]:
    """Fill the ring and context caches for the sites. Returns those that reach past the extract."""
    from shapely.geometry import box

    from . import context, detail_osm, indigenous, osm_relations
    from .release_gate import assert_public_ok
    area, sites, past = outline_of(poly), {}, []
    for i in site_ids:
        s = json.loads((data_dir() / "sites" / f"{i}.geojson").read_text())
        p = s["properties"]
        if p.get("region") == "US-NY":
            if indigenous.is_tier_a(p):
                raise RuntimeError(f"{i}: nothing is fetched for a Tier A site")
            assert_public_ok(p)
        s_, w, n, e = widest(p["model_bbox"])
        if area.contains(box(w, s_, e, n)):
            sites[i] = p["model_bbox"]
        else:
            past.append(i)
    log(f"past the edge of the extract: {', '.join(past) or 'none'}")
    if not sites:
        return past
    x = Extract(pbf, [widest(bb) for bb in sites.values()])
    log(f"{x.path.name}, map data of {x.base}: {len(x.nodes)} nodes, {len(x.ways)} ways, {len(x.rels)} relations near {len(sites)} sites")
    ask0, small0 = context.overpass_query, detail_osm.overpass_query
    context.overpass_query = detail_osm.overpass_query = lambda q, **k: x.ask(q)
    try:
        for i, bb in sites.items():
            got = detail_osm.fetch(bb, cache_dir, x.ask)
            s_, w, n, e = got["box"]
            osm_relations.fill_water_relations(got["elements"], {"min_lat": s_, "max_lat": n, "min_lon": w, "max_lon": e}, lambda q: detail_osm.cached_query(q, cache_dir))
            b = widest(bb)
            ctx = context.fetch_osm(context.BBox(b[0], b[2], b[1], b[3]), cache_dir)
            log(f"{i} {len(got['elements'])} ring {len(ctx['elements'])} context")
    finally:
        context.overpass_query, detail_osm.overpass_query = ask0, small0
    return past


if __name__ == "__main__":
    fill(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:], log=lambda m: print(m, flush=True))
