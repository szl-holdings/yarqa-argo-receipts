# Live jack-in lane (demo-holo) - bounded research prototype

Built Dec 15, 2026 (morning, ET) into the holographic demo (demo-holo, port 8766 on Windows). The verified meeting demo
(C:\Users\steph\Documents\Dalhousie-YARQA-demo, port 8765) was not touched.

## What it adds
- live/registry.py - all 27 scouted sources (P1-P5, E1-E11, J1-J6, O1-O5) with two separate decisions:
  live_fetch (may we fetch it for local display) and redistribute (may values go into a public repo/Space).
- live/connectors.py - bounded connectors (one station / last few hours / one profile / 12 rows), 45 s timeouts,
  size caps, every HTTP request recorded (URL, query, HTTP status, bytes, SHA-256), cached fallback when a source is down.
- webui/app.py - added /api/live/sources, /api/live/sample/{id}, POST /api/live/fetch/{id}, POST /api/live/fetch_all,
  /api/live/receipt. All earlier endpoints unchanged.
- webui/static/live.js + LIVE panel in index.html - source table with allowed / not allowed / unclear chips, live
  sample and provenance per source; deep link /#live=E5.
- tests/test_live.py - registry completeness, restricted values never reach live_publish/, original Argo receipt
  unchanged, at least one real live fetch.

## Storage rule
- live_cache/   LOCAL ONLY (git-ignored, docker-ignored): raw bytes + parsed samples for every fetched source.
- live_publish/ publishable tree: registry.json, receipts/<ID>.json, live_receipt.json. Values appear only for
  redistribute == "yes"; for everything else the receipt keeps URL, query, retrieval time, identifiers, units,
  licence and SHA-256, and says "values_withheld".

## Public mode
When SPACE_ID is set (Hugging Face Space) or YARQA_PUBLIC=1 (set in the Dockerfile), webui/app.py applies a licence gate:
sources with redistribute != "yes" return provenance, hashes and values_withheld only (no sample), POST /api/live/fetch
does not contact them, and fetch_all covers only redistribute == "yes" sources (with a 120 s reuse window). The local
install (no SPACE_ID, YARQA_PUBLIC unset) is unchanged. tests/test_live.py::test_public_mode_withholds_restricted_values
checks this with sentinel values.

## Argo receipt
The live lane lives outside pipeline.CODE_GLOBS (yarqa_demo/*.py, vendor/yarqa_attn/*.py, manifest.json,
queries.json), so the deterministic hash stays 6a2bf529...2b58 on Linux (17faab61...f48b on Windows).

## Run
    python -m live.connectors                      # fetch every allowed source, write receipts
    python -m uvicorn webui.app:app --host 127.0.0.1 --port 8766
    python -m pytest -q tests                      # LIVE_OFFLINE=1 skips the network test

## Do NOT publish
live_cache/, screenshots-live/live_P1*.png (shows CHS values), and any values for P1, P3, O2, O4 (local only),
J2, J3, J5, J6 (blocked/unclear), P4/O5 (not fetched).


## Cross-source comparison and revision watch (added Dec 15, 2026, about 9 AM ET)
- live/compare.py - tide-signal comparison over one bounded window: NOAA Eastport (O3, last 7 full UTC days, with NOAA
  predictions), JMA Tokyo (J1, last 7 days of the latest archived month, so NOT the same dates) and, on a local install
  only, CHS Charlottetown (P1, with CHS predictions). Per series: hourly top-of-hour values (gaps counted, never filled),
  range, a least-squares fit of one semidiurnal and one diurnal sinusoid (bands; 7 days cannot separate M2/S2 or K1/O1),
  and observed minus the agency's own predictions. Storm window: post-tropical storm Fiona, 2022-09-22 to 2022-09-27 UTC,
  Eastport (public) and Charlottetown (local only). Near-surface temperature snapshot from samples already fetched
  (Argo Canada, Argo JMA, Bedford Basin, AZMP), labelled as context, not like-for-like.
- live/revisions.py - revision watch: re-fetches fixed windows (JMA Tokyo bulk file, two fixed Argo profile files, three
  CIOOS/CEOTR ERDDAP windows, a NOAA Eastport window, and locally the CHS Charlottetown window) and records HTTP status,
  bytes, payload SHA-256 and a SHA-256 of the parsed values; compares with the previous watch and with the morning sample.
  It reports "identical" when nothing changed.
- API: GET /api/live/compare, POST /api/live/compare/run, GET /api/live/revisions, POST /api/live/revisions/run.
  Public mode never fetches P1 and strips values and derived statistics of every redistribute != yes source.
- Published: live_publish/compare.json and live_publish/revision_watch.json hold the public (gated) views only.
- Tests: tests/test_compare.py (gap counting, fit on synthetic data, sentinel CHS values never in public output, public
  mode does not fetch CHS, revision diff logic, published files gated).
- Research prototype: shape summaries, not a tidal analysis, not ocean-science validation, not a benchmark, not production.

