# Zone of theoretical visibility: method note

**Approved by JC, 23 Dec 2026, and built** (`pipeline/hyperscale_landscapes/ztv.py`; results in [`gis-quality.md`](gis-quality.md)). It was approved for `larbert` and `auchtertool-cato`; the sites covered since are listed under "As built".

A zone of theoretical visibility (ZTV) is a map of the places from which a proposal could be seen, given the shape of the land.
It does not show that a proposal will be seen, or what the effect would be.

## Guidance read

| Source | What it says | How it was read |
|---|---|---|
| Landscape Institute and IEMA, *Guidelines for Landscape and Visual Impact Assessment*, 3rd edition (GLVIA3), 2013, chapter 6 | A ZTV treats the land as bare. Use several points on the proposal. Assume an eye height of 1.5 to 1.7 m and state it. Say whether curvature and refraction are included. | Copy in a public inquiry library (City of Bradford) |
| NatureScot (then SNH), *Visual Representation of Wind Farms*, version 2.2, February 2017, paragraphs 20 to 47 and Annex D | Bare ground comes first; a screened map is an addition, never a replacement. Lean towards over-stating visibility. A 5 m terrain grid is preferred to 50 m. Viewer height is generally 2 m. Annex D gives the curvature formula. | nature.scot |
| Landscape Institute, *Notes and Clarifications on GLVIA3*, LITGN-2024-01, August 2024 | A search of its text found nothing on ZTVs. | Mid Sussex District Council copy |
| Landscape Institute, TIN 09/19, *Earth Curvature* | **Not found.** Annex D is used instead. | not read |

NatureScot's guidance is written for wind farms. No Scottish guidance specific to data centres was found.

## A correction to make first

**Made on 23 Dec 2026.** Both tiers now use NatureScot's formula; the text below is as approved.

The eye-level view and this map must use one curvature formula. The present one is wrong by a small amount.

- NatureScot, Annex D: `h = c² (1 − 2k) / 2r`, with k = 0.075 and r = 6,367 km. The air cancels about 15% of the curvature.
- The project's code: `h = c² (1 − k) / 2r`, with the same k. It cancels only 7.5%.

| Distance | Drop now | Drop by Annex D | Difference |
|---|---|---|---|
| 1 km | 0.07 m | 0.07 m | 0.01 m |
| 2 km | 0.29 m | 0.27 m | 0.02 m |
| 5 km | 1.81 m | 1.67 m | 0.15 m |
| 10 km | 7.26 m | 6.67 m | 0.58 m |

The listed viewpoints are close to their sites, so little should change there. It matters more at 10 km. **Proposed:** correct both tiers and
their shared test in one change, then recheck the sight-line result at every listed viewpoint and report any that moves.
This is held for approval because Stage 8 must show the same sight-line results before and after.

## Proposed method

| Choice | Proposal | Reason |
|---|---|---|
| Reach | 10 km from the proposed buildings | The brief |
| Eye height | 1.6 m, with 2 m as a test | 1.6 m matches the eye-level view and GLVIA3's range; 2 m is NatureScot's cautious value |
| Terrain | Scottish Public Sector LiDAR terrain, averaged to 5 m | Finer than the 30 m horizon data used now, and the cell size NatureScot prefers |
| Screened version | The highest LiDAR surface in each 5 m cell, with the viewer standing on the ground | Avoids showing views from roofs and treetops, which NatureScot warns about |
| Where nobody stands | Building footprints and open water left blank; under trees, marked "under trees, not assessed" | The surface model cannot say what is seen beneath a canopy |
| Target points | Corners, points every 25 m along each roof edge, and the roof centre, at full height; each building counted on its own | GLVIA3 asks for several points |
| Result per cell | Whether any point could be seen, and how many buildings | Simple, and does not imply a degree of effect |
| Label | MODELLED | The brief |

**Coverage.** The Phase 5 survey (2020 to 2021) lists surface tiles for all 316 of the 1 km squares within 10 km of Larbert, and 314 of 316 at
Auchtertool. So the screened map could cover nearly the whole area. Missing squares would be hatched and labelled, never filled from another source.
Reading them means streaming about 630 tiles for terrain and surface at each site, reduced to 5 m as they arrive.

## Building heights to test

| Site | Stated height | Lower and higher tests (25%) | Status of the drawing |
|---|---|---|---|
| `larbert` | 28 m above finished floor level, two buildings | 21 m and 35 m | from submitted plans |
| `auchtertool-cato` | about 24.5 m, six halls; 12 m, one auxiliary building | 18.4 m and 30.6 m; 9 m and 15 m | indicative layout |

