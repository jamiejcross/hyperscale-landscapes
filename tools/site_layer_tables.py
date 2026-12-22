"""Write docs/site-layers.md: for every curated site, what each site layer
found, read from the baked bundles ("none within 5 km" included).

    python tools/site_layer_tables.py          # write the file
    python tools/site_layer_tables.py --check  # exit 1 if it is out of date
"""
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs/site-layers.md"
COMPASS = "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split()


def dist(n, limit_m):
    if n is None:
        return f"none within {limit_m / 1000:g} km"
    return f"{n['name']}: " + ("on the site" if n["m"] == 0 else f"{n['m'] / 1000:.1f} km {COMPASS[round(n['bearing'] / 22.5) % 16]}")


def cell(s):
    return str(s).replace("|", "/")


def main():
    reg = json.loads((ROOT / "data/layers.json").read_text())["site_layers"]
    sites = [s for s in json.loads((ROOT / "data/sites/index.json").read_text())["sites"] if s.get("bundle")]
    bundles = {s["id"]: json.loads(gzip.decompress((ROOT / "data/sites" / s["bundle"]).read_bytes())) for s in sites}
    out = ["# Site layers: what was found at each site", "",
           "Written by `tools/site_layer_tables.py` from the baked bundles; do not edit by hand. Distances run from the application",
           "boundary where the record has one, else from the site's pin, to the nearest part of the place. "
           "In brackets: how many are on the model.", ""]
    for row in reg:
        rows = [(i, b) for i, b in bundles.items() if row["section"] in b and (b.get("region") or "GB-SCT") == row.get("region", b.get("region") or "GB-SCT")]
        if not rows or row["id"] == "historic-usgs":        # its own table, below
            continue
        out += [f"## {row['name']} ({row['label']}), {'New York' if row.get('region') == 'US-NY' else 'Scotland' if row.get('region') else 'all sites'}", ""]
        if row["kind"] == "drape":
            out += ["| Site | Classes on the model (share of its area) |", "|---|---|"]
            for i, b in rows:
                d = (b[row["section"]].get("drapes") or {}).get(row["drape"])
                if d is None or d.get("image"):
                    continue
                out.append(f"| {i} | {', '.join(f'''{c['c']}: {c['share']:.1%}''' for c in d['classes']) or 'none'} |")
        else:
            ts = row["types"]
            out += ["| Site | " + " | ".join(t["short"] for t in ts) + " |", "|---|" + "---|" * len(ts)]
            for i, b in rows:
                s = b[row["section"]]
                lim = s.get("searched_m") or {}
                if not any(t["id"] in s["nearest"] for t in ts):
                    out.append(f"| {i} | " + " | ".join("not included: no open data" for _ in ts) + " |")
                    continue
                out.append(f"| {i} | " + " | ".join(cell(dist(s["nearest"].get(t["id"]), lim.get(t["id"], s["search_m"]))
                                                         + (f" ({n})" if (n := s["counts"][t["id"]]["on_model"]) else "")) for t in ts) + " |")
        out.append("")
    com = [(i, b["community"]) for i, b in bundles.items() if "community" in b]
    if com:
        out += ["## People living near each site (MODELLED, area weighted)", "", "In brackets: the areas wholly inside, and every area touched.", "",
                "| Site | Within 1 km | Within 2 km | Within 5 km | The site's own area |", "|---|---|---|---|---|"]
        for i, c in com:
            z = c["deprivation"]["site"]
            own = "none" if not z else f"{z['name']}: decile {z['decile']}, rank {z['rank']:,} of {c['deprivation']['of']:,}" if "decile" in z else f"{z['name']}: {'designated' if z['designated'] else 'not designated'} (Version 1.0, superseded)"
            out.append(f"| {i} | " + " | ".join(f"{w['people']:,} ({w['low']:,} to {w['high']:,})" for w in c["population"]["within"]) + f" | {own} |")
        out.append("")
    lit = [(i, b["night_lights"]) for i, b in bundles.items() if "night_lights" in b]
    if lit:
        out += ["## Night lights at each site (DATA), nW/cm²/sr", "", "The average of the squares the application boundary touches, or the one square that holds the site's pin.",
                "Values under 0.5 are given as zero in the source, so no change is worked out from one.", "",
                "| Site | Squares | First year | Latest year | Change | Brightest within 5 km |", "|---|---|---|---|---|---|"]
        for i, n in lit:
            v = n["lights"]
            out.append(f"| {i} | {v['cells']} | {v['first']['value']} ({v['first']['year']}) | {v['last']['value']} ({v['last']['year']}) | "
                       + (f"{v['change_pct']:+d}%" if v["change_pct"] is not None else "not given") + (f" | {v['brightest']['value']}, {v['brightest']['m'] / 1000:.1f} km {COMPASS[round(v['brightest']['bearing'] / 22.5) % 16]} |" if v["brightest"]["value"] >= 0.5 else " | none reaches 0.5 |"))
        out.append("")
    out += ["## Connection queue within 15 km (REPORTED)", "", "Projects not yet connected, placed by the name of their connection point, so a minimum. Demand and generation are never added.",
            "Spare capacity (headroom) is not published openly for any of these sites.", "",
            "| Site | Demand: projects, MW | Generation and storage: projects, MW | Largest | For the site itself |", "|---|---|---|---|---|"]
    for i, b in bundles.items():
        if "grid" not in b:
            continue
        g = b["grid"]
        t, big = g["totals"], max((g["totals"][k]["largest"] for k in ("demand", "generation") if g["totals"][k]["largest"]), key=lambda x: x["mw"] or 0, default=None)
        largest = cell(f"{big['name']}, {big['mw']:g} MW") if big else "none"
        own = "; ".join(f"{e['name']}, {e['mw']:g} MW ({e['q']})" for e in g["site_match"]) or "none found"
        out.append(f"| {i} | {'not listed in the registers' if g.get('demand_listed') is False else f"{t['demand']['entries']}, {t['demand']['mw']:,.0f}"} | {t['generation']['entries']}, {t['generation']['mw']:,.0f} | {largest} | {cell(own)} |")
    out += ["", "## Earliest US Geological Survey map, New York", "", "| Site | Sheets (share of the model and its surroundings) |", "|---|---|"]
    for i, b in bundles.items():
        if "historic_maps" in b:
            out.append(f"| {i} | " + "; ".join(f"{s['name']}, {s['edition']} edition, surveyed {s['surveyed']} ({s['share']:.0%})" for s in b["historic_maps"]["drapes"]["usgs"]["image"]["sheets"]) + " |")
    out.append("")
    text = "\n".join(out)
    if "--check" in sys.argv:
        ok = OUT.exists() and OUT.read_text() == text
        print("up to date" if ok else "out of date: run tools/site_layer_tables.py")
        raise SystemExit(not ok)
    OUT.write_text(text)
    print(f"{OUT.relative_to(ROOT)}: {len(bundles)} sites")


if __name__ == "__main__":
    main()
