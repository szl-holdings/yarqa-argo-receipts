"""Local web UI for the Argo / YARQA-ATTN CPU demo (FastAPI + holographic static front end).

Run:  python -m uvicorn webui.app:app --host 127.0.0.1 --port 8766
All original endpoints are unchanged. Added read-only endpoints: /api/scene, /api/stages, /api/health,
and /api/run/stream (server-sent events of a fresh pipeline run in a temporary directory).
Reads the pinned local Argo files and the receipt bundle in runs/main (creates it if missing).
"""
import json
import queue
import re
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from webui.recovery import RecoveryError, checked_resume
from yarqa_demo import pipeline
from yarqa_demo.attention_scorer import attention_rank
from yarqa_demo.bm25 import bm25_rank
from yarqa_demo.common import ROOT
from yarqa_demo.corpus import parse_query
from yarqa_demo.features import build_qkv
from yarqa_demo.reference_numpy import compartment_attention

DATA = ROOT / "data" / "raw"
RUN = ROOT / "runs" / "main"
BUNDLE = RUN / "receipt_bundle.json"
app = FastAPI(title="YARQA / Argo CPU demo (holo front end)")
STATIC = Path(__file__).parent / "static"


def _ensure_run():
    if not BUNDLE.exists():
        pipeline.run(RUN, DATA, log=lambda *_: None)
    return json.loads(BUNDLE.read_text()), json.loads((RUN / "corpus.json").read_text())["documents"]


BUNDLE_DATA, DOCS = _ensure_run()
BY_ID = {d["id"]: d for d in DOCS}


def _hits(ranking, k):
    return [{"rank": i + 1, "doc_id": did, "score": s, "provenance": BY_ID[did]["provenance"]}
            for i, (did, s) in enumerate(ranking[:k])]


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/classic")
def classic():
    return FileResponse(Path(__file__).parent / "static" / "classic.html")


@app.get("/favicon.ico")
def favicon():
    return RedirectResponse("/static/brand/szl-orbit-holo.svg")


@app.get("/api/meta")
def meta():
    d = BUNDLE_DATA["deterministic"]
    return {"dataset": d["dataset"], "scope": d["scope"], "admission_policy": d["admission_policy"],
            "admission_totals": d["admission_totals"], "profiles": d["profiles"], "metrics": d["metrics"],
            "crosscheck": d["crosscheck"], "deterministic_sha256": BUNDLE_DATA["deterministic_sha256"],
            "code_tree_sha256": d["code_revision"]["code_tree_sha256"], "kernel_upstream": d["kernel_upstream"],
            "queries": pipeline.load_queries()["queries"], "versions": d["versions"]}


@app.get("/api/search")
def search(q: str, k: int = 5):
    pq = parse_query(q)
    if not pq["tokens"]:
        raise HTTPException(400, "Query needs at least one of: 'cycle N', 'level N', temperature/pressure/salinity")
    lanes, cross = {}, []
    identity = pq["cycle"] is not None and pq["level"] is not None
    if identity:
        lanes["exact_lookup"] = _hits(pipeline.exact_lookup(DOCS, pq), k)
    lanes["bm25"] = _hits(bm25_rank(DOCS, pq["tokens"]), k)
    qq, kk, vv = build_qkv(DOCS, pq["tokens"])
    for n in pipeline.PARAMS["attention_canals"]:
        ranking, out, chain = attention_rank(DOCS, pq["tokens"], n)
        lanes[f"yarqa_attn_{n}canal"] = _hits(ranking, k)
        ref, bounds = compartment_attention(qq, kk, vv, n)
        err = float(np.max(np.abs(ref - out)))
        cross.append({"canals": n, "bounds": bounds, "max_abs_error": err,
                      "within_tolerance": bool(np.allclose(out, ref, atol=1e-5, rtol=1e-5)),
                      "kernel_receipt_chain_head": chain["chain_head"], "docs_visible_to_query": bounds[1] - 1})
    answers = {}
    for lane, hits in lanes.items():
        top = hits[0]["doc_id"] if hits else None
        a = pipeline.gate(top, pq, BY_ID) if (identity and pq["variable"]) else None
        answers[lane] = a if a else ("ABSTAIN" if identity and pq["variable"] else "ranking only (no exact identity + variable requested)")
    return {"query": pq, "lanes": lanes, "answers": answers, "crosscheck": cross}


