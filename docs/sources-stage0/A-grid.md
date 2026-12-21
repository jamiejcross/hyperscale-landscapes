# Stage 0 sources report, layer A: grid capacity and the connection queue

Checked 21 December 2026 with small live requests, no account and no key. "Not verified" means I could not confirm it. Nothing behind a sign-in was fetched.

## Main findings

1. **SPEN: open licence, closed door.** The Embedded Capacity Register (ECR), headroom and substation datasets are labelled CC BY 4.0, but their records return HTTP 403 without a sign-in. Only 24 of the 171 catalogue entries are visible anonymously. This affects most of the Scottish sites.
2. **SSEN: the same for files.** All four portal files tried returned 403, "You must be signed in to access this data". SSEN's public map serves GSP, BSP and primary headroom with coordinates and no sign-in, but its layers state no licence.
3. **NESO works, with no sign-in.** The TEC register and a second one the brief does not mention, the **Embedded Register** (Scottish embedded generation), are both open. Neither has coordinates.
4. **NESO will rename columns on 29 December 2026** (10:00 to 16:00). A provider written against today's names will break.
5. **There is no public register of transmission demand.** NESO said so in a published information response (FOI/25/186, 29 December 2025). Hyperscale demand cannot be mapped by project from NESO data.
6. **NYISO works** and names the developer and MW for both New York test sites.

## Where the brief and the sources differ

| Brief | Found |
|---|---|
| Use SPEN datasets under the open licence | Licence and access are separate: most CC BY 4.0 datasets still need a sign-in |
| SSEN "Generation Availability and Network Capacity" is CC BY 4.0 | Confirmed, but the files need a sign-in. The latest headroom file is March 2026 |
| TEC duplicates need removing | No exact duplicate rows. Repeats are stages of one project, with a cumulative MW column |
| TEC is mostly generation | Confirmed: 104 of 2,195 rows include "Demand", always combined with another technology. No project or site name contains "data centre" |
| Look for NESO demand queue data | Only aggregate PDFs found |
| NYISO "Load Projects" sheet | Confirmed. New data-centre codes (`DAT`, `DAT-AI`, `DAT-CM`) appear in `End-Use` |

## SP Energy Networks (SPEN)

- **Portal:** `https://spenergynetworks.opendatasoft.com/`
- **API:** `/api/explore/v2.1/catalog/datasets/<id>/records` or `/exports/<geojson|json|csv>`
- **Licence:** read per dataset in the catalogue metadata. SPEN's own Open Data Licence page says its terms are based on CC BY 4.0.
- **Attribution:** the licence asks for the creator, a copyright notice and a notice of the licence. No fixed sentence was found. Suggested: "Contains SP Energy Networks data, <dataset title>, <date>, CC BY 4.0."
- Field names below come from the public schema, so they are known even where records are closed.

