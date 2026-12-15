import json, shutil

from live import connectors as lc
from live import revisions


def test_revision_targets_pinned_to_morning_files():
    assert revisions._argo_target("E1")["window"] == ["fixed file", "R4902578_164.nc"]
    assert revisions._argo_target("J4")["window"] == ["fixed file", "R2904108_025.nc"]


def test_failed_fetch_keeps_last_good_published_receipt(tmp_path, monkeypatch):
    pub = tmp_path / "live_publish"
    shutil.copytree(lc.PUBLISH, pub)
    monkeypatch.setattr(lc, "PUBLISH", pub)
    monkeypatch.setattr(lc, "CACHE", tmp_path / "live_cache")

    def boom(cfg, s):
        raise lc.FetchError("simulated: certificate verify failed")
    monkeypatch.setitem(lc.CONNECTORS, "csv", boom)
    rec = lc.fetch("P2")
    assert rec["ok"] is True and rec["served_from_cache"] is True
    assert "simulated" in rec["live_error"] and rec["cache_original_retrieved"]
    assert json.loads((pub / "receipts" / "P2.json").read_text()).get("sample", {}).get("rows")
