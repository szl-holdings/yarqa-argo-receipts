"""Live-data connectors (additive lane). Bounded requests, timeouts, SHA-256 receipts, cached fallback.

Nothing here touches yarqa_demo/, vendor/, manifest.json, queries.json, data/raw or runs/: those are the files
hashed into the Argo receipt (pipeline.CODE_GLOBS), and they stay byte-identical.

Storage
  live_cache/<ID>/latest.json, latest.bin  local only, git-ignored: raw bytes and parsed sample for ANY allowed source
  live_publish/                           publishable tree: registry, receipts; values only when redistribute == "yes"
"""
import csv
import datetime as dt
import hashlib
import io
import json
import re
import time
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

from live.registry import BY_ID, SOURCES, public_view, status

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "live_cache"
PUBLISH = ROOT / "live_publish"
UA = "SZL-YARQA-live-lane/0.1 (bounded research prototype; contact via github.com/szl-holdings)"
ET = ZoneInfo("America/New_York")
TIMEOUT = 45
MAX_BYTES = 8_000_000
SAMPLE_KEYS = ("sample",)
CONNECTOR_VERSION = "live-lane 0.2 (2026-12-15)"
TERMS_CHECK = ("Scout pages read 2026-12-15 ~03:00 ET; fresh check 2026-12-15 ~08:30 ET of ERDDAP NC_GLOBAL license fields, "
               "open.canada.ca CKAN license_id, tides.gc.ca/en/licence-agreement, tidesandcurrents.noaa.gov/disclaimers.html, "
               "ioc-sealevelmonitoring.org/disclaimer.php, jma.go.jp/jma/en/copyright.html. Metadata fields are evidence, not legal review.")
ATTRIBUTION = {
    "ogl_ca": "Contains information licensed under the Open Government Licence - Canada (https://open.canada.ca/en/open-government-licence-canada).",
    "ogl_ns": "Contains information licensed under the Open Government Licence - Nova Scotia.",
    "cc_by": "Licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/); values truncated/reformatted by SZL (changes made).",
    "argo": "These data were collected and made freely available by the International Argo Program and the national programs that contribute to it (https://argo.ucsd.edu, https://www.ocean-ops.org). Argo GDAC, doi:10.17882/42182, CC BY 4.0.",
    "noaa": "Source: NOAA NOS CO-OPS (tidesandcurrents.noaa.gov). U.S. Government data, not subject to copyright; preliminary values not quality controlled.",
}  # keys that carry values; stripped from publishable receipts unless redistribute == yes


class FetchError(Exception):
    pass


import collections, threading  # noqa: E401,E402
_IWLS_LOCK = threading.Lock()
_IWLS_TIMES = collections.deque()


def _iwls_slot():
    """CHS IWLS limits: 3 requests/s and 30/min. Enforce <=2/s and <=25 per rolling minute, process-wide."""
    with _IWLS_LOCK:
        while True:
            now = time.time()
            while _IWLS_TIMES and now - _IWLS_TIMES[0] > 60:
                _IWLS_TIMES.popleft()
            if len(_IWLS_TIMES) >= 25:
                wait = 60 - (now - _IWLS_TIMES[0]) + 0.1
                if wait > 40:
                    raise FetchError("CHS IWLS per-minute budget used; serving cache instead of exceeding 30 requests/min")
                time.sleep(wait)
                continue
            if _IWLS_TIMES and now - _IWLS_TIMES[-1] < 0.5:
                time.sleep(0.5 - (now - _IWLS_TIMES[-1]))
            _IWLS_TIMES.append(time.time())
            return


