# Layer C (who lives there, community councils): Stage 0 sources report

Checked with live requests on 21 December 2026. "Envelope" means the site's `model_bbox` plus 1,600 m on each side.

## Answers to the open questions

| Question | Answer |
|---|---|
| Is the new SIMD out? | **No.** The Scottish Government's statistics blog of 26 November 2026 moves it to **28 January 2027**. The latest published edition is SIMD 2020v2, on 2011 data zones. |
| Latest NRS small-area population year | **Mid-2024**, on 2022 data zones, published 1 September 2026. |
| Does the community council download need a login? | **Yes.** A free Spatial Hub account is required. The WFS returns 403 without a key. |
| Does it have a status field? | **Yes**, `active`, but its values are not standardised. |
| ACS block-group population without a key | The Census API now refuses requests without a key. The ACS summary file on `www2.census.gov` works without one. |
| NYS DAC 2023 | The dataset works, but it is Version 1.0. **Version 2.0 was adopted on 11 February 2025** and no open GIS file of it was found. |
| DEC PEJA | The service works, but DEC's conditions say "Secondary distribution of the data is not allowed". |

## Scotland

### Community council boundaries (Improvement Service, Spatial Hub)

- Page: `https://data.spatialhub.scot/dataset/community_council_boundaries-is`. Service: `https://geo.spatialhub.scot/geoserver/sh_commcnc/wfs`, typename `sh_commcnc:pub_commcnc`. Formats: CSV, WFS, WMTS, OGC API, Shapefile, GeoJSON, GeoPackage.
- Resource date 1 August 2026; updated annually.
- Licence: OGL v3.0, in both the Spatial Hub record and the ISO metadata. The page says "Data Provided by Improvement Service". No fuller attribution sentence was found.
- Access: the terms say you must "have registered and logged in to a free Spatial Hub account". The account is personal and not transferable. No account was created, so **counts per site, CRS and file size are not verified**.
- Fields, from the publisher's data dictionary: `cc_name`, `active`, `url`, `local_authority`, `population`, `sh_date_uploaded`, `sh_src`, `sh_src_id`, `la_s_code`.
- `active` may hold "Yes, No, Active, Not Active, Disbanded, 1 or 0". The provider must map these, and show blanks as "status not stated".
- The dictionary lists no fields for personal names, emails or phone numbers. `url` could lead to a page that has them, so links need the brief's check.
- The publisher warns of gaps between polygons, so a point-in-polygon test can miss.

Copies of this dataset exist on ArcGIS Online under unrelated accounts. They were not used: they are undated and not from the publisher.

**Council-published layers, no login:**

| Council | Result |
|---|---|
| North Ayrshire (hunterston) | Works: `https://www.maps.north-ayrshire.gov.uk/arcgis/rest/services/AGOL/Open_Data_Portal/MapServer/9`. OGL v3.0, "Contains OS data © Crown copyright and database right 2017". Fields OBJECTID, CC_NAME, ACTIVE, WEBLINK, ID. EPSG:27700. **3 at hunterston: Fairlie, West Kilbride and Dalry, all "Active".** 1.4 MB unsimplified. |
| Argyll and Bute (killean-cowal) | Listed as OGL v3.0, but the server returned 404. |
| North Lanarkshire (ravenscraig) | No council-hosted service found. |
| East Lothian (cockenzie) | No council-hosted service found. |

### SIMD 2020v2

