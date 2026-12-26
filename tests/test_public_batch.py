"""Verify public receipt readback with no remote requests."""
import hashlib
import json

import pytest

from live import connectors as lc
from webui import app as web


def test_public_batch_readback_and_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(lc, "PUBLISH", tmp_path / "published")
    monkeypatch.setattr(web, "PUBLIC_MODE", True)
    archive = lc.PUBLISH / "live_receipt.json"
    snapshot = {"generated": {"utc": "2026-12-15T00:00:00Z"}, "records": []}
    lc._write(archive, snapshot)
    old = archive.read_bytes()
    stamp = {"utc": "2026-12-26T12:00:00Z", "et": "2026-12-26T07:00:00-05:00"}
    monkeypatch.setattr(lc, "_now", lambda: (None, stamp))
    assert web.live_receipt()["scope"].startswith("packaged snapshot")

    sources = [{"id": "ok", "redistribute": "yes"},
               {"id": "degraded", "redistribute": "yes"},
               {"id": "withheld", "redistribute": "no"}]
    monkeypatch.setattr(web.live_reg, "SOURCES", sources)

    def fake(sid):
        assert sid != "withheld"
        return {"id": sid, "ok": True, "served_from_cache": sid == "degraded",
                "status": "live_publishable", "record_sha256": "a" * 64,
                "payload_sha256": "b" * 64, "sample": "sample-sentinel",
                "live_error": "error-sentinel"}

    monkeypatch.setattr(lc, "fetch", fake)
    batch = web.live_fetch_all()
    assert batch["skipped"] == ["withheld"]
    assert batch["ok"] == ["ok"] and batch["cache"] == ["degraded"]
    receipt = web.live_receipt()
    assert receipt == batch["summary"]
    assert receipt["generated"] == stamp
    assert [r["id"] for r in receipt["records"]] == ["ok", "degraded"]
    assert "sentinel" not in json.dumps(receipt)
    assert hashlib.sha256(json.dumps(receipt["records"], sort_keys=True).encode()).hexdigest() == receipt["index_sha256"]
    assert archive.read_bytes() == old

    def stop(sid):
        raise RuntimeError("incomplete batch")

    monkeypatch.setattr(lc, "fetch", stop)
    with pytest.raises(RuntimeError, match="incomplete batch"):
        web.live_fetch_all()
    assert web.live_receipt() == receipt
    receipt["records"].pop()
    lc._write(lc.CACHE / "public_batch_receipt.json", receipt)
    with pytest.raises(web.HTTPException) as error:
        web.live_receipt()
    assert error.value.status_code == 503
    monkeypatch.setattr(web, "PUBLIC_MODE", False)
    assert web.live_receipt() == snapshot