@app.get("/api/receipt")
def receipt():
    return JSONResponse(BUNDLE_DATA)


@app.get("/api/receipt/download")
def receipt_download():
    return FileResponse(BUNDLE, filename="receipt_bundle.json", media_type="application/json")


@app.post("/api/replay")
def replay():
    return pipeline.replay(BUNDLE, DATA, log=lambda *_: None)


@app.post("/api/tamper")
def tamper():
    return pipeline.tamper_test(BUNDLE, DATA, log=lambda *_: None)


# ---------------------------------------------------------------- holo front-end additions (read-only)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
SCHEMA = json.loads((RUN / "schema_report.json").read_text())
_RUN_LOCK = threading.Lock()


EXTENSIONS: list = []  # hook: append {"id", "title", "description"} dicts to surface an extra panel in the front end


@app.get("/api/extensions")
def extensions():
    return {"extensions": EXTENSIONS}


@app.get("/api/health")
def health():
    if not pipeline.verify_bundle_self(BUNDLE_DATA):
        raise HTTPException(503, "Recorded receipt failed validation")
    return {"ok": True, "deterministic_sha256": BUNDLE_DATA["deterministic_sha256"]}


@app.get("/api/scene")
def scene():
    """Everything the 3D view draws, straight from the schema report and corpus of runs/main."""
    profiles = []
    for f in SCHEMA["files"]:
        p = f["profile"]
        profiles.append({
            "cycle": p["cycle"], "file": p["file"], "float_wmo": p["float_wmo"], "latitude": p["latitude"],
            "longitude": p["longitude"], "time_utc": p["time_utc"], "status": p["status"], "levels": p["levels"],
            "admitted": p["admitted"], "rejected": p["rejected"], "rejection_reason_counts": p["rejection_reason_counts"],
            "position_qc": p["position_qc"], "time_qc": p["time_qc"], "data_mode": p["data_mode"],
            "source_sha256": p["source_sha256"], "source_url": p["source_url"],
            "source_revision_date_update": p["source_revision_date_update"], "units": p["units"],
            "admitted_levels": [{"doc_id": f"{p['float_wmo']}:{p['cycle']}:{lv['level_index']}",
                                 "level_index": lv["level_index"], "measurements": lv["measurements"],
                                 "provenance": BY_ID.get(f"{p['float_wmo']}:{p['cycle']}:{lv['level_index']}", {}).get("provenance")}
                                for lv in f["admitted_levels"]],
            "rejected_levels": [{"level_index": lv["level_index"], "reasons": lv["reasons"]} for lv in f["rejected_levels"]],
        })
    return {"profiles": profiles, "totals": SCHEMA["totals"], "policy": SCHEMA["policy"],
            "dataset": BUNDLE_DATA["deterministic"]["dataset"], "deterministic_sha256": BUNDLE_DATA["deterministic_sha256"]}


@app.get("/api/stages")
def stages():
    d = BUNDLE_DATA["deterministic"]
    return {"stages": [{"name": n, "output_sha256": d["stage_output_sha256"][n]} for n in pipeline.STAGES],
            "deterministic_sha256": BUNDLE_DATA["deterministic_sha256"],
            "code_tree_sha256": d["code_revision"]["code_tree_sha256"], "versions": d["versions"],
            "recorded_at": BUNDLE_DATA.get("run_meta", {})}


_STAGE_RE = re.compile(r"stage (\w+)\s+done\s+sha256=([0-9a-f]+)")


