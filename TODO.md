# Later

Work noted for later, not yet planned or approved. Site-record checks are in
`data/sites/TODO.md`.

## Water (from docs/claude-code-prompt-water.md, Dec 2026)

- **Where drainage goes.** Scottish Water sewer catchments (drainage operational
  areas) and septic-tank works as one layer. Both services are queried during
  `bake --water` but only counted (`water.supply_catchments.extras`); nothing is
  drawn. Their licence status needs the same check as the supply catchments.
- **Mains access.** Scottish Water stopcock density (connected properties)
  against DWQR Private Water Supply Sources (unconnected supplies). Aggregate the
  stopcocks to a density surface; never draw household points.
- **Flow accumulation from the LiDAR DTM**, to compare with the SEPA
  surface-water extents and to catch channels below SEPA's 10 km² river-network
  threshold. Would be MODELLED by this project, so it needs its own method note.
- **Watershed walls.** SEPA baseline confluence inter-catchments
  (`https://map.sepa.org.uk/server/rest/services/Open/Hydrography/MapServer/10`).
- **Surface-water depth, velocity and flow direction.** Not in SEPA's
  `Open/Flood_Maps` REST service (checked 1 Dec 2026); only in the national
  geodatabases. Needs a download, a size budget and a licence check before any
  work. The bundle records this under `water.surface_water.unavailable`.
- **Scottish Water licence.** The supply-catchment licence is still "to verify"
  (data.gov.uk says "Licence: not set"; the ISO metadata says OGL). Confirm with
  Scottish Water before any public release that shows the layer.
- **Draft layer notes.** The "why" text for both water layers in
  `data/layers.json` is marked `why_status: "draft, for JC review"`.

## Pollution (from docs/claude-code-prompt-pollution.md, Dec 2026)

- **Licences.** SPRI workbooks, SEPA authorised sites and NAEI grids are all
  "to verify" in DATA_LICENCES.md; the caption says so while either layer is
  on. Confirm at the source before any public release that shows them.
- **SPRI 2024.** Published only as a dashboard, with no full-data file (checked
  2 Dec 2026). Add it to `providers/spri.py` FILES when SEPA publishes one.
- **NAEI units.** t/km²/yr is inferred from the grid totals; CO₂ is mapped as
  carbon (×44/12 for CO₂). Confirm both against the NAEI mapping methodology.
- **NAEI sectors.** The 11 SNAP sector grids are in the cache but have no UI.
- **Permit join.** SPRI has no authorisation number; 16 of 125 sites have no
  permit matched by name within 500 m. A shared key from SEPA would replace it.
- **Draft layer notes.** The "why" text for the pollution layers in
  `data/layers.json` is marked `why_status: "draft, for JC review"`.

## Eye-level views (from docs/claude-code-prompt-eye-level.md, Dec 2026)

- **Curvature and refraction.** Radius and coefficient are to be confirmed against the Landscape Institute's TIN 09/19. NatureScot's 2017 guidance (Annex D) has `(1 − 2k)`; our code has `(1 − k)`. Fix proposed in `docs/ztv-method.md`, waiting for JC.
- **Viewpoints.** The 15 at auchtertool-cato, larbert, chapelcross and cayuga-lansing are drafts by the project team, for JC
  review. None comes from an applicant's LVIA: no such list is in the repository. The other 28 sites have none yet, and open
  at a public road about 500 m from the site.
- **Photograph with our wireline (Stage 5).** Not built: it waits for JC to accept Stages 1 to 4.
- **Zone of theoretical visibility.** A map of every place a proposal could be seen from. It needs its own brief, following
  GLVIA3 and NatureScot practice.
- **AVR 2 and 3, night lighting, animation.** Out of scope.
- **AR on phones.** TGN 06/19 (4.6) notes that its scale varies; it needs its own design work.
- **Draft note.** The "why" text under `modes` in `data/layers.json` is marked `why_status: "draft, for JC review"`.

## Site layers (from docs/claude-code-prompt-seven-layers.md, Dec 2026)

- Night lights: add each new year when NASA publishes it (about March). Needs an `EARTHDATA_TOKEN` from a free NASA account, which lasts 60 days
- Scottish historic maps: needs the National Library of Scotland's written permission, and the British Library's for Roy
- Community council areas beyond North Ayrshire: needs the Improvement Service's file from Spatial Hub
- SIMD: replace 2020v2 when the next edition is published (due 28 January 2027)
- New York: Version 2.0 of the disadvantaged communities designation, once NYSERDA publishes it as data
- Spare grid capacity (headroom): needs an SP Energy Networks account, or a stated licence from SSEN or a New York utility
- Zone of theoretical visibility
- Scotland's updated peatland map for muirburn licensing
- Land Capability for Agriculture
- Air Quality Management Areas and round 4 noise maps
- PeeringDB, if it gives permission (request drafted, not sent)
- Heat reuse against Local Heat and Energy Efficiency Strategies, with the CLAIMED label if confirmed

## Detail ring (from docs/claude-code-prompt-detail-ring-wide.md, Dec 2026)

- Trees, aerial photographs and geology in the ring
- NLCD land cover beyond the model in New York
- A ring for areas the user draws
- North, south, east and west section cuts must slice the ring exactly as they slice the terrain round it
- Softening: confirm the default (`RING_SOFTEN` in `web/js/scene/ring-math.js`)

## Building heights (from docs/claude-code-prompt-gis-quality.md, Dec 2026)

- New York: measure heights from the USGS 3DEP point clouds. Its gridded product is bare ground only
- Draw buildings mapped as OpenStreetMap relations in the browser (at least 20 are missing; see docs/gis-quality.md)
- Buildings with one much taller part: draw the parts at their own heights
