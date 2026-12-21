# Layer G (heritage designations): Stage 0 sources report

Checked with live requests on 21 December 2026. "Envelope" means the site's `model_bbox` plus 1,600 m on each side. No login or key is needed for any source here.

## Where the brief needs correcting

| Brief | Found |
|---|---|
| "Check where conservation areas are published" | Historic Environment Scotland (HES) publishes a national set, compiled from local authorities. It is in the same REST service and downloads as the other designations. |
| Listed buildings are points | There is also a boundaries layer (polygons) covering some listed buildings. |
| HES by download, WFS or Atom | HES also runs an open ArcGIS REST service, which fits `providers/arcgis.py` directly. |
| NRHP | It works, but it is a national index with approximate positions: "circumscribed" polygons and points built from nomination coordinates. |

## Scotland: Historic Environment Scotland

- Base: `https://inspire.hes.scot/arcgis/rest/services/HES/<service>/MapServer/<id>`. Methods: REST query; also WFS and zip. Formats: JSON, GeoJSON, PBF.
- CRS is EPSG:27700, except Historic Marine Protected Areas (EPSG:4326).
- `HES/HES_Designations/MapServer` holds all eight layers in one service: 0 listed buildings, 1 historic MPAs, 2 conservation areas, 3 battlefields, 4 gardens, 5 scheduled monuments, 6 World Heritage Sites, 7 listed building boundaries.
- `CANMORE` is a separate folder on the same server. It stays out of scope, so the provider must use fixed service names.

### Licence

HES portal terms (`https://portal.historicenvironment.scot/termsandconditions`, "Spatial Downloads"): all spatial downloads except Historic Landuse Assessment are "available for use under the Open Government Licence". The attribution to use is:

> Contains Historic Environment Scotland and OS data © Historic Environment Scotland and Crown Copyright and [database right] (year), licensed under the Open Government Licence v3.0.

- The ISO metadata for scheduled monuments, battlefields and gardens also states OGL v3.0. The records for listed buildings, conservation areas and World Heritage Sites give an attribution but leave the licence field empty. For those three, rely on the portal terms.
- The ISO records word the attribution differently ("…© Historic Environment Scotland - Scottish Charity No. SC045925 © Crown copyright and database right [year]"). The portal wording is the current page and is recommended.
- The WFS capabilities say "OS Derived data" under AccessConstraints. That is a note on origin, not a licence, but it should be recorded.

### Layers, fields and dates

"File date" is the Last-Modified header of the matching zip at `https://inspire.hes.scot/AtomService/DATA/`.

| Layer (service/id) | Fields | Zip, file date | Page size |
|---|---|---|---|
| `Listed_Buildings/0` points | DES_REF, DES_TITLE, CATEGORY, GROUPCAT, DESIGNATED, AMENDED, LINK, LOCAL_AUTH, PARBUR, ENT_REF, ENT_TITLE, PRECISION, ACCURACY, X, Y, CREATED, UPDATED, CLASS, LEGISLATIO, NAT_PARK, COMPILER | `lb_scotland.zip` 6.6 MB, 2026-12-17 | 5,000 |
| `Listed_Buildings/1` boundaries | mostly as above, plus CAP_SCALE, AREA; no ENT_ fields | same zip (contents not opened) | 5,000 |
| `Scheduled_Monuments/0` | DES_REF, DES_TITLE, CATEGORY (e.g. "Roman: fort"), DESIGNATED, AMENDED, LINK, PARISH, LOCAL_AUTH, AREA, PRECISION, ACCURACY | `sam_scotland.zip` 11.9 MB, 2026-12-17 | 10,000 |
| `Gardens_and_Designed_Landscapes/0` | DES_REF, DES_TITLE, DESIGNATED, AMENDED, LINK, LOCAL_AUTH, AREA | `gdl_scotland.zip` 1.1 MB, 2026-12-17 | 1,000 |
| `Battlefields_Inventory_Boundary/0` | as gardens, plus Creator | `battlefields_scotland.zip` 0.3 MB, 2026-12-17 | 1,000 |
| `World_Heritage_Sites/0` | DES_REF, DES_TITLE, LINK, CREATED, UPDATED (no DESIGNATED) | `WHS.zip` 0.2 MB, 2024-10-23 | 1,000 |
| `Conservation_Areas/0` | DES_REF, DES_TITLE, DESIGNATED, REDESIG, LOCAL_AUTH, COMPILER, LINK, AREA_HA | `ca_scotland.zip` 2.3 MB, 2026-03-11 | 1,000 |
| `Historic_Marine_Protected_Areas/0` | DES_REF, DES_TITLE, DESIGNATED, LINK, LON, LAT | `HMPA_scotland.zip` 44 KB, 2026-12-17 | 1,000 |

Notes for the parser:

- `DESIGNATED` is epoch milliseconds in most layers but a plain **year** (e.g. 1993) in conservation areas. Values before 1970 are negative.
- Empty text comes back as a single space.
- `LINK` goes to the HES record page (`https://portal.historicenvironment.scot/designation/<DES_REF>`; two were opened and work). In the conservation area row sampled it goes to the council's web page instead.
- HES says the conservation areas set "may not contain the most recent data and its accuracy is not guaranteed", and that the local authority should be asked for the current position. The caption should say so.

### Counts in the envelope

