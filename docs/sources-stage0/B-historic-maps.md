# Stage 0 sources report: B, historic maps

Checked 21 Dec 2026. "Slab plus apron" is each site's `model_bbox` plus 1,600 m on every side.

## Summary

| Source | Works today? | Main point |
|---|---|---|
| USGS Historical Topographic Map Collection (HTMC) | Yes, no login | All five New York sites are fully covered. Windowed reads work. |
| NLS Historic Maps API, through MapTiler | Needs a key (403 without one) | Of the four series wanted, it has only the OS six-inch second edition. MapTiler's terms prohibit the bake the brief describes. |
| NLS georeferenced layers outside the API | Listed with public tile addresses; no tile requested | Has Roy and the six-inch first edition. NLS intends these layers for desktop or local use, not public websites. |

## Contradictions with the brief

1. **MapTiler's terms prohibit baking.** The brief has the pipeline fetch tiles, store JPEGs and serve them from our site. The MapTiler Cloud terms prohibit bulk download of tiles, export of map content outside the service, and redistribution from a server-side cache or as a static image, unless agreed in writing. A key alone does not solve this.
2. **Three of the four Scottish series are not in the API**: Roy, six-inch first edition, and 25-inch first edition.
3. **Roy is not plain CC BY.** NLS labels it "CC-BY (BL)" and says the British Library's permission "must be sought for any reproduction".
4. **25-inch first edition**: NLS began georeferencing it in March 2026, county by county, starting with Lanarkshire. It is not a finished national layer.
5. **New York maps start in the 1890s, not the 1880s**, at these sites. The earliest editions are dated 1893 to 1902.
6. **The MapTiler catalogue page in the brief is gone.** It redirects (301) to MapTiler's news page. `geo.nls.uk/maps/api/` redirects to `maps.nls.uk/projects/api/`.

## Scotland: NLS

### How this was checked, and why it stops short

I read NLS's API, copyright, georeferencing, commercial re-use and series pages with a script using a generic browser-style User-Agent. I then read `maps.nls.uk/robots.txt`, which disallows the whole site to a list of AI agents that includes `anthropic-ai`, `ClaudeBot` and `Claude-Web`. I made no further NLS page requests after that. I requested no map tiles from NLS or MapTiler. Sheet numbers and survey dates per site were therefore not looked up.

### The four series

| Series | In the API? | Listed elsewhere by NLS? | Zoom range | Licence as NLS states it |
|---|---|---|---|---|
| Roy Military Survey, 1747–55 | No | Yes: separate Highlands (1747–52) and Lowlands (1752–55) layers | 5–14 | "CC-BY (BL)"; British Library permission required |
| OS six-inch, 1st edition, 1843–82 | No | Yes | 1–16 | CC-BY |
| OS 25-inch, 1st edition, 1855–82 | No | In progress, by county, from March 2026 | not found | not verified for the layer |
| OS six-inch, 2nd edition, 1888–1913 | Yes: `uk-osgb10k1888` | Not in the layer list I read | not verified (needs a key) | CC BY 3.0 Unported |

Other layers in the API:

| Layer | Tileset |
|---|---|
| OS 1:1 million to 1:10,560, 1900s | `uk-osgb1888` |
| OS one-inch "Hills", 1885–1903 | `uk-osgb63k1885` |
| OS 1:25,000, 1937–61 | `uk-osgb25k1937` |
| OS one-inch Seventh Series, 1955–61 | `uk-osgb63k1955` |
| OS 1:1 million to 1:63,360, 1920s–40s | `uk-osgb1919` |
| London five-foot, 1893–96 | `uk-oslondon1k1893` |
| Ireland, Bartholomew, 1940 | `uk-baire250k1940` |

### Access and terms