@app.get("/api/run/stream")
def run_stream():
    """Run the full pipeline again in a fresh temporary directory (same server process) and stream each
    stage as it completes; finally compare the fresh deterministic hash with the recorded one."""
    if not _RUN_LOCK.acquire(blocking=False):
        raise HTTPException(409, "a live run is already in progress")
    q: "queue.Queue" = queue.Queue()

    def worker():
        try:
            with tempfile.TemporaryDirectory(prefix="yarqa_live_") as td:
                t0 = time.perf_counter()

                def log(msg, *_):
                    m = _STAGE_RE.search(str(msg))
                    if m:
                        q.put({"type": "stage", "name": m.group(1), "sha256_16": m.group(2),
                               "recorded_sha256_16": BUNDLE_DATA["deterministic"]["stage_output_sha256"][m.group(1)][:16],
                               "elapsed_s": round(time.perf_counter() - t0, 3)})
                pipeline.run(Path(td) / "live", DATA, log=log)
                fresh = json.loads((Path(td) / "live" / "receipt_bundle.json").read_text())["deterministic_sha256"]
                q.put({"type": "done", "fresh_deterministic_sha256": fresh,
                       "recorded_deterministic_sha256": BUNDLE_DATA["deterministic_sha256"],
                       "match": fresh == BUNDLE_DATA["deterministic_sha256"], "elapsed_s": round(time.perf_counter() - t0, 3)})
        except Exception as e:  # report, never hide
            q.put({"type": "error", "message": f"{type(e).__name__}: {e}"})
        finally:
            q.put(None)
            _RUN_LOCK.release()

    threading.Thread(target=worker, daemon=True).start()

    def gen():
        yield f"data: {json.dumps({'type': 'start', 'stages': list(pipeline.STAGES)})}\n\n"
        while True:
            item = q.get()
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


# ---------------------------------------------------------------- loop view (labels existing stages; adds no new stage)
# One loop shown three ways. Each station maps to stages that already exist in yarqa_demo.pipeline;
# every number below is read from the recorded receipt bundle at request time (nothing hardcoded).
LOOP_STATIONS = [
    {"id": "observe", "label": "Observe / admit", "stages": ["manifest", "schema"]},
    {"id": "reason", "label": "Reason / score", "stages": ["corpus", "attention", "bm25"]},
    {"id": "verify", "label": "Verify", "stages": ["crosscheck"]},
    {"id": "decide", "label": "Decide / gate or abstain", "stages": ["evaluate"]},
    {"id": "receipt", "label": "Receipt", "stages": ["bundle"]},
    {"id": "learn", "label": "Learn / replay (closes the loop)", "stages": ["replay", "tamper", "resume"]},
]


@app.get("/api/loop")
def loop():
    d = BUNDLE_DATA["deterministic"]
    so = d["stage_output_sha256"]
    tot, cc, met = d["admission_totals"], d["crosscheck"], d["metrics"]
    lanes = {k: {"answered_correctly": v["answered_correctly"], "positive_queries": v["positive_queries"],
                 "abstained_on_positive": v["abstained_on_positive"], "negative_correct_abstentions": v["negative_correct_abstentions"],
                 "negative_queries": v["negative_queries"], "negative_false_accepts": v["negative_false_accepts"]} for k, v in met.items()}
    false_accepts = sum(v["negative_false_accepts"] for v in lanes.values())
    missed = {k: v["abstained_on_positive"] for k, v in lanes.items() if v["abstained_on_positive"]}
    ev = {
        "observe": {"state": "green", "profiles_admitted": len(d["profiles"]),
                    "levels": tot["levels"], "admitted": tot["admitted"], "rejected": tot["rejected"]},
        "reason": {"state": "green", "lanes": list(met.keys()), "canals": pipeline.PARAMS["attention_canals"]},
        "verify": {"state": "green" if cc["all_within_tolerance"] else "blocked", "comparisons": cc["comparisons"],
                   "max_abs_error": cc["max_abs_error"], "tolerance": cc["tolerance"]},
        "decide": {"state": "blocked" if false_accepts else ("advisory" if missed else "green"),
                   "false_accepts_total": false_accepts, "lanes_that_abstained_on_answerable": missed, "lanes": lanes},
        "receipt": {"state": "green" if pipeline.verify_bundle_self(BUNDLE_DATA) else "blocked",
                    "deterministic_sha256": BUNDLE_DATA["deterministic_sha256"],
                    "code_tree_sha256": d["code_revision"]["code_tree_sha256"]},
        "learn": {"state": "pending", "note": "run the live checks: replay, tamper test, interrupt + resume"},
    }
    stations = []
    for st in LOOP_STATIONS:
        hashes = [{"stage": n, "sha256": so[n]} for n in st["stages"] if n in so]
        if st["id"] == "receipt":
            hashes = [{"stage": "bundle", "sha256": BUNDLE_DATA["deterministic_sha256"]}]
        stations.append({**st, "hashes": hashes, "evidence": ev[st["id"]]})
    return {"stations": stations, "deterministic_sha256": BUNDLE_DATA["deterministic_sha256"],
            "captions": {
                "control": ["observe", "reason", "decide", "execute", "verify", "learn"],
                "honesty": ["train", "honesty battery", "refuse promotion below the bar", "receipt"],
                "honesty_out_of_scope": ["train"],
                "ouroboros": ["bounded steps", "terminal state", "trace + receipt"]},
            "terminal_state": "converged" if all(s["evidence"]["state"] in ("green", "advisory", "pending") for s in stations) else "aborted",
            "bounded_steps": len(pipeline.STAGES)}