| Layer | ravenscraig | cockenzie | killean-cowal | hunterston |
|---|---|---|---|---|
| Listed buildings (points) | 69 | 149 | 29 | 13 |
| of which A / B / C | 5 / 29 / 35 | 20 / 53 / 76 | 0 / 12 / 17 | 1 / 8 / 4 |
| Listed building boundaries | 1 | 1 | 0 | 0 |
| Scheduled monuments | 2 | 8 | 2 | 5 |
| Gardens and designed landscapes | 2 | 2 | 1 | 0 |
| Battlefields | 0 | 2 (Pinkie, Prestonpans) | 0 | 0 |
| World Heritage Sites | 0 | 0 | 0 | 0 |
| Conservation areas | 1 | 4 | 1 | 0 |
| Historic MPAs | 0 | 0 | 0 | 0 |

Expected size per site, all layers, uncompressed: about 120 KB (ravenscraig), 320 KB (cockenzie), 175 KB (killean-cowal), 55 KB (hunterston).

## New York: National Register of Historic Places

- Endpoint: `https://mapservices.nps.gov/arcgis/rest/services/cultural_resources/nrhp_locations/MapServer`, layer 0 points and layer 1 polygons. EPSG:4326, 2,000 a page.
- Fields (both layers): NRIS_Refnum, RESNAME, ResType, Address, City, County, State, Vicinity, CertDate, MultiName, NumCBldg, NumCSite, NumCStru, NumCObj, Is_NHL, BND_TYPE, BND_OTHER, IS_EXTANT, EXTANT_OTH, CREATEDATE, EDIT_DATE, MAP_METHOD, MAP_MTH_OT, SOURCE, SRC_DATE, SRC_SCALE, SRC_ACCU, SRC_COORD, ORIGINATOR, CONSTRANT, CR_ID, GEOM_ID, PROPERTY_ID, STATUS, NARA_URL. (`CONSTRANT` is the publisher's spelling.)
- Dates: the one local record was created and edited on 2026-08-07, from a source dated 2026-03-01.
- Size of the set: 74,636 points and 22,905 polygons nationally; 4,899 and 1,714 in New York. `State` is written "NEW YORK".
- Licence: the service states no licence. The NPS disclaimer page says material created by NPS is "generally considered in the public domain" unless otherwise indicated, and asks for a citation or acknowledgement. Suggested credit: "National Park Service, National Register of Historic Places".
- Use limit in the data: provided "for general reference"; it does not replace Section 106 review.

### Restricted locations

The service says it covers "NON-SENSITIVE OR RESTRICTED" properties, which reads ambiguously. The NPS download page says plainly that the data comes from the **unrestricted** register. However, 6 polygons nationally have the address "Address Restricted". They were counted, not retrieved. The provider must exclude them in the query.

### Counts in the envelope

| Layer | cayuga-lansing | tonawanda-coke |
|---|---|---|
| Points | 0 | 0 |
| Polygons | 0 | 1 (Wood and Brooks Company Factory Complex, ref. 100009162) |
| Points / polygons in a wider box (model plus 6.6 km) | 5 / 1 | 64 / 20 |

Expected size per site: 4 to 6 KB per layer.

The one local polygon is a "circumscribed polygon" whose vertices "may not represent the precise resource location". Label the positions as approximate.

## Recommended for the build

**Scotland**: `arcgis.Client.query("https://inspire.hes.scot/arcgis/rest/services/HES/<service>/MapServer/<id>", bng_envelope(bbox, 1600))`, in and out SR 27700, `page=1000`, for:

`Listed_Buildings/0`, `Listed_Buildings/1`, `Scheduled_Monuments/0`, `Gardens_and_Designed_Landscapes/0`, `Battlefields_Inventory_Boundary/0`, `World_Heritage_Sites/0`, `Conservation_Areas/0`, `Historic_Marine_Protected_Areas/0`.

Fields: `DES_REF, DES_TITLE, CATEGORY, DESIGNATED, AMENDED, LINK, LOCAL_AUTH`, dropping those a layer lacks. An unknown field name is an ArcGIS error, so set the list per layer.

**New York**: the same client with `in_sr=4326`, `out_sr=4326` on layers 0 and 1, with

```
where=Address IS NULL OR Address NOT LIKE '%Restricted%'
outFields=NRIS_Refnum,RESNAME,ResType,City,County,CertDate,Is_NHL,BND_TYPE,MAP_METHOD,NARA_URL
```

This clause was run at both sites and keeps the one polygon at tonawanda-coke. Join points and polygons on `NRIS_Refnum`, so a property in both is drawn once.

**Nearest of each type**: the same queries with a 5 km margin on the site boundary box, then true distances.

## Blocked or for JC to decide

Nothing blocks the build.

1. **Conservation areas**: include them, with HES's currency warning in the caption? Recommended.
2. **Historic MPAs**: not in the brief. None at the four Scottish test sites. Include for completeness at coastal sites, or leave out?
3. **NRHP record link**: `NARA_URL` was empty in the local record, and no other record-page link was verified.
4. **NRHP on or near Nations' land**: the tiered rule bars burial and cultural places. `ResType` alone will not identify these, so names need a check by eye for each New York site.
5. **DATA_LICENCES.md** lists "Historic Environment Scotland / Canmore records" as not integrated. That row needs splitting, so that only Canmore stays there.
