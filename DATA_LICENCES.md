# Data licences and attribution

## Terms of use (26 Nov 2026)

Hyperscale Landscapes is a non-commercial research and educational project
(University of Glasgow). The source code is GPL-3.0-or-later ([LICENSE](LICENSE)).
Our own work in the exports and downloads (the drawing and styling of images, animations,
offline viewers, print files and cross-sections, and the text) is
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (licence
text: [LICENCE-CC-BY-NC-SA-4.0.txt](LICENCE-CC-BY-NC-SA-4.0.txt)). Every source
is used under the terms of its own licence, with the attribution it requires.
The project offers nothing for commercial use, and planning material is used for research, criticism and
education within the UK fair dealing exceptions (CDPA 1988 ss. 29, 30, 32).

**The data inside an export keeps its own licence** (JC, 23 Dec 2026; wording reviewed by JC, 23 Dec 2026).
OpenStreetMap data, and anything measured and joined to it such as building heights, is under the Open Database License 1.0.
The project cannot add a non-commercial limit to it. An offline viewer and a bundle contain that data.
GIS packages (`hyperscale gis --site <id>`) hold only the layers cleared in [`docs/gis-licences.md`](docs/gis-licences.md), each under its own licence.

Outputs that contain non-commercial material (BGS 50k geology, EOX 2018–2025
imagery) carry an NC notice, and recipients are bound by it.

Third-party software and fonts bundled with the app (below) keep their own
licences; GPL-3.0 covers the project's own code and CC BY-NC-SA its own work in exports and downloads.

## Sources

Every export embeds the attribution for the sources it actually used (see
the `provenance` block of each manifest). The **Status** column records whether the
licence wording has been checked against the publisher's own licence page.
Sources marked *to verify* must be checked before the first public release.

The detail ring adds no new source. Its attribution is carried in each bundle's `detail` section, in the credit line on screen, and in
the "Detail ring sources and methods" download.

