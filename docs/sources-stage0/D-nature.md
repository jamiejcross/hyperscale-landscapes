# Layer D (nature designations): Stage 0 sources report

Checked with live requests on 21 December 2026. "Envelope" means the site's `model_bbox` plus 1,600 m on each side. UK queries use EPSG:27700 and New York queries use EPSG:4326. Sizes are uncompressed responses at full geometry unless stated. No login or key is needed for any source used here.

## Where the brief needs correcting

| Brief | Found |
|---|---|
| NSA is a NatureScot layer | NatureScot's WFS has no National Scenic Areas layer. The Scottish Government publishes it. |
| Peat class in the `IMPORTANCE` field | The field is `importance` (lower case, integer). |
| WFS by bounding box | NatureScot's `bbox` filter compares feature envelopes, not shapes. It returned the Inner Hebrides and the Minches SAC (19 MB) for killean-cowal, which that SAC does not touch. Use `INTERSECTS`. |
| Most NatureScot layers are OGL | True of SSSI, SAC, SPA, Ramsar, NNR and NCO. LNR, AWI and peat differ, as the brief says. Regional Parks and marine protected areas also carry other wording (below). |
| DEC informational wetlands: maps stopped determining status on 1 January 2025 | Correct as far as it goes, but the regulations changed again in April 2026. See "Caption facts". |

## Scotland: NatureScot WFS

- Endpoint: `https://ogc.nature.scot/geoserver/ows` (WFS 2.0.0, GetFeature). Default CRS is EPSG:27700. GeoJSON, GML and CSV are offered. The geometry field is `the_geom` in every layer queried.
- The WFS capabilities say Fees NONE and AccessConstraints NONE. The licences below come from each layer's ISO metadata on spatialdata.gov.scot (`/geonetwork/srv/api/records/<uuid>/formatters/xml`).
- "Revised" is the revision date in that metadata.

| Layer (typename) | Fields used | Revised | Licence as stated |
|---|---|---|---|
| SSSI `protectedareas:sssi` | NAME, PA_CODE, STATUS, TYPE, SITE_HA, FEATURE_HA, UPDATED (also EUROPEAN_C, MPA_NETWOR, GEOGRAPHIC, Shape_Leng, Shape_Area) | 2025-10-16 | "Contains SNH information licensed under the Open Government Licence v3.0." |
| SAC `protectedareas:sac` | NAME, PA_CODE, STATUS, EUROPEAN_CODE, TYPE, SITE_HA, FEATURE_HA, UPDATED, MPA_NETWORK, GEOGRAPHIC_LOCATION | 2023-08-29 | "Available under the Open Government Licence" (links to v3) |
| SPA `protectedareas:spa` | as SAC | 2023-08-29 | OGL; "Contains public sector information licensed under the Open Government Licence v3.0." |
| Ramsar `protectedareas:ramsar` | as SAC, without TYPE and UPDATED | 2024-01-23 | "Contains public sector information licensed under the Open Government Licence v3.0." |
| NNR `protectedareas:nnr` | as SAC, plus PHOTOID and LINK, without UPDATED | 2026-09-17 | as Ramsar |
| LNR `protectedareas:lnr` | NAME, PA_CODE, STATUS, HABITAT, LINK, SITE_HA, FEATURE_HA | 2024-12-17 | "Available under an OS Open Data licence" |
| Nature Conservation Orders `administrative:nco` | NAME_OF_ORDER, DATE_MADE, AREA_HA, HECTARES, PURPOSE_OF_ORDER, CURRENT_SSSI_AFFECTED_BY_ORD_6 | 2025-10-30 | OGL v3.0; attribution as Ramsar |
| Ancient Woodland Inventory `habitatsandspecies:awi` | SITE_NAME, WOOD_ID, HECTARE, ANTIQ_CODE, ANTIQUITY, MAP_ORIGIN (also SQUARE, SITE_ID, COMP_ID, DISTRICT, PARISH, GRID_REF, EAST, NORTH, SN_OTH, ITE_NO) | none given; created 2010-09-18 | "Available under an OS Open Data licence", with a required attribution (below) |
| Carbon and Peatland 2016 `renewables:carbonpeatlandmap2016` | importance, primary_la, secondary_, smu_name, mssg_name, conc_carbo | published 2016-06-29 | "© SNH and JHI Available under a Non-Commercial Government Licence" (links to v2) |

Attribution text:

- AWI, as stated: "Copyright NatureScot Contains Ordnance Survey data © Crown copyright and database right (year)".
- OGL layers: use the statement in each record. The older "SNH" wording for SSSI is the publisher's own. The brief's wording ("Contains NatureScot information licensed under…") was not found in these records.
- LNR: the record gives no attribution sentence. OS OpenData's standard OS credit would be needed, but the wording was not verified.

`importance` classes, from the peat metadata: 1 to 5 are the peat and carbon-rich soil classes, 0 is mineral soil, -1 is unknown soil type and -2 is non-soil (loch, built-up area, rock and scree).

