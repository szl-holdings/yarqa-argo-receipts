"""YARQA-ATTN-style retrieval scorer using the vendored SZL YARQA-ATTN v0 CPU kernel.

Kernel source: github.com/szl-holdings/YARQA-ATTN (torch-ext/yarqa_attn), vendored unmodified at
commit 370f399d40733eb89bffd41299c7ccd19f549936 (Apache-2.0). This demo uses the kernel as an
untrained compartment-attention scorer over lexical features; it is not a trained retrieval model.
"""
import sys

import numpy as np
import torch

from .common import ROOT
from .features import build_qkv

sys.path.insert(0, str(ROOT / "vendor"))
import yarqa_attn  # noqa: E402

torch.set_num_threads(1)
torch.use_deterministic_algorithms(True)


def kernel_selfcheck() -> dict:
    return yarqa_attn.selfcheck()


def attention_weights(docs: list, query_tokens: list, n_canals: int):
    q, k, v = build_qkv(docs, query_tokens)
    chain = yarqa_attn.ReceiptChain()
    out = yarqa_attn.yarqa_attn(torch.from_numpy(q), torch.from_numpy(k), torch.from_numpy(v), n_canals, chain=chain)
    ok, depth, brk = chain.verify()
    if not (ok and depth == 2 and brk == -1):
        raise RuntimeError("YARQA-ATTN receipt chain failed verification")
    out = out.numpy()
    return out, {"chain_head": chain.head(), "chain_rows": chain._rows}


def attention_rank(docs: list, query_tokens: list, n_canals: int):
    out, chain = attention_weights(docs, query_tokens, n_canals)
    w = out[0, 0, 0, 1:len(docs) + 1]
    # The query sits at position 0, so only documents in the first canal can receive weight.
    # Weights are rounded to 6 decimals before sorting so float32 noise between documents with
    # identical features cannot reorder ties; ties are then broken by document id.
    order = sorted(range(len(docs)), key=lambda j: (-round(float(w[j]), 6), docs[j]["id"]))
    ranking = [(docs[j]["id"], round(float(w[j]), 6)) for j in order if w[j] > 0]
    return ranking, out, chain
