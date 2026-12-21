# Stage 0 sources report, layer E: connectivity

Checked 21 December 2026 with small live requests, no account and no key. "Not verified" means I could not confirm it.

## Main findings

1. **OpenStreetMap works** for data centres and exchanges. Coverage is good at the four Scottish sites and patchy in New York. Fibre routes are almost absent.
2. **Ofcom Connected Nations 2026 works**, under the Open Government Licence. Ofcom **does not publish full-fibre figures for small areas**, only gigabit-capable, so the drape in the brief needs to change.
3. **FCC data is blocked for scripts from here** (HTTP 403). Whether a download needs a login is not verified.
4. **TeleGeography** images are CC BY-SA 4.0, not non-commercial. The underlying data is sold under an annual licence, so leave it out.
5. **PeeringDB** was not queried. A permission request is drafted.

## Where the brief and the sources differ

| Brief | Found |
|---|---|
| Full-fibre % choropleth by output area or postcode | Output area and postcode files give **gigabit-capable** only, "due to commercial confidentiality". Full fibre is published for local authorities and constituencies |
| TeleGeography is probably non-commercial share-alike | Maps and screenshots are CC BY-SA 4.0. The geocoded data is available "via an annual license" |
| FCC summary data by hexagon or census block | FCC's summary files stop at county, census place and similar areas. Block and hexagon codes are only in the per-location files, which carry Fabric location ids |
| `telecom=data_center` and similar | Correct. A small number of features carry only `building=data_center` or have no name |

## OpenStreetMap (Overpass)

- **Licence:** ODbL 1.0, stated in each Overpass response. **Attribution:** "© OpenStreetMap contributors". Already in DATA_LICENCES.md.
- **CRS:** EPSG:4326. **Format:** JSON. **Key:** none.
- **Fields used:** `telecom`, `building`, `name`, `operator`, and `center` for ways.

**Server behaviour on the day.** Results came from `maps.mail.ru/osm/tools/overpass`.