- Endpoint: `https://maps.gov.scot/server/rest/services/ScotGov/PeopleSociety/MapServer/7`, EPSG:27700, JSON and GeoJSON, 1,000 a page. No login.
- Key fields: `datazone`, `dzname`, `laname`, `sape2017`, `rankv2`, `decilev2`, `quintilev2`. Domain ranks: `incrankv2`, `emprank`, `hlthrank`, `edurank`, `gaccrank`, `crimerank`, `houserank`. The indicator fields are also present (e.g. `incrate`, `hlthsmr`, `crimecount`).
- Rank 1 is the most deprived of 6,976 zones. Use the `v2` fields: the income and overall ranks were revised.
- Published 28 January 2020, revised 4 October 2021 (ISO metadata).
- Licence, from the ISO metadata: OGL. "Copyright Scottish Government, contains Ordnance Survey data © Crown copyright and database right (insert year)."
- `maps.data.gov.scot`, the newer host, has a TLS certificate that expired on 10 December 2026. Do not use it, and do not switch off certificate checks.

The blog gives the reason for the delay: the population estimates needed for SIMD were not available until September 2026. It also says outputs may be released in stages, with the base data first.

### Population and data zones

| Source | Endpoint | Notes |
|---|---|---|
| Mid-2024 estimates, 2022 data zones | `https://www.nrscotland.gov.uk/media/efyoyacy/sape-2024-22dz-data.xlsx` (9.4 MB) | Sheet `2024`. Columns: data zone code and name, council code and name, sex, total population, then single years of age. Use the `Persons` rows. |
| Mid-2011 to mid-2024 series | zip on the companion NRS page | 100 MB. Not needed. |
| 2022 data zone boundaries | `https://maps.gov.scot/server/rest/services/ScotGov/StatisticalUnits/MapServer/10` | Fields `dzcode`, `dzname`, `totpop2022`, `hhres2022`, `hhcnt2022`, `stdareaha`, `stdareakm2`. |
| 2011 data zone boundaries | same service, layer 2 | Already included in the SIMD layer. |
| 2022 output area boundaries (NRS) | `https://www.nrscotland.gov.uk/media/uwdpx4hn/output-area-2022-mhw.zip` | 36.7 MB, clipped to the coast. National file, no query service found. |
| 2022 output area centroids, population weighted (NRS) | `https://www.nrscotland.gov.uk/media/gm4dvdsv/output-area-2022-pwc.zip` | 1.5 MB. |
| Census 2022 counts by output area | `scotlandscensus.gov.uk` | Returned 403 to these requests. File and fields **not verified**. |

- NRS pages state: "All content is available under the Open Government Licence v3.0, except for graphic assets and where otherwise stated © Crown Copyright". For output area centroids the ISO metadata asks for "Copyright National Records of Scotland, contains Ordnance Survey data © Crown copyright and database right (insert year)."
- The ISO record for the 2022 data zone boundaries was not found. The ArcGIS Online item for the same dataset says OGL.
- NRS files have generated paths (`/media/efyoyacy/…`), which may change when a file is replaced. Find the link from the publication page: `https://www.nrscotland.gov.uk/publications/small-area-population-estimates-mid-2024-2022-data-zones/`.

**SIMD 2020v2 and current population use different data zones** (2011 and 2022). They cannot be joined by code and must be separate layers until the new SIMD arrives.

### Counts in the envelope

| Layer | ravenscraig | cockenzie | killean-cowal | hunterston |
|---|---|---|---|---|
| SIMD 2020v2 (2011 zones) | 97 (517 KB) | 30 (161 KB) | 5 (284 KB) | 2 (61 KB) |
| 2022 data zones | 107 (455 KB) | 32 (164 KB) | 5 (476 KB) | 3 (94 KB) |
| Community councils | not verified | not verified | not verified | 3 |

With so few zones, area weighting is weak at killean-cowal and hunterston: each zone is large and mostly empty. Weighting by output area centroids would be better.

## New York

### Disadvantaged Communities (DAC)