### Other NatureScot layers found (not in the brief)

| Layer | Licence as stated |
|---|---|
| Regional Parks `protectedareas:rp` | contradictory: "Available under an OSMA EUL" and an OGL v3.0 attribution |
| Country Parks `protectedareas:cpk` | OGL v3.0 |
| Nature conservation MPAs `protectedareas:mpa` | "© Crown Copyright, 2015. All rights reserved. License No. EK001-20140401. Not to be used for Navigation." |
| Wild Land Areas 2014 `landscape:wildland` | OS OpenData licence |
| Biosphere Reserves `protectedareas:biosph` | OGL, own attribution text |

The same server holds species layers (seabirds, seals, basking shark). The provider should use a fixed list of typenames and never enumerate the server.

### National downloads (sizes from headers)

`https://gis-downloads.nature.scot/<ZIP>_SCOTLAND_GPKG_27700.zip`: SSSI 27.3 MB, SPA 18.8 MB, AWI 15.2 MB, peat (`CPM2016`) 237 MB. These are not needed if the WFS is used.

### National Scenic Areas (Scottish Government)

- `https://maps.gov.scot/server/rest/services/ScotGov/ProtectedSites/MapServer/3`, ArcGIS REST, EPSG:27700, JSON and GeoJSON, 1,000 records a page.
- Fields: objectid, nsacode, nsaname, localauth, shape, st_area(shape), st_length(shape).
- ISO metadata: OGL, "© Scottish Government, contains Ordnance Survey data © Crown copyright and database right [insert year]."
- The newer host, `maps.data.gov.scot`, has an expired TLS certificate (expired 10 December 2026). Do not use it, and do not switch off certificate checks.

### Counts in the envelope (true intersection)

| Layer | ravenscraig | cockenzie | killean-cowal | hunterston |
|---|---|---|---|---|
| SSSI | 1 (Hamilton Low Parks) | 4 (Firth of Forth) | 0 | 3 (Southannan Sands, Portencross Woods) |
| SAC | 0 | 0 | 0 | 0 |
| SPA | 0 | 4 (Firth of Forth; Outer Firth of Forth and St Andrews Bay Complex) | 0 | 0 |
| Ramsar | 0 | 3 (Firth of Forth) | 0 | 0 |
| NNR | 0 | 0 | 0 | 0 |
| LNR | 2 (Hamilton Low Parks) | 0 | 0 | 0 |
| NCO | 0 | 1 (Firth of Forth 2006) | 0 | 0 |
| NSA | 0 | 0 | 0 | 0 |
| AWI | 31 | 1 | 25 | 20 |
| Peat 2016 | 142 | 47 | 126 | 253 |
| Regional Parks | 0 | 0 | 0 | 1 (Clyde Muirshiel) |
| Country Parks | 4 (Strathclyde) | 0 | 0 | 0 |
| MPA, Wild Land, Biosphere | 0 | 0 | 0 | 0 |

These are polygon rows, not sites: one site can have several rows. Group by `PA_CODE`.

Peat classes 1 to 5 occur only at killean-cowal (35 of class 5, 1 of class 2) and hunterston (23 of class 4, 6 of class 5, 4 of class 1, 2 of class 3). Every polygon at ravenscraig and cockenzie is class 0 or -2.

Largest responses: cockenzie SPA 6.4 MB, NCO 1.0 MB, Ramsar 0.6 MB, SSSI 0.6 MB; peat 0.24 to 0.38 MB per site; everything else under 0.25 MB. The brief keeps full geometry in the bundle, so these large coastal sites need simplifying first.

## New York

### PAD-US 4.1 (USGS)

- Works: `https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Manager_Name_PADUS/FeatureServer/0` (layer name `PADUS4_1ManagerName`), 2,000 records a page, data edited 2025-06-04.
- Fields include FeatClass, Category, Own_Type, Own_Name, Mang_Type, Mang_Name, Des_Tp, Loc_Ds, Unit_Nm, Loc_Nm, State_Nm, Src_Date, GIS_Acres, Pub_Access, GAP_Sts, IUCN_Cat, Date_Est, Comments, EsmtHldr.
- The layer holds fee land, easements, designations, marine areas and proclamation boundaries. New York has 13,233 fee, 6,859 easement, 119 designation, 34 proclamation and 29 marine rows.
- `gis1.usgs.gov/arcgis` returned 502. `PADUS_Management_Areas` is a dissolved overlay for the PAD-US Explorer: it returned 24 to 26 MB per site and blank attributes, so avoid it.
- The host limits large-geometry queries to 60 a minute (a 429 was seen). Use `maxAllowableOffset`.
- Licence: a USGS item in the same organisation says the dataset "is in the public domain". USGS's data-history page gives 4.1 (March 2025) as the latest version. DOI: 10.5066/P96WBCHS, but a USGS catalogue entry gives that DOI for version 4.0, so check the landing page before citing it.
- Most rows are ordinary parks, school land and municipal land, not legal nature protection. At tonawanda-coke nearly all are GAP status 4.