| Server | Result |
|---|---|
| `overpass-api.de` (first in the repo's list) | 406 for a browser-style User-Agent, then connections refused |
| `overpass.private.coffee` (in the repo's list) | Worked once, then returned an error page **with HTTP 200** |
| `overpass.kumi.systems` (in the repo's list) | Error page with HTTP 200 |
| `maps.mail.ru/osm/tools/overpass` | Worked after some 504 retries; data current to the same evening |

A provider must check that the reply is JSON, not only that the status is 200.

**Facilities within 25 km**

| Site | Data-centre features | Exchanges | Mapped telecom lines | Response (includes substations) |
|---|---|---|---|---|
| ravenscraig | 5 (nearest DataVita DV1, 5.0 km) | 78 (nearest Motherwell, 1.1 km) | 6 | 64 kB |
| cockenzie | 8 (nearest RBS Data Centre, 5.0 km) | 52 (nearest Cockenzie, 0.9 km) | 0 | 47 kB |
| killean-cowal | None within 25 km | 26 (nearest Toward, 3.3 km) | 0 | 17 kB |
| hunterston | None within 25 km | 27 (nearest West Kilbride, 3.2 km) | 0 | 20 kB |
| cayuga-lansing | None mapped | **None mapped** | 0 | 2 kB |
| tonawanda-coke | 15 | 8 (the nearest three are Bell Canada, in Ontario) | 5 | 49 kB |

- **Features are not facilities.** At Tonawanda, 11 of the 15 are separate buildings labelled "Blockfusion Niagra Falls", all about 12.8 km away. At Cockenzie, Pulsant's South Gyle site appears more than once. Group by name and operator within about 300 m (ASSUMED).
- **No exchanges near Cayuga means none mapped**, not none present. The caption must say so.
- At Tonawanda the 25 km circle reaches Canada. Mark the country, or clip at the border.

## Ofcom Connected Nations 2026

- **Page:** `https://www.ofcom.org.uk/phones-and-broadband/coverage-and-speeds/connected-nations-2026/data-downloads-2026`
- **File:** `https://www.ofcom.org.uk/siteassets/resources/documents/research-and-data/multi-sector/infrastructure-research/connected-nations-2026/202607-fixed-broadband-coverage.zip` (the page adds `?v=429140`)
- **Size and date:** 31.7 MB zip, Last-Modified 1 December 2026; snapshot July 2026. No sign-in.
- **Licence:** Ofcom's "About this data" PDF says the data is provided "on an open basis via the Open Government Licence". The version is not stated in that sentence. **Attribution:** no wording found. Suggested: "Contains Ofcom data (Connected Nations 2026), Open Government Licence".

| File in the zip | Geography | Unzipped | Full fibre? |
|---|---|---|---|
| `202607_fixed_oa_coverage_r1.csv` | Census output area, all premises | 27.1 MB (3.9 MB zipped) | No, gigabit only |
| `202607_fixed_oa_res_coverage_r1.csv` | Output area, residential | 26.9 MB | No, gigabit only |
| `202607_fixed_postcode_coverage_r1.zip` | Postcode | 25.6 MB as a nested zip | No, gigabit only |
| `202607_fixed_laua_coverage_r1.csv` | Local authority | 71 kB | Yes |
| `202607_fixed_pcon_coverage_r1.csv` | Constituency | 126 kB | Yes |
| `202607_full_fibre_take-up_laua_r1.csv` | Local authority, take-up | 11 kB | Take-up of full fibre |

- **Main output-area fields:** `output_area`, `All Premises`, `All Matched Premises`, `SFBB availability (% premises)`, `UFBB availability (% premises)`, `Gigabit availability (% premises)`, `Number of premises with Gigabit availability`, `% of premises unable to receive decent broadband from fixed or FWA`.
- **Boundaries:** none in the file. It holds 46,266 Scottish areas, coded S00135307 to S00181669. That range looks like the **Census 2022** output areas, not 2011; confirm against the NRS boundary file, which layer C also needs.
- **Partial read works.** The server accepts byte ranges. Reading only the output-area file took about 4.2 MB.
- **Privacy:** aggregate only. Some areas are small, so show percentages, and use output areas rather than postcodes.

## FCC Broadband Data Collection (New York)

- **Pages tried:** `broadbandmap.fcc.gov/data-download`, its filing API, and `www.fcc.gov/BroadbandData`. All returned 403 "Access Denied" to scripted requests. I did not try to get round this.
- **Login:** not verified for the download page. FCC help text found by web search links use of the public data API to an FCC user account.
- **What exists,** from the FCC's June 2024 file specification (copy hosted by WPRDC):

| File | Geography | Fields | Suitable? |
|---|---|---|---|
| `bdc_us_fixed_broadband_summary_by_geography_<date>_<revision>.zip` | Nation, state, county, congressional district, tribal area, CBSA; a companion file covers census places | `geography_type`, `geography_id`, `geography_desc`, `total_units`, `biz_res`, `technology`, `speed_100_20`, `speed_1000_10` and others | Yes, but coarse |
| `bdc_<state>_<technology>_fixed_broadband_<date>_<revision>.zip` | One row per location | `location_id`, `block_geoid`, `h3_res8_id` and others | **Avoid:** keyed to the CostQuest Fabric |

- **Licence:** a US federal work would be public domain (17 U.S.C. § 105), but the publisher's own terms were not read. **Size and latest date:** not verified.
- **Esri's copy** in the Living Atlas is under the Esri Master License Agreement. Do not use it as a substitute.

## TeleGeography submarine cables

- **Read at:** `https://www2.telegeography.com/submarine-cable-faqs-frequently-asked-questions`
- Any reference to a map, URL or screen capture is under CC BY-SA 4.0. The "raw, geocoded data" is sold under an annual licence, delivered as a JSON API. TeleGeography no longer maintains its GitHub repository.
- **Conclusion:** do not fetch the map's data files. A credited screenshot could go in a paper, but not in the model.

## PeeringDB

- **Read at:** `https://www.peeringdb.com/aup` (policy page only; no data requested).
- Except for approved "Internet operational purposes", no part of the data may be reproduced, stored in a retrieval system or transmitted without prior permission. The policy names "demographic mapping" as outside the permitted purposes, though "Internet research and analysis" is within them.
- **Conclusion:** not integrated. Draft request: [peeringdb-permission-request.md](peeringdb-permission-request.md).

## Recommended for the build

1. **OSM facilities**, one query per site, cached:

   ```
   [out:json][timeout:90];
   (
     nwr["telecom"~"^(data_center|exchange)$"](around:25000,<lat>,<lon>);
     nwr["building"="data_center"](around:25000,<lat>,<lon>);
     nwr["man_made"="telecom_exchange"](around:25000,<lat>,<lon>);
     way["telecom"="line"](around:25000,<lat>,<lon>);
     way["communication"="line"](around:25000,<lat>,<lon>);
   );
   out tags center;
   ```

   Use `out tags geom;` for lines that cross the slab. Send one request at a time. Layer A's substation query can share the call.
2. **Ofcom:** fetch the zip once for all sites and read `202607_fixed_oa_coverage_r1.csv`. Keep rows whose code starts with `S`, then join to the Census 2022 output areas crossing the slab and apron. Bake `output_area`, `All Premises` and `Gigabit availability (% premises)`.
3. **Drape title:** "Gigabit-capable broadband, % of premises, July 2026". Give the local authority full-fibre figure in the caption.
4. **New York:** build OSM only for now. Add FCC county and place percentages as text, not a drape, if JC downloads the file.
5. **Labels:** OSM = DATA. Ofcom and FCC = REPORTED. Grouping of OSM buildings = ASSUMED.

**DATA_LICENCES.md rows to add at build:** Ofcom (OGL, version to verify); FCC (to verify). "Not integrated": PeeringDB, TeleGeography, Esri's FCC copy.

## Blocked or for JC to decide

1. **Gigabit instead of full fibre** for the Scottish drape: is that acceptable? Gigabit-capable can include cable networks as well as full fibre.
2. **FCC.** Please open `https://broadbandmap.fcc.gov/data-download` in a browser and say whether the "Fixed Broadband Summary by Geography Type" file downloads without a login. If it needs an account, is a county-level figure worth it?
3. **Overpass fallback.** The only server that answered reliably is run by Mail.ru, in Russia. Are you content to add it to the repo's list, or would you rather retry the existing three later? I suggest retrying.
4. **PeeringDB.** Send the draft request, or leave the source out for good?
5. **Submarine cables.** Leave out, or note only landings mapped in OSM? I did not test OSM for these.
