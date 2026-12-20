# Hyperscale Landscapes

An Open Tool for Making and Printing Landscape Data Visualisations around Hyperscale Data Centres
Designed by humans, responsibly built with AI for use in campaigning, communications, and research.

Planning documents reduce proposed data-centre sites to red lines and grid references. Many people and organisations are resorting to the use of AI as they try to visualise the impacts of hyperscale data centres on landscapes.  

This toolkit uses open data sets and traditions of landscape visualisation in data science, architecture, art and design to turn a site into evidence people can hold and share.

- **3D-printable models.** These are multi-colour terrain models showing rivers,
  power lines and substations, old mines and bings (spoil heaps), homes and
  schools. In Scotland the terrain comes from Scottish Government LiDAR; in
  New York (in development) from the USGS 3D Elevation Program. The printed
  models show the land as it is: they do not include the proposed buildings,
  whose size and shape are rarely published precisely enough to print.
- **Digital artefacts.** These are rotating GIFs, landscape images, cross-sections and
  interactive 3D viewers, sized for Facebook, WhatsApp, slides and
  leaflets. On screen, an optional **Data centre (proposed)** layer draws a
  proposal where the planning record publishes its extent and height: solid
  lines for what is documented, dashed lines for what is indicative, and
  nothing symbolic.

Every model and image states its data sources and its vertical
exaggeration, because these are used as evidence.

> **Status: early development (Phase 4 of 7).** The browser app and the Python
> command-line tool both build multi-colour print files, captioned images and
> offline 3D viewers, for 27 curated Scottish sites or any area you draw.
> Five New York sites are in development: they appear only with `?dev=1` and
> are not public until the release gate below is clear. The scale card, info pack and
> beginners' guides are still to come. See [PLAN.md](PLAN.md).

## For organisers

You don't need to install anything. Open the web app, pick a curated site or
draw an area, and preview it in 3D. From there you can:

- save **images** for Facebook, WhatsApp, slides or leaflets, with a caption
  showing the sources and the height exaggeration built into the picture;
- make a **rotating GIF or video** of the model (square, portrait or wide;
  GIFs kept under 8 MB; MP4 where your browser supports it, for WhatsApp);
- draw a **cross-section** line, for example from a village through the site
  to a substation, and save the profile as an image, at true scale unless you
  choose otherwise;
- download an **interactive 3D viewer**, a single file that opens in any
  browser, works offline, and can be emailed;
- download a **print file** for a 3D printer.

The **Context views** at the top of the layers panel show one view at a time,
on screen only and never in the print. **Terrain** (the default) is the land
about 1.6 km beyond the model, with the main roads, railways, water, buildings
and place names, running on from the model's edge with a light fade.
**Electricity Grid** is the electricity network: pylons, poles and overhead
lines, with the model's edge fading into the background in the same way. With
either, the camera stays above the ground and the soil sides and geology walls
are off. **Geological** shows the model as a block of ground, with its soil
sides and geology walls. Labels are a separate layer, off by default.

![Auchtertool in the Terrain view](docs/img/auchtertool-context.png)

The preview offers a land-cover map or open satellite imagery (Sentinel-2,
10 m) as the surface. It all runs in
your browser. The browser's print files are lower resolution than the
command-line tool's. For exhibitions or planning hearings, ask a maker or
researcher to run the command-line tool.

To run the web app locally: `python3 tools/serve.py`, then open
<http://localhost:8765>. It tells the browser not to reuse stored copies of the
code, so edits show on the next reload.

### In development: eye-level views

Planning applications show a development from where people stand, following
the Landscape Institute's *Technical Guidance Note 06/19: Visual
Representation of Development Proposals*. An **Eye level** mode is planned
that puts the camera at eye height (about 1.6 m) at a chosen viewpoint, such
as a road, a path, a school gate or a hilltop, and draws the land and any
documented proposal at true scale, with no height exaggeration. Each view will
say what kind of image it is in TGN terms (a 3D model/wireline, not a
photomontage, and not verified), with the viewpoint, direction, field of view,
distance to the site and data sources, and can be exported as an A3 sheet.
See the brief in
[docs/claude-code-prompt-eye-level.md](docs/claude-code-prompt-eye-level.md).

