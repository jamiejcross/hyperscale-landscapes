// Curated sites: data/sites/index.json plus one GeoJSON per site, and an
// optional pre-baked bundle (OSM features + elevation tiles) so that the
// common path makes no third-party requests at all.
import { gunzipSync, strFromU8 } from '../../vendor/fflate.js';

export async function listSites(search = globalThis.location?.search || '', pageRegion = null) {
  const r = await fetch('data/sites/index.json');
  return pageSites(publicSites((await r.json()).sites, search), pageRegion);
}

// Each region has its own page (web/scotland/ and web/new-york/,
// the second from tools/make_region_pages.py); a page lists only its own
// region's sites. Sites without a region are Scottish. No page region: all.
export function pageSites(sites, pageRegion = null) {
  return pageRegion ? sites.filter(s => (s.region || 'GB-SCT') === pageRegion) : sites;
}

// Sites marked dev_only (the New York sites until the release gate passes:
// licences, the US legal basis and the Indigenous tiered rule) are listed
// only with ?dev=1 in the URL.
export function publicSites(sites, search = '') {
  const dev = new URLSearchParams(search).get('dev') === '1';
  return dev ? sites : sites.filter(s => !s.dev_only);
}

export async function loadSite(entry) {
  const site = await (await fetch(`data/sites/${entry.file}`)).json();
  let bundle = null;
  if (entry.bundle) {
    const r = await fetch(`data/sites/${entry.bundle}`);
    if (r.ok) bundle = JSON.parse(strFromU8(gunzipSync(new Uint8Array(await r.arrayBuffer()))));
    // A bundle baked for a different area (e.g. before the default extent
    // changed) would leave gaps: ignore it and fetch live instead.
    const a = bundle?.bbox, b = site.properties.model_bbox;
    const same = a && ['min_lat', 'max_lat', 'min_lon', 'max_lon'].every(k => Math.abs(a[k] - b[k]) < 1e-6);
    if (bundle && !same) bundle = null;
  }
  return { site, bundle };
}

// The eye-level companion file (LiDAR surface model, 10 km horizon, grid fit),
// fetched only when the eye-level view is opened. Null where a bundle has none.
export async function loadEyelevel(bundle) {
  if (!bundle?.eyelevel?.file) return null;
  const get = () => fetch(`data/sites/${bundle.eyelevel.file}`), r = await get().catch(get);   // one more try if the connection drops
  if (!r.ok) throw new Error(`terrain file ${r.status}`);
  return JSON.parse(strFromU8(gunzipSync(new Uint8Array(await r.arrayBuffer()))));
}

// Buildings and trees in 3D across the detail ring (pipeline ring3d.py; trial), fetched after the ring is on screen.
// A site may also have a fuller file with every tree; phones and tablets keep to the lighter one.
export const ring3dFile = (note, light) => (!light && note.full || note).file;
export const lightDevice = () => !!globalThis.matchMedia?.('(max-width: 700px), (pointer: coarse)').matches;
export async function loadRing3d(bundle) {
  const r = await fetch(`data/sites/${ring3dFile(bundle.ring3d, lightDevice())}`);
  if (!r.ok) throw new Error(`ring buildings and trees ${r.status}`);
  return JSON.parse(strFromU8(gunzipSync(new Uint8Array(await r.arrayBuffer()))));
}

// The LiDAR surface on its own and the visibility map over it (pipeline lidar_surface.py): the list of sites that
// have the files, then one site's file and pictures, fetched only when the LiDAR surface or Visual screening is shown.
export const listLidar = () => fetch('data/sites/lidar.json').then(r => (r.ok ? r.json() : {})).catch(() => ({}));
export async function loadLidar(entry) {
  const r = await fetch(`data/sites/${entry.file}`);
  if (!r.ok) throw new Error(`LiDAR surface ${r.status}`);
  return JSON.parse(strFromU8(gunzipSync(new Uint8Array(await r.arrayBuffer()))));
}
export const loadPicture = file => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error(`${file} could not be loaded`)); i.src = `data/sites/${file}`; });

// The site's thinned LiDAR returns (pipeline survey_points.py), unzipped; fetched only when the Point Cloud style is shown.
export async function loadSurveyPoints(bundle) {
  const get = () => fetch(`data/sites/${bundle.survey_points.file}`), r = await get().catch(() => new Promise(ok => setTimeout(ok, 400)).then(get));   // one more try, as for the terrain file
  if (!r.ok) throw new Error(`survey points ${r.status}`);
  return gunzipSync(new Uint8Array(await r.arrayBuffer()));
}
