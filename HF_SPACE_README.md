---
title: YARQA Argo Receipts
emoji: 🌊
colorFrom: gray
colorTo: green
sdk: docker
app_port: 7860
license: apache-2.0
short_description: CPU provenance + replayable receipts on 5 public Argo profiles
pinned: false
---

# YARQA Argo receipts (bounded CPU research prototype)

Five public Argo GDAC profiles (float WMO 1900379), a manifest-gated schema check, an untrained YARQA-ATTN
lexical scorer next to BM25 and an exact lookup, a NumPy cross-check, a gated answer-or-abstain step,
and a receipt bundle that a clean replay must reproduce byte for byte. The holographic front end
(three.js, vendored) only displays what the back end recorded.

Not production, not a trained model, not a held-out benchmark, not ocean-science validation, no GPU claim.
Argo data: International Argo Program, https://doi.org/10.17882/42182 (CC BY 4.0). Code: Apache-2.0.