| Dataset id | Content | Rows | Updated | Licence | Without sign-in |
|---|---|---|---|---|---|
| `embedded-capacity-register` | ECR, 1 MW and over | 866 | 30 Nov 2026 | CC BY 4.0 | **No (403)** |
| `embedded-capacity-register-50kv-1mw` | ECR, 50 kW to 1 MW | 2,662 | 9 Oct 2026 | CC BY 4.0 | **Yes** |
| `distribution-capacity-heatmaps-spd` | Demand and generation headroom, with coordinates | 792 | 30 Nov 2026 | CC BY 4.0 | **No (403)** |
| `spd-dg-connections-network-info` | Remaining import and export capacity per GSP | 81 | 8 Oct 2025 | CC BY 4.0 | **No (403)** |
| `spd-nshr-data-workbook` | Forecast headroom to 2050 | 53,697 | 29 Apr 2026 | CC BY 4.0 | **No (403)** |
| `gsp-overview` | GSP limits and pipeline, with points | 247,596 | 9 Oct 2026 | CC BY 4.0 | **No (403)** |
| `gsp-queue-position` | Project pipeline per GSP | 787 | 2 Sep 2026 | CC BY 4.0 | **No (403)** |
| `transmission-generation-heat-map0` | SP Transmission projects, with coordinates | 374 | 2 Dec 2026 | CC BY 4.0 | **No (403)** |
| `spd-substation-naming-reference-table` | Name matching across SPEN datasets | 718 | 4 Dec 2026 | CC BY 4.0 | **No (403)** |
| `spd-dfes-substation-polygons-gsp` | GSP supply areas | 88 | 20 May 2026 | CC BY 4.0 | **Yes** (4.8 MB) |
| `spd-dfes-substation-polygons-pss` | Primary supply areas | 395 | 20 May 2026 | CC BY 4.0 | **Yes** |
| `spd-ltds-appendix-6-connection-activity-table-6` | Demand and generation offers per substation, previous year | 666 | 30 Nov 2026 | CC BY 4.0 | **Yes** (263 kB) |
| `spd_spt_gis_shapefiles_point_assets` | Asset positions | 322,273 | 4 Dec 2026 | None in metadata; description says **Shared Data Licence** | No: request form |

**Do not use the Shared Data Licence.** It bars redistribution, derived data, combining with other data, and use "for or in connection with machine learning or artificial intelligence purposes".

**Key fields**

- Headroom (`distribution-capacity-heatmaps-spd`): `name`, `type`, `voltage`, `gsp`, `latitude`, `longitude`, `demandfirmcapacity`, `demandmaximum`, `demandavailablecapacity`, `demandconstraint`, `demandconstraintlimitingfactor`, `generationfirmcapacity`, `generationavailablecapacity`, `generationconstraint`, `loadconnectionoffersacceptedcapacity`.
- GSP capacity (`spd-dg-connections-network-info`): `gsp`, `total_gsp_capacity_mw`, `remaining_import_capacity_mw_firm_non_firm`, `remaining_export_capacity_mw_firm_non_firm`, `fault_level_headroom`.
- ECR, 1 MW and over: `customer_site`, `grid_supply_point`, `primary`, `energy_source_1`, `connection_status`, `accepted_to_connect_registered_capacity_mw`, `maximum_import_capacity_mw`, `date_accepted`, `in_a_connection_queue_y_n`, `location_xcoordinate_eastings_where_data_is_held`, `location_ycoordinate_northings_where_data_is_held`, `coordinates`.
- Connection activity: `grid_supply_point`, `primary_substation`, `proposed_connection_voltage_kv`, `category`, `demand_total_number_received_in_previous_year`, `demand_total_capacity_received_in_previous_year`, and the same two for generation.

**Caveats**

- GeoJSON is lon/lat. The point in the supply-area datasets is a point for the area, so do not draw it as the substation.
- The visible 50 kW to 1 MW register is weak for mapping. The two SP Distribution rows sampled had "data not available" for GSP and for the 1 km coordinates.
- SPEN's headroom caveat: the data "are indicative only", and demand headroom also depends on upstream capacity.
- **Personal data:** `customer_name`, `address_line_1`, `address_line_2`, `postcode` and the MPAN fields. Drop them on fetch.
- SPEN's main website (`www.spenergynetworks.co.uk`) returned 403 to scripted requests, so I did not check it for other copies.

## SSEN Distribution (SHEPD, north of Scotland)

**Portal (CKAN).** API base: `https://data-api.ssen.co.uk/api/3/action/`. `package_list` and `package_show` work without sign-in. The API lists the packages below as CC BY 4.0.

