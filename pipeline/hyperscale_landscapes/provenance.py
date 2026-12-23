"""Data provenance: map each provider ``source`` id to its licence and
attribution text.

Every manifest records the full provenance, and every export prints the
short attribution.  ``status`` says whether the licence wording has been
checked against the publisher's own licence page; anything still
``"to verify"`` is listed in DATA_LICENCES.md for review before release.
"""
from __future__ import annotations

SOURCES: dict[str, dict] = {
    "osm-overpass": {
        "name": "OpenStreetMap (via the Overpass API)",
        "licence": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "url": "https://www.openstreetmap.org/copyright",
        "status": "verified",
    },
    "srtm-30m": {
        "name": "SRTM 1 arc-second (via AWS Terrain Tiles, 'skadi')",
        "licence": "Public domain (NASA/USGS)",
        "attribution": "Elevation: NASA/USGS SRTM",
        "url": "https://registry.opendata.aws/terrain-tiles/",
        "status": "to verify",
    },
    "copernicus-30m": {
        "name": "Copernicus DEM GLO-30",
        "licence": "Copernicus DEM licence (free, attribution required)",
        "short": "Elevation: Copernicus DEM © DLR, Airbus; EU/ESA",
        "attribution": ("Elevation: Copernicus DEM GLO-30 © DLR e.V. 2010–2014 "
                        "and © Airbus Defence and Space GmbH 2014–2018, provided "
                        "under COPERNICUS by the European Union and ESA"),
        "url": "https://registry.opendata.aws/copernicus-dem/",
        "status": "to verify",
    },
    "usgs-3dep-s1m": {
        "name": "USGS 3D Elevation Program (3DEP) Seamless 1-m DEM (S1M)",
        "licence": "US Government work, public domain (17 U.S.C. § 105)",
        "short": "Elevation: USGS 3DEP 1 m (public domain)",
        "attribution": ("Elevation: U.S. Geological Survey, 3D Elevation Program, Seamless 1-m DEM (S1M), "
                        "doi:10.5066/P13LJKFS (public domain)"),
        "url": "https://doi.org/10.5066/P13LJKFS",
        "status": "checked 3 Dec 2026",
    },
    "scottish-lidar": {
        "name": "Scottish Public Sector LiDAR (Scottish Remote Sensing Portal)",
        "licence": "OGL-UK-3.0",
        "short": "Elevation: Scottish Government LiDAR (OGL v3)",
        "attribution": ("Elevation: Scottish Government LiDAR. Contains public "
                        "sector information licensed under the Open Government "
                        "Licence v3.0"),
        "url": "https://remotesensingdata.gov.scot/",
        "status": "to verify",
    },
    "scottish-lidar-dsm": {
        "name": "Scottish Public Sector LiDAR DSM and DTM (canopy height)",
        "licence": "OGL-UK-3.0",
        "short": "Trees: Scottish Government LiDAR (OGL v3)",
        "attribution": ("Tree heights: Scottish Government LiDAR (surface minus terrain). Contains public "
                        "sector information licensed under the Open Government Licence v3.0"),
        "url": "https://remotesensingdata.gov.scot/",
        "status": "verified",
    },
    "scottish-lidar-buildings": {
        "name": "Scottish Public Sector LiDAR DSM and DTM (building heights)",
        "licence": "OGL-UK-3.0",
        "short": "",
        "attribution": ("Building heights: Scottish Government LiDAR (surface minus terrain). Contains public "
                        "sector information licensed under the Open Government Licence v3.0"),
        "url": "https://remotesensingdata.gov.scot/",
        "status": "verified",
    },
    "meta-wri-chm": {
        "name": "High Resolution Canopy Height Maps by WRI and Meta (v1, 1 m)",
        "licence": "CC-BY-4.0",
        "attribution": ("Tree heights (where no LiDAR): Meta and World Resources Institute (WRI) - 2024, "
                        "High Resolution Canopy Height Maps; source imagery © 2016 Maxar; CC BY 4.0"),
        "url": "https://registry.opendata.aws/dataforgood-fb-forests/",
        "status": "verified",
    },
    "nfi-scotland": {
        "name": "National Forest Inventory Scotland (Forestry Commission)",
        "licence": "OGL",
        "attribution": ("Woodland types: © Forestry Commission copyright. Contains Ordnance Survey data "
                        "© Crown copyright and database right 2026"),
        "url": "https://www.arcgis.com/home/item.html?id=de94c77f724345e69283238f75c69848",
        "status": "verified",
    },
    "nwss": {
        "name": "Native Woodland Survey of Scotland (Scottish Forestry)",
        "licence": "OGL-UK-3.0",
        "attribution": ("Native woodland: Native Woodland Survey of Scotland, Scottish Forestry. Contains public "
                        "sector information licensed under the Open Government Licence v3.0"),
        "url": "https://www.arcgis.com/home/item.html?id=6d27b064fcba471da50c8772ad0162d7",
        "status": "to verify",
    },
    "gshhg": {
        "name": "GSHHG shoreline database (Wessel & Smith)",
        "licence": "LGPL-3.0",
        "attribution": "Coastline: GSHHG (Wessel & Smith)",
        "url": "https://www.soest.hawaii.edu/pwessel/gshhg/",
        "status": "to verify",
    },
    "overture-maps": {
        "name": "Overture Maps Foundation",
        "licence": "Mixed (ODbL-1.0 / CDLA-Permissive-2.0, by theme)",
        "attribution": "© Overture Maps Foundation; © OpenStreetMap contributors",
        "url": "https://docs.overturemaps.org/attribution/",
        "status": "to verify",
    },
    "sepa-flood-maps": {
        "name": "SEPA Surface Water and Small Watercourses Flood Map v3.0 (Open/Flood_Maps REST service)",
        "licence": "OGL-UK-3.0, with OS terms",
        "short": "Flood map: © SEPA (OGL v3); contains OS data © Crown copyright",
        # The bundle's own attribution carries the year; this is the yearless form.
        "attribution": ("© SEPA; this SEPA product is licensed under the Open Government Licence 3.0. "
                        "Contains OS data © Crown copyright and database right"),
        "url": "https://map.sepa.org.uk/server/rest/services/Open/Flood_Maps/MapServer",
        "status": "checked (service copyright text, 1 Dec 2026)",
    },
    "scottish-water-supply-catchments": {
        "name": "Scottish Water, Water Supply Catchments (public view)",
        "licence": "to verify: data.gov.uk says 'not set'; ISO metadata says OGL",
        "attribution": "Water supply catchments: Scottish Water",
        "url": "https://services3.arcgis.com/SClJFeTjrkPbtMzT/arcgis/rest/services/SW_Water_Supply_Catchments_Public_(view)/FeatureServer",
        "status": "to verify",
    },
    "sepa-spri": {
        "name": "SEPA, Scottish Pollutant Release Inventory: yearly full-data workbooks (2020-2023, 2025)",
        "licence": "to verify: no licence statement on the workbooks or the publications page; SEPA's SPRI ATOM feeds say OGL",
        "attribution": "Scottish Pollutant Release Inventory: © SEPA",
        "url": "https://beta.sepa.scot/topics/environmental-data-and-reporting/spri/spri-publications/",
        "status": "to verify",
    },
    "sepa-authorised-sites": {
        "name": "SEPA authorised sites: industrial, waste, water and radioactive-substances permits (Open/Utility_and_Governmental_Services REST service)",
        "licence": "to verify: service copyright text '© Scottish Environment Protection Agency'",
        "attribution": "Authorised sites: © SEPA",
        "url": "https://map.sepa.org.uk/server/rest/services/Open/Utility_and_Governmental_Services/MapServer",
        "status": "to verify",
    },
    "naei-gridded": {
        "name": "UK National Atmospheric Emissions Inventory, 1 km gridded emissions (NAEI 2024 submission, year 2024)",
        "licence": "to verify: the zip's note says Great Britain downloads are under the OGL; derived from OS, Royal Mail and ONS data",
        "attribution": "NAEI gridded emissions: © Crown copyright (DESNZ), OGL. Contains OS data © Crown copyright and database right",
        "url": "https://naei.energysecurity.gov.uk/data/maps/download-gridded-emissions",
        "status": "to verify",
    },
    "none": {
        "name": "No features in this area",
        "licence": None, "attribution": "", "url": None, "status": "n/a",
    },
}


def lookup(source: str) -> dict:
    """Resolve a provider source id (prefix match: 'scottish-lidar-phase-3')."""
    if source in SOURCES:
        return {"id": source, **SOURCES[source]}
    for key, val in SOURCES.items():
        if source.startswith(key):
            return {"id": source, **val}
    if source.startswith("osm"):
        return {"id": source, **SOURCES["osm-overpass"]}
    return {"id": source, "name": source, "licence": None, "attribution": source,
            "url": None, "status": "unknown"}


def attribution_line(sources: dict[str, str], short: bool = False) -> str:
    """De-duplicated attribution string for captions and the 3MF.

    ``short=True`` uses the abbreviated form where one exists (for text
    engraved on the model; the full wording is always in the manifest).
    """
    seen, parts = set(), []
    for src in sources.values():
        rec = lookup(src)
        text = rec["short"] if short and "short" in rec else rec.get("attribution") or ""
        if text and text not in seen:
            seen.add(text); parts.append(text)
    return "; ".join(parts)
