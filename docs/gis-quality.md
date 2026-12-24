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

### New wording (reviewed by JC, 23 Dec 2026)

`size.exag.true`, `size.relief`, `size.relief.low` and `size.relief.unknown` in `data/i18n/en-GB.json`; the vertical-scale line in
`web/method.html`; step 2 of "How it works" on the home page; the ×1 phrase in the data-centre caption.

### Example images made before the change

Remade at true height on 23 Dec 2026, with the cameras worked out from JC's originals so that the framing stays close. `docs/img/`: `auchtertool-context.png`, `detail-ring.jpg`, `site-layers.jpg`.
`web/img/home/`: `hero`, `model`, `scotland`, `new-york`, `og` (all sizes). `plan` is seen from directly above, so the change barely shows.
`docs/img/eyelevel-sheet.jpg` is already at true scale.

## Stage 2: building heights measured from LiDAR (23 Dec 2026)

### Every Scottish site

Height is the 90th percentile of the surface model minus the ground model, at 1 m, inside each outline drawn in by 1 m.
"Change" compares it with the height drawn before. "Under 2 m" counts outlines of 20 m² or more; "no roof found" counts all sizes.

| Site | Buildings | Measured | Average change | Changed by over 3 m | Median, over 1,000 m² | Under 2 m | No roof found | Highest |
|---|---|---|---|---|---|---|---|---|
| auchtertool-cato | 224 | 224 | 1.4 m | 8% | 7.7 m | 2 | 3 | 15.7 m |
| blackdog | 236 | 234 | 1.3 m | 8% | 10.1 m | 13 | 19 | 14.3 m |
| chapelcross | 195 | 195 | 2.3 m | 19% | 8.9 m | 9 | 14 | 38.9 m |
| clydebridge | 1,767 | 1,718 | 2.6 m | 32% | 9.0 m | 18 | 34 | 27.6 m |
| cockenzie | 2,601 | 2,587 | 2.1 m | 14% | 8.0 m | 43 | 64 | 23.8 m |
| coldstream | 131 | 129 | 1.9 m | 22% | 4.7 m | 12 | 33 | 15.1 m |
| data-vita-fortis | 1,348 | 1,333 | 1.7 m | 5% | 9.6 m | 6 | 7 | 27.8 m |
| data-vita-lancaster-road | 1,496 | 1,492 | 1.6 m | 4% | 8.8 m | 4 | 4 | 30.0 m |
| data-vita-south-lanridge | 245 | 242 | 2.0 m | 22% | 7.6 m | 13 | 19 | 18.4 m |
| drumshangie | 642 | 636 | 2.3 m | 19% | 6.6 m | 58 | 58 | 11.1 m |
| dunbar | 1,090 | 1,075 | 2.9 m | 28% | 8.1 m | 299 | 304 | 11.3 m |
| duns | 10 | 8 | 1.3 m | 12% | 6.2 m | 0 | 0 | 7.8 m |
| freeport-west-calder | 847 | 829 | 2.8 m | 33% | 7.3 m | 195 | 197 | 15.3 m |
| greenock | 224 | 216 | 1.5 m | 1% | – | 1 | 1 | 8.8 m |
| haspielaw | 125 | 119 | 2.9 m | 39% | 6.6 m | 50 | 51 | 14.5 m |
| hunterston | 159 | 158 | 3.5 m | 32% | 8.1 m | 24 | 27 | 60.7 m |
| hurlford | 124 | 115 | 2.3 m | 17% | 7.6 m | 10 | 12 | 10.7 m |
| irvine-i3 | 185 | 170 | 2.2 m | 17% | 8.9 m | 0 | 0 | 20.6 m |
| killean-cowal | 20 | 0 | – | – | – | – | – | – |
| larbert | 2,927 | 2,895 | 2.0 m | 12% | 8.8 m | 11 | 29 | 15.1 m |
| newhouse | 456 | 446 | 1.8 m | 9% | 7.7 m | 10 | 11 | 18.4 m |
| ochiltree | 28 | 28 | 1.6 m | 21% | 6.8 m | 4 | 4 | 9.3 m |
| plean | 131 | 128 | 1.9 m | 18% | 6.3 m | 17 | 19 | 13.5 m |
| ravenscraig | 1,928 | 1,895 | 2.5 m | 20% | 10.5 m | 104 | 111 | 57.9 m |
| south-gyle | 2,857 | 2,809 | 2.2 m | 15% | 9.8 m | 24 | 120 | 20.1 m |
| wester-hermiston | 192 | 186 | 2.4 m | 28% | 10.7 m | 1 | 2 | 21.1 m |
| westerhill | 1,533 | 1,514 | 1.6 m | 9% | 8.6 m | 16 | 25 | 21.9 m |

`python -m hyperscale_landscapes.providers.building_heights SITE` prints this, with every building that was flagged and why.
The brief's test gave nearly the same results. Its counts are lower because it left out outlines under 20 m².

- **No roof found** falls back to storeys, then 6 m. Dunbar (304) and Freeport (197) stand out. The likely reason is houses built after the
  survey (2011–2016 and 2020–2021); this has not been checked against a dated source.
- **Chapelcross, 38.9 m:** two buildings of about 5,100 and 5,600 m² (`w255713942`, `w255712698`) whose median is about 13 m, with one much taller
  part each. The block is drawn at 38.9 m throughout, which is too bulky. They are flagged "part much taller" with others at Ravenscraig,
  Hunterston, Clydebridge, Wester Hermiston, Coldstream, Haspielaw and Auchtertool.
- **OpenStreetMap height and LiDAR more than 3 m apart:** Cockenzie `w65482659` (6.0 and 0.1 m), `w372571073` (6.0 and 14.9 m); Data Vita Fortis
  `w52592932` (10 and 15.5 m), `w56344029` (10 and 14.0 m, also in Newhouse); South Gyle `w1412158850` (2.5 and 5.9 m). OpenStreetMap is used.
- **Buildings mapped as relations are missing in the browser:** South Gyle 13, Wester Hermiston 3, Larbert 2, Hurlford 1, Dunbar 1, and none at
  10 other sites. The map server did not answer for the remaining sites. Not added yet.

### Baked so far