@app.post("/api/resume")
def resume_check():
    """Live interruption test in a throwaway directory: a child process hard-kills itself after 'attention',
    then this process resumes from its checkpoints and compares the final hash with the recorded one."""
    import subprocess, sys
    if not _RUN_LOCK.acquire(blocking=False):
        raise HTTPException(409, "a live run is already in progress")
    try:
        with tempfile.TemporaryDirectory(prefix="yarqa_resume_") as td:
            out = Path(td) / "interrupted"
            r = subprocess.run([sys.executable, "-m", "yarqa_demo.pipeline", "run", "--out", str(out), "--data", str(DATA.resolve()),
                                "--interrupt-after", "attention"], cwd=ROOT, capture_output=True, text=True)
            try:
                return checked_resume(r, out, DATA, pipeline, BUNDLE_DATA)
            except RecoveryError as exc:
                raise HTTPException(500, str(exc)) from exc
    finally:
        _RUN_LOCK.release()


# ---------------------------------------------------------------- live data lane (additive)
# Reads/writes only live_cache/ and live_publish/. Never touches runs/main or the hashed code tree.
from live import connectors as live_conn  # noqa: E402
from live import registry as live_reg  # noqa: E402

_LIVE_LOCK = threading.Lock()

# Public-mode licence gate. On a public deployment (Hugging Face Space, or YARQA_PUBLIC=1) the API never serves
# measured values from sources whose redistribute != "yes": those return provenance, hashes and values_withheld only,
# and the Space does not fetch them at all. A local install (no SPACE_ID, YARQA_PUBLIC unset) behaves as before.
import os  # noqa: E402

PUBLIC_MODE = (os.environ.get("YARQA_PUBLIC", "").strip().lower() in {"1", "true", "yes"}
               or bool(os.environ.get("SPACE_ID")))
PUBLIC_FETCH_COOLDOWN_S = 120  # public mode: reuse a fresh fetch instead of re-hitting the upstream server


def _publishable(sid):
    return live_reg.BY_ID[sid]["redistribute"] == "yes"


def _live_cached(sid):
    p = live_conn.CACHE / sid / "latest.json"
    return json.loads(p.read_text()) if p.exists() else None


def _live_published(sid):
    p = live_conn.PUBLISH / "receipts" / f"{sid}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _gate(rec, sid):
    """Apply the licence gate to a record before it leaves the server."""
    rec = dict(rec)
    rec["local_only"] = not _publishable(sid)
    rec["public_mode"] = PUBLIC_MODE
    if PUBLIC_MODE and not _publishable(sid):
        rec = live_conn.publishable_receipt(rec)
        rec.pop("sample", None)
        rec["values_withheld"] = (f"redistribute={live_reg.BY_ID[sid]['redistribute']}: this public deployment serves provenance and "
                                  "hashes only; measured values are shown only on a local install.")
    return rec


