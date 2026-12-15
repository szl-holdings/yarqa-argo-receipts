"""BM25 (Okapi) baseline in plain Python. idf = ln(1 + (N - df + 0.5)/(df + 0.5)); k1=1.2, b=0.75."""
import math
from collections import Counter


def bm25_scores(docs: list, query_tokens: list, k1: float = 1.2, b: float = 0.75) -> list:
    n = len(docs)
    avg = sum(len(d["tokens"]) for d in docs) / n
    df = Counter(t for d in docs for t in set(d["tokens"]))
    out = []
    for d in docs:
        counts = Counter(d["tokens"])
        s = 0.0
        for t in query_tokens:
            f = counts[t]
            if f:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(d["tokens"]) / avg))
        out.append(s)
    return out


def bm25_rank(docs: list, query_tokens: list) -> list:
    s = bm25_scores(docs, query_tokens)
    order = sorted(range(len(docs)), key=lambda j: (-s[j], docs[j]["id"]))
    return [(docs[j]["id"], round(s[j], 6)) for j in order if s[j] > 0]