All Scottish sites with a surface survey, since 23 Dec 2026. A trial of all
27 outside the repository added at most 19 kB to a bundle; the largest would be `clydebridge` at 4.70 MB (the limit is 5 MB).

### In print

One 0.2 mm layer is 4.3 m on the ground at 150 mm, and 2.6 m at 250 mm (3.2 km models). South Gyle, layers per building:

| Print | Layer | One layer | Different heights | Buildings that vanish |
|---|---|---|---|---|
| 150 mm | 0.2 mm | 4.3 m | 7 | 67 of 2,398 |
| 150 mm | 0.12 mm | 2.6 m | 13 | 3 of 2,398 |
| 250 mm | 0.2 mm | 2.6 m | 12 | 8 of 2,786 |
| 250 mm | 0.12 mm | 1.5 m | 18 | none |

(The groups of 12 or more layers in the raw counts are clusters of touching buildings on a slope, left out of "different heights".)

- **250 mm at 0.12 mm** shows building heights properly. At 150 mm and 0.2 mm most buildings are one or two layers.
- Buildings are printed at true height. An option raises those lower than one layer, and then the base, caption and file say so
  (`--building_min` in Python; "Raise buildings lower than …" in the browser). It is off by default and never changes the screen.
- **Roads** now stand 0.2 mm proud (were 0.5 mm). Share of buildings lower than the road:

| | 0.5 mm, 150 mm print | 0.2 mm, 150 mm print | 0.5 mm, 250 mm print | 0.2 mm, 250 mm print |
|---|---|---|---|---|
| south-gyle | 96% | 22% | 33% | 6% |
| larbert | 99% | 11% | 23% | 5% |

  **Flush since 23 Dec 2026 (JC):** `--road_raise 0` is now the default in both tiers. See "Decisions of 23 Dec 2026" below.
- **Not changed, for JC:** water stands 0.3 mm above its bed; power and rail 0.4 mm, power lines 0.35 mm, disused rail 0.25 mm and residues
  0.3 mm above the ground. At 150 mm, 0.4 mm is 8.5 m, higher than 87% of South Gyle's buildings.
- **Sliced** in Bambu Studio 2.9.2 for the A1 without supports, South Gyle single-colour STL at 150 mm: 34 layers and 33 g at 0.2 mm, 57 layers and
  30 g at 0.12 mm. The four-colour 3MF did not slice from the command line (a filament-assignment error); it has not been tried in the app window.
  Nothing has been printed.

### Eye-level views

Buildings are now the same blocks as on the model, not ragged raised cells, at sites with measured heights. Lines of sight still use the LiDAR
surface. A block at the 90th percentile can stand slightly above the survey's roof, so part of the proposal may be drawn as visible just below a
block's top edge. The detail ring draws buildings flat, so it has no second height.

### New wording (reviewed by JC, 23 Dec 2026)

`print.raise*` in `data/i18n/en-GB.json`; the sentence on blocks in `web/method.html`; "Building heights: …" in captions and files.

## Stage 3: a woodland canopy layer (23 Dec 2026)

An option for print files, called "Woodland", **off by default**. In the browser it is under "3D printing"; in Python it is `--woodland`.

- **Source:** the canopy height model in `providers/canopy.py`, which already leaves out buildings, water, power lines and turbines.
- **What prints:** the canopy averaged over about 10 m, at least 2.5 m tall, and at least 1 mm wide in print (21 m on the ground at 150 mm).
  Gaps under 1 mm² are filled and patches under 1 mm² dropped. The rules are the same in both tiers and tested against one table.
- **Height:** the average height of the canopy, which is lower than the tallest trees. Trees use the building scale. When the terrain is
  exaggerated, the file says that the trees are not. No minimum print height is applied: at 150 mm, 7–28% of the printed canopy, by site,
  is under one 0.2 mm layer (4.3 m); at 250 mm, 0–1%.
- **On screen nothing changes.** Single trees are still drawn there, so the two never appear together.
- **Every other layer has priority** where they overlap: water, roads, power, rail, residues and buildings.

| Site, 150 mm | Canopy after averaging | Printed | Too small to print |
|---|---|---|---|
| plean | 115.1 ha | 104.9 ha | 10.5 ha |
| larbert | 117.4 ha | 89.3 ha | 28.3 ha |
| auchtertool-cato | 52.8 ha | 44.3 ha | 8.6 ha |

### Checks

- `plean`, `larbert` and `auchtertool-cato` build watertight in both tiers and need no supports. With the option off, every layer is identical.
- No power-line fins at Plean: seen in the picture of the finished print file (`output/gis-stage3/`, not in the repository).
- **Sliced:** Plean at 150 mm, 0.2 mm layers, one colour, Bambu Studio for the A1. Without woodland 1 h 36 min and 38.1 g; with it 1 h 45 min and
  38.9 g. Nothing has been printed.
- The canopy adds 3–43 kB to a bundle. It is baked for these three sites only.

### For JC to choose

- **Land's colour or green.** Without a colour of its own, woodland is printed with the land and shows as texture. The new "Woodland" colours give
  it a green filament and put everything built in one colour. Both are in place, so either can be removed.

### Modelled canopy

Gaps in the LiDAR are filled from the Meta/WRI map and stated as MODELLED: 100% at `killean-cowal`, 1.4% at `cockenzie`, 0.1% at `ochiltree`, none
elsewhere. Areas drawn in the browser have no canopy, so the option is hidden there. The Python tier can measure any area in Scotland.

### New York

The option is not offered. What exists: NLCD tree canopy cover (the share of each 30 m cell under trees, MODELLED, already in the bundles), which has no
heights; the Meta/WRI canopy height map (MODELLED); and USGS 3DEP point clouds, which would allow measured heights but need the point-cloud
work noted in TODO.md. Nothing has been fetched.

## Stage 4: accuracy and age (23 Dec 2026)

- **`data/quality.json`** has one record for each layer; **`data/survey_shares.json`** has each LiDAR survey's share of the 26 Scottish sites with LiDAR.
  Neither is in the bundles, so no site was rebaked. A test fails if a layer is added without a record, or if an accuracy figure has no source.