| Package | Latest file | Size | File download |
|---|---|---|---|
| `generation-availability-and-network-capacity` | Headroom Dashboard Data, March 2026 (CSV, XLSX) | 343 kB CSV | **403, sign-in** |
| `embedded_capacity_register` | December 2026 (CSV, XLSX) | 1.26 MB CSV (1 MW and over) | **403, sign-in** |
| `ssen-connections-reform-queue` | Anonymised Gate 2 projects, 29 Oct 2026 (XLSX) | 42 kB | **403, sign-in** |
| `shepd_long_term_development_statement` | Capacity heatmap, November 2026 (GeoJSON, JSON, KML) | 1.8 MB GeoJSON | **403, sign-in** (JSON tried) |
| `ssen-substation-data` | Substation locations, 21 Dec 2026 (CSV) | 18.2 MB | Not tried |
| `bsp-gsp-supply-areas` | SHEPD GSP areas, 19 Oct 2026 (GeoJSON) | 30.0 MB | Not tried |

The API also marks some files as held in its datastore. I did not query that route, because it would go round the sign-in message.

**Attribution** (SSEN terms page): publisher; data asset title; identifier; date. SSEN's example: "SSEN Distribution, SHEPD Long Term Development Statement; 20 Sept 2023". Use of the SSEN logo is prohibited.

**Public map (works without sign-in).** The portal links to SSEN's "Centralised Network View". Its layers are at `https://services8.arcgis.com/euGIHHXuAe1iLVSR/arcgis/rest/services/`.

| Layer | Content | Last edit shown |
|---|---|---|
| `Sub_datapoint__Jan_2026_Final/FeatureServer/128` | GSP, BSP and primary points with headroom | 19 Nov 2026 |
| `GSP_Jan_2026_Final/FeatureServer/131` | GSP areas with headroom | 20 Feb 2026 |
| `Primary_Jan_2026_Final/FeatureServer/129` | Primary areas with headroom | 20 Feb 2026 |
| `ECR_Upload_18_02/FeatureServer/0` | ECR points (named "ECR_March26_New_Upload_v2") | 18 Mar 2026 |

- **CRS:** EPSG:27700. Page size 2,000. A Cowal-sized query returned 18 substations in 36 kB and 37 ECR rows in 102 kB.
- **Headroom fields:** `Substation`, `Substation_Type`, `Voltage__kV_`, `Upstream_GSP`, `Transformer_Nameplate_Ratings`, `Maximum_Observed_Gross_Demand__MVA_`, `Contracted_Demand_Excl_BESS__MVA_`, `Contracted_BESS_Demand__MVA_`, `Estimated_Demand_Headroom__MVA_`, `Substation_Demand_RAG_Status`, `Demand_Constraint`, `Connected_Generation__MW_`, `Contracted_Generation__MW_`, `Estimated_Generation_Headroom__MW_`, `Substation_Generation_RAG_Status`, `Substation_Reinforcement_Completion_Date`.
- **Demand headroom is in MVA, not MW.**
- **GSP headroom figures were null** in the GSP rows inspected (Dunoon, Port Ann, Carradale 1). The RAG status was filled.
- **Licence:** the layers' copyright field is empty. The map item carries only an accuracy disclaimer. Status: **to verify**.
- **ECR layer fault:** `X` holds latitude and `Y` longitude. Use the geometry, or `Lat` and `Long`.
- **Personal data in the ECR layer:** `Customer_Name`, `Address_Line_1`, `Address_Line_2`, `Postcode` and the MPAN fields. Leave them out of `outFields`.

## NESO

**Licence:** NESO Open Data Licence, named in each dataset's metadata and read at `https://www.neso.energy/data-portal/neso-open-licence`. It allows adaptation and commercial or non-commercial use. **Attribution:** "Supported by National Energy SO Open Data".

| Register | Resource id (datastore) | Rows | File date | JSON size |
|---|---|---|---|---|
| TEC register | `17becbab-e3e8-473f-b303-3806f43a6a10` | 2,195 (901 in SPT and SHET areas) | 17 Dec 2026 | 1.05 MB |
| Embedded Register (Scotland) | `68b6f3a1-e1bf-403b-9062-0269fc758d77` | 555 | 17 Dec 2026 | 241 kB |

