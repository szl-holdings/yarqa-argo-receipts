"""End-to-end pipeline with per-stage checkpoints, receipt bundle, clean replay and resume.

Stages: manifest -> schema -> corpus -> attention -> crosscheck -> bm25 -> evaluate -> bundle
Usage:
  python -m yarqa_demo.pipeline run --out runs/main
  python -m yarqa_demo.pipeline run --out runs/interrupted --interrupt-after attention   # hard kill (SIGKILL)
  python -m yarqa_demo.pipeline run --out runs/interrupted --resume
  python -m yarqa_demo.pipeline replay --bundle runs/main/receipt_bundle.json
  python -m yarqa_demo.pipeline tamper-test --bundle runs/main/receipt_bundle.json
"""
import argparse
import copy
import datetime as dt
import json
import os
import platform
import signal
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from . import manifest as mf
from . import schema as sc
from .common import ROOT, canonical, sha256_bytes, sha256_file, sha256_obj
from .corpus import build_corpus

STAGES = ["manifest", "schema", "corpus", "attention", "crosscheck", "bm25", "evaluate"]
PARAMS = {"attention_canals": [1, 2, 4], "crosscheck_atol": 1e-5, "crosscheck_rtol": 1e-5,
          "bm25": {"k1": 1.2, "b": 0.75}, "recall_k": [1, 5], "profile_index": 0}
KERNEL_UPSTREAM = {"repo": "https://github.com/szl-holdings/YARQA-ATTN",
                   "commit": "370f399d40733eb89bffd41299c7ccd19f549936",
                   "path": "torch-ext/yarqa_attn", "license": "Apache-2.0", "modified": False}
CODE_GLOBS = ["yarqa_demo/*.py", "vendor/yarqa_attn/*.py", "manifest.json", "queries.json"]
ET = ZoneInfo("America/New_York")


def now():
    t = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    return {"utc": t.isoformat().replace("+00:00", "Z"), "et": t.astimezone(ET).isoformat()}


def code_revision() -> dict:
    files = sorted(p for g in CODE_GLOBS for p in ROOT.glob(g))
    per = {p.relative_to(ROOT).as_posix(): sha256_file(p) for p in files}  # POSIX paths: same hash on Windows/Linux
    return {"code_tree_sha256": sha256_obj(per), "files": per}


def versions() -> dict:
    import netCDF4
    import torch
    return {"python": platform.python_version(), "numpy": np.__version__, "torch": torch.__version__,
            "netCDF4": netCDF4.__version__}


def load_queries():
    return json.loads((ROOT / "queries.json").read_text())


# ---------------- stages ----------------

def st_manifest(ctx):
    return mf.check_manifest(ctx["manifest"], ctx["data_dir"])


def st_schema(ctx):
    return sc.check_all(ctx["manifest"], ctx["data_dir"])


def st_corpus(ctx):
    return {"documents": build_corpus(ctx["out"]["schema"], ctx["manifest"])}


def st_attention(ctx):
    from .attention_scorer import attention_rank, kernel_selfcheck
    docs = ctx["out"]["corpus"]["documents"]
    selfcheck = kernel_selfcheck()
    if not selfcheck["ok"]:
        raise RuntimeError("YARQA-ATTN selfcheck failed")
    rows = []
    for qd in ctx["queries"]["queries"]:
        for n in PARAMS["attention_canals"]:
            ranking, out, chain = attention_rank(docs, qd["tokens"], n)
            rows.append({"query_id": qd["id"], "canals": n, "ranking": ranking, "ranked_count": len(ranking),
                         "kernel_output_sha256": sha256_bytes(np.ascontiguousarray(out, dtype=np.float32).tobytes()),
                         "kernel_receipt_chain_head": chain["chain_head"]})
    return {"kernel_selfcheck": selfcheck, "rows": rows}