- **Shown** in a new "Accuracy and age" panel, in the Python manifest (`quality`) and on a new page, `web/accuracy.html` (reviewed by JC, 23 Dec 2026).
- **Captions** now give the survey years, such as "LiDAR surveyed 2020–2021". Images already made are unchanged.
- **Accuracy figures found:** BGS 1:50,000 mapping, about 50 m (user guide OR/24/041, section 6.3); Copernicus GLO-30, under 4 m in height and 6 m in
  position for 90% of points (product handbook 5.0). The Scottish LiDAR records give none, nor does OpenStreetMap. The USGS S1M page gives none for the product.
- **Still to verify:** the 2025 date for the Scottish National LiDAR Programme (`chapelcross`). Its catalogue record could not be found today.

### Sites with more than one survey, or with gaps

| Site | Surveys, share of area | No survey | Step at the edge of filled ground (typical, largest) |
|---|---|---|---|
| coldstream | phase-4 53.17%, phase-3 46.72% | 0.12% | 0.15 m, up to 2.65 m |
| cockenzie | phase-3 43.46%, phase-1 34.37% | 22.18% | 2.56 m, up to 25.66 m |
| dunbar | phase-3 99.83%, phase-1 0.17% | 0% | none |
| duns | phase-3 99.97% | 0.03% | -0.72 m, up to 1.72 m |
| haspielaw | phase-3 99.98%, phase-2 0.02% | 0% | none |
| hunterston | phase-6 98.57%, phase-4 0.17%, phase-1 1.03% | 0.24% | 10.44 m, up to 17.51 m |
| hurlford | phase-4 99.19%, phase-1 0.68% | 0.13% | 1.61 m, up to 4.5 m |
| irvine-i3 | phase-6 97.9%, phase-4 0.44%, phase-1 1.4% | 0.27% | 0.22 m, up to 1.73 m |
| ochiltree | phase-4 99.93% | 0.07% | -0.15 m, up to 1.83 m |

### Filled gaps: these mattered on land at two sites

**Fixed 23 Dec 2026 (JC): see "Decisions of 23 Dec 2026" below.** This is what was found before.

- **`cockenzie`:** 22% is filled, and 98% of that is sea. The sea is filled at 0 m, about 2.6 m above the LiDAR's own sea level, which leaves a low step offshore.
  One patch of 2 ha is on land, where the power station stood. The radar recorded the buildings, so the model has a false mound about 14 m high, up to 26 m at its edge.
- **`hunterston`:** 1.2 ha on land beside the power station, a false mound about 10 m high, up to 18 m.
- **Elsewhere** the gaps are under 0.5 ha each, with steps of up to 4.5 m.

**Proposed at the time:** fill patches on land smoothly from the LiDAR round their edge, and fill sea at the LiDAR's own sea level. It would change the terrain and prints of
`cockenzie` and `hunterston`, slightly change `coldstream`, `duns`, `hurlford`, `irvine-i3` and `ochiltree`, and need those sites rebaked.

### For JC to choose: geology walls

Two mock-ups in `output/gis-stage4/geology-options.jpg` (not in the repository). **A:** every assumed boundary dashed and seams broken. **B:** the wall fades with depth. Neither is built.
**A is recommended:** it marks what is assumed, survives black-and-white printing, and matches how geological maps show inferred lines. B can suggest that the rock itself changes.

## Stage 5: site frames and red lines (23 Dec 2026)

`python tools/check_frames.py` reproduces the brief's table and runs in CI as a report. Two sites are cut off: `ravenscraig` (35% of the red line is inside)
and `duns` (72%). At `chapelcross` the map pin is 540 m outside the site. **No frame has been changed and nothing rebaked.**

### What each red line covers

- **`ravenscraig` (25/00838/PAN), 64.6 ha in three parts:** the pre-application notice for the AI data centre campus itself, not the wider regeneration area. It includes
  battery storage that needs a separate consent. The largest part, 42 ha, lies almost wholly outside the present model.
- **`duns` (25/01835/SCR and 26/01660/PAN), 148 ha:** the boundary includes long strips for access options. The main ground is 87 ha (the screening report says about 88 ha), and 99% of it is in the model already.
- **The other seven** are single applications for a data centre, with no strips of note. `coldstream` and `duns` are screening requests and `westerhill` and `ravenscraig` pre-application notices, so their boundaries may change.

### Proposed frames

Sizes are east to west × north to south, followed by the number of mapped buildings inside. Strips narrower than 60 m are left out. "Move" is how far the centre would shift.

| Site | Site frame, 250 m buffer | 500 m buffer | 1,000 m buffer | Move | Red line inside a 3.2 × 1.6 km comparison frame |
|---|---|---|---|---|---|
| south-gyle | 0.8 × 0.8 km, 129 | 1.3 × 1.3 km, 538 | 2.3 × 2.3 km, 2,061 | 21 m | 100% |
| chapelcross | 1.8 × 1.6 km, 132 | 2.3 × 2.1 km, 216 | 3.3 × 3.1 km, 271 | 269 m | 100% |
| westerhill | 1.0 × 1.5 km, 41 | 1.5 × 2.0 km, 306 | 2.5 × 3.0 km, 1,709 | 188 m | 100% |
| larbert | 1.2 × 1.0 km, 397 | 1.7 × 1.5 km, 1,251 | 2.7 × 2.5 km, 3,661 | 131 m | 100% |
| auchtertool-cato | 1.8 × 1.5 km, 119 | 2.3 × 2.0 km, 169 | 3.3 × 3.0 km, 268 | 480 m | 100% |
| greenock | 1.5 × 1.3 km, 170 | 2.0 × 1.8 km, 307 | 3.0 × 2.8 km, 892 | 174 m | 100% |
| ravenscraig | 3.1 × 1.7 km, 664 | 3.6 × 2.2 km, 2,136 | 4.6 × 3.2 km, 5,977 | 1064 m | 100% |
| duns | 2.1 × 1.7 km, 3 | 2.6 × 2.2 km, 10 | 3.6 × 3.2 km, 27 | 197 m | 71% |
| coldstream | 1.8 × 1.4 km, 54 | 2.3 × 1.9 km, 87 | 3.3 × 2.9 km, 233 | 115 m | 100% |

