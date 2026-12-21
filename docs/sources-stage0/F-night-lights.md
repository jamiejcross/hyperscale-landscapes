# Stage 0 sources report: F, night lights (VIIRS)

Checked 21 Dec 2026. "Slab plus apron" is each site's `model_bbox` plus 1,600 m on every side. Radiance is in nW/cm²/sr.

## Summary

| Source | Works today? | Years | Licence | Verdict |
|---|---|---|---|---|
| NASA Black Marble VNP46A4 v002 | Catalogue yes; download needs a free Earthdata login | 2012–2025 | CC0 | **Recommended** |
| EOG VNL v2.1 / v2.2 annual | Login needed; scripted access is now for paid subscribers | 2012–2024 (from Google's catalogue, not EOG's own listing) | CC BY 4.0 | Not recommended |
| World Bank "Light Every Night" (AWS) | Yes, no login; windowed read tested | Monthly, Jan 2012 to Jun 2025, with gaps | Publisher's statements conflict | Fallback |

## Contradictions with the brief

1. **EOG scripted downloads are no longer free.** EOG's registration page says: "Effective June 1 2026 EOG is limiting programmatic access via OpenID Client to paid subscribers." Non-commercial users pay "a nominal fee"; the amount was not found. The brief assumed a free account and a token would do.
2. **No open, no-login copy of the EOG annual composites was found.** The AWS bucket holds monthly composites, so annual values would be our own calculation.
3. **Black Marble is stated as CC0**, slightly more specific than the brief's "public domain".

## 1. NASA Black Marble: VNP46A4 and VJ146A4

| Item | VNP46A4 (Suomi-NPP) | VJ146A4 (NOAA-20) |
|---|---|---|
| Version and DOI | 002, doi:10.5067/VIIRS/VNP46A4.002 | 002, doi:10.5067/VIIRS/VJ146A4.002 |
| Years over Scotland | 2012–2025 (14 files) | 2018–2025 (8 files) |

| Item | Finding |
|---|---|
| Search, no login | `GET https://cmr.earthdata.nasa.gov/search/granules.umm_json?collection_concept_id=C3860065683-LAADS&point=<lon>,<lat>&page_size=30` |
| Download | `https://data.laadsdaac.earthdatacloud.nasa.gov/prod-lads/VNP46A4/<file>.h5`. Without a login it redirects (302) to Earthdata Login. The LAADS archive and OPeNDAP addresses do the same |
| Format | HDF5 (HDF-EOS), 10° × 10° tiles, 2,400 × 2,400 cells |
| Grid | 15 arc-second linear latitude/longitude |
| Tiles needed | Two: `h17v03` for all 27 Scottish sites, `h10v04` for all five New York sites |
| File sizes | Scotland 97–112 MB a year, 1.44 GB for 14 years. New York 147–170 MiB a year, about 2.3 GB for 14 years |
| Production dates | Scottish tile: 2012–2024 made March to June 2025; 2025 made 17 March 2026 |
| Licence | NASA Earthdata data use page: unless marked otherwise, data from a NASA-led mission "are licensed as Creative Commons Zero (CC0)". The catalogue record marks the product free and open |
| Attribution | Not required, but NASA strongly urges citation. Suggested: "NASA Black Marble VNP46A4 v002, NASA LAADS DAAC, doi:10.5067/VIIRS/VNP46A4.002" |

**Fields** (Black Marble User Guide v2.0, 2024). Radiance composites are split by view angle (`AllAngle`, `NearNadir`, `OffNadir`) and by `Snow_Free` or `Snow_Covered`. Each has a `_Num` (observation count), `_Quality` and `_Std` companion. The one to use is `AllAngle_Composite_Snow_Free`; fill value −999.9.

**Points for the caption:**

- The user guide says composite values below 0.5 are set to zero, so a zero means "below the threshold", not "dark".
- Moonlight and atmospheric effects are corrected, and aurora-affected pixels are gap-filled. Aurora matters at Scottish latitudes.

I could not open a data file, because that needs a login. Values at the sites, and whether every cell is filled at 55–57° N, are not verified.

## 2. EOG VNL annual composites

| Item | Finding |
|---|---|
| Endpoint | `https://eogdata.mines.edu/nighttime_light/annual/v21/` and `/v22/`. The v22 and parent addresses redirected to a login page; v21 was not tested separately |
| Years | EOG's own listing is behind the login. Google Earth Engine lists v2.1 for 2012–2021 and v2.2 for 2022–2024 |
| Format | Gzipped global GeoTIFF, EPSG:4326, 15 arc-second. Each file would have to be downloaded whole. Sizes not found |
| Bands | average, average-masked, cf_cvg, cvg, max, median, median-masked, min |
| Licence | EOG licence PDF (last modified 10 Nov 2026) names "VIIRS nighttime lights (VNL)" as CC BY 4.0 |
| Attribution | "This product was made utilizing (name the appropriate EOG data product) data produced by the Earth Observation Group, Payne Institute for Public Policy, Colorado School of Mines." Short form: "Source: EOG, Colorado School of Mines." Large graphics should carry the EOG logo |
| Citation | Elvidge et al. 2021, *Remote Sensing* 13(5):922, doi:10.3390/rs13050922 |

- **Method change.** EOG's readme says v2.2 combined Suomi-NPP with three NOAA-20 months for 2022, because of a satellite fault. This is a break in the series.
- **Google Earth Engine** also hosts these composites and describes them as public domain, which conflicts with EOG's CC BY 4.0. I did not test access; use there would be under Google's terms.