- **Method:** `https://api.neso.energy/api/3/action/datastore_search?resource_id=<id>&limit=10000`, or a CSV whose file name changes with each release. The TEC register is updated twice weekly.
- **TEC fields today:** `Project Name`, `Customer Name`, `Connection Site`, `Stage`, `MW Connected`, `MW Increase / Decrease`, `Cumulative Total Capacity (MW)`, `MW Effective From`, `Project Status`, `Agreement Type`, `HOST TO`, `Plant Type`, `Project ID`, `Project Number`, `Gate`. The Embedded Register is the same without `Agreement Type`.
- **Announced TEC renames, 29 December 2026:** `MW Increase / Decrease` becomes `MW Change`; `Cumulative Total Capacity (MW)` becomes `MW Cumulative Total Capacity`. The change log also covers the Embedded Register; its new names were not read.
- **Gate:** across the TEC register 1,004 rows are Gate 1, 192 are Gate 2 and 999 are blank. NESO says blank means the agreement is not yet countersigned. Show it as "not stated".
- **CRS:** none. There are no coordinates.

**How repeats arise.** The 2,195 TEC rows are 2,050 projects. 127 projects have more than one row (272 rows in all), one per `Stage`, and the MW column is cumulative. Adding every row gives 727.8 GW; taking the largest cumulative figure per `Project ID` gives 676.2 GW. A further 12 name-and-site pairs have more than one project id; report these and do not merge them. No project id appears in both registers.

**Demand data found**

| Document | Date | What it gives |
|---|---|---|
| Demand Call for Input summary, `https://www.neso.energy/document/378226/download` | March 2026 | 243 responses, over 90 GW. Totals by zone and technology, no projects. It names T2 Scotland among the zones with most demand |
| Connections Reform Detailed Results Data, `https://www.neso.energy/document/374936/download` | January 2026 | Aggregate Gate 2 results. A search of its text found no mention of "demand" |
| FOI/25/186, `https://www.neso.energy/document/375161/download` | 29 December 2025 | NESO does "not currently maintain a single register of demand connections" |

NESO also publishes GSP region boundaries (`gis-boundaries-for-gb-grid-supply-points`, latest 9 Feb 2026, ZIP). I did not open them.

## New York

**NYISO Interconnection Queue**

- **URL:** `https://www.nyiso.com/documents/20142/1407078/NYISO-Interconnection-Queue.xlsx`. Last-Modified 11 December 2026, 480 kB, no sign-in. The queue page links to a copy dated 30 November 2026 in its file name.
- **Sheets with data:** Interconnection Queue, Cluster Projects, Load Projects, Load Project Tracking, Affected System Studies, Withdrawn, Cluster Projects-Withdrawn, In Service. At least one sheet name has a leading space, so strip names.
- **Load Projects columns:** `Queue Number`, `Developer Name`, `Project: Project Name`, `IR Submission Date`, `Peak MW load`, `End-Use`, `Record Type Name`, `Type/Fuel`, `County`, `State`, `NYISO Zone`, `Points of Interconnection`, `CTO/Utility`, `Affected Transmission Owner (ATO)`, `Project Status #`, `SIS Bundle`, `Last Updated Date`, `Availability of Studies`, `IA Tender Date`, `FS Completion Date`, `Proposed Initial Backfeed Date`.
- **Status key:** at the foot of each sheet (6 = SRIS/SIS approved, 12 = under construction, 0 = withdrawn). Cluster Projects uses a different key.
- **Licence:** © NYISO, all rights reserved. The legal notice says access gives no licence. JC's facts-only decision of 3 December 2026 stands.
- **Data faults:** `County` is inconsistent. Q0850 is listed under Cayuga but connects at Milliken, like the two Tompkins requests. Two Globe DH rows give "NIAGARA FALLS" and "niagara falls" as the county. Dates are Excel serial numbers.

**Utility hosting capacity maps (report only)**