- **Site frame:** main ground plus 500 m. 250 m leaves out many nearby buildings (see the counts); 1,000 m makes models up to 4.6 km wide, so everything prints smaller.
- **Comparison frame:** 3.2 × 1.6 km, the size used now, centred on the main ground. It holds every main ground.
- **Recommended:** move and rebake `ravenscraig` first. It is the only model that misses most of its site. The other eight hold their main ground, so they can wait.

Maps: `output/gis-stage5/frames.jpg` (not in the repository).

### Sites with only a pin

18 Scottish sites have no red line on record. The map in step 1 now draws a dashed circle of 550 m round the pin and says that the location is approximate. The radius comes from the nine
pins that can be checked: the farthest was 540 m from its boundary. For eight of them it was under 50 m.

### Record fields

Each Scottish site record has a `frame` section: `basis` (`pin` for all today), `buffer_m`, `planning_ref`, `red_line_in_frame` and `checked`. `last_verified` is untouched.

## Stage 6: zone of theoretical visibility (23 Dec 2026)

The method note is in [`docs/ztv-method.md`](ztv-method.md), approved by JC on 23 Dec 2026; results are below. GLVIA3 and NatureScot's 2017 guidance were read; TIN 09/19 was not found.
Reading them showed an error in the eye-level code: it uses `(1 − k)` where NatureScot's Annex D has `(1 − 2k)`, so the allowance for curvature is 0.01 m too large at 1 km and
0.58 m too large at 10 km. Corrected on 23 Dec 2026 (JC).

## Stage 7: GIS package (23 Dec 2026)

The licence list is in [`docs/gis-licences.md`](gis-licences.md). JC decided on 23 Dec 2026; the `hyperscale gis` command is described below.
It found one conflict: the project offers every download as CC BY-NC-SA, but OpenStreetMap data cannot be given a non-commercial limit.

## Stage 8: separate trees in the eye-level view (23 Dec 2026)

Done for **larbert** and **auchtertool-cato** only. Other sites wait for JC's approval. New York is unchanged.

### Measured

| | Larbert | Auchtertool |
|---|---:|---:|
| Trees in the model | 12,248 | 5,372 |
| Median crown radius (the old rule gave about 3 m) | 4.5 m | 4.7 m |
| Crown bases held to the limit of 42% of height | 14% | 21% |
| Crown bases assumed, because there were too few survey points | 8 | 3 |
| Point files read, and not kept | 12 (463 MB) | 15 (557 MB) |
| Eye-level file, before and after | 1.22 to 1.40 MB | 0.80 to 0.90 MB |

Crown bases were compared by eye with the raw points of eight separate trees at Larbert. Undergrowth and low branches can make a base look lower than it is: at least one of the eight was.
Hedges, scrub and long grass are the survey's other growth up to 6 m. Some of the lowest is probably crops or rough grass.
Raised cells mostly along power lines are not drawn (7.7 ha at Larbert, 19.7 ha at Auchtertool), but they still count in the line of sight.

### Sight lines and the picture

The sight-line results at all eight viewpoints are **identical** before and after: they are still worked out from the survey surface.
The table gives the share of the proposal's picture area not covered by anything, in a 180-degree view.

| Viewpoint | Survey surface | Trees in leaf | Bare branches |
|---|---:|---:|---:|
| larbert, stirling-road | 40.6% | 41.4% | 41.4% |
| larbert, a9-west | 21.6% | 21.8% | 24.5% |
| larbert, kinnaird-primary-school | 0% | 0% | 0% |
| larbert, forth-valley-hospital | 0% | 0.2% | 0.9% |
| auchtertool, b925-west | 36.4% | 41.4% | 42.5% |
| auchtertool, primary-school | 8.3% | 8.6% | 9.1% |
| auchtertool, main-street | 14.1% | 14.5% | 17.0% |
| auchtertool, boglily-road | 74.6% | 79.3% | 83.0% |

At first the drawn crowns hid 6.5 points more than the survey at a9-west, because their outlines were fuller than the measured canopy. One rule for every tree fixed it: no leaf or branch is drawn above the surveyed height at its own spot.
The largest difference left is 5 points, at b925-west and boglily-road. Drawing the raised cells along the power lines would close 1.8 and 3.6 points of it. The rest is gaps between crowns.

### Speed

On JC's Mac, in Chrome, at 1,600 px wide: about 4 ms for a single frame and 24 to 29 ms for a 90-degree panorama at full quality. Moving to a new viewpoint takes about 0.25 s. **Not tested on a phone.**

### For JC to choose

- **Season.** "In leaf" is the default and the caption names the season.
- **Survey points in the Point Cloud style.** Approved by JC on 23 Dec 2026 and built: see "Second set of answers".
- **Other sites.** Each needs about a minute and up to about 0.5 GB of reading. Sites surveyed only in Phase 1 or 2 would have assumed crown bases.

## Decisions of 23 Dec 2026

### Buildings that are hard to draw (JC left the choice to Claude)

| Case | How it is drawn | Why |
|---|---|---|
| One part much taller, 100 m² or more in one piece | That part is its own block, with the survey's outline and its own height; the rest keeps its own 90th percentile | One height is wrong for both parts. At `chapelcross` two buildings now have a 13.4 m block with two 39 m blocks each |
| One small part much taller | The whole building at its median height | It is usually a tree, mast or chimney |
| Over half the outline has no survey | One block at the 90th percentile of what was surveyed, marked "partly surveyed" | The reactor building at `hunterston` (44.3 m) has a gap in its middle |
| No roof in the survey | Storeys × 3 m where OpenStreetMap gives storeys, otherwise 6 m, marked as estimated | Most were probably built after the survey, so the survey's bare ground says nothing about them |

A taller part is not counted as a second building. Parts were found at `chapelcross`, `clydebridge`, `ravenscraig` and `south-gyle`. South Gyle's is the college, 34.3 m, and is worth a look.

### Buildings mapped as relations

24 were missing in the browser: 13 at `south-gyle`, 3 at `wester-hermiston`, 2 each at `larbert` and `hunterston`, and 1 each at `hurlford`, `dunbar`, `coldstream` and `plean`. All are drawn now, with their courtyards.

