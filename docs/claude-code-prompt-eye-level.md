# Task: eye-level viewpoints (TGN 06/19 wireline views)

> Paste this into a Claude Code session opened at the root of `hyperscale-landscapes`.
> Written 20 Dec 2026. It builds on `claude-code-prompt-data-centre-v2.md` (proposed
> massing from planning records) and the context views (PLAN, 26 Nov 2026).

## Context

Every view the app makes today is from above: an orbiting camera held at 12–70°
elevation, terrain at ×2. That suits a model on a table. It isn't how anyone meets a
data centre, and it isn't the form planners and reporters work with.

Planning practice in the UK pictures development from where people stand. The
Landscape Institute's *Technical Guidance Note 06/19: Visual Representation of
Development Proposals* (17 Sept 2019; the LI says it is under review) is the
reference. Read it before you start; a copy is at
<https://www.midsussex.gov.uk/media/psmlorzu/cd_173-landscape-institute-technical-guidance-note-06_19-visual-representation-of-development-proposals.pdf>.
What matters here:

- Four Visualisation Types. **Type 2 is a 3D wireline or model**: non-photographic,
  showing the form of a development. Type 3 is a photowire or photomontage (photo
  plus model). Type 4 is survey-verified. Every image must say its type.
- **AVR levels** say how much of the proposal is shown: Level 0 location and size
  only (an outline); Level 1 massing; Level 2 architectural form; Level 3 rendered
  materials.
- A **reference frame**: 50 mm lens on a full-frame sensor, 39.6° horizontal field
  of view, printed 390 × 260 mm on A3 and viewed at about arm's length (≈ 542 mm).
  Enlargement is stated relative to this 100 % frame.
- **Per-view metadata** (TGN Appendix 10): Visualisation Type; projection (planar or
  cylindrical); enlargement factor; date and time; field of view; direction of view;
  grid coordinates and ground height (m AOD); distance to the site boundary; lens
  height above ground (1.5–1.65 m, with a reason if outside that).
- A **written method** covering height-data source and resolution, how the model and
  camera were placed, software, accuracy and limitations.
- Visualisations must be accurate, to scale and not misleading, and anything that
  doesn't fit Types 1–4 must not pass for one.

**What we're building:** an *eye-level* mode that places a camera at a person's eye
height at a chosen viewpoint and renders an honest Type 2 wireline/model view of the
land as it is, with the proposed data centre (where the planning record supports it)
at AVR Level 0 or 1. It also exports a TGN-style A3 sheet. An optional later stage lets
a user lay the wireline over their own photograph (an unverified Type 3 photowire).

This is the bridge from the tool's model-on-a-table language to the formats that
planning officers, reporters and inquiries already read. It also opens the
"AI in situ" / community photography work. Keep it plain: we are adopting TGN's
discipline of disclosure, not producing verified visualisations, and every output
says so.

## Constraints (non-negotiable)

- Read first: PLAN.md (D2, the context-view records, §7 captions), BRIEF.md,
  DATA_LICENCES.md, `web/js/scene/scene.js`, `screenterrain.js`, `apron.js`,
  `apron-math.js`, `datacentre.js`, `datacentre-math.js`, `props.js`, `caption.js`,
  `legend.js`, `scalebar.js`, `web/js/urlstate.js`, `web/js/app.js`,
  `web/js/export/viewer.js`, the pipeline's `bake.py` and `providers/`, and
  `docs/claude-code-prompt-data-centre-v2.md`. Follow the existing provider, cache,
  provenance, bundle, i18n, URL-state and test patterns.
- **Print is unchanged.** 3MF/STL output is byte-identical before and after. Diff an
  export to prove it. Eye-level mode is screen and artefact only.
- **No exaggeration at eye level, ever.** In eye-level mode terrain, buildings and the
  data-centre massing are all ×1, whatever the model setting. There is no control to
  change it. The caption says "True scale (no height exaggeration)". Leaving the mode
  restores the user's previous settings.
- **Nothing schematic stands in the view unlabelled.** Anything that could hide or
  reveal the site from eye level (trees, hedges, buildings, the proposal) must come from
  data and be labelled DATA / CONTEXT / ASSUMED / SCHEMATIC in the legend and manifest
  as elsewhere. Schematic props (e.g. tree glyphs in `props.js`) are **off** in eye-level
  mode. If a screening source is missing, the view shows the land bare and the caption
  says "Bare ground: trees and buildings not modelled beyond X". Never invent screening.
- **The proposal is drawn only from the planning record**, exactly as in data-centre v2:
  solid line = documented, dashed = indicative, flat fills, nothing that glows or moves.
  If a site has no sourced extent and height, eye-level still works but shows no
  proposal, and the caption says "No proposal shown: no published extent and height."