- Endpoint: `https://data.ny.gov/resource/2e6c-s6fp.json` (Socrata, no key; the geometry column is `the_geom`, multipolygon). Rows last updated 2023-10-11.
- Fields used: `geoid`, `dac_designation` ("Designated as DAC" or "Not Designated as DAC"), `county`, `city_town`, `population_count`, `household_count`, `percentile_rank_combined`, `burden_score_percentile`, `vulnerability_score_percentile`. Around 50 indicator columns follow, plus `tribal_designation`.
- Boundaries are 2019 census tracts.
- Terms: the OPEN-NY Terms of Use allow reuse "as you wish" if lawful, and require no attribution. Suggested credit: "NYSERDA / Climate Justice Working Group, via data.ny.gov".
- **Version problem.** climate.ny.gov says the Working Group adopted Version 2.0 on 11 February 2025, using 2020 census tracts. DEC's November 2026 rule-making summary says it changes 593 of 5,411 tracts: 298 newly designated and 295 no longer designated. It adds that the Working Group voted on 10 February 2026 to make no further changes. The site's download link still leads to the 2023 dataset. The page also offers a "List of Disadvantaged Communities" PDF; whether that is Version 2.0 was not checked.
- A challenge to the criteria (*Town of Palm Tree v. Climate Justice Working Group*) was dismissed on 14 August 2025. Any appeal was not checked.

### DEC Potential Environmental Justice Areas (PEJA)