### False mounds

Gaps of up to 5 ha are now filled from the surveyed ground around them, not from the radar. At `cockenzie` the radar had recorded the power station before it was demolished;
at `hunterston` the gap is inside the reactor building. The ground there falls from 22.6 m to 1.4 m and from 35.2 m to 7.4 m. Five sites with gaps under 0.5 ha (`coldstream`, `duns`, `hurlford`,
`irvine-i3`, `ochiltree`) keep their baked terrain; new Python builds use the new rule.

### Curvature

Both tiers now use NatureScot's formula. The share of the proposal in sight is the same at all eight listed viewpoints.

### Printed roads

Flush by default. South Gyle, Hunterston and Chapelcross each build as one watertight body with no overhangs, and South Gyle slices without errors. In a one-colour print the roads cannot be seen;
`--road_raise 0.2` brings them back.

### GIS packages

`hyperscale gis --site <id>` writes one zip: a GeoPackage, the terrain at 2 m, flood and night-light grids, a QGIS project, metadata and a README that lists what is left out and why.
It opens in the installed QGIS with every layer valid. Scottish sites only. Positions published in latitude and longitude are good to about 2 m, because the Ordnance Survey
correction grid (OSTN15) is not installed. So the brief's test of three points within 1 m of their true position is not met for OpenStreetMap layers. The terrain is on the survey's own grid.
Heights, trees and terrain from the 2025 national survey are left out until its credit line is confirmed.

### Visibility maps

`python -m hyperscale_landscapes.ztv larbert auchtertool-cato`. Two maps for each site, always apart, to 10 km. MODELLED. Area from which any proposed building could be seen:

| | larbert, bare ground | larbert, with trees and buildings | auchtertool-cato, bare ground | auchtertool-cato, with trees and buildings |
|---|---|---|---|---|
| Stated height | 137.6 km² (43.4%) | 22.5 km² (10.0%) | 38.0 km² (13.4%) | 11.1 km² (5.3%) |
| 25% lower | 126.1 km² | 16.3 km² | 25.8 km² | 8.5 km² |
| 25% higher | 146.2 km² | 27.8 km² | 48.7 km² | 15.1 km² |
| Eye at 2 m, not 1.6 m | 142.5 km² | 24.0 km² | 39.9 km² | 11.8 km² |
| Assessed | 317.1 km² | 224.5 km² | 284.4 km² | 208.8 km² |
| Mapped buildings at the stated height | 35,640 of 57,778 | 1,392 of 57,778 | 6,438 of 47,972 | 420 of 47,972 |
| Public path at the stated height | 150.1 of 261.5 km | 3.4 of 104.0 km assessed | 20.1 of 271.5 km | 4.1 of 142.1 km assessed |

- **Mapped buildings** are OpenStreetMap buildings of any kind, not homes. One counts where a proposed building could be seen from any point under it or within 10 m of it.
- **Public path** means OpenStreetMap paths tagged for public access or as core paths, which is an incomplete record. With trees and buildings, 157.5 km at Larbert and 129.4 km at Auchtertool
  could not be assessed, because the 5 m cell holds a tree or a building.
- **Not assessed:** open water, and ground under trees or buildings (92.6 km² at Larbert, 75.6 km² at Auchtertool). At Auchtertool 37.0 km² has no survey, mostly the Firth of Forth.
- **Checks:** flat ground, one ridge, curvature at 10 km, and a sample of cells against the eye-level sight-line code (over 98% the same). All eight listed viewpoints agree on
  whether anything could be seen: six yes, and two no (Kinnaird Primary School and Forth Valley Royal Hospital, both in Larbert).
- **Redone 24 Dec 2026** without the wires of power lines, which had hidden too much; the table has the new figures. See "Power lines in the visibility maps".
- **Where:** two layers in the app under "Data centres", drawn only on the model; A3 sheets and GeoTIFFs in `output/ztv/`. The maps are not in the GIS packages, because they are worked out from the proposed outlines.

### Site frames

- **`ravenscraig`:** moved and widened to 3.6 × 2.2 km, the main ground plus 500 m. All of the red line is now in the model (35% before). Every layer was baked again, with map data of 22 Dec 2026.
  The record keeps the old frame under `frame.previous`. Its rows in the tables above, in `site-layers.md` and in `detail-ring.md` describe the old frame. The night lights were cut from NASA files
  already saved for neighbouring sites; they cover the drawn area and the 5 km search in full.
- **The other eight** keep today's width and are extended only where the main ground plus 500 m reaches further, so no model gets smaller:

| Site | Extended | New size, east to west × north to south | Buildings, before and after |
|---|---|---|---|
| chapelcross | 148 m south, 437 m north | 3.2 × 2.2 km | 195, 223 |
| westerhill | 407 m south, 36 m north | 3.2 × 2.0 km | 1,533, 1,989 |
| larbert | 57 m north | 3.2 × 1.7 km | 2,929, 3,003 |
| auchtertool-cato | 362 m south | 3.2 × 2.2 km | 224, 235 |
| greenock | 1 m south, 295 m north | 3.2 × 1.9 km | 224, 563 |
| duns | 513 m south, 119 m north | 3.2 × 2.2 km | 10, 10 |
| south-gyle | not needed | 3.2 × 1.6 km | no change |
| coldstream | 264 m south, 59 m north | 3.2 × 1.9 km | 132, 169 |

  `coldstream` lies on the border, so its map data came from two extracts, Scotland and Northumberland, both of 22 Dec 2026. `duns` still shows 72% of its red line: the rest is long access strips.
  At `westerhill` the ring of surroundings now leaves out small buildings and paths and uses 8 m ground, to stay under the size limit; the model itself is unaffected.
  East to west is still the longest side, so prints keep their scale and get deeper north to south.

## Second set of answers (23 Dec 2026)

Branch `gis-10-visibility-and-choices`, on JC's Mac only.

