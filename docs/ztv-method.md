# Zone of theoretical visibility: method note

**Approved by JC, 23 Dec 2026, and built** (`pipeline/hyperscale_landscapes/ztv.py`; results in [`gis-quality.md`](gis-quality.md)). It covers `larbert` and `auchtertool-cato` only.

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

- Results, checks and limits are in "Visibility maps" in [`gis-quality.md`](gis-quality.md). Done at the five Scottish sites with building outlines and heights on record: `larbert`, `auchtertool-cato`, `greenock`, `chapelcross` and `south-gyle`. The in-app layer covers the model and its detail ring. No outline or height is assumed at the other 22 Scottish sites, and New York is not done.
- Open water is left blank, and mapped buildings and public paths are counted, from OpenStreetMap data of 22 Dec 2026.