- Endpoint: `https://services6.arcgis.com/DZHaqZm9cxOD4CWM/arcgis/rest/services/Potential_Environmental_Justice_Area__PEJA__Communities/FeatureServer/0`, EPSG:26918, 2,000 a page, data edited 2026-04-08.
- Fields: OBJECTID, GEOID_DATA, BPOVRATE, MINPOPCOUNT, MINPOPRATE, LANDTYPE, PEJA.
- Based on the 2014–2018 ACS, by block group.
- DEC conditions (the service's ArcGIS item): credit DEC in derived products; "Secondary distribution of the data is not allowed"; the documentation is part of the data. Baking the polygons into a downloadable bundle looks like secondary distribution.

### Population: ACS 5-year, block groups

- `api.census.gov` returns a "Missing Key" page for ACS queries, for 2023 and 2024 alike.
- Keyless route: `https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b01003.dat`. 18.3 MB, one national file, pipe-delimited, dated 29 January 2026. Columns `GEO_ID|B01003_E001|B01003_M001` (estimate and margin of error).
- Boundaries: `https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_ACS2024/MapServer/10` (block groups; tracts are layer 8). Join on `"1500000US" + GEOID`. All 24 block groups at the two test sites matched.
- 2020–2024 is the latest release available. The 2021–2025 folder exists but returned 401.
- US Government work. Credit: "U.S. Census Bureau, 2020–2024 American Community Survey 5-Year Estimates, table B01003".
- Margins of error are wide: one Lansing block group is 718 ± 165. Show them.

### Municipal boundaries

| Source | Endpoint | Terms |
|---|---|---|
| **Census TIGERweb** (recommended) | `https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Places_CouSub_ConCity_SubMCD/MapServer`: layer 1 county subdivisions (towns and cities), layer 4 incorporated places (cities and villages). Fields include NAME, BASENAME, GEOID, LSADC, FUNCSTAT, COUNTY | US Government work; "Source: U.S. Census Bureau" |
| NYS Civil Boundaries (ITS, March 2026) | `https://services6.arcgis.com/EbVsqZ18sv1kVJ3k/arcgis/rest/services/NYS_Civil_Boundaries/FeatureServer`: 6 cities and towns, 7 villages. Fields include NAME, MUNI_TYPE, COUNTY, SWIS, POP2020 | Disclaimer only; no reuse licence stated |

- `gisservices.its.ny.gov` closed every connection. The ArcGIS Online copy above is the state's own.
- Neither source has a website field, so municipal links must be added by hand.
- Layer 8 of the state service is Indian Territories. Leave it to the tiered rule's own boundary source.
- Layer 5 of the Census service holds census-designated places. They are statistical areas, not municipalities, so leave them out.

### CDC/ATSDR Social Vulnerability Index 2022

`https://onemap.cdc.gov/onemapservices/rest/services/SVI/CDC_ATSDR_Social_Vulnerability_Index_2022_USA/MapServer/2` works, by tract. ATSDR gives a suggested citation but no terms of use were found. It overlaps with DAC, so it is not recommended.

### Counts in the envelope

| Layer | cayuga-lansing | tonawanda-coke |
|---|---|---|
| DAC 2023 tracts | 3, none designated (88 KB) | 9, of which 4 designated (32 KB) |
| PEJA block groups | 0 | 9 (26 KB) |
| ACS 2024 block groups | 3 (34 KB) | 21 (68 KB) |
| Population of those whole block groups | 2,798 | 27,691 |
| Census tracts, 2024 | 3 | 10 |
| Towns and cities (TIGERweb layer 1) | 3 | 4 |
| Incorporated places (TIGERweb layer 4) | 0 | 3 |
| SVI 2022 tracts | 3 | 10 |

The population row counts whole block groups that touch the envelope. It is not the population near the site.

Neither envelope intersects a reservation or trust land in TIGERweb's current AIANNHA layers (2, 3 and 4), or the state's Indian Territories layer.

## Recommended for the build

**Scotland**

1. SIMD: `arcgis.Client.query` on `ScotGov/PeopleSociety/MapServer/7`, SR 27700, `outFields=datazone,dzname,laname,rankv2,decilev2,incrankv2,emprank,hlthrank,edurank,gaccrank,crimerank,houserank`. Write "SIMD 2020v2, 2011 data zones" to the manifest. Keep the edition in configuration, so the January release is a small change.
2. Population: `StatisticalUnits/MapServer/10` (`outFields=dzcode,dzname,totpop2022`), joined on `dzcode` to the `Persons` rows of the mid-2024 workbook, using `providers/xlsx.py`.
3. Radius populations: share each data zone's mid-2024 total among its output area centroids, then sum the centroids within 1, 2 and 5 km. This needs output area counts (see below). Until then, area-weight and label MODELLED.
4. Community councils: read one GeoPackage that JC downloads, from a path in an environment variable. Keep `cc_name`, `active`, `local_authority`, `sh_date_uploaded` and geometry. Drop every other field at load.

**New York**

1. DAC:
```
https://data.ny.gov/resource/2e6c-s6fp.json
  ?$select=geoid,dac_designation,county,city_town,population_count,percentile_rank_combined,the_geom
  &$where=intersects(the_geom,'POLYGON((<w> <s>,<e> <s>,<e> <n>,<w> <n>,<w> <s>))')&$limit=5000
```
2. Population: TIGERweb `tigerWMS_ACS2024/MapServer/10`, joined to the B01003 `.dat` file. Cache the file once; it is national.
3. Municipalities: TIGERweb layers 1 and 4. A village lies inside a town, so draw both.

**Radius queries** need the site boundary box plus 5 km, not the apron envelope.

## Blocked or for JC to decide

1. **Spatial Hub account.** (Done 23 Dec 2026: JC registered, accepted the terms and downloaded the GeoJSON file. It is baked at all 27 Scottish sites.) Only JC can register and accept the terms. A manual GeoPackage download once a year is enough. This blocks community councils for ravenscraig, cockenzie and killean-cowal.
2. **SIMD timing.** Build now on 2020v2 and swap after 28 January 2027, or hold the SIMD part until then? Building now is recommended.
3. **DAC version.** Options: use the 2023 data, labelled "Version 1.0, superseded February 2025"; or ask NYSERDA for the Version 2.0 file. A superseded designation should not be shown as current.
4. **PEJA.** DEC's redistribution condition conflicts with a public bundle. JC's 11 December decision on DECinfo Locator layers may or may not extend to it. Recommended: leave PEJA out unless DEC agrees, since DAC covers the same purpose.
5. **Census output area counts.** The Scotland's Census site refused these requests. JC could download the table by browser.
6. **NYS Civil Boundaries** state no licence. Using Census boundaries avoids the question.
