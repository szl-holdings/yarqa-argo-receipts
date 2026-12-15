import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from netCDF4 import Dataset

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from yarqa_demo import manifest as mf  # noqa: E402
from yarqa_demo import schema as sc  # noqa: E402
from yarqa_demo.bm25 import bm25_rank  # noqa: E402
from yarqa_demo.pipeline import run, tamper_test  # noqa: E402

DATA = ROOT / "data" / "raw"


def test_manifest_pins_verify():
    out = mf.check_manifest(mf.load_manifest(), DATA)
    assert len(out["verified_files"]) == 5 and out["refused_files_outside_manifest"] == []


def test_access_boundary_refuses_unlisted_and_modified(tmp_path):
    for f in DATA.glob("*.nc"):
        shutil.copy(f, tmp_path / f.name)
    shutil.copy(DATA / "D1900379_050.nc", tmp_path / "D9999999_001.nc")
    out = mf.check_manifest(mf.load_manifest(), tmp_path)
    assert out["refused_files_outside_manifest"] == ["D9999999_001.nc"]
    b = bytearray((tmp_path / "D1900379_050.nc").read_bytes())
    b[-1] ^= 0xFF
    (tmp_path / "D1900379_050.nc").write_bytes(bytes(b))
    with pytest.raises(mf.AccessBoundaryError):
        mf.check_manifest(mf.load_manifest(), tmp_path)


def test_schema_counts_match_declared_policy():
    out = sc.check_all(mf.load_manifest(), DATA)
    assert out["totals"] == {"levels": 274, "admitted": 54, "rejected": 220}
    status = {r["profile"]["cycle"]: r["profile"]["status"] for r in out["files"]}
    assert status == {1: "ABSTAIN", 2: "ABSTAIN", 10: "ABSTAIN", 20: "ABSTAIN", 50: "ANSWERABLE"}


def test_unit_mismatch_is_rejected_not_converted(tmp_path):
    p = tmp_path / "x.nc"
    shutil.copy(DATA / "D1900379_050.nc", p)
    with Dataset(p, "r+") as ds:
        ds["TEMP_ADJUSTED"].units = "degree_Fahrenheit"
    r = sc.check_file(p, "local-test", "n/a")
    assert r["profile"]["admitted"] == 0
    assert r["profile"]["rejection_reason_counts"]["TEMP_units_mismatch"] == 54


def test_kernel_matches_independent_numpy_on_random_inputs():
    import torch
    sys.path.insert(0, str(ROOT / "vendor"))
    import yarqa_attn
    from yarqa_demo.reference_numpy import compartment_attention
    rng = np.random.default_rng(7)
    for n in (1, 2, 3, 5):
        q, k, v = (rng.standard_normal((1, 2, 17, 8)).astype(np.float32) for _ in range(3))
        y = yarqa_attn.yarqa_attn(*(torch.from_numpy(a) for a in (q, k, v)), n).numpy()
        ref, _ = compartment_attention(q, k, v, n)
        assert np.max(np.abs(y - ref)) < 1e-5


def test_bm25_prefers_exact_identity():
    docs = [{"id": "a", "tokens": ["cycle_50", "level_1", "temperature"]},
            {"id": "b", "tokens": ["cycle_50", "level_2", "temperature"]}]
    assert bm25_rank(docs, ["cycle_50", "level_2"])[0][0] == "b"


def test_clean_replay_and_interruption_recovery(tmp_path):
    full = run(tmp_path / "full", DATA, log=lambda *_: None)
    py = [sys.executable, "-m", "yarqa_demo.pipeline", "run", "--out", str(tmp_path / "int")]
    killed = subprocess.run(py + ["--interrupt-after", "crosscheck"], cwd=ROOT, capture_output=True)
    assert killed.returncode != 0  # SIGKILL (-9) on POSIX, TerminateProcess on Windows
    assert not (tmp_path / "int" / "receipt_bundle.json").exists()
    resumed = run(tmp_path / "int", DATA, resume=True, log=lambda *_: None)
    assert resumed["run_meta"]["resumed_stages"] == ["manifest", "schema", "corpus", "attention", "crosscheck"]
    assert resumed["deterministic_sha256"] == full["deterministic_sha256"]
    res = tamper_test(tmp_path / "full" / "receipt_bundle.json", DATA, log=lambda *_: None)
    assert res["forged_bundle_self_hash_valid"] and res["rejected"]


def test_corrupt_checkpoint_refused(tmp_path):
    py = [sys.executable, "-m", "yarqa_demo.pipeline", "run", "--out", str(tmp_path / "c")]
    subprocess.run(py + ["--interrupt-after", "schema"], cwd=ROOT, capture_output=True)
    ck = tmp_path / "c" / "checkpoints" / "01_schema.json"
    d = json.loads(ck.read_text())
    d["output"]["totals"]["admitted"] = 999
    ck.write_text(json.dumps(d))
    with pytest.raises(RuntimeError):
        run(tmp_path / "c", DATA, resume=True, log=lambda *_: None)


def test_checkpoint_from_different_code_or_params_refused(tmp_path):
    py = [sys.executable, "-m", "yarqa_demo.pipeline", "run", "--out", str(tmp_path / "b")]
    subprocess.run(py + ["--interrupt-after", "schema"], cwd=ROOT, capture_output=True)
    ck = tmp_path / "b" / "checkpoints" / "00_manifest.json"
    d = json.loads(ck.read_text())
    d["binding"] = "0" * 64  # as if written by another code revision / parameter set
    ck.write_text(json.dumps(d))
    with pytest.raises(RuntimeError, match="different code"):
        run(tmp_path / "b", DATA, resume=True, log=lambda *_: None)