| Utility | Terms found | Recommendation |
|---|---|---|
| NYSEG and RG&E | The map needs a click on "I agree to the above terms and conditions", and there is a form "to monitor access". No reuse licence found. I did not click | Leave out |
| National Grid | Portal page gives accuracy disclaimers and says it does not plan to offer the maps in a downloadable format. No reuse licence found | Leave out |
| Con Edison | Offers a REST API "for informational purposes only"; page is © all rights reserved | Leave out (no site in its area among the six) |
| Central Hudson | Page loads, but no terms could be read | Not verified; leave out |
| Orange and Rockland | The Joint Utilities page says sign-in is needed | Leave out |

## Tying a queue entry to a place

| Register | Location given | Method | Confidence |
|---|---|---|---|
| SPEN ECR (sign-in) | Eastings and northings "where data is held" | Use directly | Good |
| SSEN ECR layer | Point geometry, GSP and primary names | Use directly | Good |
| NESO TEC and Embedded | `Connection Site` name only | Strip voltage and words such as "GSP" and "Substation", then match to an OSM or DNO substation name | Good for existing GSPs |
| NESO, new substations | Often named after the project, e.g. "Craigneuk 250MW BESS 275kV Substation" | No match; list as "location not published" | None |
| NYISO | A substation, or a line between two substations | Match a substation; show a line entry as "on the line between A and B" | Fair |

Two rules follow. The mapped position is the connection point, not the project site. A count within 15 km is a **minimum**, because unmatched entries are left out.

## Six-site test

Distances are from each site's `location`, using OSM substation positions.

| Site | Nearest GSP | Distance | Supply area at the site | Headroom fields without sign-in |
|---|---|---|---|---|
| ravenscraig | Newarthill (Wishaw is 4.2 km) | 4.1 km | Newarthill (SPEN) | None; last year's demand offers only |
| cockenzie | Cockenzie | 0.2 km | Cockenzie (SPEN) | None; last year's demand offers only |
| killean-cowal | Dunoon | 11.8 km | Outside SPEN's areas; SSEN (Dunoon) | GSP: demand RAG Green, MVA figure null. Nearest primary, Innellan (4.8 km): 0 MVA demand, Red |
| hunterston | Hunterston Farm | 0.9 km | **Saltcoats B** (9.6 km) | None; last year's demand offers only |
| cayuga-lansing | No GSPs in New York. Nearest 115 kV substation, unnamed in OSM, probably Milliken | 0.2 km | n/a | None usable |
| tonawanda-coke | No GSPs. Nearest named substation is Sawyer Avenue (0.8 km); Huntley, in the queue entry, is 1.3 km | 0.8 km | n/a | None usable |

The nearest GSP is not always the one that supplies the site, as Hunterston shows. Report both.

| Site | Queue entries within 15 km | Not yet built | Detail |
|---|---|---|---|
| ravenscraig | 39 | 31 | TEC 15, Embedded 24. Largest unbuilt: Lanarkshire BESS, 500 MW, at Strathaven |
| cockenzie | 11 | 10 | TEC 9, Embedded 2. Largest unbuilt: Inch Cape platforms, 540 MW each |
| killean-cowal | 3 | 3 | Embedded 3. SSEN's ECR layer separately shows 13 points, 3 of them accepted to connect |
| hunterston | 26 | 15 | TEC 13, Embedded 13. Largest unbuilt: Hunterston PARC BESS, 250 MW |
| cayuga-lansing | 6 | Not counted | 4 at Milliken: Q0850 (50 MW), Q1683 (88 MW), Q1733 (162 MW), and C24-135 solar (60 MW). 2 on lines from Milliken: Q1009, Q1148 |
| tonawanda-coke | 7 | Not counted | Q1726 (300 MW) on the Huntley to Packard line. 6 others tied to Packard (14.5 km): Q1681, Q1741, Q1747, Q1748, Q1749, C24-129. Q1741 is tied by line number only |