def st_crosscheck(ctx):
    from .attention_scorer import attention_weights
    from .features import build_qkv
    from .reference_numpy import compartment_attention
    docs = ctx["out"]["corpus"]["documents"]
    recorded = {(r["query_id"], r["canals"]): r for r in ctx["out"]["attention"]["rows"]}
    rows, worst = [], 0.0
    for qd in ctx["queries"]["queries"]:
        q, k, v = build_qkv(docs, qd["tokens"])
        for n in PARAMS["attention_canals"]:
            out, _ = attention_weights(docs, qd["tokens"], n)
            same = sha256_bytes(np.ascontiguousarray(out, dtype=np.float32).tobytes()) == recorded[(qd["id"], n)]["kernel_output_sha256"]
            ref, bounds = compartment_attention(q, k, v, n)
            if ref.shape != out.shape or not (np.all(np.isfinite(ref)) and np.all(np.isfinite(out))):
                raise RuntimeError("kernel / reference shape mismatch or non-finite values")
            err = float(np.max(np.abs(ref - out)))
            ok = bool(np.allclose(out, ref, atol=PARAMS["crosscheck_atol"], rtol=PARAMS["crosscheck_rtol"]))
            worst = max(worst, err)
            # Ranking-level check: order induced by the reference must equal the kernel's recorded order.
            wr = ref[0, 0, 0, 1:len(docs) + 1]
            ref_order = [docs[j]["id"] for j in sorted(range(len(docs)), key=lambda j: (-round(float(wr[j]), 6), docs[j]["id"])) if wr[j] > 0]
            ker_order = [d for d, _ in recorded[(qd["id"], n)]["ranking"]]
            rows.append({"query_id": qd["id"], "canals": n, "bounds": bounds, "max_abs_error": err,
                         "within_tolerance": ok, "kernel_output_matches_attention_stage": same,
                         "ranking_matches_reference": ref_order == ker_order})
    allok = all(r["within_tolerance"] and r["kernel_output_matches_attention_stage"] and r["ranking_matches_reference"] for r in rows)
    if not allok:
        raise RuntimeError("kernel / NumPy reference disagreement beyond tolerance")
    return {"comparisons": len(rows), "max_abs_error": worst, "all_within_tolerance": allok,
            "tolerance": {"atol": PARAMS["crosscheck_atol"], "rtol": PARAMS["crosscheck_rtol"]}, "rows": rows}


def st_bm25(ctx):
    from .bm25 import bm25_rank
    docs = ctx["out"]["corpus"]["documents"]
    return {"rows": [{"query_id": qd["id"], "ranking": bm25_rank(docs, qd["tokens"])}
                     for qd in ctx["queries"]["queries"]]}


def gate(top_id, qd, docs_by_id):
    """Ranking is never authority: answer only if top-1 has the exact requested identity."""
    if top_id is None or qd.get("cycle") is None or qd.get("level") is None:
        return None
    p = docs_by_id[top_id]["provenance"]
    if (p["cycle"], p["level_index"]) != (qd["cycle"], qd["level"]):
        return None
    var = {"temperature": "TEMP", "pressure": "PRES", "salinity": "PSAL"}[qd["variable"]]
    return {"doc_id": top_id, "variable": var, **p["measurements"][var], "source_sha256": p["source_sha256"]}


def exact_lookup(docs, qd):
    hits = [(d["id"], 1.0) for d in docs
            if (d["provenance"]["cycle"], d["provenance"]["level_index"]) == (qd["cycle"], qd["level"])]
    return hits if len(hits) <= 1 else []  # ambiguous identity -> abstain rather than pick by order


def metrics(rows):
    pos = [r for r in rows if r["expected"]]
    neg = [r for r in rows if not r["expected"]]

    def rank_of(r):
        ids = [i for i, _ in r["ranking"]]
        return ids.index(r["expected"]) + 1 if r["expected"] in ids else None
    if not pos:
        raise ValueError("query set needs at least one positive query")
    m = {"positive_queries": len(pos), "negative_queries": len(neg)}
    for k in PARAMS["recall_k"]:
        m[f"recall_at_{k}"] = round(sum(1 for r in pos if rank_of(r) and rank_of(r) <= k) / len(pos), 6)
    m["mrr"] = round(sum(1 / rank_of(r) for r in pos if rank_of(r)) / len(pos), 6)
    m["answered_correctly"] = sum(1 for r in pos if r["answer"] and r["answer"]["doc_id"] == r["expected"])
    m["abstained_on_positive"] = sum(1 for r in pos if r["answer"] is None)
    m["negative_false_accepts"] = sum(1 for r in neg if r["answer"] is not None)
    m["negative_correct_abstentions"] = sum(1 for r in neg if r["answer"] is None)
    return m


def st_evaluate(ctx):
    docs = ctx["out"]["corpus"]["documents"]
    by_id = {d["id"]: d for d in docs}
    att = {(r["query_id"], r["canals"]): r["ranking"] for r in ctx["out"]["attention"]["rows"]}
    bm = {r["query_id"]: r["ranking"] for r in ctx["out"]["bm25"]["rows"]}
    lanes = {"exact_lookup": [], "bm25": []}
    lanes.update({f"yarqa_attn_{n}canal": [] for n in PARAMS["attention_canals"]})
    for qd in ctx["queries"]["queries"]:
        cands = {"exact_lookup": exact_lookup(docs, qd), "bm25": bm[qd["id"]]}
        cands.update({f"yarqa_attn_{n}canal": att[(qd["id"], n)] for n in PARAMS["attention_canals"]})
        for lane, ranking in cands.items():
            top = ranking[0][0] if ranking else None
            lanes[lane].append({"query_id": qd["id"], "text": qd["text"], "expected": qd["expected"],
                                "ranking": ranking[:5], "answer": gate(top, qd, by_id)})
    return {"metrics": {lane: metrics(rows) for lane, rows in lanes.items()}, "lanes": lanes}