- **Privacy (D5, §9).** Curated viewpoints are public places only (roads, paths, school
  gates, village greens, hill summits, public buildings' frontages). If a user clicks a
  private dwelling, warn before export that the grid reference will be printed on the
  image, and offer to round the printed coordinate to 100 m (the camera itself stays
  where it was placed; the rounding is stated). No person fields anywhere.
- The page stays black and white (PLAN, 24 Nov). Wirelines are ink; the land takes the
  look's palette as now.
- British English in all UI strings, captions and docs; add i18n strings, and follow
  the region rules for units (NY: feet first, metric in brackets).
- Work in stages. After each stage show me screenshots and the numbers asked for.
  Use `auchtertool-cato`, `larbert` and `chapelcross` as the test sites (documented,
  mixed and indicative evidence), plus one NY dev site.

## Stage 1: geometry and maths (pure functions, tested first)

Put these in a new `web/js/scene/eyelevel-math.js`, mirrored in Python under
`pipeline/hyperscale_landscapes/` where the Python tier needs them. Share test
fixtures between Node and pytest (follow `test_query_parity.py`).

1. **Camera placement.** Given a viewpoint (E, N in the region's grid; OSGB 27700 for
   Scotland, UTM or lat/lon for NY) and a lens height (default 1.6 m, allowed
   1.5–1.65 m without a reason; outside that range only with a stated reason string),
   sample ground height from the **best available terrain at that point** (LiDAR DTM
   inside the model; context elevation in the apron; report which) and set the camera
   at ground + lens height. Return the ground height in m AOD (NY: the DEM's datum,
   stated) and the source.
2. **Field of view.**
   - `planar` single frame: 39.6° HFoV, 3:2 aspect (the TGN reference).
   - `cylindrical` panorama: 90° default, up to 180°.
   - `hfovFromLens(focalMm, sensorWidthMm)` for Stage 5 photos. Unit-test that
     50 mm on 36 mm gives 39.6°.
3. **Earth curvature and refraction.** Apply the drop `d² / 2R × (1 − k)` to distant
   vertices in eye-level mode. Take R and k from LI TIN 09/19 *Earth Curvature*; if you
   can't get the note, use R = 6,371 km and k = 0.075, flag it in PLAN.md as "to
   confirm against TIN 09/19", and record the values used in the manifest. Test the
   drop at 1, 5 and 10 km.
4. **Distances.** Distance from the camera to the nearest point of the application red
   line, and to the nearest documented or indicative building. Report both; the
   caption uses the red line.
5. **Visibility check (not a ZTV).** Cast rays from the camera to a grid of points on the
   proposal's outline and top (heights from `datacentre-math.js`) against the terrain
   (and Stage 2's surface model when on). Return the fraction visible and the highest
   visible part. This drives a caption line, e.g. "From here, about 40 % of the
   proposed building outline is in direct line of sight (bare ground)". It is **not** a
   zone of theoretical visibility; don't call it one.

Tests: placement on a synthetic slope; the HFoV identity; curvature drop values;
red-line distance on a known polygon; the visibility fraction on a synthetic ridge
(fully hidden, half hidden, fully visible).

## Stage 2: terrain good enough to stand in

The model is LiDAR at 2 m, but the context apron is about 20 m (Terrarium or
Copernicus), and nothing exists beyond 1.6 km. At eye level that matters: the
foreground is in front of the lens, and the horizon is often several kilometres away.

1. **Surface model for screening (Scotland).** Check whether the Scottish Public Sector
   LiDAR bucket (`srsp-open-data`) has a DSM product for each curated site, and its
   licence. If so, add a provider that reads the DSM at 2 m over the model area and
   writes it to the bundle as a separate layer (`elevation.lidar_dsm`, same encoding),
   with survey year in the provenance. In eye-level mode offer "Ground only (DTM)" or
   "Ground, trees and buildings (DSM)", default DSM where it exists. The caption names
   which, and the survey year. NY: say whether 3DEP has a first-return surface; if not,
   use DTM plus OSM buildings at stated heights and say "trees not modelled".
2. **Horizon terrain.** Add an optional bake, `--eyelevel-horizon KM` (default 10), that
   fetches Copernicus GLO-30 out to that distance around the site, coarse and screen
   only, and stores it as `context.horizon` in the bundle. Bump the bundle schema (next
   `site-bundle@N`) and update `bundle.schema.json`.
3. **Edge of data.** Anywhere the view runs past the furthest terrain we have, draw a thin
   dashed ink line along the last modelled ridge and write in the caption "Terrain beyond
   X km not modelled". Never let open sky stand in for missing land.
4. **Data bands.** The caption and method note list the terrain source by distance band,
   e.g. "0–0.8 km LiDAR DSM 2 m (2021); 0.8–2.4 km context 20 m; 2.4–10 km Copernicus
   30 m".
5. Numbers: gzipped bundle size before and after per site (target under +2 MB; propose
   thinning if over); bake time; DSM coverage per site.

## Stage 3: the eye-level view in the web app and offline viewer

1. **Entering the mode.** A new **Eye level** button beside the camera presets. The user
   picks a viewpoint in one of three ways:
   - a **curated viewpoint** from the site file (see 4 below);
   - a **receptor** from the receptors layer (schools, care homes, community centres,
     etc.), snapped to the nearest public frontage or road point;
   - **click on the model** or **type a grid reference**.
   Then set the direction of view (default: towards the centroid of the red line, or
   of the site if there is no proposal), the projection (single frame or panorama),
   lens height and Terrain/DSM choice.
2. **Rendering.**
   - A true perspective camera at the computed position, with the HFoV fixed (no zoom,
     no dolly). Turning left/right and tilting are allowed, with tilt held to ±10° and
     shown in the caption.
   - Panorama: render strips and stitch into a cylindrical projection (or use a
     cube-map then reproject; say which and why). Keep it legible at 180°.
   - Land in the current look's palette with the existing lighting; sun position from a
     stated date and time (default: today, 12:00 local; user-settable). The caption
     prints them.
   - **The proposal as wireline.** Documented features as solid ink lines; indicative as
     dashed (v2 dash pattern, in world units). Parts hidden by terrain or the DSM are
     drawn as **thin dotted lines** (a "hidden line"), so the user sees where the
     building would be even when it is out of sight. Offer three styles:
     `outline` (AVR Level 0: red line and footprints only, on the ground),
     `massing` (AVR Level 1: flat-shaded volumes, ink edges; default) and
     `wireline only` (no fill). Nothing beyond Level 1. The caption and sheet print the
     AVR level.
   - Labels: off by default. When on, label only named places and the site in the
     existing label style. No labels floating in the sky.
   - Turn off soil sides, geology walls and the context fade in this mode.
3. **URL state** (`urlstate.js`, with round-trip tests):
   `?eye=E,N&h=1.6&dir=203&tilt=0&proj=planar|cyl&hfov=39.6|90…&surf=dtm|dsm&avr=0|1&wire=1&t=2026-12-20T12:00`.
   Coordinates in the region's grid. A shared link must reproduce the same view.
4. **Curated viewpoints.** Add an optional `viewpoints` list to site files and the site
   schema: `id`, `name`, `kind` (`road`, `path`, `school`, `summit`, `settlement`,
   `public_building`, `other`), grid coordinates, optional `direction`, `why` (one line:
   why this viewpoint matters), `source` (who proposed it; a community group, the
   developer's LVIA viewpoint number, or "project team"). Where an application's LVIA
   lists viewpoints, add them with `source: "Applicant LVIA VP n"`, so the same spots
   can be compared directly. Add 3–5 for each test site and mark `why` text as
   `why_status: "draft, for JC review"`. Lint: no person fields, public places only.
5. **Offline viewer.** The downloaded viewer gets the same mode (one file, works
   offline). Curated viewpoints travel with it.
6. Numbers: frame time on the default eye-level view vs the default orbit view; panorama
   render time at 90° and 180°.

## Stage 4: captions, the A3 sheet and the method note

1. **Caption strip** (drawn into the canvas, top and bottom as §7 requires). In eye-level
   mode it carries, at minimum:
   - "Visualisation Type 2 (LI TGN 06/19): 3D model/wireline. Not a photomontage; not
     verified."
   - "AVR level 0 | 1"; projection; HFoV; "True scale (no height exaggeration)".
   - viewpoint name, grid reference, ground height (m AOD), lens height, direction of
     view (° from grid north), distance to the red line;
   - date and time of the render's sun; terrain sources by band; DSM or DTM and survey
     year; "Terrain beyond X km not modelled" where it applies;
   - the proposal's evidence line from v2 (documented/indicative, sources, heights);
   - the visibility line from Stage 1.5, with "(bare ground)" or "(with trees and
     buildings, DSM YEAR)";
   - the usual data and licence credits, and the CC BY-NC-SA notice.
2. **A3 sheet export** (`web/js/export/eyelevel-sheet.js`, plus the Python tier via
   Playwright for full resolution). A landscape A3 PDF and a 300 dpi PNG:
   - the view at **100 %** (planar: 390 × 260 mm image at 39.6°); panoramas at the same
     vertical scale, so a 90° panorama is wider and runs over two sheets or a stated
     reduction (say which, and print the enlargement factor);
   - beneath it, a **location plan**: a small top-down map of the model with the
     viewpoint, the view cone and the red line, plus a north arrow and scale bar;
   - a **metadata panel** with every TGN Appendix 10 item listed above;
   - the line "View at comfortable arm's length (about 54 cm) with the image printed at
     A3", and "Visualisation Type 2: illustrative; not a substitute for a site visit";
   - Optional second sheet: the same view at 150 % (TGN's common enlargement for close
     views), labelled with its factor.
   Social-media sizes stay available for eye-level images but carry an extra caption
   line: "Reduced for screens: not to TGN scale."
3. **Method note.** A generated `method_<site>_<viewpoint>.md` (and a section in the
   manifest) covering: purpose and intended users of the image; terrain and surface
   sources, resolution and years; how the camera and the proposal were placed;
   georeferencing fit (from v2); curvature and refraction values; software and
   versions; known limitations (no seasonal variation, OSM positional accuracy, no
   verification survey, sun model only). Add a static page `web/method.html` explaining
   the eye-level mode, what TGN 06/19 is, and what our images are and are not, linked
   from the caption strip.
4. Legend: an entry for the hidden-line style, the edge-of-data line, and documented vs
   indicative.

## Stage 5 (optional, behind `?dev=1` and a flag): your photo plus our wireline

Only after Stages 1–4 are accepted.

1. The user loads their own photograph. **It never leaves the browser.** Read EXIF
   (focal length, 35 mm-equivalent focal length or sensor, GPS, date/time, direction if
   present) with a small vendored parser. Compute HFoV from the lens. If GPS is missing,
   the user places the viewpoint by hand.
2. Alignment: the user marks two or more target points (a pylon, a building corner, a
   hilltop) on the photo and on the model; solve for heading, tilt and roll (and a small
   FoV correction) by least squares. Report the residual in pixels and in degrees.
3. Output: the photo with the wireline over it (a photowire), labelled "Visualisation
   Type 3 (photowire), unverified: alignment by targets, residual X px; camera position
   from phone GPS (±Y m)". Never call it a photomontage. Never render a photo-real
   building into it.
4. Strip the user's EXIF from every export (TGN 4.4.3 warns about people and number
   plates linked to time and location; the same goes for GPS in files sent on).
5. Add a one-page guide, `docs/guide-viewpoint-photos.md`: how to take a photo for this
   (phone held level at eye height, main camera lens not ultra-wide, note the time and
   place, shoot towards the site, a second frame either side for a panorama, no faces
   or number plates).

## Stage 6: documentation and licences

- PLAN.md: a dated decision record (20 Dec 2026): eye-level mode; TGN 06/19 as the
  reference and its review status; Type 2 / AVR 0–1 only; ×1 forced; DSM where
  available; hidden lines; viewpoints public only; why we don't claim Type 4.
- DATA_LICENCES.md: the DSM product and its licence; Copernicus horizon terrain; the
  LI TGN cited (not redistributed).
- README: a short "Eye-level views" paragraph and one A3 sheet as a screenshot.
- `layers.json`: "why" text for the eye-level mode, marked draft for JC review.

## Out of scope (note in TODO.md, don't build)

- A zone of theoretical visibility (ZTV) map. It's the natural next step and should
  follow GLVIA3/NatureScot practice; it needs its own brief.
- Photo-real rendering of the proposal (AVR 2–3), night-time lighting, or anything
  animated.
- AR on phones in the field. TGN 4.6 notes AR's variable scale; it needs its own
  design work.

## Done when

- [ ] 3MF/STL byte-identical (diff shown).
- [ ] Stage 1 maths has Node and pytest tests that share fixtures and pass.
- [ ] Bundles rebaked with DSM (where available) and horizon terrain; sizes, bake times
      and DSM coverage reported.
- [ ] Eye-level views at 3+ curated viewpoints on each test site, in all looks, single
      frame and 90° panorama, with DTM and DSM, documented and indicative proposals
      drawn correctly, hidden lines where the proposal is out of sight.
- [ ] Every eye-level image carries the full caption; exaggeration is ×1 and can't be
      changed in the mode.
- [ ] A3 PDF sheets for those viewpoints, with the 100 % view, location plan and the full
      metadata panel; printed check on one sheet that the 39.6° image measures 390 mm.
- [ ] URL `?eye=` round-trips and reproduces the view; the offline viewer has the mode.
- [ ] Method note generated per viewpoint; `web/method.html` published.
- [ ] PLAN.md, DATA_LICENCES.md, README and TODO.md updated.