@app.get("/api/live/sources")
def live_sources():
    out = []
    for s in live_reg.SOURCES:
        v = live_reg.public_view(s)
        c = _live_cached(s["id"]) or _live_published(s["id"])
        v["last"] = None if not c else {"ok": c.get("ok"), "retrieved": c.get("retrieved"), "served_from_cache": c.get("served_from_cache"),
                                        "payload_sha256": c.get("payload_sha256")}
        out.append(v)
    counts = {}
    for v in out:
        counts[v["status"]] = counts.get(v["status"], 0) + 1
    return {"sources": out, "counts": counts, "argo_receipt_sha256": BUNDLE_DATA["deterministic_sha256"], "public_mode": PUBLIC_MODE,
            "note": "live_fetch and redistribute are separate decisions; values from sources with redistribute != yes stay local (live_cache/)"
                    + ("; this public deployment withholds them and serves provenance and hashes only." if PUBLIC_MODE else ".")}


@app.get("/api/live/sample/{sid}")
def live_sample(sid: str):
    if sid not in live_reg.BY_ID:
        raise HTTPException(404, "unknown source")
    c = _live_cached(sid) or _live_published(sid)
    if not c:
        raise HTTPException(404, "no live sample cached yet; POST /api/live/fetch/" + sid)
    return _gate(c, sid)


def _recent(rec):
    try:
        import calendar
        t = calendar.timegm(time.strptime(rec["retrieved"]["utc"], "%Y-%m-%dT%H:%M:%SZ"))
        return rec.get("ok") and not rec.get("served_from_cache") and time.time() - t < PUBLIC_FETCH_COOLDOWN_S
    except Exception:  # noqa: BLE001
        return False


@app.post("/api/live/fetch/{sid}")
def live_fetch(sid: str):
    if sid not in live_reg.BY_ID:
        raise HTTPException(404, "unknown source")
    if PUBLIC_MODE:
        if not _publishable(sid):
            p = _live_published(sid) or {"id": sid, "name": live_reg.BY_ID[sid]["name"], "ok": False,
                                         "reason": "not fetched on the public deployment"}
            p = _gate(p, sid)
            p["public_fetch"] = "skipped: values from this source are not redistributable; fetch it on a local install"
            return p
        c = _live_cached(sid)
        if c and _recent(c):
            return _gate(c, sid)
    return _gate(live_conn.fetch(sid), sid)


@app.post("/api/live/fetch_all")
def live_fetch_all():
    if not _LIVE_LOCK.acquire(blocking=False):
        raise HTTPException(409, "a live fetch is already running")
    try:
        if not PUBLIC_MODE:
            recs, summary = live_conn.fetch_all()
        else:
            from concurrent.futures import ThreadPoolExecutor
            ids = [s["id"] for s in live_reg.SOURCES if s["redistribute"] == "yes"]
            with ThreadPoolExecutor(6) as ex:
                recs = list(ex.map(lambda i: (lambda c: c if c and _recent(c) else live_conn.fetch(i))(_live_cached(i)), ids))
            index = [{"id": r["id"], "status": r.get("status"), "ok": r.get("ok"), "served_from_cache": r.get("served_from_cache"),
                      "payload_sha256": r.get("payload_sha256"), "record_sha256": r.get("record_sha256")} for r in recs]
            # Keep the shipped historical snapshot intact. Publish the last completed
            # public batch atomically, without raw values, internal URLs or error bodies.
            _, generated = live_conn._now()
            summary = {"public_mode": True, "generated": generated, "records": index,
                       "scope": "latest completed public batch on this server instance",
                       "index_sha256": live_conn.sha256(json.dumps(index, sort_keys=True).encode())}
            live_conn._write(live_conn.CACHE / "public_batch_receipt.json", summary)
            recs += [{"id": s["id"], "skipped": True} for s in live_reg.SOURCES if s["redistribute"] != "yes"]
        return {"summary": summary, "public_mode": PUBLIC_MODE,
                "ok": [r["id"] for r in recs if r.get("ok") and not r.get("served_from_cache")],
                "cache": [r["id"] for r in recs if r.get("served_from_cache")],
                "failed": [r["id"] for r in recs if r.get("ok") is False and not r.get("skipped")],
                "errors": {r["id"]: (r.get("live_error") or r.get("error") or "")[:240] for r in recs
                           if (r.get("ok") is False and not r.get("skipped")) or r.get("served_from_cache")},
                "cache_original": {r["id"]: r.get("cache_original_retrieved") for r in recs if r.get("served_from_cache")},
                "skipped": [r["id"] for r in recs if r.get("skipped")]}
    finally:
        _LIVE_LOCK.release()