## For technical users

```bash
pip install -e "pipeline[uk]"          # from a checkout; Python 3.10+
hyperscale sites list
hyperscale build --site auchtertool-cato
hyperscale build --min_lat 56.0916 --max_lat 56.1064 --min_lon -3.3054 --max_lon -3.2457 --stl
```

### Presets and layers

```bash
hyperscale build --site auchtertool-cato --preset residues
```

Elevation in Scotland comes from the Scottish Public Sector LiDAR terrain
model (bare earth, read at 2 m from the public `srsp-open-data` bucket; newer
surveys take priority). Any gaps are filled from Copernicus 30 m, and the
manifest records how much. `--elevation copernicus` or `--elevation srtm`
uses the coarser global sources instead.

In New York the terrain comes from the USGS 3D Elevation Program Seamless 1 m
DEM (S1M, public domain), read at 2 m, with gaps filled from Copernicus. Units
on screen, in captions and on the engraved base follow the region: feet,
miles and acres first with metric in brackets, and dates as "December 2, 2026".
The New York bundles also carry an aerial-photograph drape from the USDA
National Agriculture Imagery Program (NAIP, public domain, 0.6 m; screen
only, never printed), NLCD land cover and tree canopy, USGS hydrography, EPA
TRI and NEI records, EIA-860 power plants and USGS SGMC bedrock (1:250,000).

| Preset | Filament slots |
|---|---|
| `power-and-place` (default) | Land · Water · Power, roads and rail · Buildings |
| `residues` | Land · Water · Industrial residues · Buildings, roads and rail |
| `full` | up to eight objects |
| `classic` | Land · Water · Roads · Buildings (the original layout) |
| `single-colour` | one watertight STL |

The underside of the base is engraved with the site name, the height exaggeration,
the data sources, the date, a north arrow and a scale bar. Turn the model over to
read them.

Outputs go to `./output/`:

- `terrain_*.3mf`: one object each for Land, Water, Roads and Buildings, pre-assigned to filament slots 1–4
- `terrain_*.stl`: with `--stl`, a single watertight body for one-colour printing
- `features_*.geojson`: power, rail, residues, receptors and land cover, for the viewer
- `viewer_*.html`: with `--viewer`, the offline interactive 3D viewer at full resolution
- `manifest_*.json`: statistics, printability check, pause heights for single-extruder colour changes, and full data provenance

Downloads are cached in your user cache folder (`~/.cache/hyperscale-landscapes`
on Linux, `~/Library/Caches/hyperscale-landscapes` on macOS).

Defaults: 150 mm print, terrain height ×2, buildings at true height, 5 mm
base. The models are designed to print **without supports**.

### Development briefs

Each feature is specified in a Claude Code brief in `docs/`
(`claude-code-prompt-*.md`), written before the work starts. They record the
decisions, constraints and checks behind each part of the tool.

## Data and licences

Map data © OpenStreetMap contributors (ODbL). Elevation, coastline and other
sources are listed with their licences in [DATA_LICENCES.md](DATA_LICENCES.md).
Curated site data is CC BY 4.0. The source code is GPL-3.0-or-later
([LICENSE](LICENSE)). All exports and downloads are
[CC BY-NC-SA 4.0](LICENCE-CC-BY-NC-SA-4.0.txt): this is a non-commercial
research and educational project (University of Glasgow, UK; Cornell University, USA). See the terms of use at the top of
[DATA_LICENCES.md](DATA_LICENCES.md).

### New York: the release gate

```bash
python tools/release_gate.py      # lists what is still open; exits 1 until it is clear
```

Nothing from New York goes public until the gate is clear: every US licence
still **to verify**, the US legal basis for planning material (still a draft
in DATA_LICENCES.md), every site still behind `dev_only`, and every site whose
Indigenous record does not meet its tier. JC signs items off in
`data/release_signoffs.json`; Indigenous items clear only from the site record.
The bake refuses a New York site that is not `dev_only` while its items are open.

## Credits

Jamie Cross (University of Glasgow) and Alex Nading (Cornell University).
See [CITATION.cff](CITATION.cff).