| Item | Finding | Where read |
|---|---|---|
| API endpoint | `https://api.maptiler.com/tiles/{tileset}/{z}/{x}/{y}.jpg?key=…`; metadata at `…/tiles.json?key=…`; EPSG:3857 | NLS API page |
| Key | Required. `tiles.json` without one returned 403 "Missing key" | tested |
| Free tier | Non-commercial, 100,000 tile requests a month or fewer | NLS API page |
| API licence | CC BY 3.0 Unported. The "only condition" is attribution to NLS with a link to its website. Derivative work is allowed | NLS API page |
| Default licence, map images site | CC BY, linked to version 4.0. Some series are listed as exceptions | NLS copyright page |
| Layers outside the API | Re-use is "intended within a desktop or local environment". For a public website NLS points to the API layers | NLS georeferencing page |
| Non-commercial use of those layers | Free, educational bodies included. NLS measures use by tiles requested | NLS commercial re-use page |
| MapTiler caching | Personal cache for one end user only; no server-side cache, static image or export without written agreement | MapTiler Cloud terms |

NLS's licence is more permissive than MapTiler's terms. The obstacle is the delivery route, not the maps' copyright.

**Attribution.** The copyright page asks for "Reproduced with the permission of the National Library of Scotland", with a link to the map images site for online use. The commercial re-use page asks for "Courtesy of the National Library of Scotland".

**Bytes per site.** Not measured, because no tiles were fetched.

### Coverage of the 27 Scottish sites

These are series-level statements, not sheet checks.

| Series | What can be said now |
|---|---|
| Six-inch, 2nd edition | NLS says it covers all of Great Britain, so all 27 sites should be covered |
| Six-inch, 1st edition | NLS calls it the first comprehensive survey of Scotland. Not verified per site |
| Roy | NLS says it covers the entire Scottish mainland. All 27 sites are on the mainland. Which layer (Highlands or Lowlands) covers each is not verified |
| 25-inch, 1st edition | NLS says it covers "all the inhabited regions", but only released counties are georeferenced. Whether Lanarkshire is live yet is not verified |

Sites that I place in the historic county of Lanarkshire, and so first in line for the 25-inch layer: ravenscraig, newhouse, data-vita-fortis, data-vita-lancaster-road, data-vita-south-lanridge, drumshangie, haspielaw, clydebridge, westerhill. This is my reading of the geography, not an NLS list.

## New York: USGS HTMC

### Access

| Item | Finding |
|---|---|
| Search | `GET https://tnmaccess.nationalmap.gov/api/v1/products?datasets=Historical Topographic Maps&bbox=W,S,E,N&max=100&outputFormat=JSON`. Working today |
| Better index | `https://prd-tnm.s3.amazonaws.com/StagedProducts/Maps/Metadata/historicaltopo.zip` (17.5 MB, CSV of 186,059 maps, dated 21 Dec 2026). It has survey and imprint years, which the search results lack |
| Fields used | `scan_id`, `map_name`, `map_scale`, `date_on_map`, `survey_year`, `imprint_year`, `westbc`/`eastbc`/`northbc`/`southbc`, `geotiff_url`, `metadata_url` |
| Format | GeoTIFF, 3-band RGB, JPEG-compressed, 512-pixel tiles, overviews; about 5.3 m per pixel |
| CRS | Polyconic on NAD27, with a different central meridian for each quadrangle and no single EPSG code. Read it from the file |
| Login or key | None |
| Licence | Metadata record read for the 1894 Buffalo sheet: access constraints "None"; use constraints "None", with a caution that the map may no longer show actual conditions. US Government work (17 U.S.C. § 105) |
| Attribution | Metadata: "Acknowledgment of the U.S. Geological Survey is expected for products derived from these data." Suggested: "U.S. Geological Survey, Historical Topographic Map Collection, <quadrangle>, <edition>, surveyed <year>" |

`sizeInBytes` in the search results did not match the GeoTIFF size on the file checked. Use the file's own `Content-Length`.

### Earliest edition covering each site

All are 1:62,500, 15-minute quadrangles. "Share" is the part of the slab plus apron that each sheet adds. In every case the first sheet listed covers the whole slab, and the others fill the apron. Together they cover 100%.

