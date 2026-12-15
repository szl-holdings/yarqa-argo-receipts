---
title: YARQA Argo Receipts
emoji: 🌊
colorFrom: gray
colorTo: green
sdk: docker
app_port: 7860
license: apache-2.0
short_description: CPU provenance + replayable receipts, 5 Argo profiles
pinned: false
---

# YARQA Argo receipts (bounded CPU research prototype)

Five public Argo GDAC profiles (float WMO 1900379), a manifest-gated schema check, an untrained YARQA-ATTN
lexical scorer next to BM25 and an exact lookup, a NumPy cross-check, a gated answer-or-abstain step,
and a receipt bundle that a clean replay must reproduce byte for byte. The holographic front end
(three.js, vendored) only displays what the back end recorded.

Not production, not a trained model, not a held-out benchmark, not ocean-science validation, no GPU claim.

Guided start: open the START HERE panel and pick New here, Investor or Developer, or use `/?mode=investor&tour=1`.
Argo data: International Argo Program, https://doi.org/10.17882/42182 (CC BY 4.0). Code: Apache-2.0.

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

Source of truth: https://github.com/szl-holdings/yarqa-argo-receipts
