# Front-end study: what the leaders do, and what we took (Dec 15, 2026)

Public pages only. Read-only. Nothing below is a claim about YARQA beyond the bounded CPU prototype.

| Source | What they do well | What we took |
|---|---|---|
| Hugging Face trending Spaces (Dec 15, 2026: harness-hub/harness-leaderboard, HuggingFaceTB/smol-training-playbook, webml-community/Qwen4-WebGPU, google/cellgemma, facebook/grog3d, DontPlanToEnd/UGI-Leaderboard) — https://huggingface.co/spaces | Docker/FastAPI back ends, static WebGPU/WebGL front ends, one-screen story, shareable URL state | FastAPI + static front end; URL params (`?q=`, `?select=`, `?force2d=`) |
| Open LLM Leaderboard — https://huggingface.co/spaces/open-llm-leaderboard/open_llm_leaderboard/blob/main/README.md, https://www.uitaste.dev/library/hf-leaderboard | Search, filter chips, shaded score cells, pinned rows, URL-synced state | Query chips, side-by-side lanes, MEASURED tags on every number |
| MTEB leaderboard (Apache-2.0 code; mteb/leaderboard Space MIT), RTEB (NDCG@10), LightEval (MIT), lm-evaluation-harness (MIT), Ragas (Apache-2.0) | Fixed task sets, declared metrics, baselines shown next to the model | 13 queries fixed before ranking, BM25 + exact lookup baselines, negative results kept on screen |
| OpenSSF model-transparency (Apache-2.0) | Signed, verifiable provenance for ML artefacts | Receipt bundle + replay + tamper test in the UI (no signing claimed here) |
| Argovis — https://argovis.colorado.edu/argo, https://journals.ametsoc.org/view/journals/atot/37/3/JTECH-D-19-0041.1.xml | Map-first, WMO search, T/S/P profile plots, colour by QC; no 3D | Colour by temperature, QC-refused levels visibly distinct, profile-by-cycle view |
| Copernicus MyOcean Pro v17 — https://help.marine.copernicus.eu/en/articles/16844213-new-features-of-myocean-pro-viewer-v17 | 3D globe proof of concept, aligned depth ranges (full 3D due Jan 2027) | Depth axis with ticks, explicit "not to scale" labelling |
| OceanOPS — https://argo.ucsd.edu/oceanops/, https://www.ocean-ops.org/board?t=argo | Metadata filters, KPI tiles | Header chips with real counts (54/274 admitted) |
| Marquez / OpenLineage — https://deepwiki.com/MarquezProject/marquez/3.3-lineage-visualization, https://marquezproject.ai/docs/api/get-column-lineage/ | Layered lineage graph, run-state colours, column-level lineage | Provenance trail per record (source file → QC → record → ranking → gated answer → receipt) |
| SZL brand (szl-holdings/szl-brand, CC BY 4.0) incl. hololattice module | Graphite surface, one coral node, −22° orbit, truth vocabulary, "honest BLOCKED beats fake green" | All colours, the orbit, REAL/MEASURED tags, green/advisory/blocked states in the loop view |
| vtk.js — https://github.com/Kitware/vtk-js (BSD-3-Clause, WebGPU/WebXR) | Scientific volume rendering | Considered, not adopted: three.js (MIT) already met the brief offline; switching close to the meeting added risk |

Built: FastAPI back end (all original endpoints unchanged) + holographic front end (three.js r183 vendored,
bloom, grid/scan shader, screen-space label declutter with leader lines, depth axis, animated playback of the
recorded track, hover/click provenance, refused-level quarantine stacks), 2D fallback, loop view, extension hook.