| Site | Quadrangle | Edition | Surveyed | Share | Scan | GeoTIFF size |
|---|---|---|---|---|---|---|
| cayuga-lansing | Genoa | 1902 | 1899 | 100% | 139576 | 8.06 MB |
| tonawanda-coke | Buffalo | 1894 | 1893 | 91% | 139320 | 6.00 MB |
| | Tonawanda | 1897 | 1893 | 9% | 144342 | 4.74 MB |
| lysander | Baldwinsville | 1900 | 1898 | 100% | 139210 | 8.18 MB |
| ilion-remington | Utica | 1898 | 1896 | 75.7% | 144386 | 8.35 MB |
| | Winfield | 1907 | 1905 | 17.1% | 144514 | 8.19 MB |
| | Little Falls | 1900 | 1898 | 5.8% | 139806 | 8.56 MB |
| | Richfield Springs | 1903 | 1900 | 1.3% | 148306 | 8.47 MB |
| kenwood-albany | Albany | 1893 | 1891 | 78.2% | 139136 | 7.36 MB |
| | Troy | 1893 | 1891 | 21.8% | 144351 | 8.25 MB |

Files are at `https://prd-tnm.s3.amazonaws.com/StagedProducts/Maps/HistoricalTopo/GeoTIFF/NY/NY_<Name>_<scan>_<edition>_62500_geo.tif`, with spaces in the name written as `%20`. All ten returned 200.

- **Reprints.** Most editions were scanned several times from later printings. The scans above are the ones with no imprint year recorded. For Albany 1893 there is also scan 8032220, with imprint year 1893.
- **Survey dates.** USGS defines `survey_year` as the latest field survey, and says these fields were read by eye from the scans and may contain errors.
- **Mixed dates at Ilion.** The apron joins sheets surveyed between 1896 and 1905, so seams will show. The slab itself is entirely Utica 1898.

### Windowed read test

I read the tonawanda-coke slab plus apron from the Buffalo sheet: 1,212 × 906 pixels, 8 requests, 0.43 MB transferred, 0.25 MB when saved as a JPEG at quality 85. The Niagara River, Erie Canal and railway were legible. The sheet's printed margin appears north of 43° N, so each sheet must be clipped to its quadrangle bounds before joining. Alignment against modern features was not tested.

Expect roughly 0.4 to 0.5 MB transferred per sheet and about 0.3 MB stored per site. This is an estimate from one test.

## Recommended for the build

**New York: build now from HTMC.**

1. Fetch `historicaltopo.zip` once and cache it. Keep rows where `map_scale` is 62500 or larger in scale and the quadrangle meets the slab plus apron.
2. Sort by `date_on_map`, then blank `imprint_year` first. Add sheets until the area is covered. This gives the table above.
3. Read each `geotiff_url` by window through `/vsicurl/`, as `_fetch_copernicus_windowed` does. Transform the box to the file's own CRS first.
4. Clip to `westbc`/`eastbc`/`northbc`/`southbc`, reproject to the site CRS and join, with the earliest sheet on top.
5. Write the scan id, quadrangle, edition, survey year and share of each sheet to the sidecar.

**Scotland: do not build yet.** The preferred request, if NLS agrees in writing, is the six-inch first edition layer, for the 27 site boxes only, at zoom 16 or lower, with tiles counted and cached. The second edition would follow by whichever route NLS or MapTiler approves.

## Blocked or for JC to decide

1. **Write to NLS (`maps@nls.uk`)?** Ask for permission to bake small crops of the six-inch first and second editions for 27 sites into a public, non-commercial website, and whether they would supply crops or GeoTIFFs directly. This is the most useful single step.
2. **MapTiler.** An account and key do not permit baking. Either get written agreement, or load tiles live in the browser. Live loading would expose a key in `web/` and break the offline viewer, and the brief rules out both.
3. **Roy.** Needs British Library permission. Pursue it, or drop it?
4. **25-inch first edition.** Wait for the county releases, or leave it out? Someone should check in a browser whether Lanarkshire is live.
5. **Sheet numbers and survey dates per Scottish site.** Not established. They need a manual look-up in the NLS Map Finder, or NLS's agreement to automated queries.
6. **Pipeline access to NLS.** Its `robots.txt` names AI agents, not our pipeline. It is still worth raising in the same email.
7. **Ilion apron.** Accept sheets from 1898 to 1907, or draw only the Utica sheet and leave the rest of the apron blank?