@app.get("/api/live/receipt")
def live_receipt():
    recent = live_conn.CACHE / "public_batch_receipt.json"
    if PUBLIC_MODE and recent.exists():
        summary = json.loads(recent.read_text(encoding="utf-8"))
        digest = live_conn.sha256(json.dumps(summary["records"], sort_keys=True).encode())
        if summary.get("public_mode") is not True or digest != summary.get("index_sha256"):
            raise HTTPException(503, "Public batch receipt failed validation")
        return summary
    p = live_conn.PUBLISH / "live_receipt.json"
    if not p.exists():
        raise HTTPException(404, "no live receipt yet")
    summary = json.loads(p.read_text(encoding="utf-8"))
    if PUBLIC_MODE:
        summary["scope"] = "packaged snapshot; no public batch completed on this server instance"
    return summary



# ---------------------------------------------------------------- cross-source comparison + revision watch (additive)
from live import compare as live_cmp  # noqa: E402
from live import revisions as live_rev  # noqa: E402

_CMP_LOCK = threading.Lock()
_CMP_LAST = {"compare": 0.0, "revisions": 0.0}


def _load_json(p):
    return json.loads(p.read_text()) if p.exists() else None


def _cmp_view(full):
    """Local install: full result (CHS values shown locally). Public mode: licence-gated view only."""
    if full is None:
        return None
    return live_cmp.public_view(full) if PUBLIC_MODE else full


@app.get("/api/live/compare")
def live_compare():
    full = _load_json(live_conn.CACHE / "compare" / "latest.json")
    if full is not None and (not PUBLIC_MODE or not full.get("include_restricted")):
        out = _cmp_view(full)
    else:
        out = _load_json(live_conn.PUBLISH / "compare.json")
    if out is None:
        raise HTTPException(404, "no comparison yet; POST /api/live/compare/run")
    out = dict(out)
    out["public_mode"] = PUBLIC_MODE
    return out


@app.post("/api/live/compare/run")
def live_compare_run():
    if not _CMP_LOCK.acquire(blocking=False):
        raise HTTPException(409, "a comparison or revision watch is already running")
    try:
        if PUBLIC_MODE and time.time() - _CMP_LAST["compare"] < PUBLIC_FETCH_COOLDOWN_S:
            return live_compare()
        full, pub = live_cmp.run(include_restricted=not PUBLIC_MODE)
        _CMP_LAST["compare"] = time.time()
        out = dict(pub if PUBLIC_MODE else full)
        out["public_mode"] = PUBLIC_MODE
        return out
    finally:
        _CMP_LOCK.release()


@app.get("/api/live/revisions")
def live_revisions():
    full = _load_json(live_conn.CACHE / "revisions" / "latest.json")
    hist = _load_json(live_conn.PUBLISH / "revision_watch.json") or {"runs": []}
    if full is not None and PUBLIC_MODE:
        full = live_rev.public_view(full)
    latest = full or (hist["runs"][-1] if hist.get("runs") else None)
    if latest is None:
        raise HTTPException(404, "no revision watch yet; POST /api/live/revisions/run")
    return {"latest": latest, "history": [{"generated": r.get("generated"), "public_sha256": r.get("public_sha256"),
                                           "verdicts": {t.get("target"): t.get("verdict") or t.get("skipped") for t in r.get("targets", [])}}
                                          for r in hist.get("runs", [])], "public_mode": PUBLIC_MODE}


@app.post("/api/live/revisions/run")
def live_revisions_run():
    if not _CMP_LOCK.acquire(blocking=False):
        raise HTTPException(409, "a comparison or revision watch is already running")
    try:
        if not (PUBLIC_MODE and time.time() - _CMP_LAST["revisions"] < PUBLIC_FETCH_COOLDOWN_S):
            live_rev.run(include_restricted=not PUBLIC_MODE)
            _CMP_LAST["revisions"] = time.time()
        return live_revisions()
    finally:
        _CMP_LOCK.release()
