# GIS package: what can be shared

**Decided by JC, 23 Dec 2026: share only the cleared layers, each under its own licence.** Built as `hyperscale gis --site <id>`
(`pipeline/hyperscale_landscapes/gis.py`); no package has been published. A GIS package hands over the data itself, which is a bigger step than drawing
it on screen. This is a reading of each publisher's stated terms, not legal advice. Unless a link is given, the source for each row is the record in
[`DATA_LICENCES.md`](../DATA_LICENCES.md).

## Can share, with a credit

| Layer | Terms | Condition |
|---|---|---|
| Terrain (Scottish LiDAR) | Open Government Licence v3.0 (OGL) | Credit line for each survey phase. The 2025 national programme's line is still to verify: leave those tiles out until it is |
| Trees and woodland canopy, positions and heights | OGL v3.0, from the same LiDAR | as above |
| Native woodland survey type of each tree | OGL v3.0 | Ordnance Survey notice to verify |
| National Scenic Areas; SSSI, SAC, SPA, Ramsar, NNR, NCO | OGL v3.0 | NatureScot and Scottish Government credit |
| Heritage designations | OGL v3.0 | Historic Environment Scotland's own sentence |
| Surface-water flood extent (SEPA) | OGL v3.0, on Ordnance Survey data | SEPA and OS credit |
| Deprivation (SIMD 2020v2); population (2022 data zones) | OGL v3.0 | The boundary service's wording is to verify |
| Community councils, North Ayrshire | OGL v3.0 | OS credit |
| Connection queue (NESO) | NESO Open Data Licence | Customer names stay out |
| Supply areas (SP Energy Networks) | CC BY 4.0 | Credit |
| Night lights (NASA) | CC0 1.0 | Credit is asked for, not required |
| Site name, pin and model frame | CC BY 4.0 (this project) | Figures reported by APRS are a separate question: see below |

## Can share, with conditions that affect the whole package

| Layer | Terms | Condition |
|---|---|---|
| Buildings, roads, railways, water, power, land cover, industrial residues, schools and care, telephone exchanges | OpenStreetMap, [Open Database License](https://www.openstreetmap.org/copyright) (ODbL) | Any adapted version must be offered under the ODbL. Our building layer with measured heights is an adapted version |
| Carbon and peatland map | Non-Commercial Government Licence | Non-commercial use only |

**A conflict to settle.** The project says that all downloads are CC BY-NC-SA 4.0. The ODbL allows commercial use and does not let us add a
non-commercial limit to OpenStreetMap data. So a package cannot carry one licence. **Proposed:** each layer keeps its own licence, listed in the README and in the layer's
own fields; OpenStreetMap layers are ODbL; and the project's non-commercial licence covers only the styling and text.

## Cannot share as things stand

| Layer | Why |
|---|---|
| Geology on the cut faces (BGS 1:50,000) | JC holds a licence for non-commercial use. It covers use in this project. Nothing on record says that it allows passing the data on. BGS [licenses this product for a fee](https://www.bgs.ac.uk/datasets/bgs-geology-50k-digmapgb/) for commercial use |
| Application boundaries (red lines) | Drawn on Ordnance Survey data and used under fair dealing for criticism and review, on screen. Giving out the coordinates as reusable data goes further than that basis was written for |
| Proposed building outlines | Traced from developers' drawings on OS base maps, on the same basis |
| Results worked out from those outlines | Include only as figures, not as shapes |

## To verify before sharing

| Layer | What is missing |
|---|---|
| Copernicus elevation (land beyond the model) | Licence wording not checked at source. Not needed: leave it out |
| Coastline (GSHHG) | LGPL wording not checked. Not needed: leave it out |
| Local Nature Reserves; Ancient Woodland Inventory | OS OpenData licence: wording for reuse of the first is to verify |
| Woodland type (National Forest Inventory) | Licence version not stated |
| Water supply catchments (Scottish Water) | One record says no licence is set; another says OGL |
| Industrial releases (SEPA, SPRI) and authorised sites | No licence statement on the workbooks |
| Estimated emissions (NAEI) | Recorded as to verify |
| Boreholes, pits and shallow coal (BGS) | Service terms not checked |
| Mine plan records | Mining Remediation Authority terms not checked |
| Planning allocations | The licence for council plan data has not been confirmed |
| Gigabit broadband (Ofcom) | OGL version not stated |
| The site list and reported figures (APRS) | Used under a fair dealing exception for research. Ask APRS before giving out a dataset |

## New York

Not included. Packages would be for Scottish sites only until JC decides otherwise. The release gate and the rules on Indigenous places stay exactly as they are.

## Decided (points 1 and 2) and still open (point 3)

1. Start with only the first two tables, and list everything else in the README as left out (recommended).
2. Let each layer keep its own licence, instead of one non-commercial licence for the package (recommended; the ODbL needs it).
3. Whether to ask BGS, the councils and APRS for permission. Those messages would be JC's to send.

Without the red line, a package would still hold the site's pin, the council's name and the planning reference, so a reader can find the boundary in the council's register.