No finished floor level is on record for either site. The base would be the ground at the building, as in the eye-level view, and the map would say so.
Flues and roof plant are left out unless their heights are stated.

## Outputs

- A screen layer, an A3 map sheet and a GeoTIFF in British National Grid. Bare ground and screened are always separate, named maps.
- Counts within each area: **mapped buildings**, and length of public path. Never a list or map of individual homes.
- "Public path" would mean OpenStreetMap paths tagged for public access or as core paths. That record is incomplete, and the map would say so.

## Wording

> Reviewed by JC, 23 Dec 2026: "Places from which the proposed buildings could be seen, worked out from the shape of the land. Trees and buildings are not
> included. MODELLED."

> Reviewed by JC, 23 Dec 2026: "As above, with trees and buildings as surveyed in 2020 to 2021. Trees are felled, planted and lose their leaves, so this is not a permanent screen."

Never "will be seen from", "impact" or "homes".

## Tests

1. Flat ground: everything within reach can be seen.
2. One ridge that hides the target: the hidden area ends where the geometry says it should.
3. Curvature: on flat ground at 10 km, 6.67 m of the target is hidden from an eye at ground level.
4. The same result, cell by cell, from the eye-level sight-line function on a sample of cells.
5. All eight listed viewpoints at the two sites against their eye-level results. Any disagreement is reported.

## For JC to decide

1. Approve this method, or change it.
2. Correct the curvature formula in both tiers (recommended).
3. Heights to test: stated, and 25% either side (recommended).

## As built, 23 Dec 2026

- Results, checks and limits are in "Visibility maps" in [`gis-quality.md`](gis-quality.md). Done at the five Scottish sites with building outlines and heights on record: `larbert`, `auchtertool-cato`, `greenock`, `chapelcross` and `south-gyle`. The in-app layer covers the model and its detail ring. `ravenscraig` was added the same day, from the buildings in application 26/00847/FUL. New York is not done.
- Open water is left blank, and mapped buildings and public paths are counted, from OpenStreetMap data of 22 Dec 2026.

## Sites with a height but no layout (JC, 23 Dec 2026)

At `westerhill`, `duns` and `coldstream` the record gives a building height and a site boundary, but no layout. The layer there answers a different question:
from which places could a building of that height be seen **if it stood anywhere inside the boundary**?

- **Test points:** every 50 m across the site and along its edge, each on the ground as surveyed, at the stated height. Parts of the site narrower than 60 m, such as access strips, are left out.
- **Result:** a cell counts if any one of those points could be seen from it. The number of buildings is not given.
- **It over-states.** One building stands in one place, so it would be seen from no more ground than the map shows, and usually less. A "could not be seen" cell holds for every tested position.
- **Trees and buildings now inside the boundary are taken as gone**, because the record does not say what would stay. Ground inside the boundary is left without colour.
- The legend, note and caveat use their own wording. The 10 km map is not made for these sites.
- The height is the one figure on record, at an early planning stage. The maps for heights 25% lower and higher are worked out but not shown.

## Overhead power lines

The highest LiDAR surface along a power line is its wires, which would stand in the map as a solid wall. Within 15 m of a mapped line (7.5 m of a minor line), anything less than 5 m across in the 1 m survey is taken out. Trees and buildings larger than that stay. This applies to all nine maps with trees and buildings. Figures and limits are in "Power lines in the visibility maps" in [`gis-quality.md`](gis-quality.md).

## On the terrain, and the LiDAR surface on its own (24 Dec 2026)

Asked for by JC, 24 Dec 2026. `pipeline/hyperscale_landscapes/lidar_surface.py` writes separate files (`data/sites/<site>.lidar.*`, listed in `data/sites/lidar.json`), fetched only when one of these is shown. The site bundles and the print files are not changed.

- **Visibility layers at `larbert` and `auchtertool-cato`:** the map now goes on past the detail ring to the edge of its 10 km circle. The land there is the LiDAR surface at 30 m, in place of the plain surroundings, while either layer is on. At the other seven sites the maps still end at the detail ring, about 3 km out.
- **Visual screening** (Context views, at the nine sites with a map): the LiDAR surface and the map with trees and buildings, and nothing else. It stands alone, as Geological does. The camera moves to take in the whole map and returns afterwards.
- **LiDAR** (Surface, at the 26 Scottish sites with a LiDAR surface model): the surveyed surface alone.

Limits: the surface is drawn at 5 m on the model, 10 m over the ring and 30 m beyond, with relief shading from 2 m cells on the model and 5 m cells elsewhere. A small device draws the two finer grids at a third of that. Wires of mapped power lines are left out. Where there is no survey there is no surface. The offline viewer does not carry these views.
