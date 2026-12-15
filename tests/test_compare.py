"""Tests for the cross-source comparison and revision watch. Offline-safe (network test skipped with LIVE_OFFLINE=1)."""
import datetime as dt
import json
import math
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from live import compare as cmp  # noqa: E402
from live import connectors as lc  # noqa: E402
from live import revisions as rev  # noqa: E402

SENT = 7.31415926  # restricted sentinel (CHS)
OPEN = 3.14159265


def _synthetic(start, end, amp_m2, amp_k1, mean, step_min=60, drop=()):
    pts, t, i = [], start, 0
    while t < end:
        h = (t - start).total_seconds() / 3600
        v = mean + amp_m2 * math.cos(2 * math.pi * h / cmp.M2_H) + amp_k1 * math.sin(2 * math.pi * h / cmp.K1_H)
        if i not in drop:
            pts.append((t, v))
        t += dt.timedelta(minutes=step_min)
        i += 1
    return pts


def test_hourly_counts_gaps_and_never_fills():
    s = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
    e = s + dt.timedelta(days=2)
    times, vals = cmp.hourly(_synthetic(s, e, 1, 0, 0, drop={5, 6, 7}), s, e)
    assert len(vals) == 48 and vals[5] is None and vals[6] is None and vals[7] is None
    m = cmp.summarize(times, vals)
    assert m["hours_missing"] == 3 and m["longest_gap_h"] == 3 and m["hours_present"] == 45


def test_band_fit_recovers_known_amplitudes():
    s = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
    e = s + dt.timedelta(days=7)
    times, vals = cmp.hourly(_synthetic(s, e, 1.25, 0.4, 2.0, step_min=6), s, e)
    fit = cmp.summarize(times, vals)["fit"]
    assert abs(fit["semidiurnal_band_amp"] - 1.25) < 0.01 and abs(fit["diurnal_band_amp"] - 0.4) < 0.01
    assert abs(fit["fitted_level_mid_window"] - 2.0) < 0.01 and fit["fit_residual_rms"] < 0.01


def _fake_fetchers(monkeypatch):
    def east(start, end, s):
        s.requests.append({"url": "https://example.invalid/coops", "http_status": 200, "bytes": 1, "sha256": "e" * 64})
        o = _synthetic(start, end, 2.4, 0.2, OPEN, step_min=6)
        return o, _synthetic(start, end, 2.4, 0.2, OPEN), {"station": "8410140", "datum": "MLLW"}

    def ch(start, end, s):
        s.requests.append({"url": "https://example.invalid/iwls", "http_status": 200, "bytes": 1, "sha256": "c" * 64})
        o = [(t, SENT) for t, _ in _synthetic(start, end, 0, 0, 0, step_min=1)]
        return o, [(t, SENT - 1) for t, _ in _synthetic(start, end, 0, 0, 0, step_min=15)], {"station": "01700", "datum": "CD"}

    def tk(days, s):
        s.requests.append({"url": "https://example.invalid/jma", "http_status": 200, "bytes": 1, "sha256": "j" * 64})
        e0 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        s0 = e0 - dt.timedelta(days=days)
        return _synthetic(s0, e0, 0.4, 0.25, 1.9), s0, e0, {"station": "TK"}
    monkeypatch.setattr(cmp, "eastport", east)
    monkeypatch.setattr(cmp, "charlottetown", ch)
    monkeypatch.setattr(cmp, "tokyo", tk)


