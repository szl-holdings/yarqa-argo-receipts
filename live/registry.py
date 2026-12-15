"""Source registry for the live-data lane (additive; not part of the hashed Argo receipt).

Every dataset from 11_dataset_scout.md (P1-P5, E1-E11, J1-J6, O1-O5) is listed with two separate decisions:
  live_fetch    - may this demo fetch the data live, for local display?   yes | no | unclear | needs_key
  redistribute  - may the fetched VALUES go into a public repo or Space?   yes | no | unclear
Only redistribute == "yes" lets values into the publishable tree. Everything else keeps values in the local,
git-ignored live_cache/ and publishes only fetch parameters, hashes and receipts.
Licence checks: the scout (Dec 15 2026, ~3 AM ET) plus a fresh check on Dec 15 2026, ~8:30 AM ET (ERDDAP
NC_GLOBAL license attributes, open.canada.ca CKAN license_id, tides.gc.ca licence agreement, NOAA NOS
disclaimer, IOC SLSMF disclaimer, JMA copyright page). Bounded research prototype; not legal advice.
"""

ERDDAP_CIOOS = "https://erddap.cioosatlantic.ca/erddap"

SOURCES = [
 # ---------------- Prince Edward Island ----------------
 dict(id="P1", data_status="real-time; qcFlagCode and reviewed flag per point", conditions="Internal research display only. Showing CHS values to outside parties (live demo screen, screenshots, plots) may count as giving data to a third party under the CHS licence; confirm with CHS before external display.", licence_family="chs", name="CHS IWLS water levels - Charlottetown 01700, Souris 01650, Wood Islands 01680", region="PEI",
      provider="Canadian Hydrographic Service (DFO)", endpoint="https://api-iwls.dfo-mpo.gc.ca/api/v1/",
      licence="CHS Licence Agreement (bespoke, not open)", licence_url="https://tides.gc.ca/en/licence-agreement",
      live_fetch="yes", redistribute="no",
      reason="Public IWLS API; use is allowed under the CHS Licence Agreement, but CHS keeps copyright, the data 'shall not be sold, licensed, leased, assigned or given to a third party', and no commercial derivatives. Local display only; publish receipts, never values.",
      connector=dict(kind="iwls", stations=["01700", "01650", "01680"], series="wlo", hours=3)),
 dict(id="P2", licence_family="ogl_ca", fetch_scope="station metadata", name="Canadian Tide and Water Level Station Inventory (open.canada.ca record)", region="PEI / Canada",
      provider="DFO / CHS", endpoint="https://api-proxy.edh-cde.dfo-mpo.gc.ca/catalogue/records/87b08750-4180-4d31-9414-a9470eba9b42/attachments/tide%20and%20water%20level%20station.csv",
      licence="Open Government Licence - Canada (inventory); observations fall under the CHS licence (P1)",
      licence_url="https://open.canada.ca/en/open-government-licence-canada",
      live_fetch="yes", redistribute="yes",
      reason="CKAN license_id ca-ogl-lgo for the station inventory CSV (fresh check). Only the station list is treated as OGL; water-level observations reached through tides.gc.ca follow P1.",
      connector=dict(kind="csv", url="https://api-proxy.edh-cde.dfo-mpo.gc.ca/catalogue/records/87b08750-4180-4d31-9414-a9470eba9b42/attachments/tide%20and%20water%20level%20station.csv",
                     bbox=dict(lat_col="LATITUDE", lon_col="LONGITUDE", lat=[45.9, 47.1], lon=[-64.5, -61.9]),
                     keep_cols=["STATION_NUMBER", "STATION_NAME", "LATITUDE", "LONGITUDE", "STATUS", "MEDS_STATUS", "DATUM_CODE"], max_rows=25)),
 dict(id="P3", licence_family="psmsl", data_status="monthly RLR, PSMSL-checked", conditions="Cite PSMSL and Holgate et al. (2013). Values local only.", name="PSMSL monthly RLR mean sea level - Charlottetown (station 427)", region="PEI",
      provider="Permanent Service for Mean Sea Level", endpoint="https://psmsl.org/data/obtaining/rlr.monthly.data/427.rlrdata",
      licence="No licence statement found; citation requested (Holgate et al. 2013)", licence_url="https://psmsl.org/data/obtaining/",
      live_fetch="yes", redistribute="unclear",
      reason="Open public download with a citation request; no explicit redistribution licence found. Fetch for local display; do not publish values until terms are confirmed.",
      connector=dict(kind="psmsl", url="https://psmsl.org/data/obtaining/rlr.monthly.data/427.rlrdata", tail=12)),
 dict(id="P4", licence_family="odc_by", name="PEI Surface Water Quality Monitoring (DataStream)", region="PEI",
      provider="Province of PEI via DataStream", endpoint="https://api.datastream.org/ (API key required)",
      licence="ODC-By 1.0", licence_url="https://doi.org/10.25976/g5s5-yj38",
      live_fetch="needs_key", redistribute="yes",
      reason="Licence allows reuse with attribution, but the DataStream API needs a registered API key that is not configured here. Not wired.",
      connector=None),
 dict(id="P5", licence_family="ogl_ca", name="Nearshore Ice - PEI National Park (2008-2025)", region="PEI",
      provider="Parks Canada", endpoint="https://open.canada.ca/data/dataset/c1f9aadf-ea83-4a32-a04e-720b5cf0437d/resource/e953a82e-ad5a-4287-9a8d-830464473419/download/pei_np_coastal_nearshore_ice_2008-2025_data.csv",
      licence="Open Government Licence - Canada", licence_url="https://open.canada.ca/en/open-government-licence-canada",
      live_fetch="yes", redistribute="yes", reason="CKAN license_id ca-ogl-lgo (fresh check). Small CSV.",
      connector=dict(kind="csv", url="https://open.canada.ca/data/dataset/c1f9aadf-ea83-4a32-a04e-720b5cf0437d/resource/e953a82e-ad5a-4287-9a8d-830464473419/download/pei_np_coastal_nearshore_ice_2008-2025_data.csv", max_rows=15)),
 # ---------------- East coast of Canada ----------------
 dict(id="E1", licence_family="argo", data_status="real-time or delayed mode per DATA_MODE; newest-modified file, not necessarily newest observation", name="Argo Canada (MEDS DAC) floats at the Argo GDAC", region="Atlantic Canada / global",
      provider="DFO MEDS / Argo GDAC (Ifremer)", endpoint="https://data-argo.ifremer.fr/dac/meds/",
      licence="CC BY 4.0 (Argo DOI 10.17882/42182); OGL-Canada on the portal record", licence_url="https://doi.org/10.17882/42182",
      live_fetch="yes", redistribute="yes", reason="Same terms the bundled float 1900379 already uses. Newest-modified MEDS profile file, one profile.",
      connector=dict(kind="argo_gdac", dac="meds")),
 dict(id="E2", licence_family="ogl_ca", name="DFO Maritimes AZMP rosette CTD profiles", region="Scotian Shelf / Gulf of Maine",
      provider="DFO BIO via CIOOS Atlantic", endpoint=ERDDAP_CIOOS + "/tabledap/bio_atlantic_zone_monitoring_program_ctd",
      licence="Open Government Licence - Canada", licence_url="https://open.canada.ca/en/open-government-licence-canada",
      live_fetch="yes", redistribute="yes", reason="ERDDAP NC_GLOBAL license = OGL-Canada (fresh check).",
      connector=dict(kind="erddap", base=ERDDAP_CIOOS, dataset="bio_atlantic_zone_monitoring_program_ctd", window="1days")),
 dict(id="E3", licence_family="cc_by", data_status="archive; series ends 2023", name="DFO Maritimes AZMP moored time series", region="Scotian Shelf",
      provider="DFO BIO via CIOOS Atlantic", endpoint=ERDDAP_CIOOS + "/tabledap/bio_atlantic_zone_monitoring_program_moored_ctd",
      licence="CC BY 4.0", licence_url="https://creativecommons.org/licenses/by/4.0/",
      live_fetch="yes", redistribute="yes", reason="ERDDAP NC_GLOBAL license = CC BY 4.0 (fresh check). Series ends 2023; 'latest' is the last day on record.",
      connector=dict(kind="erddap", base=ERDDAP_CIOOS, dataset="bio_atlantic_zone_monitoring_program_moored_ctd", window="1days")),
 dict(id="E4", licence_family="ogl_ca", name="Bedford Basin Monitoring Program bottle samples (AZMP)", region="Halifax / Bedford Basin",
      provider="DFO BIO via CIOOS Atlantic", endpoint=ERDDAP_CIOOS + "/tabledap/bio_atlantic_zone_monitoring_program_bottle_bbmp",
      licence="Open Government Licence - Canada", licence_url="https://open.canada.ca/en/open-government-licence-canada",
      live_fetch="yes", redistribute="yes", reason="ERDDAP NC_GLOBAL license = OGL-Canada (fresh check).",
      connector=dict(kind="erddap", base=ERDDAP_CIOOS, dataset="bio_atlantic_zone_monitoring_program_bottle_bbmp", window="7days")),
 dict(id="E5", licence_family="cc_by", data_status="Level 2 binned", name="Bedford Basin Time Series - Dalhousie CEOTR (HYP Level 2 binned)", region="Halifax / Bedford Basin",
      provider="Dalhousie CEOTR", endpoint="https://ceotr.ocean.dal.ca/erddap/tabledap/new_bb1_hyp_level2_binned",
      licence="CC BY 4.0 (HYP L2 set only)", licence_url="https://creativecommons.org/licenses/by/4.0/",
      live_fetch="yes", redistribute="yes",
      reason="ERDDAP license = CC BY 4.0 for this dataset (fresh check). The Winkler/chlorophyll and BIO CTD tables on the same server carry only ERDDAP default text and stay 'unclear' (not wired).",
      connector=dict(kind="erddap", base="https://ceotr.ocean.dal.ca/erddap", dataset="new_bb1_hyp_level2_binned", window="7days")),
 dict(id="E6", licence_family="ogl_ca", data_status="contains raw data; use with caution", name="CTD sampling, Gulf of St. Lawrence / Estuary / Saguenay (OGSL)", region="Gulf of St. Lawrence",
      provider="DFO IML via OGSL", endpoint="https://erddap.ogsl.ca/erddap/tabledap/mpoSgdoCtdAgg",
      licence="Open Government Licence - Canada", licence_url="https://open.canada.ca/en/open-government-licence-canada",
      live_fetch="yes", redistribute="yes", reason="ERDDAP license = OGL-Canada (fresh check); record says it contains raw data, use with caution.",
      connector=dict(kind="erddap", base="https://erddap.ogsl.ca/erddap", dataset="mpoSgdoCtdAgg", window="1days")),
 dict(id="E7", licence_family="ogl_ca", fetch_scope="metadata only (data dictionary)", name="BioChem marine discrete data, Gulf of St. Lawrence (IML)", region="Gulf of St. Lawrence",
      provider="DFO", endpoint="https://api-proxy.edh-cde.dfo-mpo.gc.ca/catalogue/records/8d60214b-70a2-44d4-80ae-f4a37326c178/attachments/data_dictionary_dictionnaire_de_donnees.csv",
      licence="Open Government Licence - Canada", licence_url="https://open.canada.ca/en/open-government-licence-canada",
      live_fetch="yes", redistribute="yes",
      reason="CKAN license_id ca-ogl-lgo (fresh check). The observations are a 1990-2024 bulk zip, so the live lane fetches only the small data dictionary (metadata lane).",
      connector=dict(kind="csv", url="https://api-proxy.edh-cde.dfo-mpo.gc.ca/catalogue/records/8d60214b-70a2-44d4-80ae-f4a37326c178/attachments/data_dictionary_dictionnaire_de_donnees.csv", max_rows=12, metadata_only=True)),
 dict(id="E8", licence_family="ogl_ca", data_status="delayed mode", name="Maritimes glider delayed-mode data (LaHave SEA032, Nov 2025)", region="Scotian Shelf",
      provider="DFO via CIOOS Atlantic", endpoint=ERDDAP_CIOOS + "/tabledap/bio_maritimes_glider_LaHaveSEA032_20251125",
      licence="Open Government Licence - Canada", licence_url="https://open.canada.ca/en/open-government-licence-canada",
      live_fetch="yes", redistribute="yes", reason="Scout had this 'unclear'; fresh check of this deployment's ERDDAP license attribute = OGL-Canada. Other deployments must be checked one by one.",
      connector=dict(kind="erddap", base=ERDDAP_CIOOS, dataset="bio_maritimes_glider_LaHaveSEA032_20251125", window="1hours")),
 dict(id="E9", licence_family="cc_by", data_status="real-time buoy", name="SmartAtlantic Holyrood Buoy 2 (Marine Institute, NL)", region="Newfoundland",
      provider="Memorial University Marine Institute via CIOOS Atlantic", endpoint=ERDDAP_CIOOS + "/tabledap/SMA_Holyrood_Buoy2",
      licence="CC BY 4.0", licence_url="https://creativecommons.org/licenses/by/4.0/",
      live_fetch="yes", redistribute="yes", reason="ERDDAP license = CC BY 4.0 for this buoy (fresh check); other SmartAtlantic stations not checked.",
      connector=dict(kind="erddap", base=ERDDAP_CIOOS, dataset="SMA_Holyrood_Buoy2", window="1days")),
 dict(id="E10", licence_family="ogl_ca", name="DFO NAFC Marine Conservation Targets CTD profiles (NL)", region="Newfoundland and Labrador",
      provider="DFO NAFC via CIOOS Atlantic", endpoint=ERDDAP_CIOOS + "/tabledap/nafc_mct_ctd_profiles",
      licence="Open Government Licence - Canada", licence_url="https://open.canada.ca/en/open-government-licence-canada",
      live_fetch="yes", redistribute="yes", reason="ERDDAP license = OGL-Canada (fresh check).",
      connector=dict(kind="erddap", base=ERDDAP_CIOOS, dataset="nafc_mct_ctd_profiles", window="1hours")),
 dict(id="E11", licence_family="ogl_ns", name="CMAR Coastal Monitoring Program - Halifax County water quality", region="Nova Scotia",
      provider="Centre for Marine Applied Research", endpoint=ERDDAP_CIOOS + "/tabledap/x9dy-aai9",
      licence="Nova Scotia Open Government Licence", licence_url="https://novascotia.ca/opendata/licence.asp",
      live_fetch="yes", redistribute="yes", reason="ERDDAP license = Nova Scotia OGL (fresh check).",
      connector=dict(kind="erddap", base=ERDDAP_CIOOS, dataset="x9dy-aai9", window="1days")),
 # ---------------- Japan ----------------
 dict(id="J1", licence_family="jma_pdl", data_status="latest archived month in the bulk file (hourly, cm)", name="JMA hourly tide - Tokyo (TK), bulk download", region="Japan",
      provider="Japan Meteorological Agency", endpoint="https://www.data.jma.go.jp/kaiyou/data/db/tide/sea_lev_var/download/TK.hry.zip",
      licence="Public Data License (Version 1.0), source citation required", licence_url="https://www.jma.go.jp/jma/en/copyright.html",
      live_fetch="yes", redistribute="yes",
      reason="JMA site content may be used under PDL 1.0 (compatible with CC BY 4.0) with source citation; edited content must say it was edited (fresh check). Cite: 'Source: Japan Meteorological Agency website (https://www.data.jma.go.jp/kaiyou/db/tide/sea_lev_var/index_download.php), edited by SZL'.",
      connector=dict(kind="jma_zip", url="https://www.data.jma.go.jp/kaiyou/data/db/tide/sea_lev_var/download/TK.hry.zip", station="TK")),
 dict(id="J2", licence_family="jodc", name="JODC J-DOSS hourly tidal height", region="Japan",
      provider="Japan Oceanographic Data Center (JCG)", endpoint="https://www.jodc.go.jp/jodcweb/JDOSS/infoTide.html (interactive search only)",
      licence="JODC usage cautions: no duplication or provision to third parties without permission", licence_url="https://www.jodc.go.jp/jodcweb/JDOSS/caution_j.html",
      live_fetch="no", redistribute="no",
      reason="No machine API; interactive search form, and the terms forbid duplicating data or giving it to third parties without permission. Not wired.",
      connector=None),
 dict(id="J3", licence_family="gsi", name="GSI tide station data", region="Japan",
      provider="Geospatial Information Authority of Japan", endpoint="https://www.gsi.go.jp/kanshi/tide_furnish_e.html",
      licence="'ALL RIGHTS RESERVED'; no reuse licence found", licence_url="https://www.gsi.go.jp/kanshi/tide_furnish_e.html",
      live_fetch="unclear", redistribute="unclear", reason="No reuse licence found; treated as unclear. Not wired.", connector=None),
 dict(id="J4", licence_family="argo", data_status="real-time or adjusted per DATA_MODE", name="Argo floats from the JMA DAC at the Argo GDAC", region="Japan / NW Pacific",
      provider="JMA / Argo GDAC (Ifremer)", endpoint="https://data-argo.ifremer.fr/dac/jma/",
      licence="CC BY 4.0 (Argo DOI 10.17882/42182)", licence_url="https://doi.org/10.17882/42182",
      live_fetch="yes", redistribute="yes", reason="Same Argo terms as the bundled float. Newest-modified JMA profile file, one profile.",
      connector=dict(kind="argo_gdac", dac="jma")),
 dict(id="J5", licence_family="jamstec", conditions="Even local use must avoid modification/commercial use without JAMSTEC permission.", name="JAMSTEC Argo-derived products (MOAA GPV, G-YoMaHa, AQC Argo, MLD GPV)", region="Global / Pacific",
      provider="JAMSTEC", endpoint="https://www.jamstec.go.jp/argo_research/dataset/moaagpv/moaa_en.html",
      licence="JAMSTEC terms: free use in principle; reprint, redistribution, modification and commercial use prohibited without permission",
      licence_url="https://www.jamstec.go.jp/argo_research/dataset/moaagpv/moaa_en.html",
      live_fetch="yes", redistribute="no",
      reason="Free use allowed in principle, so a local fetch is permitted, but redistribution and modification are prohibited and the files are large gridded NetCDF. Not wired in this pass (local-only if added).",
      connector=None),
 dict(id="J6", licence_family="jcope", name="JCOPE2M ocean reanalysis", region="NW Pacific",
      provider="JAMSTEC", endpoint="https://www.jamstec.go.jp/jcope/htdocs/e/distribution/index.html (email request)",
      licence="By request; research use; no copying for distribution", licence_url="https://www.jamstec.go.jp/jcope/htdocs/e/distribution/index.html",
      live_fetch="no", redistribute="no", reason="Data are supplied only after an email request; no open live endpoint. Not wired.", connector=None),
 # ---------------- Other ----------------
 dict(id="O1", licence_family="argo", fetch_scope="metadata only (landing page)", name="Argo GDAC monthly snapshot (SEANOE DOI 10.17882/42182)", region="Global",
      provider="Argo / SEANOE", endpoint="https://www.seanoe.org/data/00311/42182/",
      licence="CC BY 4.0", licence_url="https://doi.org/10.17882/42182",
      live_fetch="yes", redistribute="yes",
      reason="Snapshot archives are many GB, so the live lane fetches only the landing-page record (metadata lane) to pin which snapshot DOI is current.",
      connector=dict(kind="landing", url="https://www.seanoe.org/data/00311/42182/", metadata_only=True)),
 dict(id="O2", licence_family="erddap_default", data_status="Fast Delivery (preliminary); station coverage end is as observed 2026-12-15", name="UHSLC Fast Delivery hourly sea level - Ofunato, Japan (uhslc_id 351)", region="Japan / global",
      provider="University of Hawaii Sea Level Center", endpoint="https://uhslc.soest.hawaii.edu/erddap/tabledap/global_hourly_fast",
      licence="ERDDAP default text only ('may be used and redistributed for free but is not intended for legal use'); citation requested",
      licence_url="https://uhslc.soest.hawaii.edu/erddap/info/global_hourly_fast/index.html",
      live_fetch="yes", redistribute="unclear",
      reason="Open ERDDAP service. Fresh check: UHSLC Fast Delivery for Halifax (275), St. John's (276) and Port aux Basques (273) ends 2023-06-01, so the live sample uses Ofunato (351, current to Oct 2026). The license attribute is ERDDAP's boilerplate, not a named licence, so values stay local until UHSLC terms are confirmed.",
      connector=dict(kind="erddap", base="https://uhslc.soest.hawaii.edu/erddap", dataset="global_hourly_fast", window="1days", anchor_per_station=True,
                     fixed_vars=["time", "sea_level", "quality", "uhslc_id", "station_name", "latitude", "longitude"], extra='&uhslc_id=351')),
 dict(id="O3", licence_family="noaa", data_status="preliminary, not QC'd", name="NOAA CO-OPS water level - Eastport, ME (8410140), Bay of Fundy border", region="Gulf of Maine",
      provider="NOAA NOS CO-OPS", endpoint="https://api.tidesandcurrents.noaa.gov/api/prod/datagetter",
      licence="U.S. Government public domain (NOS disclaimer); attribution requested; preliminary data not QC'd", licence_url="https://tidesandcurrents.noaa.gov/disclaimers.html",
      live_fetch="yes", redistribute="yes",
      reason="Scout had this 'unclear'; the NOS disclaimer (fresh check) says information on government servers is public domain unless annotated otherwise, and asks for attribution. Real-time values are preliminary.",
      connector=dict(kind="coops", station="8410140", hours=6)),
 dict(id="O4", licence_family="ioc_nc", data_status="raw real-time, not QC'd", conditions="Non-commercial use only. Company-owned demos shown externally may not count as non-commercial; local research view only.", name="IOC Sea Level Station Monitoring Facility - St. John's NL (stjo)", region="Newfoundland / global",
      provider="IOC / VLIZ", endpoint="https://www.ioc-sealevelmonitoring.org/service.php",
      licence="IOC SLSMF disclaimer: no commercial use", licence_url="https://www.ioc-sealevelmonitoring.org/disclaimer.php",
      live_fetch="yes", redistribute="no",
      reason="Fresh check: 'Data and products available on this web-site may not be used for any commercial purposes.' Fetch for a non-commercial local research view only; a public repo or Space could be reused commercially, so values stay out.",
      connector=dict(kind="ioc", code="stjo", hours=6)),
 dict(id="O5", licence_family="onc", name="Ocean Networks Canada Oceans 3.0", region="Pacific / Atlantic Canada",
      provider="Ocean Networks Canada", endpoint="https://data.oceannetworks.ca/api (token required)",
      licence="CC BY 4.0 for ONC-owned data; partner data may be CC BY-NC or restricted", licence_url="https://www.oceannetworks.ca/data/data-policy/",
      live_fetch="needs_key", redistribute="unclear",
      reason="API needs a personal ONC token (not configured). Redistribution depends on each dataset's owner, so 'unclear' until a specific dataset is chosen. Not wired.",
      connector=None),
]

