# GIS quality: what to review and decide

**JC's answers, 23 Dec 2026:** decisions 1 to 6 approved as recommended; the smaller points answered (relief limit and 90th percentile kept, relation buildings added, printed roads flush, wording accepted, unusual buildings left to Claude).
What was built is in "Decisions of 23 Dec 2026" in [`gis-quality.md`](gis-quality.md), on branch `gis-9-review-decisions`. **7 to 11 answered by JC on 23 Dec 2026:** dashed boundaries (7A), green woodland (8), in leaf by default (9), survey points at up to 1 MB more for each site (10) and new example images (11), on branch `gis-10-visibility-and-choices`. The rest of this page is the list as it was asked.

**23 Dec 2026. Stages 1 to 8 are on JC's Mac only. Nothing has been pushed or published.** Results and checks are in [`gis-quality.md`](gis-quality.md).
Each stage is a separate branch that builds on the one before. To see everything, use `gis-8-separate-trees`.

| Stage | Branch | Images (in `output/`, not in the repository) |
|---|---|---|
| 1 Terrain at true height | `gis-1-true-scale` | `gis-stage1/before-after.jpg` |
| 2 Measured building heights | `gis-2-building-heights` | `gis-stage2/` |
| 3 Woodland in print | `gis-3-woodland` | `gis-stage3/` |
| 4 Accuracy and age of each layer | `gis-4-quality-records` | `gis-stage4/` |
| 5 Site frames and red lines | `gis-5-site-frames` | `gis-stage5/frames.jpg` |
| 6 Method for visibility maps | `gis-6-visibility-method` | none: [`ztv-method.md`](ztv-method.md) |
| 7 Licence list for a GIS package | `gis-7-licence-list` | none: [`gis-licences.md`](gis-licences.md) |
| 8 Separate trees at eye level | `gis-8-separate-trees` | `gis-stage8/` |

## Decisions that hold up more work

| | Question | Recommended |
|---|---|---|
| 1 | Bake measured building heights, woodland and separate trees for the remaining sites? So far heights cover south-gyle, larbert, chapelcross and auchtertool-cato; separate trees cover larbert and auchtertool-cato | Yes, after looking at the images |
| 2 | Approve the visibility method note, and the building heights it would test? | Yes: larbert 28 m (tested from 21 to 35); auchtertool 24.5 m (18.4 to 30.6) and 12 m (9 to 15) |
| 3 | Correct the curvature formula in the eye-level view? It drops distant land too far: 0.02 m at 2 km, 0.58 m at 10 km. It was left alone so that Stage 8 could show unchanged sight lines | Yes |
| 4 | Change the site frames? ravenscraig shows 35% of its red line and duns 72% | Yes: the main ground plus 500 m, ravenscraig first |
| 5 | Which layers may a GIS package share, and under which licences? The project now offers every download as CC BY-NC-SA, but OpenStreetMap data cannot carry a non-commercial limit | Share only the cleared layers, each under its own licence |
| 6 | Fix the false mounds at cockenzie (2 ha) and hunterston (1.2 ha), where gaps in the survey were filled wrongly? | Yes |

## Choices of appearance

| | Question | Recommended |
|---|---|---|
| 7 | Geology walls: dash the assumed boundaries (A) or fade with depth (B)? | A |
| 8 | Woodland in print: the land's own colour, or green? | No recommendation: both work |
| 9 | Trees in leaf by default, with the season in the caption? | Yes |
| 10 | Real survey points in the Point Cloud style, up to 1 MB more for each site? | Yes, if that size is acceptable |
| 11 | Remake the example images with terrain at true height? | Yes |

## Smaller points

- **Relief limit.** The builder warns when printed relief is under 2 mm. Keep that figure?
- **Building height.** The 90th percentile of the roof is used, which suits most roofs. The median would read lower.
- **Buildings with no roof in the survey, and buildings with one much taller part.** Both are listed in `gis-quality.md` for a decision on how to draw them.
- **Buildings mapped as relations in OpenStreetMap** are missing in the browser: 13 at South Gyle, 3 at Wester Hermiston, 2 at Larbert, 1 each at Hurlford and Dunbar. Add them?
- **Printed roads** stand 0.2 mm high so that they show. They could be flush.
- **New wording** is marked `draft, for JC review` in the records, including the accuracy page and `web/method.html`.

## Not done, or not tested

- The trees have not been tested on a phone.
- No visibility map, GIS package or geology change has been built.
- No New York site has been changed by Stage 8.
