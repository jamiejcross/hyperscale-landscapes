"""Write docs/detail-ring.md: what each site's detail ring holds, from the
baked bundles, and the bundle sizes at an earlier commit for comparison.

    PYTHONPATH=pipeline python tools/detail_ring_table.py --before <commit>
"""
from __future__ import annotations

import gzip
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
OUT = ROOT / "docs/detail-ring.md"
STEPS = {"small_buildings_and_paths": "small buildings and paths", "lidar_8m": "8 m LiDAR", "simplify_2m": "simpler outlines", "round_1m": "points to 1 m"}


def old(rev: str, name: str) -> bytes | None:
    r = subprocess.run(["git", "show", f"{rev}:data/sites/{name}"], cwd=ROOT, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def main():
    from hyperscale_landscapes.detail import gz_size
    rev = sys.argv[sys.argv.index("--before") + 1]
    mb = lambda n: f"{n / 1e6:.2f}"  # noqa: E731
    out = ["# Detail ring: what each site has", "",
           f"Written by `tools/detail_ring_table.py` from the baked bundles; do not edit by hand. Sizes are gzipped megabytes; \"before\" is commit `{rev}`.", "",
           "| Site | Ring asked, got (m) | Thinned | Bundle before, after | Ring | Terrain round it before, after | Grids | No LiDAR | OSM fetched, dropped, kept | Offset to model, to ring (m) | Notes |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in json.loads((ROOT / "data/sites/index.json").read_text())["sites"]:
        if not s.get("bundle"):
            continue
        raw, was = (ROOT / "data/sites" / s["bundle"]).read_bytes(), old(rev, s["bundle"])
        b = json.loads(gzip.decompress(raw))
        d, c = b.get("detail"), b["context"]
        if not d:
            out.append(f"| {s['id']} | none | | {mb(len(was))}, {mb(len(raw))} | | | | | | | no LiDAR grid, so no ring |" if not b["elevation"].get("lidar") else f"| {s['id']} | not baked yet | | | | | | | | | |")
            continue
        o, e, grids, notes = d["osm"], c["elevation"], [d[k] for k in ("elevation", "elevation_far") if k in d], []
        gap, a, r = grids[0]["gap_fraction"], e["offset_m"], e["offset_ring_m"]
        if d["pad_m"] < 2000:
            notes.append("narrower than 2,000 m")
        if gap > 0.05:
            notes.append("over 5% without LiDAR")
        if max(abs(a), abs(r)) > 3:
            notes.append("offset over 3 m")
        if o["dropped_cultural"]:
            notes.append(f"{o['dropped_cultural']} left out by the cultural-feature rule")
        out.append(f"| {s['id']} | {d['pad_requested_m']:.0f}, {d['pad_m']:.0f} | {'; '.join(STEPS[t] for t in d['thinning']) or 'no'} | {mb(len(was))}, {mb(len(raw))} | {mb(d['bytes_gzipped'])} | "
                   f"{mb(gz_size(json.loads(gzip.decompress(was))['context']))}, {mb(gz_size(c))} | {'; '.join(f'''{g['w']} × {g['h']} at {g['res_m']:.0f} m''' for g in grids)} | "
                   f"{gap:.1%}{' (' + grids[0]['gap_fill_source'] + ')' if gap and grids[0]['gap_fill_source'] else ''} | {o['fetched_features']:,}, {o['dropped_inside']:,}, {o['kept']:,} | {a:+.2f}, {r:+.2f} | {'; '.join(notes)} |")
    OUT.write_text("\n".join(out) + "\n")
    print(OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
