# GIS quality: working record

From `docs/claude-code-prompt-gis-quality.md`. The decisions are in PLAN.md §11.

## Stage 1: terrain at true height (23 Dec 2026)

### Printed relief, lowest to highest ground

From the terrain grid in each site bundle. Sea counts as 0 m.

| Site | On the ground | 150 mm print, ×1 | 150 mm print, ×2 | 200 mm print, ×1 |
|---|---|---|---|---|
| irvine-i3 | 25.5 m | 1.2 mm | 2.4 mm | 1.6 mm |
| south-gyle | 28.5 m | 1.3 mm | 2.7 mm | 1.8 mm |
| coldstream | 29.1 m | 1.4 mm | 2.7 mm | 1.8 mm |
| cockenzie | 32.0 m | 1.5 mm | 3.0 mm | 2.0 mm |
| clydebridge | 34.4 m | 1.6 mm | 3.2 mm | 2.2 mm |
| tonawanda-coke | 37.1 m | 1.7 mm | 3.5 mm | 2.3 mm |
| lysander | 37.9 m | 1.8 mm | 3.6 mm | 2.4 mm |
| westerhill | 39.8 m | 1.9 mm | 3.7 mm | 2.5 mm |
| wester-hermiston | 45.3 m | 2.1 mm | 4.2 mm | 2.8 mm |
| newhouse | 55.9 m | 2.6 mm | 5.2 mm | 3.5 mm |
| hurlford | 56.7 m | 2.7 mm | 5.3 mm | 3.5 mm |
| chapelcross | 57.5 m | 2.7 mm | 5.4 mm | 3.6 mm |
| dunbar | 61.2 m | 2.9 mm | 5.7 mm | 3.8 mm |
| ravenscraig | 61.6 m | 2.9 mm | 5.8 mm | 3.9 mm |
| kenwood-albany | 61.8 m | 2.9 mm | 5.8 mm | 3.9 mm |
| drumshangie | 63.5 m | 3.0 mm | 6.0 mm | 4.0 mm |
| ilion-remington | 68.1 m | 3.2 mm | 6.4 mm | 4.3 mm |
| data-vita-south-lanridge | 68.5 m | 3.2 mm | 6.4 mm | 4.3 mm |
| blackdog | 73.4 m | 3.4 mm | 6.9 mm | 4.6 mm |
| haspielaw | 75.4 m | 3.5 mm | 7.1 mm | 4.7 mm |
| ochiltree | 75.7 m | 3.5 mm | 7.1 mm | 4.7 mm |
| larbert | 81.4 m | 3.8 mm | 7.6 mm | 5.1 mm |
| data-vita-lancaster-road | 99.0 m | 4.6 mm | 9.3 mm | 6.2 mm |
| freeport-west-calder | 100.6 m | 4.7 mm | 9.4 mm | 6.3 mm |
| plean | 103.4 m | 4.8 mm | 9.7 mm | 6.5 mm |
| data-vita-fortis | 106.8 m | 5.0 mm | 10.0 mm | 6.7 mm |
| duns | 108.0 m | 5.1 mm | 10.1 mm | 6.7 mm |
| auchtertool-cato | 117.0 m | 5.5 mm | 11.0 mm | 7.3 mm |
| cayuga-lansing | 144.5 m | 6.8 mm | 13.5 mm | 9.0 mm |
| hunterston | 172.3 m | 8.1 mm | 16.2 mm | 10.8 mm |
| greenock | 249.3 m | 11.7 mm | 23.4 mm | 15.6 mm |

`killean-cowal` has no survey grid in its bundle, so the size step gives its relief once the model is built (308 m, 19.2 mm at 200 mm).

### Checks

South Gyle, Auchtertool and Greenock were built at ×1 and ×2 in both tiers. Python prints were 150 mm, browser prints 200 mm.

- Every mesh is watertight. There are no overhangs that need supports.
- Python water stands 0.3 mm above its bed, and none is below the land at ×1. No browser water surface is below its bed.
- The ×2 geometry is identical to the geometry before this change, in both tiers.
- Not checked: a sliced file or a test print.
- For Greenock and South Gyle, the public map servers refused one query in the Python tier (power, rail, residues and schools). It was
  answered from the same query stored in the site bundle (24 Nov 2026).

### New wording (draft, for JC review)

`size.exag.true`, `size.relief`, `size.relief.low` and `size.relief.unknown` in `data/i18n/en-GB.json`; the vertical-scale line in
`web/method.html`; step 2 of "How it works" on the home page; the ×1 phrase in the data-centre caption.

### Example images made before the change

Not replaced: JC sees the new look first. `docs/img/`: `auchtertool-context.png`, `detail-ring.jpg`, `site-layers.jpg`.
`web/img/home/`: `hero`, `model`, `scotland`, `new-york`, `og` (all sizes). `plan` is seen from directly above, so the change barely shows.
`docs/img/eyelevel-sheet.jpg` is already at true scale.