| Source | Used for | Licence | Attribution text | Status |
|---|---|---|---|---|
| OpenStreetMap (Overpass API) | buildings, roads, rail, water, power, residues, receptors, land cover; the **context apron** (curated sites): main roads, rail, power lines, pylons and poles (`context.power`), water, pipelines, buildings, landuse and place names within 1.6 km of the model, from a padded-bbox query (`context` section of each bundle); the **detail ring** (`detail` section of each bundle, up to 3 km round the model, screen only): the same query as the model, under the same terms | ODbL 1.0 | © OpenStreetMap contributors | verified |
| SRTM 1″ via AWS Terrain Tiles | elevation (fallback) | Public domain (NASA/USGS) | Elevation: NASA/USGS SRTM | to verify |
| Copernicus DEM GLO-30 | elevation (global default); terrain of the **context apron** round all 27 curated sites (screen only, never printed; offset to meet the model's own terrain at its edge) | Copernicus DEM licence | Copernicus DEM GLO-30 © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA | to verify |
| Scottish Public Sector LiDAR (DTM), via the public `srsp-open-data` bucket (Scottish Government / JNCC) | elevation in Scotland: Python tier, and curated-site bundles in the browser; the **detail ring** (`detail` section of each bundle, up to 3 km round the model, screen only): the same survey data, under the same terms | OGL v3.0 (the Remote Sensing Portal states OGL v3 unless a dataset says otherwise; the one stated exception is the Phase 2 LAZ point clouds, which we do not use) | Elevation: Scottish Government LiDAR. Contains public sector information licensed under the Open Government Licence v3.0 | licence checked 24 Nov 2026; per-programme copyright lines now recorded (see Trees and canopy below, and `PROGRAMME_CAPTURE` in providers/lidar.py); national programme 2025 line **to verify** |
| GSHHG (Wessel & Smith) | coastline | LGPL 3.0 | Coastline: GSHHG (Wessel & Smith) | to verify |
| AWS Terrain Tiles (Mapzen / tilezen) | elevation (browser tier) | composite: SRTM and GMTED2010 (public domain, USGS), ETOPO1 (public domain, NOAA), UK Environment Agency LiDAR (OGL v3) | Elevation: Mapzen Terrain Tiles (SRTM and GMTED2010 courtesy of the U.S. Geological Survey; ETOPO1, NOAA; UK: © Environment Agency 2015) | to verify: which source covers Scotland (the joerd attribution page does not say) |
| Overture Maps (opt-in only) | buildings / roads fallback | mixed by theme | © Overture Maps Foundation; © OpenStreetMap contributors | to verify |
| Curated sites (`data/sites/`) | site metadata | CC BY 4.0 | Hyperscale Landscapes contributors | — |

## Planning records and drawings (decided by JC, 26 Nov 2026)

The proposed-data-centre layer draws on planning records. JC decided to use them under the
UK fair dealing exceptions for non-commercial research, criticism and review, and
illustration for instruction (CDPA 1988 ss. 29, 30, 32), and, for the site list, the
fair dealing exception for databases used for non-commercial teaching or research
(Copyright and Rights in Databases Regulations 1997, reg. 20). Grounds:

- the project is non-commercial research and education (Terms of use above);
- the purpose is criticism and review of proposals in the public planning process;
- only what that purpose needs is used: a boundary line per application and building
  outlines, not the drawings themselves or their base maps;
- every use carries a sufficient acknowledgement (below), in the caption and manifest.

This is a judgement under the exceptions, not a licence from the rights holders. It
replaces the earlier plan to keep this geometry behind a `DEV_ONLY_PLANNING_GEOMETRY`
flag until an OS licensing check was done (`data/sites/TODO.md` items 1 and 3).

| Source | Used for | Basis | Acknowledgement |
|---|---|---|---|
| Councils' planning registers (Idox Public Access map services, WFS `Planning_Application_Polygons`; `tools/fetch_council_boundaries.py`) | application boundaries (red lines), drawn on screen only | fair dealing (CDPA ss. 29, 30); the boundaries are drawn on Ordnance Survey data | "Application boundary: <council> planning register, <ref>. Contains OS data © Crown copyright and database right 2026." |
| Developers' planning drawings (Larbert, South Gyle, Chapelcross, Greenock; `tools/georef_drawing.py`) and the Auchtertool illustrative layout (traced by hand) | building outlines, siting and parameter zones, traced and georeferenced; screen only | fair dealing (CDPA ss. 29, 30); the drawings are on OS base maps | "Building outlines from <drawing title and number>, <ref>. Contains OS data © Crown copyright and database right 2026." |
| APRS map of proposed data centres in Scotland (`tools/import_aprs_map.py`) | the site list and the figures reported by APRS | facts are not protected; the compilation under database fair dealing (reg. 20), source credited | "Site list: APRS, map of proposed data centres in Scotland" (already cited on every site) |

The traced outlines and boundaries are not offered under CC BY 4.0 with the rest of
`data/sites/`; they are reused here on the basis above, and anyone reusing them must make
their own assessment. The check images that overlay our outlines on the developers'
drawings (`docs/reference/check-*.png`) are working files and are not published.

## Planning records and drawings: United States (decided by JC, 3 Dec 2026)

> **Decided by JC, 3 Dec 2026** (US-NY brief, Stage 0c; drafted the same day and
> signed off in `data/release_signoffs.json`). It is not legal advice. The UK basis
> above (CDPA ss. 29, 30, 32; database reg. 20) does not apply to US material.

Basis, by kind of material:

| Material | Basis | Acknowledgement | Status |
|---|---|---|---|
| US federal government works: USGS (3DEP, 3DHP, NHDPlus HR, NLCD, GeMS), EPA (TRI, GHGRP, NEI, SEMS), FEMA (NFHL), USDA (NAIP), EIA, Census (TIGER) | Not protected by copyright: works of the US Government (17 U.S.C. § 105). No licence is needed; attribution is still given, in each publisher's requested form | the publisher's citation (e.g. DOI and release date) | to confirm the attribution wording per source (Stage 3) |
| New York State and county data (DEC, ITS, NYSM, data.ny.gov, county GIS) | **Per dataset.** Many state no licence; several carry a DEC disclaimer with indemnity wording. Each is **to verify** against the publisher's own terms, and the disclaimer is quoted in that dataset's row before use. Absence of a stated licence is not treated as "open" | as the publisher asks (e.g. DEC: "credited in derived products") | decided: each dataset verified in its own row (US providers) |
| Town and village planning-board materials, SEQR documents (EAFs, DEIS/FEIS), IDA resolutions, developers' site plans and drawings | US **fair use** (17 U.S.C. § 107) for non-commercial research, criticism, comment and education. Considered under the four statutory factors: purpose (non-commercial, critical, scholarly); nature (largely factual, published in a public review process); amount (only what the purpose needs: a boundary line and building outlines, not the drawings, title blocks or base maps); market effect (none: the drawings are not sold, and the outlines do not substitute for them) | "Site boundary / building outlines from <document title, sheet and date>, <municipality> <board>, <ref>." with the same pattern as the Scottish entries | decided (JC, 3 Dec 2026) |
| Facts in those records (MW, acreage, dates, parties, decisions) | facts are not protected by copyright; each is cited to its record | the record cited on every figure | decided (JC, 3 Dec 2026) |
| NYISO interconnection queue | NYISO's workbook is © NYISO, all rights reserved: use the **facts only** (entity, MW, county, queue position, status), cited to the workbook and its date; no redistribution of the workbook | "Source: NYISO Interconnection Queue, <workbook date>." | decided (JC, 3 Dec 2026): facts only |
| Records not online | New York's Freedom of Information Law (Public Officers Law, Article 6, §§ 84–90) is the route for records held by agencies, towns and IDAs; a FOIL release is used on the same basis as the published record of its kind | as above, plus "obtained under FOIL, <date>" | decided (JC, 3 Dec 2026) |

As in Scotland: traced outlines and boundaries are not offered under CC BY 4.0 with
the rest of `data/sites/`; anyone reusing them must make their own assessment. Tax-parcel
records carry owner names: those fields are dropped on fetch and never cached (brief rule 4).

## Indigenous nations and territory: the tiered rule (decided by JC, 2 Dec 2026)

JC decided this rule for the North American sites (US-NY brief, Stage 0d). Every
upstate New York site is on Haudenosaunee land. Basis: the **CARE Principles for
Indigenous Data Governance** (Collective benefit, Authority to control,
Responsibility, Ethics; Carroll et al. 2020, *Data Science Journal* 19(1): 43,
doi:10.5334/dsj-2020-043), which put a Nation's authority over data about its lands
and people ahead of open-data defaults.

| Tier | Test | What the build does | Release condition |
|---|---|---|---|
| **A** | the model extent **or its 1.6 km context apron** intersects a reservation or territory boundary (Census TIGER/Line AIANNH, or a boundary the Nation publishes) | dev build only; the boundary drawn as a labelled line in the Nation's own name; **nothing** fetched, baked or drawn inside it (buildings, receptors, land cover, imagery, canopy, geology walls, labels); queries clipped to the outside before caching | `contact_status = agreed`, on the Nation's terms; otherwise `DEV_ONLY` indefinitely |
| **B** | no boundary crossed, but on land the Nation itself publicly names as ancestral, claimed or trust land | a short site note quoting the Nation's own published words, with source and date; no polygon of any claim or ancestral area | `contact_status` ∈ {notified, in dialogue, agreed}; `declined` blocks release |
| **C** | within a wider homeland | a short land-history note in the site panel from the Nation's own published history, with source; no line on the map | `contact_status` ∈ {notified, in dialogue, agreed} |

JC assigns each tier; code checks only the boundary test, and a crossing always
forces Tier A. Rules for every tier: use each Nation's own name and published
statements, quoted and cited, never paraphrased into its voice; draw only boundaries a
public authority or the Nation has published, labelled with whose they are, and never
construct one; never map cultural, gathering, hunting or burial places (such features
returned by a provider are dropped for Tier A and B sites and counted, unnamed, in the
manifest); where more than one body speaks for a people, record and write to each;
institutional facts on the public record are ordinary data, with their source;
notification and contact are done by JC, and code only reads `contact_status`.
`contact_log` holds dates, bodies and events only, and the `indigenous_context` block
is excluded from bundles, exports and manifests except `tier`, `self_name`, the quoted
statement and its source.

| Source | Used for | Licence | Status |
|---|---|---|---|
| Census TIGERweb / TIGER/Line AIANNH (current layers: federal reservations, off-reservation trust lands, state reservations) | the Tier A boundary test; the boundary line in Tier A dev builds | US Government work (17 U.S.C. § 105) | federal; used only as decided above |

Boundary test run 3 Dec 2026 on the first five sites (provisional pins): only
`massena` crosses (St. Regis Mohawk Reservation, 421 m from the model). See
`docs/us-port-audit.md`.

## US providers (US-NY brief, Stage 3; one row per provider, added as each is built)

Each endpoint is opened and checked before the provider is written; the date is that
check. Federal sources are US Government works (17 U.S.C. § 105): no licence is
needed, and the credit is the publisher's own wording. Anything else stays **to verify**
until checked against the publisher's terms. `tools/release_gate.py` lists every
row here still **to verify**, with the 0c decision above, as items that must be
cleared (or signed off by JC in `data/release_signoffs.json`) before any New York
material is released.

| Source | Used for | Endpoint (checked) | Licence | Attribution | Status |
|---|---|---|---|---|---|
| USGS 3DEP **Seamless 1-m DEM (S1M)**, doi:10.5066/P13LJKFS | bare-earth terrain for US sites (print and screen), 1 m averaged to 2 m; Copernicus fills any gap; the **detail ring** (`detail` section of each bundle, up to 3 km round the model, screen only): the same data, under the same terms | tile index `prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/S1M/FullExtentSpatialMetadata/S1M_Products.gpkg` (Last-Modified 3 Dec 2026); COG tiles in the same bucket, read by window. All five NY sites covered (tiles published Nov 2025 to Sep 2026). The TNM Access products API failed for every dataset on 3 Dec 2026 | US Government work, public domain. Tile metadata: no use constraint beyond the USGS no-warranty statement | "U.S. Geological Survey, 3D Elevation Program, Seamless 1-m DEM (S1M), doi:10.5066/P13LJKFS"; metadata credit "USGS National Geospatial Program: 3D Elevation Program" | federal: checked 3 Dec 2026 |
| USGS **3D Hydrography Program** (3DHP), `usgs_3dhp_all` | streams (layer 50) and water bodies (layer 60) over US models; catchments (layer 80) when populated | `3dhp.nationalmap.gov/arcgis/rest/services/usgs_3dhp_all/FeatureServer` (service credit: "Data refreshed September 4, 2026"). At all five NY sites every feature has `workunitid = NHD` (NHD carried into 3DHP); layer 80 has no catchments there yet | US Government work, public domain | "U.S. Geological Survey, 3D Hydrography Program (3DHP)"; service credit "USGS TNM / NGTOC – 3D National Hydrographic Program" | federal: checked 3 Dec 2026 |
| USGS **NHDPlus High Resolution** (static since the 3DHP transition) | catchments where 3DHP has none (layer 10, NHDPlusCatchment) | `hydro.nationalmap.gov/arcgis/rest/services/NHDPlus_HR/MapServer` ("Data refreshed October, 2022"). Slow: 100 s or a 504 per query; the provider records a failure and goes on | US Government work, public domain | "U.S. Geological Survey, NHDPlus High Resolution" | federal: checked 3 Dec 2026 |
| USGS **Watershed Boundary Dataset** (WBD) | the 12-digit hydrologic units under a model, and the route downstream by `tohuc` | `hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer` layer 6 ("Data refreshed October, 2026") | US Government work, public domain | "U.S. Geological Survey, Watershed Boundary Dataset" | federal: checked 3 Dec 2026 |
| EPA **Toxics Release Inventory** (TRI), Basic Data Files (REPORTED) | facilities within 2 km of a US model, releases by medium and year (2020–2024), Form A kept without a quantity | `data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/<year>_NY/csv` (2024 file: 1,509 rows; 2025 not yet published, 404); page "TRI Basic Data Files: Calendar Years 1987–present" | US Government work, public domain | "U.S. Environmental Protection Agency, Toxics Release Inventory, Basic Data Files" | federal: checked 3 Dec 2026 |
| EPA **National Emissions Inventory** 2023 (INVENTORY: reported and EPA-estimated) | facilities within 2 km of a US model (point sources, by pollutant, each row marked reported / EPA estimate / mixed) and the county's CAP totals by sector; never gridded | `gaftp.epa.gov/air/nei/2023/data_summaries/`: `eis_report_38234_2023NEI_facility_summary_21jul2026.zip` (Last-Modified 22 Jul 2026) and `eis_report_38706_county_Sector_allpolls_28aug26.zip` (31 Aug 2026). The 2023 data page on www.epa.gov was not found at the expected address (404); the 2020 page answers | US Government work, public domain | "U.S. Environmental Protection Agency, 2023 National Emissions Inventory" | federal: checked 3 Dec 2026 |
| EIA **Form EIA-860** (2025 final) and **EIA-860M** Retired tab (Oct 2026) (REPORTED) | power plants within 2 km of a US model: location, water source, grid voltage, and each generator's technology, fuel, capacity, status and years; plants retired whole (e.g. Cayuga, Lansing, 2019) from 860M. Respondent ("utility") names are not read: for small plants they can be individuals | `www.eia.gov/electricity/data/eia860/xls/eia8602025.zip` (released 10 Sep 2026); `www.eia.gov/electricity/data/eia860m/xls/october_generator2026.xlsx` (released 24 Nov 2026) | US Government work, public domain | "U.S. Energy Information Administration, Form EIA-860 and EIA-860M" | federal: checked 3 Dec 2026 |
| USGS **State Geologic Map Compilation** (SGMC), doi:10.5066/F7WH2N65, New York part = NYS Museum / NYS Geological Survey 1:250,000 bedrock map (1999 digital; after Fisher et al. 1970) | bedrock unit along the walls of US models | `mrdata.usgs.gov/geology/state/shp/NY.zip` (11.9 MB, retrieved 3 Dec 2026). The page in the brief, `state.php?state=NY`, returns 404 | US Government work, public domain. Metadata: "Access_Constraints: None"; use constraint: intended for about 1:1,000,000 or smaller, and modifications must be described | "U.S. Geological Survey, State Geologic Map Compilation"; NY source credited to the NYS Museum | federal: checked 3 Dec 2026. Walls captioned 1:250,000 against BGS 1:50,000 |
| USGS GeMS compilation of Cadwell et al. 1991, *Surficial Geology of New York* (ScienceBase `6390afa2d34ed907bf7e14b1`) | surficial deposits on the walls | ScienceBase refused this network (403) on 3 Dec 2026 | US Government work (the USGS compilation) | to confirm | **held**: not reachable from here |
| USGS **Annual NLCD** Collection 1 v1.2, doi:10.5066/P94UXNTS (MODELLED) | land cover on a 30 m app grid round US models (class shares, forest leaf type for tree typing) | MRLC GeoServer WCS 2.0.1, `www.mrlc.gov/geoserver/mrlc_Land-Cover-Native_conus_year_data/wcs` (1985–2025; Fees and AccessConstraints NONE). On 3 Dec 2026 DescribeCoverage answered but every GetCoverage failed server-side ("Failed to read the coverage"), so the provider falls back to **NLCD 2021 Land Cover** (`mrlc_download__NLCD_2021_Land_Cover_L48`, same server) and records which it used. The USGS S3 bucket returned 403 | US Government work, public domain | "U.S. Geological Survey, National Land Cover Database" | federal: checked 3 Dec 2026. Annual product to retry before release |
| USDA Forest Service **NLCD Tree Canopy Cover** (MODELLED) | percent tree canopy on the same grid | MRLC WCS `mrlc_NLCD-Tree-Canopy-Native_conus_year_data` (same fault on 3 Dec 2026); fallback `mrlc_download__nlcd_tcc_conus_2021_v2021-4` | US Government work, public domain | "USDA Forest Service, NLCD Tree Canopy Cover" | federal: checked 3 Dec 2026 |
| USDA FSA **NAIP** aerial imagery (NY 2024, 0.6 m, 4-band; 2022 where 2024 does not cover a model) | screen-only drape baked into US bundles as an RGB JPEG over the model bbox (2048 px wide: about 0.6 MB, 1.56 m/px; 4096 px: about 2.3 MB, 0.78 m/px, checked at Kenwood and Tonawanda). Never fetched by the browser, never printed | Microsoft Planetary Computer STAC collection `naip` (`planetarycomputer.microsoft.com/api/stac/v1`), COGs on `naipeuwest.blob.core.windows.net` read with the anonymous SAS token from `/api/sas/v1/token/naip`; the endpoint the brief names. USDA's own `gis.apfo.usda.gov` image service did not answer from here. NY 2024 was only partly loaded on 3 Dec 2026, so each model uses the latest year that covers it whole, and records any year skipped | US Government work, public domain (USDA FSA); Planetary Computer terms of use for the service | "USDA Farm Service Agency, National Agriculture Imagery Program (NAIP), <year>" | federal: checked 3 Dec 2026 |
| NYS DEC **Environmental Remediation Sites** (REGULATORY) and DEC **Remediation_Parcels** boundaries | remediation sites within 2 km of a NY model (programme, class, contaminants, controls) and the remediation site boundary where DEC has one, labelled as such, never as a red line. Owner, operator and disposal-party names and addresses are never requested | data.ny.gov `c6ci-rzpg` (daily; checked 3 Dec 2026); `services6.arcgis.com/DZHaqZm9cxOD4CWM/ArcGIS/rest/services/Remediation_Parcels/FeatureServer/0` (nightly, EPSG:26918) | **No licence stated** (data.ny.gov `license` empty). Notes field: "Any documentation provided is an integral part of the data set. Although every effort has been made to ensure the accuracy of information, errors may be reflected in the data supplied. The user must be aware of data conditions and bear responsibility for the appropriate use of the information with respect to possible errors, original map scale, collection methodology, currency of data, and other conditions." The service: "The NYS DEC asks to be credited in derived products" (brief, Appendix A). No indemnity wording found in the dataset metadata; DEC's site-wide disclaimer not yet read | "New York State Department of Environmental Conservation" | verified by JC, 3 Dec 2026: records of public acts (regulatory and administrative records), not creative works, so used with attribution as given. Site-class meanings still to check against DEC's glossary |
| NYS DEC **Oil, Gas & Other Regulated Wells** (since 1860) and **Orphaned Wells** (REGULATORY) | wells within 2 km of a NY model: type, status, dates, formation, depth, surface and bottom-hole position. Well names (usually the lease, i.e. the landowner) are never requested; operator names kept only when plainly an organisation | data.ny.gov `szye-wmt3` (quarterly) and `vgue-bamz` (annual), checked 3 Dec 2026 | **No licence stated** (data.ny.gov `license` empty). Limitations (szye-wmt3): "Although every effort has been made to ensure the accuracy of information, errors may be reflected in the data supplied. The user must be aware of data conditions and bear responsibility for the appropriate use of the information with respect to possible errors, collection methodology, currency of data, and other conditions." `vgue-bamz` adds: "NYSDEC provides these data “as is.”" and "approximate locations are expected to be within 100 meters of the actual well location. The data should not be used for determining precise distances to buildings, property boundaries or other features." | "New York State Department of Environmental Conservation, Division of Mineral Resources" (the datasets' attribution) | verified by JC, 3 Dec 2026: records of public acts (regulatory and administrative records), not creative works, so used with attribution as given |
| NYS DEC **Mined Land Permits** (since 1974) (REGULATORY) | mines within 2 km of a NY model: permit, status, commodity, acres, underground flag. Permittee and mine names kept only when the permittee is plainly an organisation | data.ny.gov `va8e-9s3h` (daily), checked 3 Dec 2026. The DEC MapServer layer the brief names (`dil_permits_and_regs/MapServer/24`) is now Chemical Bulk Storage; Permitted Mines is layer 25 (not used) | **No licence stated**. Limitations: "The New York State Department of Environmental Conservation (NYSDEC) provides these data \"as is\". Any documentation provided is an integral part of the data set." followed by the same wording as the wells | "New York State Dept. of Environmental Conservation" | verified by JC, 3 Dec 2026: records of public acts (regulatory and administrative records), not creative works, so used with attribution as given |
| NYS DEC **Environmental Quality Layers** of the DECinfo Locator map (REGULATORY) | DEC permits, registrations, listings, plans, hearings, orders and water body assessments **inside** each New York model (no 2 km buffer), as pins, stream lines and tinted areas, off by default, screen only, never printed. Left out: remediation sites and wells (already drawn from the sources above), water wells (can mark private homes) and municipal stormwater areas. Owner, operator, contact and phone fields are never requested; storage registered to a private resident and orders naming an individual are dropped, and a site name that is not plainly an organisation is withheld. Two chemical storage records that DEC places in the wrong town are dropped (7-000212, Camillus; Aquatech, Beacon) | `gisservices.dec.ny.gov/arcgis/rest/services/dil/<service>/MapServer`, the services behind `gisservices.dec.ny.gov/gis/dil/`: `dil_env_monitoring` layers 0 Priority Waterbody List - Lakes, 1 Priority Waterbody List - Estuaries, 2 Priority Waterbody List -Streams, 4 Clean Water Plans, 9 Aquatic Biological Monitoring, 7 Community Air Quality Screening Reports; `dil_permits_and_regs` layers 4 Air Permits Title V, 5 Air Permits State, 3 Air Facility Registrations, 22 Petroleum Bulk Storage Facility, 24 Chemical Bulk Storage Facility, 23 Major Oil Storage Facility, 8 Active Landfills - Permits, 12 Inactive Solid Waste Landfills, 10 Regulated Transfer Facilities, 13 Construction and Demolition Debris Handling and Recovery Facilities, 15 Recyclables Handling and Recovery Facilities, 16 Vehicle Dismantling Facilities, 17 Scrap Metal Processors, 19 Wastewater Facility (SPDES), 21 Multi-Sector General Permits (MSGP), 28 Water Withdrawal Annual Reports, 30 Dams; `dil_cleanup` layers 0 Environmental Easements, 5 Sediment Caps, 6 Sediment Caps; `dil_pub_involvement` layers 0 Potential Environmental Justice Area (PEJA) Communities; `dil_legal_info` layers 0 DEC Hearings, 1 Orders of Consent. Read 11 Dec 2026 by `providers/dec_environment.py` | No licence text found in the service metadata | "New York State Department of Environmental Conservation, DECinfo Locator" | used under DEC's licensing conditions, on JC's decision of 11 Dec 2026 |
| NYS **Public Tax Parcels** (NYS ITS Geospatial Services; publication May 2026) | the tax parcels named in an application, as candidate red lines (use waits on JC's 0c sign-off; never captioned as an application boundary). Only identifiers, class, use, acres and parcel address are requested; owner names, mailing addresses, values and house details are never fetched, and responses are scrubbed again before caching | `nysgeohub.ny.gov/arcgis/rest/services/Parcels/NYS_Tax_Parcels_Public/FeatureServer` (layer 1 parcels, layer 0 counties included), checked 3 Dec 2026. The address in the brief (`gisservices.its.ny.gov/.../NYS_Tax_Parcels_Public`) answers "Service ... not started"; gis.ny.gov/parcels links to the nysgeohub service. Public counties include Onondaga, Tompkins, Erie, Albany and St Lawrence; **Herkimer (Ilion) is not**, and needs the county's own GIS | **No licence stated.** Service: counties "gave NYS ITS Geospatial Services permission to share this data with the public"; copyright text: "Contributing counties, NYS Office of Information Technology Services Geospatial Services and NYS Department of Taxation and Finance’s Office of Real Property Tax Services (ORPTS)." | as the copyright text | verified by JC, 3 Dec 2026: records of public acts (regulatory and administrative records), not creative works, so used with attribution as given |
| FEMA **National Flood Hazard Layer** (REGULATORY) | flood zones (1% and 0.2% annual chance) | **unreachable from here on 3 Dec 2026**: `hazards.fema.gov` and `msc.fema.gov` reset the connection, `www.fema.gov` returns 403; Census and USGS answer normally, so FEMA is refusing this network. Not coded: the brief asks for the endpoint to be confirmed first, and no third-party mirror without JC's say-so | US Government work, public domain (to confirm the credit wording) | to confirm | **held**: needs a US network, or JC's decision on a mirror |

## Trees and canopy (checked 24 Nov 2026)

| Source | Used for | Licence | Attribution | Status |
|---|---|---|---|---|
| Scottish Public Sector LiDAR **DSM** (same bucket and tiles as the DTM) | canopy height = DSM − DTM: tree positions and heights | OGL v3.0 | Per programme, from each data.gov.uk record: Phase 1 "Crown copyright Scottish Government, SEPA and Scottish Water (2012)"; Phase 2 "Copyright Scottish Government and SEPA (2014)"; Phase 3 "Crown copyright Scottish Government, SEPA and Fugro (2020)"; Phases 4–6 "Crown copyright Scottish Government and Fugro (2020)" | checked; national programme 2025 record not found (404): **to verify** |
| Scottish Public Sector LiDAR **DSM** (same bucket and tiles) | trees and buildings in **eye-level views**, 2 m grid, baked in `<site>.eyelevel.json.gz` for 26 of 27 Scottish sites (none at killean-cowal) | OGL v3.0 | Surface model: Scottish Government LiDAR. Contains public sector information licensed under the Open Government Licence v3.0 | as the row above |
| Scottish Public Sector LiDAR **point clouds** (LAZ; same bucket), Phases 3 to 6 only | the height where each tree's crown begins, in **eye-level views** of the Scottish sites with a surface survey. The points are read while baking and are not stored or redistributed | OGL v3.0 | as the LiDAR DSM row above | Phase 2 point clouds are not under the OGL and are not read |
| Copernicus DEM GLO-30, 40 m grid to about 10 km | horizon of **eye-level views**, all 32 sites | Copernicus DEM licence | as the Copernicus row under Sources | to verify, as there |
| Landscape Institute **TGN 06/19**, *Visual Representation of Development Proposals* | guidance cited in captions, method notes and `web/method.html` | © Landscape Institute | cited by title only; no text or figure is redistributed | not data |
| Meta / WRI High Resolution Canopy Height Maps v1 (1 m; `dataforgood-fb-data` on AWS) | canopy height **fallback only**, where no LiDAR DSM exists | CC BY 4.0 (AWS Open Data Registry entry) | "Meta and World Resources Institute (WRI) - 2024. High Resolution Canopy Height Maps (CHM). Source imagery for CHM © 2016 Maxar." | checked |
| National Forest Inventory Scotland **2025** (Forestry Commission; ArcGIS FeatureServer `National_Forest_Inventory_Scotland_2025`) | woodland type (interpreted forest type, IFT_IOA) | OGL | "© Forestry Commission copyright. Contains Ordnance Survey data © Crown copyright and database right 2026." | checked |
| Native Woodland Survey of Scotland (Scottish Forestry; FeatureServers `Native_Woodland_Survey_of_Scotland` and `NWSS_Species_Structures`) | native woodland type and species proportions | OGL v3.0 | Contains public sector information licensed under the Open Government Licence v3.0 (Scottish Forestry). Older NWSS layers also carry an Ordnance Survey notice: **to verify** for the services used | licence checked; OS notice to verify |

## Reference figures for 3D symbols (checked 25 Nov 2026)

Figures quoted, with their source, where OpenStreetMap gives no size; each is labelled "assumed" or "curated" in the manifest and caption.

| Source | Used for | Status |
|---|---|---|
| Telcontar, *British pylon series* (telcontar.net/Power/pylons/series) | default lattice tower heights by voltage | factual figures cited; checked |
| National Grid, "What is a pylon?" | 400 kV pylons "typically up to 50 metres" | cited |
| Electricity North West, ES400W2 *Wood Poles* (Issue 10, Aug 2024) | wood-pole lengths (9–24 m) and planting depths; our default length is a choice within its classes | cited; default lengths are assumptions |
| Renewable Energy Planning Database (DESNZ, July 2026 extract; OGL) | identifying wind projects and planning references | used for identification only |
| Fife Council planning register (11/04794/EIA amendment) | Gevens turbine tip height and rotor | cited in the site record |
| energymap.co.uk (third-party) | Tod Hill turbine hub and rotor | **to verify** against Falkirk P/11/0326/FUL |

## Imagery (checked 24 Nov 2026; EOX 2025 is the only satellite drape; OSM land cover and contours are the other surfaces)

The tool's exports (PNG, GIF, offline HTML) are forwarded freely, so imagery
must allow embedding in exported files and redistribution by end users.

| Source | Licence | Browser use | In redistributed exports | Resolution | Verdict |
|---|---|---|---|---|---|
| EOxCloudless **2016** (tiles.maps.eox.at, layer `s2cloudless_3857`) | CC BY 4.0 | yes; no key; CORS ok; fair use | yes, attribution visibly embedded | 10 m (imagery from 2016–17) | **not offered** (removed by JC, 24 Nov 2026) |
| EOxCloudless **2018–2025** (`s2cloudless-2025_3857` etc.) | CC BY-NC-SA 4.0 | yes; no key; CORS ok; non-commercial apps only | yes, with attribution + CC BY-NC-SA notice; recipients bound by NC and ShareAlike; EOX counts government/agency use as commercial | 10 m | **current imagery, with conditions** |
| Copernicus Sentinel-2 (raw scenes) | EU Copernicus legal notice: free, full and open, incl. distribution | via AWS COGs (CORS ok) but single, often cloudy scenes | yes; "Contains modified Copernicus Sentinel data [year]" | 10 m | possible later; more engineering |
| Esri World Imagery | proprietary (Esri Master Agreement E204) | works without a key, but keyless use not expressly permitted | static images arguably for account holders; embedding tiles in forwarded HTML doubtful; open licensing of exports conflicts with B.1(k) | ~0.3 m | **not for exports** |
| APGB / Getmapping / Digimap | public-sector / educational licences | — | no redistribution | 12.5–25 cm | not usable |
| Mapbox, Google, Bing/Azure | proprietary | key required | storage and redistribution prohibited | sub-metre | not usable |
| OpenAerialMap (CC BY 4.0) | CC BY 4.0 | yes | yes | 2–5 cm, tiny patches only (8 in the central belt, none at the sites) | not useful here |
| Landsat (USGS / NASA GIBS) | public domain | yes | yes | 30 m | too coarse |

Attribution wording (EOX): "EOxCloudless https://cloudless.eox.at by EOX IT
Services GmbH (Contains modified Copernicus Sentinel data [year])"; links
required in online publications and social media.

No openly licensed sub-metre aerial imagery of the central belt was found.

## Services used by the browser app

| Service | Use | Terms |
|---|---|---|
| OpenStreetMap tiles | background map in the area picker | OSMF Tile Usage Policy (attribution shown; light use) |
| Nominatim | place search, on submit only | Nominatim Usage Policy (max 1 request/s, no autocomplete) |
| Overpass API | features for drawn areas | public instances; polite rate limit (1 request per 1.5 s) |

## Bundled software (web/vendor)

| Library | Version | Licence |
|---|---|---|
| three.js | 0.170.0 | MIT |
| Leaflet | 1.9.4 | BSD-2-Clause |
| fflate | 0.8.2 | MIT |
| earcut | 3.0.1 | ISC |
| @tmcw/togeojson | 5.8.1 | BSD-2-Clause |
| gifenc | 1.0.3 | MIT |

Licence texts are in `web/vendor/licences/`.

## Fonts

| Font | Used for | Licence | Status |
|---|---|---|---|
| Aileron Regular (dotcolon.net), embedded in Pillow | text engraved on the model base | CC0 1.0 (believed) | to verify |
| Inter 4 (400, 700), `web/vendor/fonts/` | web app, captions, cross-sections, offline viewer | SIL Open Font Licence 1.1 | verified (licence text in `web/vendor/licences/inter.LICENSE`) |

## Not integrated: licence unclear (for review)

These sources are listed in the brief but are **not used**. They will stay out of the code
until each licence has been confirmed.

- DESNZ Renewable Energy Planning Database (REPD): believed OGL v3.0, to confirm
- Scottish Vacant and Derelict Land Survey (via the Spatial Hub)
- Coal Authority / Mining Remediation Authority mining data
- Canmore records (the National Record of the Historic Environment). HES's designations are used under the OGL: see "Site layers" below
- Local development plan allocations (Spatial Hub)
- OS Terrain 50 (OGL v3.0, believed; not yet needed)
- PeeringDB: its Acceptable Use Policy forbids reproducing the data without permission. A request is drafted, not sent (`docs/sources-stage0/peeringdb-permission-request.md`)
- TeleGeography submarine cables: the map pictures are CC BY-SA 4.0, but the data is sold under an annual licence
- FCC Broadband Data Collection: refused scripted requests; the location fabric is licensed to CostQuest
- National Library of Scotland maps through MapTiler: MapTiler's terms do not allow a baked copy. Needs written permission from the library
- VIIRS night lights from EOG (paid for scripted use since June 2026) and the World Bank's open copy (conflicting licence statements). NASA's Black Marble is used instead: see "Site layers" below
- SSEN and New York utilities' hosting capacity maps: no licence to reuse is stated

## Site layers (seven-layers brief, Dec 2026)

Screen and artefact only; the print never reads them. Each request's URL, layer, licence and date are in the bundle's own
`sources`. Reports with every endpoint, field and check: `docs/sources-stage0/`.

| Source | Used for | Licence, as stated | Attribution shown | Status |
|---|---|---|---|---|
| NatureScot WFS: SSSI, SAC, SPA, Ramsar, NNR, NCO | nature designations | Open Government Licence v3.0 | "Contains NatureScot information licensed under the Open Government Licence v3.0." | checked 21 Dec 2026; wording to verify |
| NatureScot WFS: Local Nature Reserves | nature designations | OS OpenData licence | as above | **to verify** (wording) |
| NatureScot: Ancient Woodland Inventory (provisional) | ancient woodland | OS OpenData licence | "Copyright NatureScot. Contains Ordnance Survey data © Crown copyright and database right 2026." | checked 21 Dec 2026 |
| NatureScot and James Hutton Institute: Carbon and Peatland Map 2016 | peat class drape (MODELLED) | Non-Commercial Government Licence: marked `nonCommercial` | "© SNH and JHI" | checked 21 Dec 2026; non-commercial use only |
| Scottish Government: National Scenic Areas | nature designations | Open Government Licence v3.0 | "© Scottish Government, contains Ordnance Survey data © Crown copyright and database right 2026" | checked 21 Dec 2026 |
| Historic Environment Scotland designations: listed buildings, scheduled monuments, gardens, battlefields, World Heritage Sites, conservation areas | heritage designations | Open Government Licence v3.0 | HES's own sentence, in `providers/heritage.py` | checked 21 Dec 2026. Conservation areas may be out of date (HES's warning, shown) |
| USGS PAD-US 4.1 | protected areas, New York (GAP status 1 to 3) | US Government work | "U.S. Geological Survey, PAD-US 4.1" | checked 21 Dec 2026. Easement names and holders are never kept |
| NYS DEC informational and previously mapped wetlands | wetlands, New York | none stated | "New York State Department of Environmental Conservation" | no licence text found; used under DEC's licensing conditions, on JC's decision of 11 Dec 2026, extended to this layer by JC on 23 Dec 2026. The informational map is labelled MODELLED |
| USFWS National Wetlands Inventory | wetlands, New York | US Government work; wording not found | "U.S. Fish and Wildlife Service, National Wetlands Inventory" | **to verify** (wording) |
| NPS National Register of Historic Places | heritage, New York | none stated by the service | "National Park Service" | **to verify**. Restricted, archaeological, burial and Native American listings are never kept |
| Scottish Government: SIMD 2020v2 | deprivation drape and ranks | Open Government Licence v3.0 | "Copyright Scottish Government, contains Ordnance Survey data © Crown copyright and database right 2021" | checked 21 Dec 2026. The next SIMD is due 28 January 2027 |
| National Records of Scotland: mid-2024 small area population; 2022 data zone boundaries | population within 1, 2 and 5 km (MODELLED) | Open Government Licence v3.0 | "Copyright National Records of Scotland, contains Ordnance Survey data © Crown copyright and database right 2026" | checked 21 Dec 2026; the boundary service's own wording **to verify** |
| North Ayrshire Council: community councils | council areas, North Ayrshire sites only | Open Government Licence v3.0 | "Contains OS data © Crown copyright and database right 2017" | checked 21 Dec 2026 |
| Improvement Service: Community Council Boundaries - Scotland | community council boundary, name and stated status at the 27 Scottish sites. The file holds no contact details and none are added | Open Government Licence v3.0; needs a free Spatial Hub account. JC accepted the terms and downloaded the file, dated 1 Aug 2026, on 23 Dec 2026 | "Data provided by Improvement Service" | checked 23 Dec 2026; read from `COMMUNITY_COUNCILS_GEOJSON`, and the national file is not redistributed |
| Scottish Government LiDAR point clouds | thinned survey points for the Point Cloud style (`<site>.points.bin.gz`) at 24 Scottish sites | Open Government Licence v3.0 | "Contains public sector information licensed under the Open Government Licence v3.0. Scottish Government LiDAR" | checked 23 Dec 2026; no file for `blackdog`, `chapelcross` or `killean-cowal`, and none in New York |
| NYSERDA: Disadvantaged Communities 2023, Version 1.0 | designation drape, New York | OPEN-NY Terms of Use | "NYSERDA and the Climate Justice Working Group, via data.ny.gov" | checked 21 Dec 2026. Superseded in February 2025, and labelled so |
| U.S. Census Bureau: ACS 2020–2024 table B01003, block groups, municipal boundaries | population and towns, New York | US Government work | "U.S. Census Bureau" | checked 21 Dec 2026 |
| OpenStreetMap, through Overpass | substations, data centres, telephone exchanges | Open Database Licence 1.0 | "© OpenStreetMap contributors, ODbL." | checked 21 Dec 2026. The date of the map data is in each bundle: June 2026 for Scottish data centres and exchanges |
| NESO: TEC register; Embedded Register | connection queue, Scotland (REPORTED) | NESO Open Data Licence | in `providers/grid_uk.py` | checked 21 Dec 2026; customer names never kept |
| SP Energy Networks: grid supply point areas; LTDS Appendix 6 | supply area and past-year connection offers | CC BY 4.0 | in `providers/grid_uk.py` | checked 21 Dec 2026. Its "Shared Data Licence" datasets are not used |
| NYISO Interconnection Queue workbook | connection queue, New York (REPORTED) | © NYISO: facts only (JC, 3 Dec 2026) | "facts from the NYISO Interconnection Queue workbook, 11 December 2026" | checked 21 Dec 2026; the workbook is not redistributed |
| Ofcom: Connected Nations 2026, output areas and local authorities | gigabit-capable drape (REPORTED) | Open Government Licence, version not stated | "Contains Ofcom data (Connected Nations 2026), Open Government Licence" | **to verify** (version and wording) |
| National Records of Scotland: 2022 output area boundaries | the areas of that drape | Open Government Licence v3.0 | "Copyright National Records of Scotland, contains Ordnance Survey data © Crown copyright and database right 2026" | wording **to verify** |
| NASA Black Marble VNP46A4 v002, 2012 to 2025 | night lights | CC0 1.0 | "NASA Black Marble VNP46A4 v002, NASA LAADS DAAC, doi:10.5067/VIIRS/VNP46A4.002" | checked 21 Dec 2026. Credit is asked for, not required. Downloading needs a free Earthdata token, read from `EARTHDATA_TOKEN` by the pipeline only |
| USGS Historical Topographic Map Collection | earliest map, New York | US Government work; no use constraints stated | "U.S. Geological Survey, Historical Topographic Map Collection" | checked 21 Dec 2026 |

Never requested: NatureScot sensitive species, New York Natural Heritage Program rare species, New York SHPO archaeological
sensitivity, and Canmore. Not used: DEC's Potential Environmental Justice Areas (its conditions do not allow
secondary distribution).

## Subsurface geology and coal (added 25 Nov 2026; geology brief, Stage 1)

Outputs that use BGS Geology 50k carry `nonCommercial: true` and an NC notice in the caption, like the EOX satellite layer.

| Source | Used for | Licence | Attribution | Status |
|---|---|---|---|---|
| BGS Geology 50k (WMS `BGS_Detailed_Geology`, version 9.25, released 31 Mar 2025) | bedrock, superficial, artificial ground and mass movement along the slab walls | JC holds a BGS licence for non-commercial use, which covers this project | Contains British Geological Survey materials © UKRI <year> | licence held by JC; **non-commercial only** |
| BGS minerals WMS: `Shallow.Coal` | opencast coal resource extent at the walls | BGS WMS terms: **to verify** | Contains British Geological Survey materials © UKRI <year> | to verify |
| BGS minerals WMS: `Mines.and.quarries` (BritPits) | pit names, positions (EASTING/NORTHING) and status | BGS WMS terms: **to verify** | Contains British Geological Survey materials © UKRI <year> | to verify |
| BGS Borehole Index (ArcGIS REST, `GeoIndex_Onshore/boreholes`) | borehole positions, depths, log links (scanned logs linked, not read) | **to verify** | Contains British Geological Survey materials © UKRI <year> | to verify |
| BGS Mine Plans (OGC API `mine_plans`) | abandonment plan metadata: catalogue number, year, seam names, scan availability | metadata and scans: Mining Remediation Authority terms, **to verify**; link: https://www.miningremediation.co.uk | per MRA terms | to verify |
| Mining Remediation Authority, *Development High Risk Area* (ArcGIS FeatureServer `DevelopmentHighRiskArea`, org `Qn4lKcPDVHNivEyr`) | **not used yet**: found 25 Nov 2026, queryable, 40,186 polygons, last edited 27 Apr 2026 | OGL according to a third-party metadata record (Natural Resources Wales): **to verify** at source | — | not used |
| Mining Remediation Authority, *Mine Entries 2026* and *Mine Entry Zone of Influence 2026* (ArcGIS tile services) | **not used**: PNG tiles only, no attributes or query | — | — | not used |

## Water: supply catchments and surface-water runoff (added 1 Dec 2026; water brief, Stage 1)

Screen and artefact layers only; the print (3MF/STL) never reads them.

| Source | Used for | Licence | Attribution | Status |
|---|---|---|---|---|
| SEPA *Surface Water and Small Watercourses Flood Map* v3.0 (ArcGIS REST `Open/Flood_Maps/MapServer`, layers 3, 4, 5 and 11: high, medium, low and medium + climate change extents) | MODELLED surface-water extents, sampled to a 4 m grid over the model area | OGL v3.0, and OS terms (the maps are built on OS data) | © SEPA <year>; this SEPA product is licensed under the Open Government Licence 3.0. Contains OS data © Crown copyright and database right <year> | checked against the service's own copyright text, 1 Dec 2026 |
| SEPA flood map depth, velocity and velocity direction | **not used**: not in the REST service; only in the national geodatabases, which this project does not download | — | — | not used |
| Scottish Water *Water Supply Catchments* (ArcGIS FeatureServer `SW_Water_Supply_Catchments_Public_(view)`, org `SClJFeTjrkPbtMzT`) | catchment boundaries and plant codes (`PlantNumber`); the layer has no works names | data.gov.uk summary: "Licence: not set"; ISO metadata: OGL | Water supply catchments: Scottish Water | **confirmed by JC, 20 Dec 2026**: OGL |
| Scottish Water *Sewer Catchments* and *Septic Tanks* (same org, public views) | **cached only**, for a later stage; not drawn or bundled | as above; **to verify** (the 20 Dec 2026 confirmation covered the supply catchments only) | — | not used |

## Pollution: SPRI releases and NAEI gridded emissions (added 2 Dec 2026; pollution brief, Stage 1)

Screen and artefact layers only; the print (3MF/STL) never reads them. SPRI is REPORTED by operators; NAEI is MODELLED. The two are kept apart and never combined. Licences confirmed by JC on 20 Dec 2026; the "licence to verify" note no longer shows in captions. If a bundle's `licence_status` ever says "to verify" again, the caption shows the note.

| Source | Used for | Licence | Attribution | Status |
|---|---|---|---|---|
| SEPA *Scottish Pollutant Release Inventory*, yearly "Full data" workbooks for 2020, 2021, 2022, 2023 and 2025 (beta.sepa.scot SPRI publications page; 2024 was published only as an interactive dashboard, with no full-data file) | REPORTED site positions (BNG), operator, activity, and releases to air, water and waste water (kg; radioactive in MBq) and off-site waste transfers (tonnes), by year | no statement on the workbooks or the publications page; SEPA's SPRI ATOM feeds (2018) say OGL | Scottish Pollutant Release Inventory: © SEPA | **confirmed by JC, 20 Dec 2026**: OGL |
| SEPA authorised sites (ArcGIS REST `Open/Utility_and_Governmental_Services/MapServer`: "Industrial Activities - Permit", "Waste - Permit", "Water - Permit", "Radiactive Substances - Permit"; ids 420, 416, 414, 422 on 2 Dec 2026, looked up by name) | regime and authorisation number for SPRI sites (joined by name within 500 m: there is no shared key); industrial permits with no SPRI return | service copyright text "© Scottish Environment Protection Agency" | Authorised sites: © SEPA | **confirmed by JC, 20 Dec 2026**: used with attribution |
| UK *National Atmospheric Emissions Inventory*, 1 km gridded emissions, NAEI 2024 submission, year 2024 (zip per pollutant from `naei.energysecurity.gov.uk/data/maps/download-gridded-emissions/24/<pollutant>/2024`) | MODELLED total emissions per 1 km cell for NOx, PM2.5, PM10, SO2, NH3, NMVOC and CO2 (as carbon), clipped to each model plus one cell; sector grids cached only | the zip's licence note: Great Britain downloads under the OGL; derived from OS, Royal Mail and ONS data under the PSMA | NAEI gridded emissions: © Crown copyright (DESNZ), OGL. Contains OS data © Crown copyright and database right <year> | **confirmed by JC, 20 Dec 2026**: OGL |
