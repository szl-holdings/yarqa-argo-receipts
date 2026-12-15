"""Independent NumPy reference for compartment attention.

Deliberately shares no code with the vendored kernel: its own contiguous partition rule,
float64 arithmetic and a numerically stable softmax. Used only to cross-check the kernel output.
"""
import math

import numpy as np


def partition(n: int, canals: int) -> list:
    base, rem = divmod(n, canals)
    bounds, start = [0], 0
    for c in range(canals):
        start += base + (1 if c < rem else 0)
        bounds.append(start)
    return bounds


def compartment_attention(q, k, v, canals: int):
    n, dim = q.shape[2], q.shape[-1]
    b = partition(n, canals)
    chunks = []
    for s, e in zip(b, b[1:]):
        a = q[:, :, s:e, :].astype(np.float64)
        kk = k[:, :, s:e, :].astype(np.float64)
        vv = v[:, :, s:e, :].astype(np.float64)
        scores = a @ np.swapaxes(kk, -1, -2) / math.sqrt(dim)
        scores -= scores.max(axis=-1, keepdims=True)
        w = np.exp(scores)
        w /= w.sum(axis=-1, keepdims=True)
        chunks.append(w @ vv)
    return np.concatenate(chunks, axis=2), b