## 3. World Bank "Light Every Night" (AWS Open Data)

| Item | Finding |
|---|---|
| Endpoint | `https://globalnightlight.s3.amazonaws.com/composites/<sat>_<yyyymm>_<rp2 or ops>/…avg_rade9.tif`, with a matching `…n_cf.tif` for the clear-night count |
| Login | None |
| Format | Tiled GeoTIFF with overviews, LZW, 256-pixel blocks, float32 and uint16, EPSG:4326, 15 arc-second. Files are 2.7–5.1 GB (radiance), so read by window only |
| Versions | `slexcl` leaves out stray-light data; `slcorr` corrects it. File names for October 2024 differ (`ecmcfg`, `ecmslcfg`) |
| Suomi-NPP gaps | 2014-03, 2021-08, 2022-06, 2022-08. Nothing after June 2025 |
| NOAA-20 | June 2023 to June 2025, without August 2023 |
| Licence | **Unclear.** The AWS registry says "World Bank Open Database License (ODbL)" but links that to CC BY 4.0. The bucket's catalogue file says MIT |
| Documentation | The registry and readme describe nightly images to 2020. I found no description of the `composites/` folder, its maker or its method |
| Attribution | Registry form: "World Bank - Light Every Night was accessed on DATE from https://registry.opendata.aws/wb-light-every-night" |

### Windowed read test

I read 12 months of Suomi-NPP and averaged them, weighting by clear nights.

| Test | Transfer | Time |
|---|---|---|
| 2 sites, 2024, `slexcl` | 9.2 MB | 23 s |
| All 32 sites, 2024, `slcorr` | 28.4 MB | 70 s |

At that rate, 2012–2024 for all sites would be about 370 MB, or 12 MB per site. That is an estimate.

| Site | Grid (rows × columns) | Year, version | Minimum | Median | Maximum | Centre cell | Clear nights (median) |
|---|---|---|---|---|---|---|---|
| ravenscraig | 11 × 25 | 2013, `slexcl` | 6.66 | 23.63 | 62.92 | 23.55 | 79 |
| ravenscraig | 11 × 25 | 2024, `slexcl` | 3.91 | 14.55 | 70.14 | 17.63 | 51 |
| ravenscraig | 11 × 25 | 2024, `slcorr` | 3.67 | 14.33 | 52.99 | 17.08 | 89 |
| cayuga-lansing | 12 × 20 | 2013, `slexcl` | 0.33 | 0.46 | 5.60 | 5.60 | 62 |
| cayuga-lansing | 12 × 20 | 2024, `slexcl` | 0.38 | 0.50 | 1.46 | 1.20 | 49 |

- These are test values, not results to publish. They are not masked for fires, aurora or background.
- **Summer is missing in Scotland.** At ravenscraig `slexcl` had no clear nights from April to August in either year. With `slcorr`, June and July were still empty, and May had two. A Scottish "annual" value is really autumn to spring.
- **Changes over time need care.** VIIRS is insensitive to blue light, so a switch from sodium to LED lamps can look like dimming. This is general knowledge about the sensor, not something tested here.

## Other copies looked at

- **NASA GIBS** (map image service, no login) lists Black Marble and Day/Night Band layers. I read its layer list only. It serves pictures for display, so it is not a substitute for the annual data.
- **Zenodo 17847442**, "2012–2024 global nighttime light annual radiant flux", CC BY 4.0, 274–327 MB a year. A third-party derivative in different units (watts), so not used.
- **Microsoft Planetary Computer**: a search for night-light or VIIRS collections found none.

## Size of the baked layer

A site is about 11–12 rows by 20–26 columns. Fourteen years as float16 is under 9 KB uncompressed, so this could sit in the lazy per-site file at almost no cost.

## Recommended for the build

**Use NASA Black Marble VNP46A4 v002, 2012–2025.** It is a finished annual product from its producer, with one method throughout, a clear licence and free access. EOG now charges for scripted access. The AWS copy has an unclear licence and would make us the author of the annual figures.

1. Query CMR (address above) once for a Scottish point and once for a New York point. Record file name, production date and checksum.
2. Download the 28 files once with `Authorization: Bearer $EARTHDATA_TOKEN`, about 3.8 GB in total. Keep only the site crops afterwards. The header form is the usual Earthdata one and was not tested.
3. Open with rasterio; its build in the project environment includes the HDF5 driver. Work out cell positions from the tile's bounds: 10° ÷ 2,400 cells.
4. Crop `AllAngle_Composite_Snow_Free` and its `_Num` and `_Quality` fields to the slab plus apron. Do not resample.
5. Read the 5 km window for the "maximum within 5 km" figure from the same tile.
6. Use Suomi-NPP for the whole series. Do not mix in VJ146A4.

## Blocked or for JC to decide

1. **Earthdata account.** JC needs to create a free NASA Earthdata account and put a token in `EARTHDATA_TOKEN`. The layer cannot be built as recommended until then. I created no account.
2. **Confirm Black Marble over EOG.** The brief lists EOG first. Choosing EOG means paying for a subscription, or a person downloading files in a browser; whether a free account still reaches the annual files that way is not verified.
3. **If an account is not wanted**, the AWS copy works today. Ask the World Bank contacts to confirm the licence and who made the `composites/` folder first, and label the annual values MODELLED, not DATA.
4. **First check once a token exists:** open the 2012 and 2025 Scottish tiles and confirm that all 27 sites have valid values and enough observations.
5. **Caption wording:** agree a sentence on the 0.5 threshold and on LED lighting.