REQUIRED_FIELDS = ["id", "name", "region", "endpoint", "live_fetch", "redistribute", "licence", "reason"]
SCOUT_IDS = [f"P{i}" for i in range(1, 6)] + [f"E{i}" for i in range(1, 12)] + [f"J{i}" for i in range(1, 7)] + [f"O{i}" for i in range(1, 6)]
BY_ID = {s["id"]: s for s in SOURCES}


def status(s):
    if s["live_fetch"] == "yes" and s.get("connector") and str(s.get("fetch_scope", "")).startswith("metadata"):
        return "live_metadata_only"
    if s["live_fetch"] == "yes" and s.get("connector") and s["redistribute"] == "yes":
        return "live_publishable"
    if s["live_fetch"] == "yes" and s.get("connector"):
        return "live_local_only"
    if s["live_fetch"] == "yes":
        return "allowed_not_wired"
    return {"no": "blocked", "unclear": "unclear", "needs_key": "needs_key"}[s["live_fetch"]]


def public_view(s):
    d = {k: s.get(k) for k in ["id", "name", "region", "provider", "endpoint", "licence", "licence_url", "live_fetch", "redistribute", "reason",
                               "fetch_scope", "data_status", "conditions"]}
    d["fetch_scope"] = d["fetch_scope"] or "observations"
    d["status"] = status(s)
    d["wired"] = bool(s.get("connector"))
    return d
