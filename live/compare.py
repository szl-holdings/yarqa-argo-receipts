"""Cross-source tide-signal comparison (PEI / Atlantic Canada / Japan) - bounded research prototype.

What it measures, per water-level series, over one bounded window:
  * hourly values taken at the top of each hour (gaps counted, never filled)
  * coverage, min / max / range (in the station's own datum; datums differ, so only demeaned shapes are compared)
  * a least-squares fit of a mean, a linear trend, one semidiurnal (M2, 12.4206 h) and one diurnal (K1, 23.9345 h)
    sinusoid. Over 7 days M2/S2 and K1/O1 are NOT separable (Rayleigh), so the amplitudes are labelled
    "semidiurnal band" and "diurnal band"; this is a shape summary, not a tidal harmonic analysis.
  * where the agency publishes official predictions for the same window, observed minus predicted (residual).
Plus a near-surface temperature snapshot read from samples the live lane already fetched (Argo, Bedford Basin, AZMP).

Licence rule: values from sources whose registry entry has redistribute != "yes" (here the CHS gauge, P1) are computed
only on a local install and are never written to live_publish/ or returned by the public API. Not ocean-science
validation, not a benchmark, not production.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import math
import zipfile

import numpy as np

from . import connectors as lc
from .registry import BY_ID

M2_H, K1_H = 12.4206012, 23.9344697
COMPARE_VERSION = "compare 0.1 (2026-12-15)"
FIONA = ("2022-09-22T00:00:00Z", "2022-09-27T00:00:00Z")  # post-tropical storm Fiona crossed the Gulf of St. Lawrence 2022-09-24


def _iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(s: str) -> dt.datetime:
    s = s.strip().replace(" ", "T")
    if not s.endswith("Z") and "+" not in s[10:]:
        s += "Z"
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def default_window(days=7, now=None):
    """Last N full UTC days, ending at 00:00 UTC today. Fixed once chosen, so it can be re-fetched."""
    now = now or dt.datetime.now(dt.timezone.utc)
    end = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return end - dt.timedelta(days=days), end


def hourly(points, start, end):
    """points: [(datetime, float)]. Keep only top-of-hour values inside [start, end). No interpolation."""
    want = {}
    t = start
    while t < end:
        want[t] = None
        t += dt.timedelta(hours=1)
    for ts, v in points:
        if ts in want and v is not None and math.isfinite(v):
            want[ts] = v
    times = list(want)
    vals = [want[t] for t in times]
    return times, vals


def fit_bands(times, vals):
    t0 = times[0]
    x = np.array([(t - t0).total_seconds() / 3600 for t, v in zip(times, vals) if v is not None])
    y = np.array([v for v in vals if v is not None], dtype=float)
    if len(y) < 48:
        return None
    x = x - x.mean()  # centre time so the intercept is the fitted level at mid-window, not at the first timestamp
    cols = [np.ones_like(x), x / 24.0]
    for p in (M2_H, K1_H):
        w = 2 * math.pi / p
        cols += [np.cos(w * x), np.sin(w * x)]
    A = np.vstack(cols).T
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    res = y - A @ coef
    return {"fitted_level_mid_window": round(float(coef[0]), 4), "trend_per_day": round(float(coef[1]), 4),
            "fit_note": "single-frequency fitted amplitudes at the M2 and K1 frequencies; not separated tidal constituents; QC flags recorded, not applied",
            "semidiurnal_band_amp": round(float(math.hypot(coef[2], coef[3])), 4),
            "diurnal_band_amp": round(float(math.hypot(coef[4], coef[5])), 4),
            "fit_residual_rms": round(float(np.sqrt(np.mean(res ** 2))), 4),
            "band_ratio_diurnal_over_semidiurnal": round(float(math.hypot(coef[4], coef[5]) / max(math.hypot(coef[2], coef[3]), 1e-9)), 3)}


def summarize(times, vals, pred=None):
    got = [v for v in vals if v is not None]
    out = {"window_utc": [_iso(times[0]), _iso(times[-1] + dt.timedelta(hours=1))], "hours_expected": len(vals),
           "hours_present": len(got), "hours_missing": len(vals) - len(got),
           "coverage_pct": round(100 * len(got) / max(len(vals), 1), 1)}
    if got:
        out.update({"min": round(min(got), 4), "max": round(max(got), 4), "range": round(max(got) - min(got), 4)})
        out["fit"] = fit_bands(times, vals)
        run = best = 0
        for v in vals:
            run = run + 1 if v is None else 0
            best = max(best, run)
        out["longest_gap_h"] = best
    if pred is not None:
        r = [(t, o - p) for t, o, p in zip(times, vals, pred) if o is not None and p is not None]
        if r:
            rv = [x for _, x in r]
            imax = max(range(len(r)), key=lambda i: rv[i])
            imin = min(range(len(r)), key=lambda i: rv[i])
            out["residual_obs_minus_pred"] = {"n": len(r), "rms": round(float(np.sqrt(np.mean(np.square(rv)))), 4),
                                              "max": round(rv[imax], 4), "max_at_utc": _iso(r[imax][0]),
                                              "min": round(rv[imin], 4), "min_at_utc": _iso(r[imin][0])}
        else:
            out["residual_obs_minus_pred"] = None
    return out


def demeaned(vals):
    got = [v for v in vals if v is not None]
    m = sum(got) / len(got) if got else 0
    return [None if v is None else round(v - m, 4) for v in vals]


# ---------------------------------------------------------------- series fetchers (each records its requests)
def eastport(start, end, s: lc.Session):
    base = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
    q = {"begin_date": start.strftime("%Y%m%d %H:%M"), "end_date": (end - dt.timedelta(minutes=6)).strftime("%Y%m%d %H:%M"),
         "station": "8410140", "datum": "MLLW", "time_zone": "gmt", "units": "metric", "format": "json", "application": "SZL_YARQA_demo"}
    older = (dt.datetime.now(dt.timezone.utc) - end).days > 60
    obs = json.loads(s.get(base, dict(q, product="hourly_height" if older else "water_level")))
    if "error" in obs:
        raise lc.FetchError(f"CO-OPS: {obs['error']}")
    pr = json.loads(s.get(base, dict(q, product="predictions", interval="h")))
    o = [(_parse(d["t"]), float(d["v"]) if d["v"] not in ("", None) else None) for d in obs["data"]]
    p = [(_parse(d["t"]), float(d["v"])) for d in pr.get("predictions", [])]
    quality = sorted({d.get("q") for d in obs["data"]} - {None})
    return o, p, {"station": "8410140 Eastport, ME", "datum": "MLLW", "units": "m", "data_quality_codes": quality,
                  "product": "hourly_height" if older else "water_level (6-min, top-of-hour values kept)",
                  "quality_note": "p = preliminary, v = verified (NOAA CO-OPS)"}


def charlottetown(start, end, s: lc.Session):
    lc._iwls_slot()
    st = json.loads(s.get("https://api-iwls.dfo-mpo.gc.ca/api/v1/stations", {"code": "01700"}))[0]
    out = {}
    for code in ("wlo", "wlp"):
        lc._iwls_slot()
        d = json.loads(s.get(f"https://api-iwls.dfo-mpo.gc.ca/api/v1/stations/{st['id']}/data",
                             {"time-series-code": code, "from": _iso(start), "to": _iso(end)}))
        out[code] = d
    o = [(_parse(x["eventDate"]), x["value"]) for x in out["wlo"]]
    p = [(_parse(x["eventDate"]), x["value"]) for x in out["wlp"]]
    return o, p, {"station": "01700 Charlottetown, PE", "datum": "chart datum (CHS)", "units": "m",
                  "qc_flags": sorted({x.get("qcFlagCode") for x in out["wlo"]} - {None}),
                  "reviewed_points": sum(1 for x in out["wlo"] if x.get("reviewed")), "raw_points": len(out["wlo"])}


def tokyo(days, s: lc.Session):
    """JMA bulk file: latest archived month. It does not cover the live window; we take its last N days."""
    b = s.get(BY_ID["J1"]["connector"]["url"], max_bytes=8_000_000, timeout=60)
    z = zipfile.ZipFile(io.BytesIO(b))
    name = sorted(z.namelist())[-1]
    pts = []
    for line in z.read(name).decode("ascii", "replace").splitlines():
        if len(line) < 80 or not line[72:78].strip().isdigit():
            continue
        day = dt.datetime.strptime(line[72:78].replace(" ", "0"), "%y%m%d").replace(tzinfo=dt.timezone(dt.timedelta(hours=9)))
        for h in range(24):
            raw = line[3 * h:3 * h + 3].strip()
            v = None if raw in ("", "999", "9999") else int(raw) / 100.0
            pts.append(((day + dt.timedelta(hours=h)).astimezone(dt.timezone.utc), v))
    pts.sort()
    end = pts[-1][0] + dt.timedelta(hours=1)
    start = end - dt.timedelta(days=days)
    return pts, start, end, {"station": "TK Tokyo (JMA)", "datum": "station observation datum (JMA)", "units": "m (file is cm; /100)",
                             "file_read": name, "time_basis": "JST in file, converted to UTC",
                             "attribution": "Source: Japan Meteorological Agency website, parsed and edited by SZL"}


# ---------------------------------------------------------------- comparisons
def _series_entry(sid, label, region, fn):
    s = lc.Session()
    e = {"source_id": sid, "label": label, "region": region, "redistribute": BY_ID[sid]["redistribute"],
         "licence": BY_ID[sid]["licence"]}
    try:
        e.update(fn(s))
        e["ok"] = True
    except Exception as ex:  # noqa: BLE001
        e.update({"ok": False, "error": f"{type(ex).__name__}: {str(ex)[:240]}"})
    e["requests"] = s.requests
    e["payload_sha256"] = [r.get("sha256") for r in s.requests]
    return e


def _withheld(sid, label, region):
    return {"source_id": sid, "label": label, "region": region, "ok": False, "redistribute": BY_ID[sid]["redistribute"],
            "licence": BY_ID[sid]["licence"], "values_withheld": "not fetched on a public deployment; computed on a local install only"}


def tide_compare(days=7, include_restricted=True, now=None):
    start, end = default_window(days, now)
    entries = []

    def ep(s):
        o, p, meta = eastport(start, end, s)
        t, v = hourly(o, start, end)
        _, pv = hourly(p, start, end)
        return {"meta": meta, "summary": summarize(t, v, pv), "hours_utc": [_iso(x) for x in t], "demeaned": demeaned(v)}
    entries.append(_series_entry("O3", "Eastport, ME (Bay of Fundy mouth)", "Atlantic (US border)", ep))

    def tk(s):
        pts, s0, e0, meta = tokyo(days, s)
        t, v = hourly(pts, s0, e0)
        return {"meta": meta, "summary": summarize(t, v), "hours_utc": [_iso(x) for x in t], "demeaned": demeaned(v),
                "window_note": "latest archived month in the JMA bulk file; NOT the same dates as the other series"}
    entries.append(_series_entry("J1", "Tokyo (JMA hourly tide)", "Japan", tk))

    if include_restricted:
        def ch(s):
            o, p, meta = charlottetown(start, end, s)
            t, v = hourly(o, start, end)
            _, pv = hourly(p, start, end)
            return {"meta": meta, "summary": summarize(t, v, pv), "hours_utc": [_iso(x) for x in t], "demeaned": demeaned(v)}
        entries.append(_series_entry("P1", "Charlottetown, PEI (CHS gauge)", "PEI", ch))
    else:
        entries.append(_withheld("P1", "Charlottetown, PEI (CHS gauge)", "PEI"))
    return {"kind": "tide_compare", "window_utc": [_iso(start), _iso(end)], "days": days, "series": entries}


def storm_window(include_restricted=True):
    """Fiona (Sept 2022): observed minus predicted water level. Eastport (public) and Charlottetown (local only)."""
    start, end = (_parse(x) for x in FIONA)
    out = {"kind": "storm_window", "name": "Post-tropical storm Fiona", "window_utc": list(FIONA), "series": []}

    def mk(fetch):
        def f(s):
            o, p, meta = fetch(start, end, s)
            t, v = hourly(o, start, end)
            _, pv = hourly(p, start, end)
            return {"meta": meta, "summary": summarize(t, v, pv), "hours_utc": [_iso(x) for x in t],
                    "residual": [None if a is None or b is None else round(a - b, 4) for a, b in zip(v, pv)]}
        return f
    out["series"].append(_series_entry("O3", "Eastport, ME", "Atlantic (US border)", mk(eastport)))
    if include_restricted:
        out["series"].append(_series_entry("P1", "Charlottetown, PEI", "PEI", mk(charlottetown)))
    else:
        out["series"].append(_withheld("P1", "Charlottetown, PEI", "PEI"))
    return out


TEMP_SOURCES = [("E1", "Argo Canada (MEDS) float", "Atlantic Canada DAC", "TEMP", "PRES"),
                ("J4", "Argo JMA float", "Japan DAC", "TEMP", "PRES"),
                ("E5", "Bedford Basin (Dalhousie CEOTR)", "Nova Scotia", "sea_water_temperature", "depth"),
                ("E2", "AZMP CTD (Halifax line)", "Nova Scotia", "TEMPS901", "depth")]


def temperature_snapshot():
    """Shallowest temperature in each already-fetched sample. Different dates, places and instruments: context only."""
    out = []
    for sid, label, region, tcol, zcol in TEMP_SOURCES:
        p = lc.CACHE / sid / "latest.json"
        if not p.exists() and BY_ID[sid]["redistribute"] == "yes":
            p = lc.PUBLISH / "receipts" / f"{sid}.json"  # fresh install (e.g. the Space): the published sample
        e = {"source_id": sid, "label": label, "region": region, "redistribute": BY_ID[sid]["redistribute"]}
        if not p.exists():
            e["note"] = "not fetched yet on this install"
            out.append(e)
            continue
        r = json.loads(p.read_text())
        smp = r.get("sample") or {}
        cols, rows = smp.get("columns", []), smp.get("rows", [])
        best = None
        if tcol in cols and zcol in cols:
            for row in rows:
                try:
                    z, tv = float(row[cols.index(zcol)]), float(row[cols.index(tcol)])
                except (TypeError, ValueError):
                    continue
                if math.isfinite(tv) and (best is None or z < best[0]):
                    best = (z, tv, row[cols.index("time")] if "time" in cols else None,
                            row[cols.index("latitude")] if "latitude" in cols else None,
                            row[cols.index("longitude")] if "longitude" in cols else None)
        ids = r.get("identifiers") or smp.get("identifiers") or {}
        e.update({"retrieved": r.get("retrieved"), "payload_sha256": r.get("payload_sha256"),
                  "depth_or_pressure": None if not best else best[0], "temperature_C": None if not best else round(best[1], 3),
                  "observed_utc": (best[2] if best and best[2] else ids.get("juld_utc")),
                  "lat": ids.get("latitude") if ids.get("latitude") is not None else (float(best[3]) if best and best[3] else None),
                  "lon": ids.get("longitude") if ids.get("longitude") is not None else (float(best[4]) if best and best[4] else None),
                  "data_mode": ids.get("data_mode")})
        out.append(e)
    return {"kind": "temperature_snapshot", "note": "shallowest level of the latest fetched sample per source; different dates, "
            "locations and instruments, so this is context, not a comparison of like with like", "rows": out}


def _strip(entry):
    keep = {k: entry.get(k) for k in ("source_id", "label", "region", "redistribute", "licence", "ok", "requests", "payload_sha256", "error")}
    keep["values_withheld"] = entry.get("values_withheld") or ("redistribute != yes: values and derived statistics are kept "
                                                               "on the local install (live_cache/compare/) and not published")
    return keep


def public_view(result):
    """Remove values and derived statistics of non-redistributable sources from a comparison result."""
    r = json.loads(json.dumps(result, default=str))
    for block in ("tide", "storm"):
        if block in r:
            r[block]["series"] = [e if e.get("redistribute") == "yes" else _strip(e) for e in r[block]["series"]]
    if "temperature" in r:
        r["temperature"]["rows"] = [e for e in r["temperature"]["rows"] if e.get("redistribute") == "yes"]
    r.pop("public_sha256", None)
    return r


def _public_env():
    import os
    return os.environ.get("YARQA_PUBLIC", "").strip().lower() in {"1", "true", "yes"} or bool(os.environ.get("SPACE_ID"))


def run(include_restricted=True, days=7, now=None, write=True):
    if _public_env():
        include_restricted = False  # defence in depth: a public deployment never fetches CHS, whatever the caller asks
    _, ts = lc._now()
    res = {"version": COMPARE_VERSION, "generated": ts, "include_restricted": include_restricted,
           "claims": "bounded research prototype: shape summaries of public tide series over short windows; not a tidal analysis, "
                     "not ocean-science validation, not a benchmark, not production. Datums differ between stations; only demeaned "
                     "shapes and residuals against each agency's own predictions are compared. Observed-minus-predicted residuals are not "
                     "storm-surge attribution.",
           "tide": tide_compare(days, include_restricted, now), "storm": storm_window(include_restricted),
           "temperature": temperature_snapshot()}
    pub = public_view(res)
    pub["public_sha256"] = res["public_sha256"] = lc.sha256(json.dumps(pub, sort_keys=True, default=str).encode())
    if write:
        (lc.CACHE / "compare").mkdir(parents=True, exist_ok=True)
        lc._write(lc.CACHE / "compare" / "latest.json", res)
        lc._write(lc.PUBLISH / "compare.json", pub)
    return res, pub


if __name__ == "__main__":
    import sys
    full, pub = run(include_restricted="--public" not in sys.argv)
    for blk in ("tide", "storm"):
        for e in full[blk]["series"]:
            print(blk, e["source_id"], e.get("ok"), e.get("error", ""), json.dumps(e.get("summary", {}))[:600])
    print("public_sha256", pub["public_sha256"])