FUNCS = {"manifest": st_manifest, "schema": st_schema, "corpus": st_corpus, "attention": st_attention,
         "crosscheck": st_crosscheck, "bm25": st_bm25, "evaluate": st_evaluate}


# ---------------- runner ----------------

def run(out_dir: Path, data_dir: Path, resume=False, interrupt_after=None, fetch=False, log=print):
    out_dir = Path(out_dir)
    ck = out_dir / "checkpoints"
    if out_dir.exists() and not resume:
        raise SystemExit(f"{out_dir} exists; use a fresh directory or --resume")
    ck.mkdir(parents=True, exist_ok=True)
    ctx = {"manifest": mf.load_manifest(), "queries": load_queries(), "data_dir": Path(data_dir), "out": {}}
    if fetch:
        got = mf.fetch_missing(ctx["manifest"], ctx["data_dir"])
        log(f"fetched: {got or 'nothing (all pinned files present)'}")
    started = now()
    resumed = []
    # Checkpoints are bound to the exact code, inputs and parameters; a changed run cannot reuse them.
    binding = sha256_obj({"code": code_revision()["code_tree_sha256"], "params": PARAMS,
                          "data_dir": str(Path(data_dir).resolve())})
    can_resume = resume
    for i, name in enumerate(STAGES):
        path = ck / f"{i:02d}_{name}.json"
        if can_resume and path.exists():
            c = json.loads(path.read_text())
            if c.get("stage") != name or c["output_sha256"] != sha256_obj(c["output"]):
                raise RuntimeError(f"checkpoint {path.name} is corrupt; refusing to resume from it")
            if c.get("binding") != binding:
                raise RuntimeError(f"checkpoint {path.name} was made with different code/params/data; refusing to resume")
            ctx["out"][name] = c["output"]
            resumed.append(name)
            log(f"[resume] stage {name:<10} loaded from checkpoint sha256={c['output_sha256'][:16]}")
            continue
        can_resume = False  # only a contiguous prefix of checkpoints is ever reused
        output = FUNCS[name](ctx)
        output = json.loads(canonical(output))  # normalise exactly as it will be stored
        ctx["out"][name] = output
        tmp = path.with_suffix(".tmp")
        with open(tmp, "wb") as fh:
            fh.write(canonical({"stage": name, "binding": binding, "output": output, "output_sha256": sha256_obj(output)}))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)  # atomic rename: a killed process never leaves a half-written checkpoint visible
        log(f"[run]    stage {name:<10} done                   sha256={sha256_obj(output)[:16]}")
        if interrupt_after == name:
            hard = getattr(signal, "SIGKILL", None)
            log(f"[kill]   simulating hard interruption ({'SIGKILL' if hard else 'TerminateProcess'}) after stage '{name}'")
            sys.stdout.flush()
            # POSIX: SIGKILL. Windows: os.kill with any signal calls TerminateProcess (no cleanup handlers run).
            os.kill(os.getpid(), hard if hard is not None else signal.SIGTERM)
    bundle = make_bundle(ctx, started, resumed)
    (out_dir / "receipt_bundle.json").write_text(json.dumps(bundle, indent=1, sort_keys=True))
    (out_dir / "corpus.json").write_text(json.dumps(ctx["out"]["corpus"], indent=1))
    (out_dir / "schema_report.json").write_text(json.dumps(ctx["out"]["schema"], indent=1))
    (out_dir / "evaluation.json").write_text(json.dumps(ctx["out"]["evaluate"], indent=1))
    log(f"[bundle] deterministic_sha256={bundle['deterministic_sha256']}")
    return bundle