- **Geology walls:** assumed boundaries are dashed. **Printed woodland:** green at every site. **Eye level** button: now in "Context views".
- **Visibility layer.** "Visibility" (with trees and buildings) and "Visibility: bare ground only" cover the model and its detail ring at `larbert`, `auchtertool-cato`, `greenock`, `chapelcross` and `south-gyle`. The pictures are separate files beside each bundle, which keeps bundles under 5 MB.
  - Heights at `chapelcross` are maximum or indicative (9, 15 and 40 m). `greenock` shows developable areas at a maximum of 18 m, not building designs.
  - "None could be seen" has its own pale colour, so that land colours are not read as part of the map. Uncoloured means open water, inside the proposed outlines, or not surveyed.
  - The layer is not drawn in the Point Cloud style.
  - **Later the same day:** four more sites were added, `ravenscraig` from drawn buildings, and `westerhill`, `duns` and `coldstream` by the "anywhere inside the boundary" method. See "Corrections and four more visibility maps". The list first given here was wrong to say that those four had no height on record.
  - **No height, or no boundary or outline, on record, so no layer (18):** blackdog, clydebridge, cockenzie, data-vita-fortis, data-vita-lancaster-road, data-vita-south-lanridge, drumshangie, dunbar, freeport-west-calder, haspielaw, hunterston, hurlford, irvine-i3, killean-cowal, newhouse, ochiltree, plean, wester-hermiston.
- **Community councils:** boundary, name and stated status at all 27 Scottish sites. No contact details.
- **Survey points:** 24 sites, at most 1 MB each. One random return for each square of about 2.8 m, and up to three in trees. Larger sites use wider squares (3.84 m at `ravenscraig`).
  - No file at `blackdog` (Phase 1), `chapelcross` (National LiDAR Programme) or `killean-cowal` (no LiDAR surface), nor in New York. They keep the even scatter.
  - Survey tiles are missing over part of `cockenzie` (57% of squares) and `coldstream`; the scatter fills those places.
  - At eye level a near tree has only a few points, because of the thinning.
- **New wording for JC to review:** the point-cloud caption and `eye.trees.points`.

## Trial: the detail ring in 3D at auchtertool-cato (23 Dec 2026)

Branch `gis-11-ring-3d-trial`, on JC's Mac only. One site; the others wait for JC's decision.

- **Drawn:** 7,351 buildings and 40,395 tree symbols in the 3 km ring. Of the buildings, 7,038 use a LiDAR height; 10 use storeys, 3 a mapped height and 300 an assumed height.
- **Trees:** 117,312 were detected. One symbol is kept in each 10 m square up to 800 m from the model, 15 m to 1,500 m and 25 m beyond, so the symbols stand for 108,846 trees. Types come from the woodland surveys, as in the model.
- **Processing:** 137 s on the first run and 118 s on the second (M3 Max), mostly reading the survey (79 to 90 s). Peak memory was 6.5 GB on the first run. Map data was already on disk.
- **Size:** `auchtertool-cato.ring3d.json.gz` is 0.31 MB. The bundle grows by 48 bytes.
- **Speed** (M3 Max, 1724 x 1076 pixels, median time to draw one frame): opening view 7.4 ms with, 7.2 ms without; close view 6.1 ms with, 7.3 ms without, which is within the variation between runs. Building the shapes takes about 0.5 s after the ring appears. Not measured on a phone or an older computer.
- **Print:** the STL is byte for byte the same with and without the ring's 3D detail, and so are the contents of the 3MF.
- **Power lines:** the first run read pylon lines as rows of trees, because the model's copies of the lines, cut at its edge, replaced the ring's. Fixed before the numbers above.
- **Not included:** shadows and ink outlines in the ring, the Anthropogenic and Point Cloud styles, and the downloaded offline viewer.
- To make the file: `python -m hyperscale_landscapes.ring3d SITE`. It refuses New York sites.

### South Gyle, the built-up test (23 Dec 2026)

JC said yes to South Gyle after seeing Auchtertool. The other sites are not decided.