def test_compare_never_publishes_restricted_values(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(lc, "PUBLISH", tmp_path / "publish")
    _fake_fetchers(monkeypatch)
    monkeypatch.setattr(cmp, "_public_env", lambda: False)  # simulate a local install even inside the public Docker build
    full, pub = cmp.run(include_restricted=True, now=dt.datetime(2026, 12, 15, 12, tzinfo=dt.timezone.utc))
    local_text = (tmp_path / "cache" / "compare" / "latest.json").read_text()
    pub_text = (tmp_path / "publish" / "compare.json").read_text()
    assert str(SENT) in local_text or "7.3142" in local_text  # local install keeps CHS-derived numbers
    for needle in (str(SENT), "7.3142", "7.31415926"):
        assert needle not in pub_text
    ch_pub = [e for blk in ("tide", "storm") for e in pub[blk]["series"] if e["source_id"] == "P1"]
    assert ch_pub and all("values_withheld" in e and "summary" not in e and "demeaned" not in e and "residual" not in e for e in ch_pub)
    ep = [e for e in pub["tide"]["series"] if e["source_id"] == "O3"][0]
    assert ep["ok"] and ep["summary"]["hours_present"] == 168 and abs(ep["summary"]["fit"]["semidiurnal_band_amp"] - 2.4) < 0.02
    assert ep["summary"]["residual_obs_minus_pred"]["rms"] < 1e-6


def test_public_mode_compare_does_not_fetch_chs(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(lc, "PUBLISH", tmp_path / "publish")
    _fake_fetchers(monkeypatch)

    def boom(*a, **k):
        raise AssertionError("public mode must not fetch the CHS gauge")
    monkeypatch.setattr(cmp, "charlottetown", boom)
    from webui import app as web
    monkeypatch.setattr(web, "PUBLIC_MODE", True)
    web._CMP_LAST["compare"] = 0.0
    out = web.live_compare_run()
    txt = json.dumps(out, default=str)
    assert out["public_mode"] is True and str(SENT) not in txt
    assert [e for e in out["tide"]["series"] if e["source_id"] == "P1"][0].get("values_withheld")
    # a full local result sitting in the cache is still gated when served publicly
    lc._write(lc.CACHE / "compare" / "latest.json", {"include_restricted": True, "tide": {"series": [
        {"source_id": "P1", "redistribute": "no", "summary": {"max": SENT}}]}})
    assert str(SENT) not in json.dumps(web.live_compare(), default=str)
    monkeypatch.setattr(web, "PUBLIC_MODE", False)


def test_public_env_forces_restricted_off(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(lc, "PUBLISH", tmp_path / "publish")
    _fake_fetchers(monkeypatch)

    def boom(*a, **k):
        raise AssertionError("CHS fetched although the environment is public")
    monkeypatch.setattr(cmp, "charlottetown", boom)
    monkeypatch.setenv("YARQA_PUBLIC", "1")
    full, _ = cmp.run(include_restricted=True, now=dt.datetime(2026, 12, 15, 12, tzinfo=dt.timezone.utc))
    assert full["include_restricted"] is False and str(SENT) not in json.dumps(full, default=str)


def test_row_diff_identical_changed_and_nan():
    cols = ["time", "depth", "v"]
    a = [["t1", "1", "NaN"], ["t1", "1", "5.0"], ["t2", "2", "6.0"]]
    same = rev._row_diff(cols, a, cols, [list(r) for r in reversed(a)], ["time", "depth"])
    assert same["rows_changed"] == 0 and same["rows_matched"] == 2
    b = [["t1", "1", "NaN"], ["t1", "1", "5.0"], ["t2", "2", "6.5"]]
    d = rev._row_diff(cols, a, cols, b, ["time", "depth"])
    assert d["rows_changed"] == 1 and d["examples"][0]["key"] == ["t2", 2.0]
    assert rev._canon(cols, a) == rev._canon(cols, list(reversed(a)))  # order-independent values hash


def test_revision_public_view_withholds_restricted_examples():
    full = {"targets": [
        {"target": "P1_iwls_window", "source_id": "P1", "redistribute": "no",
         "comparisons": {"vs_previous_watch": {"examples": [{"before": [[SENT]], "after": [[SENT + 1]]}]}}},
        {"target": "O3_coops_window", "source_id": "O3", "redistribute": "yes",
         "comparisons": {"vs_previous_watch": {"examples": [{"before": [[OPEN]], "after": [[OPEN + 1]]}]}}}]}
    pub = json.dumps(rev.public_view(full))
    assert str(SENT) not in pub and str(OPEN) in pub


def test_published_compare_and_watch_files_are_gated():
    for name in ("compare.json", "revision_watch.json"):
        p = lc.PUBLISH / name
        if not p.exists():
            continue
        d = json.loads(p.read_text())
        if name == "compare.json":
            for blk in ("tide", "storm"):
                for e in d[blk]["series"]:
                    if e["redistribute"] != "yes":
                        assert set(e) >= {"values_withheld"} and not set(e) & {"summary", "demeaned", "residual", "hours_utc"}
        else:
            for run in d["runs"]:
                for t in run["targets"]:
                    if t.get("redistribute") not in (None, "yes"):
                        for c in (t.get("comparisons") or {}).values():
                            assert not isinstance(c.get("examples"), list) or not c["examples"]


@pytest.mark.skipif(os.environ.get("LIVE_OFFLINE") == "1", reason="offline")
def test_live_eastport_window_fetch():
    s = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=2)
    o, p, meta = cmp.eastport(s, s + dt.timedelta(days=1), lc.Session())
    assert len(o) > 100 and len(p) >= 23 and meta["datum"] == "MLLW"
