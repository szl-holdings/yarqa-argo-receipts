# Trace an Argo ocean measurement with YARQA-ATTN

[Open the guided demo](https://szlholdings-yarqa-argo-receipts.hf.space/?mode=newcomer&tour=1) · [Developer view](https://szlholdings-yarqa-argo-receipts.hf.space/?mode=developer) · [Download the receipt](https://szlholdings-yarqa-argo-receipts.hf.space/api/receipt/download) · [Check deployment parity](https://github.com/szl-holdings/yarqa-argo-receipts/actions/workflows/space-parity.yml)

Try **salinity at cycle 50 level 12**. Select the result to see its source profile,
units and quality flags. Then try **temperature at cycle 20 level 0**. The recorded
quality checks exclude that level, so every method should abstain.

The replay test starts from the same five pinned profiles. The tamper test changes
a result and recalculates its hash, then checks whether a fresh replay catches it.
The recovery test stops after the attention stage and verifies that the resumed run
actually reused all four checkpoints. [See how releases are checked](ops/README.md).

The separate ocean-source panel shows dated observations. Use the timestamp on its
[collection receipt](https://szlholdings-yarqa-argo-receipts.hf.space/api/live/receipt)
to judge freshness. A successful replay does not refresh those observations.

**What this is:** a small, CPU-only, reproducible research prototype prepared for a scoping
discussion with Dr. Lu Yang (Dalhousie / DeepSense), 15 Dec 2026. It shows whether an answer
retrieved from ocean data can be traced back to the original measurement, its units, identifiers,
timestamp, coordinates, transformations and source revision, and whether the run can be replayed
and recovered after an interruption.

**What this is not:** production software, a trained model, a held-out benchmark, ocean-science
validation, or a GPU result. The scorer is *untrained*; the data are a tiny convenience sample.

## Data (real, public)
- Argo GDAC, float WMO **1900379**, delayed-mode profile files `D1900379_001/002/010/020/050.nc`
  from `https://data-argo.ifremer.fr/dac/coriolis/1900379/profiles/` (retrieved 2026-12-15T02:51:53Z
  UTC = 14 Dec 2026, 9:51 PM ET). SHA-256 pins, sizes, HTTP Last-Modified and ETag are in `manifest.json`.
- Argo DOI https://doi.org/10.17882/42182 · licence CC BY 4.0 (per the SEANOE landing page).
  "These data were collected and made freely available by the International Argo Program and the
  national programs that contribute to it."
- Same five files as the 10 Dec 2026 pre-read (`SZL_YARQA_Dalhousie_Winter_2027.pdf`). Profile index 0 only.

## Pipeline
`manifest/permissions → schema & unit checks → YARQA-ATTN scorer → independent NumPy reference
→ BM25 baseline → fixed-query evaluation → receipt bundle → clean replay → interruption recovery`

| Stage | Module | What it checks / produces |
|---|---|---|
| manifest | `yarqa_demo/manifest.py` | permission record; only manifest-listed files with matching SHA-256 enter; others refused |
| schema | `yarqa_demo/schema.py` | required variables, WMO/cycle, coordinates, JULD→UTC, exact units, QC; rejected levels kept with reasons |
| corpus | `yarqa_demo/corpus.py` | one record per admitted level, carrying full provenance |
| attention | `yarqa_demo/attention_scorer.py` | vendored **unmodified** SZL YARQA-ATTN v0 kernel (`vendor/yarqa_attn`, from github.com/szl-holdings/YARQA-ATTN @ 370f399, Apache-2.0) used as an untrained lexical scorer with 1, 2, 4 canals |
| crosscheck | `yarqa_demo/reference_numpy.py` | independent float64 NumPy compartment attention; outputs must agree within atol=rtol=1e-5 and induce the identical ranking |
| bm25 | `yarqa_demo/bm25.py` | plain-Python Okapi BM25 (k1=1.2, b=0.75) |
| evaluate | `yarqa_demo/pipeline.py` | 13 fixed queries (8 positive, 5 negative) declared in `queries.json` before ranking; recall@1/@5, MRR, gated answers, false accepts |
| bundle | `runs/main/receipt_bundle.json` | input hashes, code-tree hash, kernel commit, parameters, versions, per-stage output hashes, metrics; timestamps kept in `run_meta`, outside the deterministic hash |

Answers are **gated**: a lane answers only if its top hit is the exact requested float/cycle/level;
otherwise it abstains. Ranking is never treated as authority.

## Run it
```bash
# Python 3.12/3.13, Linux x86-64, CPU only
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0+cpu
pip install numpy==2.5.5 netCDF4==1.7.5.1.post1 cftime==1.6.6.1 fastapi==0.168.1 uvicorn==0.57.0 pytest==9.2.0
bash run_demo.sh         # or: SETUP_VENV=1 bash run_demo.sh   (creates .venv and installs pins)
```
`run_demo.sh` does: full run (fetches the five files if missing) → clean replay → tamper test →
hard SIGKILL after the attention stage → resume from checkpoints → hash comparison → pytest → metrics.
Output: `logs/demo_run.log`, `runs/main/receipt_bundle.json`.

Individual commands:
```bash
python -m yarqa_demo.pipeline run --out runs/main
python -m yarqa_demo.pipeline replay --bundle runs/main/receipt_bundle.json
python -m yarqa_demo.pipeline tamper-test --bundle runs/main/receipt_bundle.json
python -m yarqa_demo.pipeline run --out runs/x --interrupt-after attention   # killed with SIGKILL
python -m yarqa_demo.pipeline run --out runs/x --resume
python -m pytest -q tests
```

## Web UI
```bash
python -m uvicorn webui.app:app --host 127.0.0.1 --port 8766   # open http://127.0.0.1:8766
```
Type or pick a fixed query; see exact lookup, BM25 and YARQA-ATTN (1/2/4 canals) side by side, the
gated answer per lane, full provenance of any hit, the kernel-vs-NumPy cross-check, the receipt bundle
(view / download), and buttons for a clean replay and a tamper test. URL parameters
`?q=...&replay=1&tamper=1` run those automatically (used for the screenshots).

## Measured results (this repository's run; see logs/demo_run.log)
Summary of logs/demo_run.log: 274 levels inspected, 54 admitted, 220 rejected
(cycles 1, 2, 10, 20: adjusted values QC=4 with fill values → abstain; cycle 50: 54/54 admitted).
39 kernel/NumPy comparisons, max |diff| ≈ 1e-8. Exact lookup, BM25 and 1-canal YARQA-ATTN: 8/8
positives, MRR 1.0; 2 canals: 4/8; 4 canals: 3/8; 0/5 false accepts on negatives in every lane.

## Limitations (read these)
- One float, five files, profile 0 only; a convenience sample. No generalisation is possible.
- Queries are identifier-style (cycle/level/variable). They test traceability plumbing, not a
  scientific question. Exact lookup is expected to tie or beat any ranker here.
- The attention scorer is untrained and uses binary lexical features. With >1 canal the query (position 0)
  can only see the first canal, so recall falls; this is a property of the construction, reported as a negative result.
- Byte-identical hashes hold within one platform; across Linux and Windows the attention-stage float bytes differ
  (rankings and metrics identical), so the overall receipt hash differs. Versions are recorded in the bundle.
- Files are fetched live from the GDAC; a course should freeze a dated GDAC snapshot (DOI version).
- The vendored kernel is the public YARQA-ATTN v0 CPU source; its own README notes GitHub-to-Hub
  source binding is UNAVAILABLE. No GPU, throughput or production claim is made.
- No student data, credentials or private data are used.

## Running on Windows (verified on native Windows 11, Python 3.12.10)
Double-click, in this folder (shortcuts with the same names are on the Desktop):
- `Run YARQA Demo.bat` - first time: creates `.venv` here and installs the pinned packages (several minutes);
  then full run -> clean replay -> tamper test -> hard kill + resume -> 9 tests -> metrics. Ends with `OVERALL: PASS`.
  Log: `logs\demo_run_windows.log`.
- `Start YARQA Holo Demo.bat` - starts the local server (minimized window) and opens http://127.0.0.1:8766/ .
- `Stop YARQA Holo Demo.bat` - stops the server on port 8766 only (the original demo on 8765 is not touched).

Measured on Windows (Dec 15, 2026): same metrics as Linux; replay match, tamper rejected, kill+resume identical, 9 passed.
deterministic_sha256 on Windows = 17faab619cc05d04eccb71dffad2649b62fad803695d29bd5fdf97c72957f48b;
Linux with the identical Python 3.12.10 / torch 2.15.0+cpu / numpy 2.5.5 and identical code tree =
6a2bf52992f6db3c1845b9487ac4137627f190f255f0e4b89c6b63a0b7bd2b58. The two differ only because the raw float32
bytes of the attention kernel output differ in 22 of 39 kernel calls (CPU math libraries differ by platform);
inputs, admission, corpus, BM25, all 39 rankings and scores (6 dp), and all evaluation metrics are byte-identical,
and both cross-checks pass (max |diff| 8.7e-09 Windows, 1.07e-08 Linux). Each platform replays its own receipt exactly.

## Holographic front end (port 8766)
`webui/static/index.html` + `holo.js` + `scene3d.js` (three.js r183, MIT, vendored under `webui/static/vendor/three`,
no network needed) with an automatic 2D fallback when WebGL is unavailable (`?force2d=1` forces it). The old page is at `/classic`.
- 3D view: admitted levels at their recorded pressure, coloured by temperature; refused levels stacked in red
  above the surface (they have no valid pressure, so they are never drawn at a depth); float track in cycle order;
  depth axis with ticks; hover or click a level for its provenance. Axes are not to scale.
- Loop view: labels the existing stages with loop stations (observe, reason, verify, decide, receipt, learn).
  It adds no stage; every state and hash comes from `/api/loop` or from live replay / tamper / resume checks.
- Extension hook: `window.YARQA_EXTENSIONS` (front end) and `EXTENSIONS` / `/api/extensions` (back end) add a panel
  without touching the rest. A new pipeline stage belongs in `yarqa_demo/pipeline.py` and deliberately changes the receipt.
- Extra endpoints (read-only over the recorded run): `/api/health`, `/api/scene`, `/api/stages`, `/api/loop`,
  `/api/extensions`, `/api/run/stream` (live re-run in a temp dir), `POST /api/resume` (hard kill + resume in a temp dir).
- Check everything: `python webui/check_endpoints.py http://127.0.0.1:8766`.
- Windows: `Start YARQA Holo Demo.bat` / `Stop YARQA Holo Demo.bat` (port 8766 only).
- Guided start: a START HERE panel explains the page in one paragraph and switches its wording for three audiences
  (New here, Investor, Developer). Each panel then gets a one-line caption for that audience, and "Take the guided tour"
  walks six panels with optional one-click actions (ask Q01, clean replay, tamper test, live pipeline). Every number
  in the guide is read from `/api/meta`, `/api/stages` and `/api/live/sources`. Deep links: `/?mode=investor`,
  `/?mode=developer`, `/?mode=newcomer`; add `&tour=1` to start the tour. `tests/test_webui_static.py` checks the
  page assets and element ids and that the guide copy stays inside the bounded-claims scope.

## Live data lane (LIVE panel, `/#live`)
27 scouted public ocean sources (PEI and Atlantic Canada, Japan, global) in `live/registry.py`, each with two separate
decisions: `live_fetch` (may we fetch it) and `redistribute` (may its values be published). Bounded connectors in
`live/connectors.py` record every request (URL, HTTP status, bytes, SHA-256). Endpoints: `/api/live/sources`,
`/api/live/sample/{id}`, `POST /api/live/fetch/{id}`, `POST /api/live/fetch_all`, `/api/live/receipt`.
- `live_publish/` holds the publishable registry and receipts; values appear only where `redistribute == "yes"`.
- `live_cache/` (local only, git- and docker-ignored) holds raw bytes and samples.
- **Public mode** (Hugging Face Space, or `YARQA_PUBLIC=1`, set in the Dockerfile): sources with `redistribute != "yes"`
  (CHS PEI gauges P1, PSMSL P3, UHSLC O2, IOC O4) return provenance, hashes and `values_withheld` only and are never
  fetched by the public deployment. A local install shows them for local research use only.
- The live lane sits outside `pipeline.CODE_GLOBS`, so the Argo receipt hash is unchanged. Details: `README_LIVE.md`.
