"""Tests for the additive live-data lane. Run: python -m pytest -q tests/test_live.py
Set LIVE_OFFLINE=1 to skip the network test."""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from live import connectors as lc  # noqa: E402
from live import registry as lr  # noqa: E402
from yarqa_demo import pipeline  # noqa: E402

LINUX_REF = "6a2bf52992f6db3c1845b9487ac4137627f190f255f0e4b89c6b63a0b7bd2b58"
WINDOWS_REF = "17faab619cc05d04eccb71dffad2649b62fad803695d29bd5fdf97c72957f48b"
KNOWN_RESTRICTED = {"P1", "J2", "J3", "J5", "J6"}  # named restricted/unclear in the scout


def test_registry_complete_and_well_formed():
    ids = [s["id"] for s in lr.SOURCES]
    assert ids == lr.SCOUT_IDS and len(ids) == 27 and len(set(ids)) == 27
    for s in lr.SOURCES:
        for f in lr.REQUIRED_FIELDS:
            assert s.get(f), (s["id"], f)
        assert s["live_fetch"] in {"yes", "no", "unclear", "needs_key"}
        assert s["redistribute"] in {"yes", "no", "unclear"}
        if s.get("connector"):
            assert s["live_fetch"] == "yes", s["id"]  # nothing is wired unless live fetch is allowed
            assert s["connector"]["kind"] in lc.CONNECTORS
    for sid in KNOWN_RESTRICTED:
        assert lr.BY_ID[sid]["redistribute"] != "yes", sid


def _walk_keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk_keys(v)


def test_restricted_values_never_reach_publishable_tree(tmp_path, monkeypatch):
    """Synthetic sentinel values through the real fetch() path, with cache and publish dirs redirected."""
    monkeypatch.setattr(lc, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(lc, "PUBLISH", tmp_path / "publish")
    sentinel = {"P1": "RESTRICTED-SENTINEL-731.4159", "O4": "RESTRICTED-SENTINEL-882.7182", "E2": "OPEN-SENTINEL-123.456"}

    def fake(cfg, s):
        sid = fake.sid
        s.payloads.append(sentinel[sid].encode())
        s.requests.append({"url": "https://example.invalid/" + sid, "http_status": 200, "bytes": 1, "sha256": lc.sha256(sentinel[sid].encode())})
        return {"columns": ["t", "v"], "rows": [["2026-12-15T00:00:00Z", sentinel[sid]]], "units": {"v": "m"}, "identifiers": {"x": 1}}

    for sid in sentinel:
        kind = lr.BY_ID[sid]["connector"]["kind"]
        monkeypatch.setitem(lc.CONNECTORS, kind, fake)
        fake.sid = sid
        rec = lc.fetch(sid)
        assert rec["ok"] and rec["sample"]["rows"][0][1] == sentinel[sid]  # local cache keeps the value
    pub_text = "\n".join(p.read_text() for p in (tmp_path / "publish").rglob("*") if p.is_file())
    assert sentinel["P1"] not in pub_text and sentinel["O4"] not in pub_text
    assert sentinel["E2"] in pub_text  # open source: value is publishable
    for sid in ("P1", "O4"):
        r = json.loads((tmp_path / "publish" / "receipts" / f"{sid}.json").read_text())
        assert "sample" not in set(_walk_keys(r)) and "values_withheld" in r and r["payload_sha256"]
        assert sentinel[sid] in (tmp_path / "cache" / sid / "latest.json").read_text()


def test_real_publish_tree_has_no_restricted_values():
    """Checks whatever live_publish/ currently holds (after a real fetch_all)."""
    rec_dir = lc.PUBLISH / "receipts"
    if not rec_dir.exists():
        pytest.skip("no live fetch has been run yet")
    pub_text = "\n".join(p.read_text() for p in lc.PUBLISH.rglob("*.json"))
    checked = 0
    for p in rec_dir.glob("*.json"):
        sid = p.stem
        if lr.BY_ID[sid]["redistribute"] == "yes":
            continue
        assert "sample" not in set(_walk_keys(json.loads(p.read_text()))), sid
        cache = lc.CACHE / sid / "latest.json"
        if cache.exists():
            for row in json.loads(cache.read_text()).get("sample", {}).get("rows", []):
                assert json.dumps(row) not in pub_text, (sid, row)
                checked += 1
    assert not list(lc.PUBLISH.rglob("*.bin")), "raw payload bytes must never be in the publishable tree"
    print("restricted rows checked:", checked)


def test_original_argo_receipt_unchanged():
    files = pipeline.code_revision()["files"]
    assert not any(f.startswith("live/") or f.startswith("webui/") or f.startswith("tests/") for f in files)
    recorded = json.loads((ROOT / "runs" / "main" / "receipt_bundle.json").read_text())["deterministic_sha256"]
    with tempfile.TemporaryDirectory() as td:
        fresh = pipeline.run(Path(td) / "run", ROOT / "data" / "raw", log=lambda *_: None)["deterministic_sha256"]
    assert fresh == recorded
    if sys.platform.startswith("linux"):
        assert fresh == LINUX_REF
    elif sys.platform.startswith("win"):
        assert fresh == WINDOWS_REF


@pytest.mark.skipif(os.environ.get("LIVE_OFFLINE") == "1", reason="offline")
def test_at_least_one_live_fetch_succeeds(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(lc, "PUBLISH", tmp_path / "publish")
    ok = []
    for sid in ("O3", "E9", "E1"):
        r = lc.fetch(sid)
        if r.get("ok") and not r.get("served_from_cache"):
            ok.append(sid)
            assert r["payload_sha256"] and r["requests"][-1]["sha256"] and r["sample"]["rows"]
            break
    assert ok, "no live source reachable"


def test_public_mode_withholds_restricted_values(tmp_path, monkeypatch):
    """Public deployment (Space): restricted sources return provenance/hashes only; publishable ones keep their sample."""
    from webui import app as web
    monkeypatch.setattr(lc, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(lc, "PUBLISH", tmp_path / "publish")
    sentinel = {"P1": "RESTRICTED-SENTINEL-731.4159", "O4": "RESTRICTED-SENTINEL-882.7182", "E5": "OPEN-SENTINEL-123.456"}
    for sid, val in sentinel.items():
        rec = {"id": sid, "name": sid, "ok": True, "served_from_cache": False, "payload_sha256": "ab" * 32,
               "retrieved": {"utc": "2026-01-01T00:00:00Z", "et": "2025-12-31T19:00:00-05:00"},
               "sample": {"columns": ["t", "v"], "rows": [["2026-01-01T00:00:00Z", val]]}}
        lc._write(lc.CACHE / sid / "latest.json", rec)

    def boom(sid):
        raise AssertionError("public mode must not fetch restricted source " + sid)

    monkeypatch.setattr(web, "PUBLIC_MODE", True)
    for sid in ("P1", "O4"):
        out = json.dumps(web.live_sample(sid))
        assert sentinel[sid] not in out and "values_withheld" in out and "payload_sha256" in out
        monkeypatch.setattr(lc, "fetch", boom)
        out = json.dumps(web.live_fetch(sid))
        assert sentinel[sid] not in out and "values_withheld" in out
    assert sentinel["E5"] in json.dumps(web.live_sample("E5"))
    assert web.live_sources()["public_mode"] is True

    monkeypatch.setattr(web, "PUBLIC_MODE", False)  # local install: unchanged behaviour
    assert sentinel["P1"] in json.dumps(web.live_sample("P1"))