def make_bundle(ctx, started, resumed):
    stage_hashes = {s: sha256_obj(ctx["out"][s]) for s in STAGES}
    det = {
        "schema": "szl.argo-yarqa-demo.receipt.v1",
        "scope": ("CPU-only bounded teaching prototype on a tiny convenience sample (one Argo float, five profiles). "
                  "Not production, not a trained model, not a held-out benchmark, not ocean-science validation, no GPU claim."),
        "inputs": ctx["out"]["manifest"],
        "dataset": ctx["manifest"]["dataset"],
        "code_revision": code_revision(),
        "kernel_upstream": KERNEL_UPSTREAM,
        "parameters": PARAMS,
        "queries_sha256": sha256_file(ROOT / "queries.json"),
        "versions": versions(),
        "compute": {"device": "cpu", "note": "YARQA-ATTN v0 refuses non-CPU tensors; torch threads=1, deterministic algorithms on"},
        "admission_policy": ctx["out"]["schema"]["policy"],
        "admission_totals": ctx["out"]["schema"]["totals"],
        "profiles": [f["profile"] for f in ctx["out"]["schema"]["files"]],
        "kernel_selfcheck": ctx["out"]["attention"]["kernel_selfcheck"],
        "crosscheck": {k: ctx["out"]["crosscheck"][k] for k in ("comparisons", "max_abs_error", "all_within_tolerance", "tolerance")},
        "metrics": ctx["out"]["evaluate"]["metrics"],
        "stage_output_sha256": stage_hashes,
    }
    return {"deterministic": det, "deterministic_sha256": sha256_obj(det),
            "run_meta": {"run_id": str(uuid.uuid4()), "started": started, "finished": now(),
                         "resumed_stages": resumed, "platform": platform.platform(),
                         "note": "run_meta is excluded from deterministic_sha256 by design"}}


def verify_bundle_self(bundle) -> bool:
    return sha256_obj(bundle["deterministic"]) == bundle["deterministic_sha256"]


def replay(bundle_path: Path, data_dir: Path, log=print) -> dict:
    """Clean local replay: fresh process and directory, same pinned inputs and the same installed
    environment (not a hermetic rebuild). Compare everything deterministic."""
    bundle = json.loads(Path(bundle_path).read_text())
    with tempfile.TemporaryDirectory() as td:
        outd = Path(td) / "replay"
        cmd = [sys.executable, "-m", "yarqa_demo.pipeline", "run", "--out", str(outd), "--data", str(Path(data_dir).resolve()), "--quiet"]
        subprocess.run(cmd, cwd=ROOT, check=True)
        new = json.loads((outd / "receipt_bundle.json").read_text())
    diff = sorted(s for s in STAGES if new["deterministic"]["stage_output_sha256"][s] != bundle["deterministic"]["stage_output_sha256"][s])
    res = {"recorded_deterministic_sha256": bundle["deterministic_sha256"],
           "replayed_deterministic_sha256": new["deterministic_sha256"],
           "recorded_bundle_self_consistent": verify_bundle_self(bundle),
           "match": new["deterministic_sha256"] == bundle["deterministic_sha256"] and verify_bundle_self(bundle)
           and canonical(new["deterministic"]) == canonical(bundle["deterministic"]),
           "differing_stages": diff, "replayed_at": now()}
    log(json.dumps(res, indent=1))
    return res


def tamper_test(bundle_path: Path, data_dir: Path, log=print) -> dict:
    """Modify a recorded metric, recompute the bundle hash, and show replay still rejects it."""
    bundle = json.loads(Path(bundle_path).read_text())
    forged = copy.deepcopy(bundle)
    forged["deterministic"]["metrics"]["bm25"]["recall_at_1"] = 0.0
    assert forged["deterministic"] != bundle["deterministic"], "tamper must actually change the bundle"
    forged["deterministic_sha256"] = sha256_obj(forged["deterministic"])  # attacker rehashes
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "forged.json"
        p.write_text(json.dumps(forged))
        res = replay(p, data_dir, log=lambda *_: None)
    out = {"forged_bundle_self_hash_valid": verify_bundle_self(forged), "replay_match": res["match"],
           "rejected": not res["match"]}
    log(json.dumps(out, indent=1))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--data", type=Path, default=ROOT / "data" / "raw")
    r.add_argument("--resume", action="store_true")
    r.add_argument("--interrupt-after", choices=STAGES)
    r.add_argument("--fetch", action="store_true")
    r.add_argument("--quiet", action="store_true")
    for name in ("replay", "tamper-test"):
        p = sub.add_parser(name)
        p.add_argument("--bundle", type=Path, required=True)
        p.add_argument("--data", type=Path, default=ROOT / "data" / "raw")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run(a.out, a.data, a.resume, a.interrupt_after, a.fetch, log=(lambda *_: None) if a.quiet else print)
    elif a.cmd == "replay":
        sys.exit(0 if replay(a.bundle, a.data)["match"] else 1)
    else:
        sys.exit(0 if tamper_test(a.bundle, a.data)["rejected"] else 1)


if __name__ == "__main__":
    main()
