#!/usr/bin/env python3
"""A3 sheets, method notes and manifests for a site's curated eye-level viewpoints.

    pip install playwright && playwright install chromium
    python tools/eyelevel_sheets.py larbert --out output/eyelevel [--pano] [--channel chrome]

The web app draws the sheets itself, at 300 dpi; this drives it in a headless
browser from a local server, so a sheet made here is the one a visitor saves.
Playwright is not a dependency of the pipeline: it is imported only here.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# without a graphics processor a sheet takes minutes, not seconds
GPU = {"darwin": ["--use-angle=metal"], "win32": ["--use-angle=d3d11"]}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def viewpoints(site: str) -> tuple[list[dict], str]:
    p = json.loads((ROOT / "data/sites" / f"{site}.geojson").read_text())["properties"]
    return p.get("viewpoints") or [], p.get("region") or "GB-SCT"


def link(site: str, region: str, vp: dict, pano: bool = False) -> str:
    """The page address of a viewpoint; the app fills in what is left out."""
    e, n = vp["coords"]
    q = f"site={site}&eye={e},{n}" + ("" if vp.get("direction") is None else f"&dir={vp['direction']}")
    q += "&proj=cyl&hfov=90" if pano else ""
    return ("/new-york/?dev=1&" if region == "US-NY" else "/scotland/?") + q


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site")
    ap.add_argument("--out", default="output/eyelevel")
    ap.add_argument("--pano", action="store_true", help="also a 90° panorama of each viewpoint")
    ap.add_argument("--channel", default=None, help="use an installed browser, e.g. chrome")
    a = ap.parse_args(argv)
    vps, region = viewpoints(a.site)
    if not vps:
        print(f"{a.site}: no curated viewpoints", file=sys.stderr)
        return 1
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is needed: pip install playwright && playwright install chromium", file=sys.stderr)
        return 2
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT / "web")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel=a.channel, args=GPU.get(sys.platform, []))
            page = b.new_page(accept_downloads=True)
            for vp in vps:
                for pano in ([False, True] if a.pano else [False]):
                    page.goto(base + link(a.site, region, vp, pano))
                    page.wait_for_function("window.__eye && window.__eye.on && window.__eye.facts", timeout=45_000)
                    for kind, ext in [("pdf", "pdf")] + ([] if pano else [("a3png", "png"), ("method", "md"), ("manifest", "json")]):
                        with page.expect_download(timeout=120_000) as d:
                            page.evaluate(f"window.__eye.save('{kind}')")
                        stem = f"method_{a.site}_{vp['id']}" if kind == "method" else f"{a.site}_{vp['id']}" + ("_90" if pano else "")
                        d.value.save_as(out / f"{stem}.{ext}")
                        print(out / f"{stem}.{ext}")
            b.close()
    finally:
        srv.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
