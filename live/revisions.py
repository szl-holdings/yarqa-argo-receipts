"""Revision watch - re-fetch the same bounded window and record whether the bytes or the values changed.

Every target is a fixed request (absolute times or one fixed file), so two observations are comparable. For each
observation we keep: URL, retrieval time, HTTP status, byte count, payload SHA-256, and a SHA-256 of the parsed,
normalised values. A comparison says bytes_changed / values_changed and, for publishable sources, which rows changed.
If nothing changed it says so; nothing is inferred or invented.

Baseline: where the morning live fetch (live_cache/<ID>/latest.json) holds a sample from the same fixed window or
file, the first observation is also compared row-by-row against that sample ("vs_morning_sample").

Storage: live_cache/revisions/<target>.jsonl (local, values) and live_publish/revision_watch.json (public: values of
non-redistributable sources removed, hashes kept). Bounded research prototype; not production.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import zipfile

from . import connectors as lc
from .registry import BY_ID

WATCH_VERSION = "revision-watch 0.1 (2026-12-15)"


def _rdir():
    return lc.CACHE / "revisions"


def _canon(cols, rows) -> str:
    """Order-independent hash of parsed values (rows sorted)."""
    return _h([cols, sorted((list(r) for r in rows), key=lambda r: json.dumps(r, default=str))])


def _h(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


BASELINE_DIR_NAME = "revision_baseline"


def _morning(sid):
    """Baseline sample. First the pinned baseline committed in live_publish/revision_baseline/ (the 2026-12-15 morning
    receipts; never written by the live lane, so a later "Fetch all" cannot move the watched files or windows), then the
    published receipt when it carries values, else the frozen first local fetch, else the latest local fetch."""
    pin = lc.PUBLISH / BASELINE_DIR_NAME / f"{sid}.json"
    if pin.exists():
        return json.loads(pin.read_text())
    pub = lc.PUBLISH / "receipts" / f"{sid}.json"
    if pub.exists():
        r = json.loads(pub.read_text())
        if r.get("sample") and r["sample"].get("rows"):
            return r
    for name in ("latest_morning.json", "latest.json"):
        p = lc.CACHE / sid / name
        if p.exists():
            return json.loads(p.read_text())
    return None


def freeze_morning():
    """Keep a copy of the first live sample per source so later fetches don't overwrite the baseline."""
    for sid in ("J1", "E1", "J4", "E5", "E2", "E4", "O3", "P1"):
        src, dst = lc.CACHE / sid / "latest.json", lc.CACHE / sid / "latest_morning.json"
        if src.exists() and not dst.exists():
            dst.write_bytes(src.read_bytes())
            b = lc.CACHE / sid / "latest.bin"
            if b.exists():
                (lc.CACHE / sid / "latest_morning.bin").write_bytes(b.read_bytes())