- **Drawn:** 33,614 buildings in the ring (about 4.5 times Auchtertool's). When drawn, 32,458 use a LiDAR height, 213 storeys, 57 a mapped height and 877 an assumed height; 9 have outlines that give no block. The ring here already leaves out small buildings, to keep the bundle under 5 MB.
- **Trees:** 105,641 detected; 49,083 symbols stand for 101,452 of them.
- **Survey years:** 2011-2012, 2017-2019 and 2020-2021, so newer buildings may have no roof in the survey.
- **Processing:** 140 s on the first run, 101 s of it reading the survey. Peak memory 6.0 GB. A second run took 166 s with Auchtertool running beside it.
- **Size:** 0.52 MB. The bundle grows by 73 bytes, to 4.72 MB.
- **Speed** (as measured above): opening view 7.6 ms a frame with, 7.3 ms without; close view 7.5 ms with, 7.0 ms without. Building the shapes takes about 0.7 s.
- **Print:** STL and 3MF contents are the same with and without.
- **Tower blocks:** tops within 6 m of a building over 15 m, and at least 70% as tall, were mostly the towers' own edges read as trees. They are now left out at both sites (258 here, 60 at Auchtertool). A few real tall trees beside such buildings may go with them.

### The other Scottish sites (23 Dec 2026)

JC asked for every other Scottish site with LiDAR, and for wider rings where possible. 26 of the 27 Scottish sites now have the ring in 3D. `killean-cowal` has no LiDAR, so it has no ring.

| Site | Ring (m) | Buildings drawn | With an assumed height | Tree symbols | File (MB) | Survey years |
|---|---|---|---|---|---|---|
| blackdog | 3000 | 5,653 | 1,041 | 8,509 | 0.07 | 2011-2012 |
| south-gyle | 3000 | 37,906 | 1,036 | 54,329 | 0.59 | 2011-2012, 2017-2019, 2020-2021 |
| wester-hermiston | 3000 | 23,265 | 548 | 49,246 | 0.46 | 2011-2012, 2020-2021 |
| chapelcross | 3000 | 3,783 | 184 | 29,568 | 0.22 | 2025 |
| hurlford | 3000 | 12,077 | 595 | 28,146 | 0.26 | 2011-2012, 2017-2019, 2021-2022 |
| ochiltree | 3000 | 1,855 | 81 | 22,215 | 0.16 | 2011-2012, 2017-2019 |
| westerhill | 3000 | 27,637 | 1,359 | 50,326 | 0.48 | 2020-2021 |
| cockenzie | 3000 | 17,012 | 1,060 | 13,549 | 0.18 | 2011-2012, 2015-2016, 2020-2021 |
| dunbar | 3000 | 3,577 | 459 | 22,987 | 0.18 | 2011-2012, 2015-2016 |
| larbert | 3000 | 22,526 | 738 | 47,836 | 0.45 | 2020-2021 |
| auchtertool-cato | 3000 | 7,351 | 300 | 40,395 | 0.31 | 2020-2021 |
| greenock | 3000 | 8,655 | 291 | 32,219 | 0.27 | 2011-2012, 2012-2014, 2015-2016, 2021-2022 |
| hunterston | 3000 | 2,863 | 144 | 14,981 | 0.12 | 2011-2012, 2012-2014, 2017-2019, 2021-2022 |
| irvine-i3 | 3000 | 13,499 | 397 | 40,656 | 0.34 | 2011-2012, 2017-2019, 2021-2022 |
| data-vita-fortis | 3000 | 22,212 | 1,149 | 54,175 | 0.48 | 2020-2021 |
| data-vita-lancaster-road | 3000 | 18,680 | 954 | 49,494 | 0.43 | 2020-2021 |
| data-vita-south-lanridge | 3000 | 14,532 | 752 | 46,922 | 0.39 | 2020-2021 |
| drumshangie | 3000 | 13,800 | 531 | 50,451 | 0.41 | 2020-2021 |
| newhouse | 3000 | 16,405 | 832 | 47,610 | 0.41 | 2020-2021 |
| ravenscraig | 3000 | 30,003 | 1,266 | 73,640 | 0.66 | 2011-2012, 2012-2014, 2015-2016, 2020-2021 |
| duns | 3000 | 188 | 10 | 8,684 | 0.06 | 2015-2016 |
| coldstream | 3000 | 1,024 | 292 | 19,032 | 0.14 | 2015-2016, 2017-2019 |
| clydebridge | 2750 | 41,988 | 1,753 | 54,030 | 0.60 | 2020-2021, 2021-2022 |
| haspielaw | 3000 | 20,527 | 2,165 | 32,562 | 0.33 | 2011-2012, 2012-2014, 2015-2016, 2020-2021 |
| plean | 3000 | 12,339 | 618 | 46,170 | 0.37 | 2011-2012, 2017-2019, 2020-2021 |
| freeport-west-calder | 3000 | 12,206 | 871 | 48,567 | 0.39 | 2020-2021 |

- **Together:** 391,563 buildings, 366,870 with a LiDAR height and 19,426 with an assumed one; the rest use mapped heights or storeys. The files add 8.8 MB over the 26 sites, and one page loads one of them.
- **Processing:** 2 to 6 minutes a site, with three running at once. Peak memory 5 to 8.4 GB each.
- **Wider rings:** `south-gyle` went from 2,750 to 3,000 m and `clydebridge` from 2,500 to 2,750 m. The other 24 were already at 3,000 m, the agreed maximum. `clydebridge` cannot reach 3,000 m within the 5 MB bundle limit (its ring would be 3.12 MB, with room for 2.91 MB).
- **How they fit:** a new last thinning step, used only at these two sites, rounds outlines more than 1,500 m from the model to 0.00001 degree (at most about 0.6 m out). The room kept spare in a bundle went from 200 kB to 50 kB. Both bundles are now 4.85 and 4.89 MB, so there is little room for new layers there. The visibility layer at `south-gyle` was made again for the wider ring.
- **Partial surveys:** `blackdog` has survey for 39% of the area and `cockenzie` for 56%, partly because of the sea. There are no trees outside the survey.
- **Speed at the largest site** (`clydebridge`, M3 Max, measured with other work running): 7.3 ms a frame with, 5.2 ms without.

## Corrections and four more visibility maps (23 Dec 2026)

On JC's Mac only. JC approved five corrections, the "anywhere inside the boundary" method, and tracing Ravenscraig from the drawings in 26/00847/FUL.

- **Eye level, placed blocks:** where our code chose the position of the block (`westerhill`, `duns`, `coldstream`), the caption says so and gives no line-of-sight result.
- **Eye level, season:** broadleaved trees open bare from November to April and in leaf otherwise. The line of sight does not change with the season.
- **Eye level at `killean-cowal`:** the button was offered but could not open, because the site has no LiDAR. It is now hidden there. This fault was older than the review.
- **Killean's sea** is drawn at sea level on screen. The print was compared before and after at `killean-cowal`, `hunterston`, `cockenzie`, `blackdog`, `greenock` and `duns`, and every part was identical.
- **Planning details** were read from the council registers and the DPEA on 23 Dec 2026. Pre-application notices and screening requests are no longer called applications.
- **`ravenscraig`:** eight buildings traced from the site development plans, 166,091 m² together, 25 m high (West B: 26.6 m). Heights are the dimensions printed on the elevations. Generator flues, 3 m higher, are not modelled. The drawings were placed by their Ordnance Survey base map, because the council's own boundary is too coarse to fit (up to about 65 m from the drawn line). Fit: 0.9 m (west) and 1.2 m (east) RMS.

| Site | Method | Height | With trees and buildings, km² (of assessed) | Bare ground, km² (of assessed) |
|---|---|---|---|---|
| ravenscraig | drawn buildings | 25 to 26.6 m | 3.8 (51.4) | 43.8 (96.9) |
| westerhill | anywhere inside the boundary, 183 points | 15 m | 5.6 (54.7) | 36.2 (88.3) |
| duns | anywhere inside the boundary, 445 points | 24 m | 28.9 (81.1) | 38.8 (88.1) |
| coldstream | anywhere inside the boundary, 340 points | 15 m | 17.9 (84.4) | 55.0 (97.7) |

- **Power lines:** see the next section.

## Power lines in the visibility maps (24 Dec 2026)

The highest LiDAR surface along a power line is its wires, which stood in the maps as a solid wall. All nine maps with trees and buildings were made again without them. The bare-ground maps did not change.

| Site | Extent | Before, km² (of assessed) | Now, km² (of assessed) |
|---|---|---|---|
| larbert | 10 km | 10.7 (220.2) | 22.5 (224.5) |
| auchtertool-cato | 10 km | 6.3 (205.4) | 11.1 (208.8) |
| greenock | model and ring | 1.3 (56.4) | 1.5 (57.0) |
| chapelcross | model and ring | 33.5 (80.0) | 34.6 (80.7) |
| south-gyle | model and ring | 5.0 (49.3) | 5.7 (49.9) |
| coldstream | model and ring | 12.2 (82.9) | 17.9 (84.4) |
| duns | model and ring | 28.6 (80.9) | 28.9 (81.1) |
| westerhill | model and ring | 4.8 (54.0) | 5.6 (54.7) |
| ravenscraig | model and ring | 3.4 (50.6) | 3.8 (51.4) |

- **Method:** within 15 m of a mapped line (7.5 m of a minor line), anything in the 1 m survey less than 5 m across is taken out. Larger things, such as trees and buildings, stay.
- **Why 5 m:** at Larbert, 99% of the points along pylon lines had something over 6 m high as surveyed. A 3 m limit left 72%, and 5 m left 28%. What stays has not been checked line by line: it should be trees, buildings and pylons.
- **How much the choice matters at Larbert** (a quicker run with half the roof points): 18.2 km² at 3 m, 20.8 at 4 m, 21.7 at 5 m. A first version cleared everything in the strip and gave 24.3 km², but it also removed real trees.
- **Limits:** single trees under 5 m across beside a line are taken out with the wires. A line missing from OpenStreetMap still counts as solid.
- **Viewpoints:** the number of buildings that could be seen is the same as before at all eight listed viewpoints.
- **Eye level (24 Dec 2026):** the same wires are now out of the eye-level survey surface at all 26 sites with LiDAR surface data (0.1 to 17.5 ha a site; Auchtertool has the most). Nothing else in those files changed.
  - Before and after were compared at 60 listed viewpoints and public buildings at the six sites that give a line-of-sight result, with `visibility()` and the drawn proposal. Only Auchtertool changed: the primary school and the road outside it go from 8% to 10% of the outline in direct line of sight, and Boglily Road gains 3 of 1,623 points (still 29%).
  - Nothing went from hidden to visible, or the other way.
  - Eye level stands only on the model, close to the site, where few lines cross the view. The 10 km maps changed much more.
  - At sites with no listed viewpoint the opening point is chosen by the tool from this surface, so it could move.
- The earlier sheets and GeoTIFFs are kept in `output/ztv-before-power-line-fix/`.

### Every tree at Auchtertool, on computers (24 Dec 2026)

JC compared an example with the current version and asked for it at `auchtertool-cato`. `ring3d.py --full` writes a second file, `auchtertool-cato.ring3dfull.json.gz`, with every tree top found and no thinning. Trees within 800 m of the model get the model's own shapes, with trunks.

| | Lighter file | Full file |
|---|---|---|
| Loaded by | phones and tablets (touch, or up to 700 px wide) | computers |
| Trees | 40,395 | 108,815 |
| File | 0.31 MB | 0.67 MB |
| Triangles, with buildings | 794,140 | 3,023,800 |

The surroundings add about 2 ms a frame with the full file and up to 1 ms with the lighter one (M3 Max, 1724 x 1076). It has not been tried on a phone or an older computer. A computer with a touch screen as its main pointer also gets the lighter file. The other sites have only the lighter file.

### Closed woodland at Auchtertool, on computers (24 Dec 2026, trial)

JC asked what would fully close up the woodland, and agreed to try two steps at `auchtertool-cato`, on the model as well as in the ring. This replaces the full file described above; the other sites are not changed.

1. Every tree top found is drawn at true height, with its crown as wide as the canopy that belongs to it (the watershed already used for the eye-level view). The median crown radius goes from 3.1 to 4.6 m.
2. Canopy of 4 m or more that is still bare gets estimated trees at the mean canopy height measured there: one per 5 m cell on the model and up to 800 m from it, one per 8 m cell beyond. Their number and exact positions are not data. They are stored with the source "estimated", have no trunks, and the page says what they are.

| Canopy of 4 m or more covered by drawn crowns | Before | Measured crowns | With estimated trees |
|---|---|---|---|
| Model (every top in the full file) | 26% (5,040 trees) | 74% (6,899) | 93% (13,719) |
| Detail ring | 31 to 38% (108,815) | 76% (108,815) | 89% (152,170) |

About 6% of the crown area falls outside the canopy, because a round crown does not follow its edge. Clearings and felled areas stay open: an 8.3 ha wood mapped beside the reservoir has no canopy over 4 m in the survey, so it has no trees.

The full file is 1.1 MB. On an M3 Max at 1724 x 1076 a frame takes 15.3 ms with the ring and 13.4 ms without (14.3 and 13.1 before). The model's trees are swapped in when the full file loads. The bundle, the lighter file for phones and tablets, and the prints do not use them.

### Closed woodland at the other 25 sites (24 Dec 2026)

JC then asked for it at the other 25 Scottish sites with LiDAR (not `killean-cowal`, which has none). Each now has a `<site>.ring3dfull.json.gz` for computers.

| | Range over the 25 sites |
|---|---|
| Canopy covered on the model | 88 to 93% |
| Canopy covered in the detail ring | 85 to 90% |
| Trees in the ring | 33,937 (blackdog) to 255,819 (ravenscraig) |
| Trees on the model | 801 (duns) to 53,378 (ravenscraig) |
| Full file | 0.24 to 2.2 MB |

At ravenscraig, the heaviest, a frame takes about 19 ms at 1724 x 1076 on an M3 Max, and about 15 ms before. The Mac was busy with other work during these timings.

**Not all of it is LiDAR.** Where there is none, `canopy.py` takes canopy heights from the Meta/WRI global map. That is 49% of the land in blackdog's detail area, 2.4% at cockenzie and under 1% at ten others. The models themselves are not affected at blackdog (100% LiDAR). That map is smooth, so it gives few separate tree tops, and more of the ring's trees there are estimated (44%). The share is recorded as `canopy_fallback_pct` in the bundle and both files, the credit is added, and the page says it. The lighter files had used the same map without saying so.