- Scottish counts are projects, not rows. The two registers and the SSEN ECR may overlap, so do not add the ECR figure.
- **Site matches in the queue:** Cayuga (three load requests, 300 MW in total) and Tonawanda (Q1726, Riverview, 300 MW), as in the NY register. I did not find a data-centre entry for the four Scottish sites; TEC does not label them.
- Unmatched entries with nearby-sounding names include Craigneuk, Newarthill Energy Park, Meadowmill (2), Giffordland (2) and New Dunoon. Their distances are unknown.

## Expected size per site

| Source | Fetched | Notes |
|---|---|---|
| NESO registers | 1.3 MB once for all sites | Filter to SPT and SHET |
| SPEN open datasets | About 5 MB once | Mostly GSP polygons |
| SSEN map layers | About 140 kB per site | |
| NYISO workbook | 480 kB once | |
| OSM substations and telecoms | 2 to 64 kB per site | Shared with layer E |

Bundle size after filtering was not measured.

## Recommended for the build

1. **NESO, both registers:** `GET https://api.neso.energy/api/3/action/datastore_search?resource_id=17becbab-e3e8-473f-b303-3806f43a6a10&limit=10000`, and the same with `68b6f3a1-e1bf-403b-9062-0269fc758d77`. Keep `HOST TO` in (`SPT`, `SHET`). Accept old and new column names, and fail loudly on any other. Group by `Project ID`, take the largest cumulative MW, and keep the stages as a list.
2. **SSEN substations:** `GET .../Sub_datapoint__Jan_2026_Final/FeatureServer/128/query` with the BNG envelope plus 15 km, `inSR=27700`, `outSR=27700`, and only the fields listed above. `arcgis.Client.query` already does this if `extra` overrides `outFields`. Use it only once the licence is confirmed.
3. **SPEN supply areas:** `GET .../datasets/spd-dfes-substation-polygons-gsp/exports/geojson`. Test the site point against each polygon to name the supplying GSP.
4. **SPEN demand activity:** `GET .../datasets/spd-ltds-appendix-6-connection-activity-table-6/exports/json`. Label it "offers in the previous year", not headroom.
5. **Substation positions:** OSM `nwr["power"="substation"]["voltage"](around:15000,<lat>,<lon>);out tags center;`. The bundles' existing OSM data reaches only 1.6 km past the slab, so this is a new query.
6. **NYISO:** download the workbook once and read the three live sheets with `providers/xlsx.py`. Bake only the facts JC allowed.
7. **SPEN headroom and ECR, if JC registers:** `distribution-capacity-heatmaps-spd`, `spd-dg-connections-network-info` and `embedded-capacity-register`, with a key read from an environment variable such as `SPEN_ODS_KEY`.

**Labels:** headroom = MODELLED. Queue MW = REPORTED for now; CLAIMED would apply to every queue MW here. Substation positions = DATA. A position reached by name matching should say so.

## Blocked or for JC to decide

1. **SPEN account.** Without one there is no SPEN headroom, no ECR of 1 MW and over, and no official substation points. Will you register and create a key? Please read the sign-up terms, which I have not seen.
2. **SSEN account or map.** Either register for the CC BY 4.0 files, or ask `data@ssen.co.uk` whether the public map layers carry the same licence. The files are the cleaner route, and the ECR there is newer (December against March 2026).
3. **Transmission demand.** Accept that Scottish data-centre demand cannot be shown by project from NESO data, and say so in the panel? The planning records already in `data/sites/` could carry the site's own stated MW.
4. **"Demand" in TEC.** The rows checked are mainly batteries and wind farms. I suggest showing the technology as published and never counting these as demand MW.
5. **CLAIMED label.** Confirm or reject before Stage A1.
6. **Utility hosting capacity.** Confirm that all five New York maps are left out.
7. **Timing.** Start the NESO provider after 29 December 2026, or support both sets of names.