# ---------------------------------------------------------------- target builders
def _erddap_target(sid):
    m = _morning(sid)
    smp = m["sample"]
    cols, rows = smp["columns"], smp["rows"]
    times = sorted(r[cols.index("time")] for r in rows)
    cfg = BY_ID[sid]["connector"]
    pad = lambda t, d: (dt.datetime.fromisoformat(t.replace("Z", "+00:00")) + dt.timedelta(seconds=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
    q = ",".join(cols) + "&time>=" + pad(times[0], -1) + "&time<=" + pad(times[-1], 1)  # +-1 s: ERDDAP stores sub-second times
    url = f"{cfg['base']}/tabledap/{cfg['dataset']}.csv?" + q.replace(">", "%3E").replace("<", "%3C")
    key_cols = [c for c in ("time", "latitude", "longitude", "depth", "station", "station_id") if c in cols]
    # ERDDAP rejects constraints outside its actual_range attribute, which can lag the newest row; fallback: lower bound only,
    # then keep rows inside the window locally.
    fallback = f"{cfg['base']}/tabledap/{cfg['dataset']}.csv?" + (",".join(cols) + "&time>=" + pad(times[0], -60)).replace(">", "%3E")
    lo, hi = pad(times[0], -1), pad(times[-1], 1)

    def parse(b):
        import csv
        rdr = [r for r in csv.reader(io.StringIO(b.decode("utf-8", "replace"))) if r]
        ti = rdr[0].index("time")
        return rdr[0], [r for r in rdr[2:] if lo <= r[ti] <= hi]
    return {"key": f"{sid}_erddap_window", "sid": sid, "url": url, "fallback_url": fallback, "parse": parse, "key_cols": key_cols,
            "window": [times[0], times[-1]], "morning_cols": cols, "morning_rows": rows}


def _argo_target(sid):
    m = _morning(sid)
    url = (m.get("identifiers") or m["sample"].get("identifiers") or {})["file"]

    def parse(b):
        from netCDF4 import Dataset
        import numpy as np
        with Dataset("mem.nc", memory=b) as nc:
            out = []
            for v in ("PRES", "TEMP", "PSAL"):
                a = np.ma.asarray(nc.variables[v][:])
                a = a[0] if a.ndim == 2 else a
                out.append([None if mk else round(float(x), 3) for x, mk in zip(np.ma.getdata(a), np.ma.getmaskarray(a))])
            dm = b"".join(x for x in nc.variables["DATA_MODE"][:].compressed() if x).decode() if "DATA_MODE" in nc.variables else None
        return ["PRES", "TEMP", "PSAL", "DATA_MODE"], [[p, t, s] for p, t, s in zip(*out)] + [["DATA_MODE", dm, None]]
    return {"key": f"{sid}_argo_file", "sid": sid, "url": url, "parse": parse, "key_cols": ["PRES"],
            "window": ["fixed file", url.rsplit("/", 1)[-1]],
            "morning_payload_sha256": next((q.get("sha256") for q in m.get("requests", []) if q.get("url") == url), None)}


def _jma_target():
    url = BY_ID["J1"]["connector"]["url"]
    m = _morning("J1")

    def parse(b):
        z = zipfile.ZipFile(io.BytesIO(b))
        rows = []
        for n in sorted(z.namelist()):
            for line in z.read(n).decode("ascii", "replace").splitlines():
                if len(line) >= 80:
                    rows.append([n, line[72:78], line[:72]])
        return ["member", "YYMMDD", "hourly_cm"], rows
    return {"key": "J1_jma_zip", "sid": "J1", "url": url, "parse": parse, "key_cols": ["member", "YYMMDD"],
            "window": ["whole bulk file", "TK.hry.zip"], "morning_payload_sha256": m.get("payload_sha256") if m else None}


def _coops_target():
    m = _morning("O3")
    rows = m["sample"]["rows"]
    t0, t1 = rows[0][0], rows[-1][0]
    url = ("https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?begin_date=" + t0.replace("-", "").replace(" ", "%20")
           + "&end_date=" + t1.replace("-", "").replace(" ", "%20")
           + "&station=8410140&product=water_level&datum=MLLW&time_zone=gmt&units=metric&format=json&application=SZL_YARQA_demo")

    def parse(b):
        d = json.loads(b)
        if "error" in d or "data" not in d:
            raise lc.FetchError(f"CO-OPS returned no data: {str(d.get('error'))[:160]}")
        return ["time_gmt", "water_level", "sigma", "flags", "quality"], [[x["t"], x["v"], x["s"], x["f"], x["q"]] for x in d.get("data", [])]
    return {"key": "O3_coops_window", "sid": "O3", "url": url, "parse": parse, "key_cols": ["time_gmt"], "window": [t0, t1],
            "morning_cols": m["sample"]["columns"], "morning_rows": rows}


def _iwls_target():
    m = _morning("P1")
    ids = (m.get("identifiers") or m["sample"].get("identifiers") or {})["stations"][0]
    rows = [r for r in m["sample"]["rows"] if r[0] == ids["name"]]
    t0, t1 = rows[0][1], rows[-1][1]
    url = (f"https://api-iwls.dfo-mpo.gc.ca/api/v1/stations/{ids['iwls_id']}/data?time-series-code=wlo&from="
           + t0.replace(":", "%3A") + "&to=" + t1.replace(":", "%3A"))

    def parse(b):
        d = json.loads(b)
        return ["station", "eventDate_utc", "water_level", "qcFlagCode", "reviewed"], [[ids["name"], x["eventDate"], x["value"], x.get("qcFlagCode"), x.get("reviewed")] for x in d]
    return {"key": "P1_iwls_window", "sid": "P1", "url": url, "parse": parse, "key_cols": ["station", "eventDate_utc"],
            "window": [t0, t1], "morning_cols": m["sample"]["columns"], "morning_rows": rows}


BUILDERS = [("J1", _jma_target), ("E1", lambda: _argo_target("E1")), ("J4", lambda: _argo_target("J4")),
            ("E5", lambda: _erddap_target("E5")), ("E2", lambda: _erddap_target("E2")), ("E4", lambda: _erddap_target("E4")),
            ("O3", _coops_target), ("P1", _iwls_target)]


# ---------------------------------------------------------------- compare
def _norm(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return "NaN" if f != f else round(f, 6)


def _row_diff(cols_a, rows_a, cols_b, rows_b, key_cols):
    """Compare rows keyed by key_cols on the shared columns. Returns counts and up to 5 examples."""
    shared = [c for c in cols_a if c in cols_b]
    ka = [cols_a.index(c) for c in key_cols if c in cols_a]
    kb = [cols_b.index(c) for c in key_cols if c in cols_b]
    def cell(r, i):
        return r[i] if i < len(r) else None  # short rows (e.g. the Argo DATA_MODE row) pad with None

    def group(cols, rows, kidx):
        g = {}
        for r in rows:
            g.setdefault(tuple(_norm(cell(r, i)) for i in kidx), []).append(tuple(_norm(cell(r, cols.index(c))) for c in shared))
        return {k: sorted(v, key=str) for k, v in g.items()}
    A, B = group(cols_a, rows_a, ka), group(cols_b, rows_b, kb)  # duplicate keys compared as sorted groups
    changed, examples = 0, []
    for k, ga in A.items():
        gb = B.get(k)
        if gb is None or ga == gb:
            continue
        changed += 1
        if len(examples) < 5:
            examples.append({"key": list(k), "fields": shared, "before": [list(x) for x in ga], "after": [list(x) for x in gb]})
    return {"rows_before": len(A), "rows_after": len(B), "rows_matched": len(set(A) & set(B)), "rows_only_before": len(set(A) - set(B)),
            "rows_only_after": len(set(B) - set(A)), "rows_changed": changed, "examples": examples}


def observe(tgt):
    s = lc.Session()
    _, ts = lc._now()
    ob = {"target": tgt["key"], "source_id": tgt["sid"], "retrieved": ts, "url": tgt["url"], "window": tgt["window"]}
    try:
        try:
            b = s.get(tgt["url"], max_bytes=8_000_000, timeout=90)
        except lc.FetchError as e:
            if not tgt.get("fallback_url") or "404" not in str(e):
                raise
            ob["note"] = ("primary request returned HTTP 404 (ERDDAP actual_range metadata ends before the newest row); "
                          "re-requested with a lower time bound only and kept rows inside the window")
            ob["url"] = tgt["fallback_url"]
            b = s.get(tgt["fallback_url"], max_bytes=8_000_000, timeout=90)
        cols, rows = tgt["parse"](b)
        ob.update({"ok": True, "http_status": s.requests[-1]["http_status"], "bytes": len(b), "payload_sha256": lc.sha256(b),
                   "n_rows": len(rows), "values_sha256": _canon(cols, rows), "_cols": cols, "_rows": rows})
    except Exception as e:  # noqa: BLE001
        ob.update({"ok": False, "error": f"{type(e).__name__}: {str(e)[:240]}"})
    return ob


def _load_prev(key):
    p = _rdir() / f"{key}.jsonl"
    if not p.exists():
        return None
    lines = [l for l in p.read_text().splitlines() if l.strip()]
    return json.loads(lines[-1]) if lines else None


def _load_prev_published(tgt):
    """Previous watch from the published history (hashes only) when this install has no local history, e.g. a fresh
    container. Only a run of the same target with the same window/file counts."""
    hist = lc.PUBLISH / "revision_watch.json"
    if not hist.exists():
        return None
    for run_ in reversed(json.loads(hist.read_text()).get("runs") or []):
        for t in run_.get("targets") or []:
            if (t.get("target") == tgt["key"] and t.get("ok") and t.get("payload_sha256") and t.get("values_sha256")
                    and list(t.get("window") or []) == list(tgt["window"])):
                return t
    return None


def run(include_restricted=True, write=True):
    from .compare import _public_env
    if _public_env():
        include_restricted = False  # defence in depth
    freeze_morning()
    results = []
    for sid, build in BUILDERS:
        publishable = BY_ID[sid]["redistribute"] == "yes"
        if not include_restricted and not publishable:
            results.append({"target": f"{sid}", "source_id": sid, "skipped": "not fetched on a public deployment (redistribute != yes)"})
            continue
        try:
            tgt = build()
        except Exception as e:  # noqa: BLE001
            results.append({"target": sid, "source_id": sid, "ok": False, "error": f"no fixed window could be built from the morning sample: {e}"})
            continue
        prev = _load_prev(tgt["key"])
        if prev and list(prev.get("window") or []) != list(tgt["window"]):
            prev = None  # a different file/window is not the same request; never compare across targets
        ob = observe(tgt)
        cmp = {}
        pub_prev = None if prev else _load_prev_published(tgt)
        if ob.get("ok") and pub_prev:
            cmp["vs_previous_watch"] = {"previous_retrieved": pub_prev["retrieved"], "previous_source": "published watch history (hashes only)",
                                        "bytes_changed": pub_prev["payload_sha256"] != ob["payload_sha256"],
                                        "values_changed": pub_prev["values_sha256"] != ob["values_sha256"],
                                        "rows_changed": None, "rows_only_after": None, "rows_only_before": None}
        if ob.get("ok") and prev and prev.get("ok"):
            cmp["vs_previous_watch"] = {"previous_retrieved": prev["retrieved"], "bytes_changed": prev["payload_sha256"] != ob["payload_sha256"],
                                        "values_changed": _canon(prev["_cols"], prev["_rows"]) != ob["values_sha256"],
                                        **_row_diff(prev["_cols"], prev["_rows"], ob["_cols"], ob["_rows"], tgt["key_cols"])}
        if ob.get("ok") and tgt.get("morning_payload_sha256"):
            cmp["vs_morning_payload"] = {"morning_payload_sha256": tgt["morning_payload_sha256"],
                                         "bytes_changed": tgt["morning_payload_sha256"] != ob["payload_sha256"]}
        if ob.get("ok") and tgt.get("morning_rows"):
            d = _row_diff(tgt["morning_cols"], tgt["morning_rows"], ob["_cols"], ob["_rows"], tgt["key_cols"])
            d["note"] = "morning sample held at most 8-12 rows of this window; only those rows can be compared"
            cmp["vs_morning_sample"] = d
        if write and ob.get("ok"):
            _rdir().mkdir(parents=True, exist_ok=True)
            with open(_rdir() / f"{tgt['key']}.jsonl", "a") as f:
                f.write(json.dumps(ob, default=str) + "\n")
        rec = {k: v for k, v in ob.items() if not k.startswith("_")}
        rec.update({"redistribute": BY_ID[sid]["redistribute"], "comparisons": cmp,
                    "verdict": _verdict(ob, cmp)})
        results.append(rec)
    _, ts = lc._now()
    full = {"version": WATCH_VERSION, "generated": ts, "include_restricted": include_restricted, "targets": results,
            "claims": "re-fetch of fixed windows; reports only changes actually observed in bytes or parsed values. Bounded research prototype."}
    pub = public_view(full)
    pub["public_sha256"] = full["public_sha256"] = _h(pub)
    if write:
        lc._write(lc.CACHE / "revisions" / "latest.json", full)
        hist = lc.PUBLISH / "revision_watch.json"
        old = json.loads(hist.read_text()) if hist.exists() else {"runs": []}
        old["runs"] = (old.get("runs") or [])[-19:] + [pub]
        old.update({"version": WATCH_VERSION, "note": "last 20 revision-watch runs; values of non-redistributable sources removed"})
        lc._write(hist, old)
    return full, pub


def _verdict(ob, cmp):
    if not ob.get("ok"):
        return "fetch failed: " + ob.get("error", "")
    parts = []
    v = cmp.get("vs_previous_watch")
    if v:
        if v["values_changed"] and v.get("rows_changed") is None:
            vals = "values changed (row detail unavailable: previous watch kept as hashes only)"
        elif v["values_changed"]:
            vals = "values changed (%d keys changed, %d added, %d removed)" % (v["rows_changed"], v["rows_only_after"], v["rows_only_before"])
        else:
            vals = "parsed values identical"
        pr = v.get("previous_retrieved")
        when = pr.get("et") if isinstance(pr, dict) else None
        parts.append(("bytes changed" if v["bytes_changed"] else "bytes identical") + ", " + vals + " vs previous watch"
                     + (" of " + when if when else ""))
    else:
        parts.append("first watch observation (baseline)")
    m = cmp.get("vs_morning_payload")
    if m:
        parts.append("payload " + ("differs from" if m["bytes_changed"] else "identical to") + " the morning fetch")
    s = cmp.get("vs_morning_sample")
    if s:
        parts.append(f"{s['rows_matched']}/{s['rows_before']} morning rows found, {s['rows_changed']} changed")
    return "; ".join(parts)


def public_view(full):
    r = json.loads(json.dumps(full, default=str))
    for t in r["targets"]:
        if t.get("redistribute") not in (None, "yes"):
            for c in (t.get("comparisons") or {}).values():
                if isinstance(c, dict) and "examples" in c:
                    c["examples"] = "withheld (redistribute != yes)"
    r.pop("public_sha256", None)
    return r


if __name__ == "__main__":
    import sys
    full, pub = run(include_restricted="--public" not in sys.argv)
    for t in full["targets"]:
        print(t.get("target"), t.get("ok"), t.get("bytes"), (t.get("payload_sha256") or "")[:12], (t.get("values_sha256") or "")[:12], t.get("n_rows"), "|", t.get("verdict") or t.get("skipped") or t.get("error"))
    print("public_sha256", pub["public_sha256"])