def _now():
    t = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    return t, {"utc": t.isoformat().replace("+00:00", "Z"), "et": t.astimezone(ET).isoformat()}


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _ssl_context():
    """TLS verification stays on. Prefer certifi's current Mozilla CA bundle: slim container images can ship an older
    system bundle that lacks newer roots (e.g. DFO's api-proxy chain ends at Sectigo Public Server Authentication Root R46)."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        return ssl.create_default_context()


_SSL = _ssl_context()


class Session:
    """Records every HTTP request a connector makes."""
    def __init__(self):
        self.requests = []
        self.payloads = []

    def get(self, url, params=None, timeout=TIMEOUT, max_bytes=MAX_BYTES, raw_query=None):
        full = url
        if params:
            full += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        if raw_query:
            full += ("&" if "?" in full else "?") + raw_query
        t0 = time.time()
        req = urllib.request.Request(full, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as r:
                body = r.read(max_bytes + 1)
                status_, ctype = r.status, r.headers.get("Content-Type")
        except Exception as e:  # noqa: BLE001
            self.requests.append({"url": full, "error": f"{type(e).__name__}: {str(e)[:200]}", "elapsed_s": round(time.time() - t0, 2)})
            raise FetchError(f"{full}: {type(e).__name__}: {str(e)[:200]}")
        if len(body) > max_bytes:
            raise FetchError(f"{full}: response larger than cap {max_bytes} bytes")
        self.requests.append({"url": full, "params": params or {}, "raw_query": raw_query, "http_status": status_,
                              "content_type": ctype, "bytes": len(body), "sha256": sha256(body),
                              "elapsed_s": round(time.time() - t0, 2)})
        self.payloads.append(body)
        return body


# ---------------------------------------------------------------- connectors
def c_iwls(cfg, s: Session):
    end = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
    start = end - dt.timedelta(hours=cfg["hours"])
    rows, ids = [], []
    for code in cfg["stations"]:
        _iwls_slot()
        st = json.loads(s.get("https://api-iwls.dfo-mpo.gc.ca/api/v1/stations", {"code": code}))
        if not st:
            raise FetchError(f"station {code} not found")
        st = st[0]
        ids.append({"code": code, "iwls_id": st["id"], "name": st["officialName"], "lat": st["latitude"], "lon": st["longitude"], "operating": st.get("operating")})
        _iwls_slot()
        data = json.loads(s.get(f"https://api-iwls.dfo-mpo.gc.ca/api/v1/stations/{st['id']}/data",
                                {"time-series-code": cfg["series"], "from": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "to": end.strftime("%Y-%m-%dT%H:%M:%SZ")}))
        for d in data[-8:]:
            rows.append([st["officialName"], d["eventDate"], d["value"], d.get("qcFlagCode"), d.get("reviewed")])
    return {"columns": ["station", "eventDate_utc", "water_level", "qcFlagCode", "reviewed"], "rows": rows,
            "units": {"water_level": "m (chart datum per CHS station metadata)", "eventDate_utc": "UTC"},
            "identifiers": {"stations": ids, "time_series": cfg["series"], "window_utc": [start.isoformat(), end.isoformat()]}}


_PREF = ["TEMPS901", "TEMPPR01", "TEMPS601", "TEMP", "temperature", "sea_water_temperature", "sea_surface_temperature", "surface_temp_avg",
         "PSALST01", "PSLTZZ01", "PSAL", "sea_water_practical_salinity", "Chlorophyll_A", "dissolved_oxygen", "wave_ht_sig", "PRESPR01", "PRES", "sea_level"]
_STATION = ["station", "station_name", "station_id", "platform_name", "waterbody", "profile_id"]


def c_erddap(cfg, s: Session):
    base, ds = cfg["base"], cfg["dataset"]
    info = json.loads(s.get(f"{base}/info/{ds}/index.json"))["table"]["rows"]
    vars_ = [r[1] for r in info if r[0] == "variable"]
    g = {r[2]: r[4] for r in info if r[0] == "attribute" and r[1] == "NC_GLOBAL"}
    units = {r[1]: r[4] for r in info if r[0] == "attribute" and r[2] == "units"}
    if cfg.get("fixed_vars"):
        pick = [v for v in cfg["fixed_vars"] if v in vars_]
    else:
        pick = [v for v in ["time", "latitude", "longitude", "depth"] if v in vars_]
        pick += [v for v in _STATION if v in vars_][:1]
        pick += [v for v in _PREF if v in vars_ and v not in pick][:3]
    tcon = f'&time>=max(time)-{cfg["window"]}'
    if cfg.get("anchor_per_station"):  # dataset-wide max(time) can be newer than this station's last value
        last = s.get(f"{base}/tabledap/{ds}.csv?time" + cfg.get("extra", "") + urllib.parse.quote('&orderByMax("time")', safe="&=()"))
        tmax = dt.datetime.fromisoformat(last.decode().strip().splitlines()[-1].replace("Z", "+00:00"))
        hours = int(cfg["window"].replace("days", "")) * 24 if "days" in cfg["window"] else int(cfg["window"].replace("hours", ""))
        tcon = "&time>=" + (tmax - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    q = ",".join(pick) + urllib.parse.quote(tcon, safe="&=()-,:") + cfg.get("extra", "") \
        + urllib.parse.quote('&orderByLimit("12")', safe="&=()")
    body = s.get(f"{base}/tabledap/{ds}.csv?{q}")
    rdr = list(csv.reader(io.StringIO(body.decode("utf-8", "replace"))))
    cols, unit_row, rows = rdr[0], rdr[1], [r for r in rdr[2:] if r]
    return {"columns": cols, "rows": rows[:12], "units": dict(zip(cols, unit_row)),
            "identifiers": {"erddap": base, "dataset_id": ds, "title": g.get("title"), "institution": g.get("institution"),
                            "time_coverage_end": g.get("time_coverage_end")},
            "licence_attribute_at_fetch": g.get("license")}


def _listing_first(html: bytes, pattern):
    m = re.findall(pattern, html.decode("utf-8", "replace"))
    if not m:
        raise FetchError("no matching entry in directory listing")
    return m[0]


def c_argo(cfg, s: Session):
    from netCDF4 import Dataset
    base = f"https://data-argo.ifremer.fr/dac/{cfg['dac']}/"
    wmo = _listing_first(s.get(base + "?C=M;O=D", max_bytes=20_000_000, timeout=90), r'href="(\d{5,8})/"')
    fn = _listing_first(s.get(f"{base}{wmo}/profiles/?C=M;O=D", timeout=60), r'href="([RD]\d+_\d+D?\.nc)"')
    url = f"{base}{wmo}/profiles/{fn}"
    b = s.get(url, max_bytes=5_000_000)
    with Dataset("mem.nc", memory=b) as nc:
        def txt(v):
            return b"".join(x for x in nc.variables[v][0].compressed() if x).decode().strip() if v in nc.variables else None
        juld = float(nc.variables["JULD"][:].ravel()[0])
        t = dt.datetime(1950, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(days=juld)
        import numpy as np
        u = {v: (nc.variables[v].units if v in nc.variables else None) for v in ("PRES", "TEMP", "PSAL")}
        def col(v):
            if v not in nc.variables:
                return None, None
            a = np.ma.asarray(nc.variables[v][:])
            a = a[0] if a.ndim == 2 else a
            return np.ma.getdata(a), np.ma.getmaskarray(a)
        (P, Pm), (T, Tm), (S, Sm) = col("PRES"), col("TEMP"), col("PSAL")
        rows = []
        for i in range(len(P)):
            if len(rows) >= 10:
                break
            if Pm[i]:
                continue
            rows.append([round(float(P[i]), 2), None if Tm[i] else round(float(T[i]), 3),
                         None if S is None or Sm[i] else round(float(S[i]), 3)])
        ident = {"wmo": txt("PLATFORM_NUMBER"), "cycle": int(nc.variables["CYCLE_NUMBER"][:].ravel()[0]), "data_mode": txt("DATA_MODE"),
                 "juld_utc": t.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                 "latitude": float(nc.variables["LATITUDE"][:].ravel()[0]), "longitude": float(nc.variables["LONGITUDE"][:].ravel()[0]),
                 "file": url, "n_levels": int(len(P)), "dac": cfg["dac"], "doi": "10.17882/42182"}
    return {"columns": ["PRES", "TEMP", "PSAL"], "rows": rows, "units": u, "identifiers": ident}


def c_jma(cfg, s: Session):
    b = s.get(cfg["url"], max_bytes=8_000_000, timeout=60)
    z = zipfile.ZipFile(io.BytesIO(b))
    names = sorted(z.namelist())
    lines = []
    for n in reversed(names):
        lines = [l for l in z.read(n).decode("ascii", "replace").splitlines() if l.strip()]
        if lines:
            last_file = n
            break
    rows = []
    for l in lines[-5:]:
        vals = [l[i:i + 3].strip() for i in range(0, 72, 3)]
        rows.append([l[72:78], l[78:80], ",".join(vals)])
    return {"columns": ["YYMMDD", "station", "hourly_values_00_to_23"], "rows": rows,
            "units": {"hourly_values_00_to_23": "cm above the station's observation datum (9999 = missing), per JMA format_download.html"},
            "identifiers": {"station": cfg["station"], "zip_members": len(names), "file_read": last_file, "last_line_raw": lines[-1][:80]},
            "attribution": "Source: Japan Meteorological Agency website (https://www.data.jma.go.jp/kaiyou/db/tide/sea_lev_var/index_download.php); parsed and truncated by SZL (edited)."}


def c_psmsl(cfg, s: Session):
    b = s.get(cfg["url"]).decode()
    rows = []
    for l in [x for x in b.splitlines() if x.strip()][-cfg["tail"]:]:
        p = [x.strip() for x in l.split(";")]
        yr = float(p[0]); y = int(yr); m = int(round((yr - y) * 12 + 0.5))
        rows.append([f"{y}-{m:02d}", None if p[1] == "-99999" else int(p[1]), p[2], p[3]])
    return {"columns": ["month", "msl_rlr", "missing_days", "flags"], "rows": rows,
            "units": {"msl_rlr": "mm (Revised Local Reference)"}, "identifiers": {"psmsl_id": 427, "station": "Charlottetown"}}


def c_csv(cfg, s: Session):
    b = s.get(cfg["url"])
    try:
        t = b.decode("utf-8-sig")
    except UnicodeDecodeError:
        t = b.decode("latin-1")
    rdr = [r for r in csv.reader(io.StringIO(t)) if r]
    cols, body = rdr[0], rdr[1:]
    if cfg.get("filter_contains"):
        f = cfg["filter_contains"]
        body = [r for r in body if any(c.strip() in f or any(len(x) > 3 and x in c for x in f) for c in r)]
    if cfg.get("bbox"):
        la, lo = cols.index(cfg["bbox"]["lat_col"]), cols.index(cfg["bbox"]["lon_col"])
        (a0, a1), (o0, o1) = cfg["bbox"]["lat"], cfg["bbox"]["lon"]
        def inside(r):
            try:
                return a0 <= float(r[la]) <= a1 and o0 <= float(r[lo]) <= o1
            except (ValueError, IndexError):
                return False
        body = [r for r in body if inside(r)]
    if cfg.get("keep_cols"):
        idx = [cols.index(c) for c in cfg["keep_cols"] if c in cols]
        cols, body = [cols[i] for i in idx], [[r[i] for i in idx] for r in body]
    return {"columns": cols, "rows": body[:cfg.get("max_rows", 15)], "units": {},
            "identifiers": {"total_rows_after_filter": len(body), "metadata_only": bool(cfg.get("metadata_only"))}}


def c_landing(cfg, s: Session):
    h = s.get(cfg["url"]).decode("utf-8", "replace")
    title = (re.search(r"<title>(.*?)</title>", h, re.S) or [None, None])[1]
    snaps = sorted(set(re.findall(r"10\.17882/42182#\d+", h)))
    return {"columns": ["field", "value"], "rows": [["title", (title or "").strip()[:200]], ["snapshot_dois_listed", len(snaps)],
            ["latest_listed", snaps[-1] if snaps else None]], "units": {}, "identifiers": {"doi": "10.17882/42182", "metadata_only": True}}


def c_coops(cfg, s: Session):
    d = json.loads(s.get("https://api.tidesandcurrents.noaa.gov/api/prod/datagetter",
                         {"range": cfg["hours"], "station": cfg["station"], "product": "water_level", "datum": "MLLW", "time_zone": "gmt",
                          "units": "metric", "format": "json", "application": "SZL_YARQA_research_prototype"}))
    if "error" in d:
        raise FetchError(str(d["error"]))
    rows = [[x["t"], x["v"], x.get("s"), x.get("f"), x.get("q")] for x in d["data"][-12:]]
    return {"columns": ["time_gmt", "water_level", "sigma", "flags", "quality"], "rows": rows,
            "units": {"water_level": "m above MLLW", "quality": "p = preliminary (not QC'd), v = verified"}, "identifiers": d["metadata"]}


def c_ioc(cfg, s: Session):
    end = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
    start = end - dt.timedelta(hours=cfg["hours"])
    d = json.loads(s.get("https://www.ioc-sealevelmonitoring.org/service.php",
                         {"query": "data", "code": cfg["code"], "timestart": start.strftime("%Y-%m-%dT%H:%M"),
                          "timestop": end.strftime("%Y-%m-%dT%H:%M"), "format": "json"}))
    if not d:
        raise FetchError("IOC returned no data for the window")
    rows = [[x.get("stime"), x.get("slevel"), x.get("sensor")] for x in d[-12:]]
    return {"columns": ["stime_utc", "slevel", "sensor"], "rows": rows, "units": {"slevel": "m, relative, raw (not QC'd)"},
            "identifiers": {"ioc_code": cfg["code"], "window_utc": [start.isoformat(), end.isoformat()]}}


CONNECTORS = {"iwls": c_iwls, "erddap": c_erddap, "argo_gdac": c_argo, "jma_zip": c_jma, "psmsl": c_psmsl, "csv": c_csv,
              "landing": c_landing, "coops": c_coops, "ioc": c_ioc}


# ---------------------------------------------------------------- receipts and storage
def _strip_values(obj):
    if isinstance(obj, dict):
        return {k: _strip_values(v) for k, v in obj.items() if k not in SAMPLE_KEYS}
    if isinstance(obj, list):
        return [_strip_values(v) for v in obj]
    return obj


def publishable_receipt(rec):
    src = BY_ID[rec["id"]]
    if src["redistribute"] == "yes":
        return rec
    r = _strip_values(rec)
    r["values_withheld"] = f"redistribute={src['redistribute']}: values kept only in local live_cache/ (not publishable)"
    # identifiers stay (station codes, coordinates, file names); the measured values do not.
    return r


def _write(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    tmp.replace(path)


def fetch(sid: str) -> dict:
    src = BY_ID[sid]
    if src["live_fetch"] != "yes" or not src.get("connector"):
        return {"id": sid, "ok": False, "status": status(src), "skipped": True, "reason": src["reason"]}
    t, ts = _now()
    s = Session()
    rec = {"id": sid, "name": src["name"], "retrieved": ts, "licence": src["licence"], "licence_url": src["licence_url"],
           "live_fetch": src["live_fetch"], "redistribute": src["redistribute"], "connector": src["connector"],
           "values_published": src["redistribute"] == "yes",
           "provider": src.get("provider"), "fetch_scope": src.get("fetch_scope", "observations"),
           "data_status": src.get("data_status"), "conditions": src.get("conditions"),
           "required_attribution": src.get("attribution") or ATTRIBUTION.get(src.get("licence_family"), None),
           "terms_check": TERMS_CHECK, "connector_version": CONNECTOR_VERSION,
           "timezone_note": "retrieved.utc is UTC; retrieved.et is America/New_York with its UTC offset"}
    try:
        out = CONNECTORS[src["connector"]["kind"]](src["connector"], s)
        rec.update({"ok": True, "served_from_cache": False, "requests": s.requests,
                    "payload_sha256": sha256(b"".join(s.payloads)),
                    "units": out.get("units"), "identifiers": out.get("identifiers"),
                    "licence_attribute_at_fetch": out.get("licence_attribute_at_fetch"),
                    "attribution": out.get("attribution"),
                    "sample": {"columns": out["columns"], "rows": out["rows"]}})
        d = CACHE / sid
        d.mkdir(parents=True, exist_ok=True)
        (d / "latest.bin").write_bytes(s.payloads[-1])
        _write(d / "latest.json", rec)
    except Exception as e:  # noqa: BLE001
        prev, old = CACHE / sid / "latest.json", None
        if prev.exists():
            old = json.loads(prev.read_text())
        else:  # fresh install / container: fall back to the last good published receipt instead of overwriting it
            pp = PUBLISH / "receipts" / f"{sid}.json"
            if pp.exists():
                o = json.loads(pp.read_text())
                if o.get("ok"):
                    old = o
        if old is not None:
            old.update({"served_from_cache": True,
                        "cache_original_retrieved": old.get("cache_original_retrieved") or old.get("retrieved"),
                        "cache_original_payload_sha256": old.get("cache_original_payload_sha256") or old.get("payload_sha256"),
                        "live_error": str(e)[:300], "live_attempt": ts, "live_attempt_requests": s.requests})
            rec = old
        else:
            rec.update({"ok": False, "served_from_cache": False, "error": str(e)[:300], "requests": s.requests})
    rec["status"] = status(src)
    rec["record_sha256"] = sha256(json.dumps({k: v for k, v in rec.items() if k != "record_sha256"}, sort_keys=True, default=str).encode())
    if rec.get("ok") and not rec.get("served_from_cache"):
        _write(CACHE / sid / "latest.json", rec)
    _write(PUBLISH / "receipts" / f"{sid}.json", publishable_receipt(rec))
    return rec


def write_registry():
    reg = [public_view(s) for s in SOURCES]
    _write(PUBLISH / "registry.json", {"note": "Bounded research prototype. live_fetch and redistribute are separate decisions.", "sources": reg})
    return reg


def fetch_all(workers=6):
    write_registry()
    ids = [s["id"] for s in SOURCES]
    with ThreadPoolExecutor(workers) as ex:
        recs = list(ex.map(fetch, ids))
    _, ts = _now()
    index = [{"id": r["id"], "status": r.get("status"), "ok": r.get("ok"), "served_from_cache": r.get("served_from_cache"),
              "payload_sha256": r.get("payload_sha256"), "record_sha256": r.get("record_sha256")} for r in recs]
    summary = {"generated": ts, "argo_receipt_untouched": "runs/main/receipt_bundle.json is not read or written by the live lane",
               "records": index, "index_sha256": sha256(json.dumps(index, sort_keys=True).encode())}
    _write(PUBLISH / "live_receipt.json", summary)
    return recs, summary


if __name__ == "__main__":
    recs, summary = fetch_all()
    for r in recs:
        print(f"{r['id']:4} {r.get('status',''):18} ok={r.get('ok')} cache={r.get('served_from_cache')} "
              f"rows={len(r.get('sample',{}).get('rows',[])) if r.get('sample') else '-'} err={(r.get('error') or r.get('live_error') or '')[:120]}")
    print("index_sha256", summary["index_sha256"])
