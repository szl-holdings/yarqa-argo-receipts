"""Untrained lexical feature construction shared by the attention scorer and its reference.

Position 0 is the query; positions 1..N are documents. K rows are binary bags of tokens,
V is the identity over positions, so the query row of the attention output is the softmax
weight the query assigns to each document. No training, no learned weights.
"""
import numpy as np


def build_qkv(docs: list, query_tokens: list):
    vocab = {t: i for i, t in enumerate(sorted({t for d in docs for t in d["tokens"]}))}
    n = len(docs) + 1
    dim = max(n, len(vocab))
    q = np.zeros((1, 1, n, dim), np.float32)
    k = np.zeros_like(q)
    v = np.zeros_like(q)
    for t in set(query_tokens):
        if t in vocab:
            q[0, 0, 0, vocab[t]] = 1.0
    for j, d in enumerate(docs, 1):
        for t in set(d["tokens"]):
            k[0, 0, j, vocab[t]] = 1.0
        v[0, 0, j, j] = 1.0
    return q, k, v