### DEC Informational Freshwater Wetland Mapping

- Works: `https://gisservices.dec.ny.gov/arcgis/rest/services/erm/erm_wetlands/MapServer/1`, EPSG:26918, 2,000 a page, pagination supported.
- Fields: OBJECTID, COUNT, SHAPE, SHAPE.AREA, SHAPE.LEN. There is no name, class or date.
- Layer 0, Previously Mapped Freshwater Wetlands, does have WETID, CLASS, SIZE_, WETL_ACRES, COUNTY and NAME.
- Terms, from the DEC item for the same layer (modified 2026-09-24): the maps "are for informational purposes only" and "do not necessarily depict wetlands regulated under New York's Freshwater Wetlands Act". No open licence is stated. JC's decision of 11 December 2026 covers DECinfo Locator layers under DEC conditions; whether it reaches this service is for JC.

### National Wetlands Inventory (USFWS)

- Works: `https://fwspublicservices.wim.usgs.gov/wetlandsmapservice/rest/services/Wetlands/MapServer/0`, EPSG:3857, 500 a page.
- Fields: OBJECTID, ATTRIBUTE, WETLAND_TYPE, QAQC_CODE, ACRES, GlobalID, Shape_Length, Shape_Area.
- `www.fws.gov` returned 403 to these requests, so the licence wording was **not verified** at source. It is a federal dataset. FWS's suggested citation has DOI 10.7944/USFWS.NWI, seen in search results only.

### Counts in the envelope

| Layer | cayuga-lansing | tonawanda-coke | Size, full geometry | Size with 0.00002° offset |
|---|---|---|---|---|
| PAD-US 4.1 | 0 | 23 | not measured | 0 / 96 KB |
| DEC informational wetlands | 92 | 124 | 452 KB / 2.0 MB | 40 / 105 KB |
| DEC previously mapped wetlands | 0 | 9 | 1 / 38 KB | not measured |
| NWI | 42 | 129 | 709 KB / 16.7 MB | 120 / 549 KB |

Cayuga's zero for PAD-US is a real result. A wider box (model plus 6.6 km) returns Taughannock Falls State Park, Salmon Creek and others.

### Caption facts for DEC wetlands

DEC's remote-determination SOP and the published decision (2026 NY Slip Op 26053) say:

- On 8 April 2026 Albany County Supreme Court annulled the new 6 NYCRR Part 664 "in their entirety", for noncompliance with SEQRA (the state environmental review act).
- Article 24 of the Environmental Conservation Law, as amended in 2022, stays in force. The version of Part 664 in effect to 31 December 2024 applies again where it does not conflict with the Act.
- DEC now asserts jurisdiction over wetlands of 12.4 acres or more, including newly identified ones, **and** wetlands mapped before 1 January 2025.

So the previously mapped layer (layer 0) has regulatory meaning again. The brief leaves it out. Local press and E&E News report that the property owners have appealed; the appeal's status was not checked.

## Recommended for the build

**NatureScot**, one request per typename:

```
https://ogc.nature.scot/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature
  &typeNames=<typename>&srsName=EPSG:27700&outputFormat=application/json
  &cql_filter=INTERSECTS(the_geom,POLYGON((<xmin> <ymin>,<xmax> <ymin>,<xmax> <ymax>,<xmin> <ymax>,<xmin> <ymin>)))
```

- Typenames: sssi, sac, spa, ramsar, nnr, lnr (`protectedareas:`), `administrative:nco`, `habitatsandspecies:awi`, `renewables:carbonpeatlandmap2016`.
- Dissolve by `PA_CODE`. For peat, set `nonCommercial: true` and label MODELLED.
- For "nearest within 5 km", run the same query with the site boundary box plus 5,000 m, then measure from the true geometry.

**NSA**: `arcgis.Client.query` on `ScotGov/ProtectedSites/MapServer/3`, in and out SR 27700.

**New York**: `arcgis.Client.query` with `in_sr=4326`, `out_sr=4326` and `extra={"maxAllowableOffset": 0.00002, "geometryPrecision": 6}` on PAD-US, DEC layers 1 and 0, and NWI (`page=500`). For PAD-US request only Unit_Nm, FeatClass, Des_Tp, Mang_Type, Mang_Name, GAP_Sts, IUCN_Cat, Src_Date, GIS_Acres. Leave out Comments and EsmtHldr, which can name individuals.

## Blocked or for JC to decide

1. **PAD-US scope.** Draw everything, or only GAP status 1 to 3 and designations? Drawing school grounds as "nature designations" would mislead.
2. **DEC previously mapped wetlands (layer 0).** Recommended as an addition, given the April 2026 decision.
3. **DEC terms.** Does the 11 December decision cover the `erm_wetlands` service?
4. **NWI licence** needs checking from a network that FWS does not refuse. Mark it `to verify`.
5. **Extra Scottish layers.** Country Parks are OGL and could be added. Regional Parks need the licence contradiction resolved first.
6. **LNR attribution** wording is `to verify`.
