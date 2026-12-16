"""Hybrid retrieval: vector top-n + BM25 top-n, merged with reciprocal-rank fusion (RRF)."""
from __future__ import annotations

from dataclasses import dataclass

from rag.store import Store, tokenize

RRF_K = 60
# Dua questions (router mode "dua"): Hisnul Muslim is organised by occasion, so its chapter titles are the
# best signal. Tuned on everyday questions (travel, rain, anxiety, sneezing, the sick, morning adhkar).
DUA_WORDS = {"dua", "duaa", "invocation", "supplication", "adhkar", "dhikr", "azkar"}
WORD_WEIGHT = 0.5      # title words vs title meaning in the chapter score
TITLE_WEIGHT = 2       # the chapter ranking counts as two lists in RRF
CHAPTER_MIN = 0.8      # a chapter this good, and clearly ahead of the next, is always included...
CHAPTER_MARGIN = 0.05
FORCED = 2             # ...as its first two passages


@dataclass
class Hit:
    id: str
    text: str
    meta: dict
    similarity: float     # cosine similarity between question and chunk
    bm25: float           # BM25 score (0 if keyword search did not find it)
    score: float          # fused RRF score, used for ordering


def rrf(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
    return scores


def retrieve(store: Store, question: str, k: int = 6, pool: int = 30, where: dict | None = None) -> list[Hit]:
    """`where` filters by chunk metadata, e.g. {"book_id": "the-straight-path"} (F16 compare)."""
    n = store.count()
    if n == 0:
        return []
    qv = store.embedder.embed_query(question)
    res = store.col.query(query_embeddings=[qv], n_results=min(pool, n), where=where,
                          include=["documents", "metadatas", "distances"])
    vec_ids = res["ids"][0]
    sims = {i: 1.0 - d for i, d in zip(vec_ids, res["distances"][0])}
    docs = {i: (doc, m) for i, doc, m in zip(vec_ids, res["documents"][0], res["metadatas"][0])}

    idx = store.bm25()
    bm_scores: dict[str, float] = {}
    q = tokenize(question)
    if idx["bm25"] is not None and q:
        raw = idx["bm25"].get_scores(q)
        rows = range(len(raw))
        if where:      # rank inside the filter, not the whole corpus
            allowed = set(store.col.get(where=where, include=[])["ids"])
            rows = [i for i in rows if idx["ids"][i] in allowed]
        top = sorted(rows, key=lambda i: raw[i], reverse=True)[:pool]
        bm_scores = {idx["ids"][i]: float(raw[i]) for i in top if raw[i] > 0}

    rankings = [vec_ids, sorted(bm_scores, key=bm_scores.get, reverse=True)]
    forced: list[str] = []
    if _wants_duas(where) and idx.get("duas"):
        scores = dua_chapter_scores(idx, question, qv)
        order = sorted(scores, key=scores.get, reverse=True)
        rankings += [[i for t in order for i in idx["duas"][t]["ids"]][:pool]] * TITLE_WEIGHT
        if order and scores[order[0]] >= CHAPTER_MIN and (
                len(order) == 1 or scores[order[0]] - scores[order[1]] >= CHAPTER_MARGIN):
            forced = idx["duas"][order[0]]["ids"][:FORCED]

    fused = rrf(rankings)
    best = sorted(fused, key=fused.get, reverse=True)
    best = (forced + [i for i in best if i not in forced])[:k]
    missing = [i for i in best if i not in docs]
    if missing:   # BM25-only hits: fetch text and compute a real similarity for the refusal gate
        got = store.col.get(ids=missing, include=["documents", "metadatas", "embeddings"])
        for i, d, m, e in zip(got["ids"], got["documents"], got["metadatas"], got["embeddings"]):
            docs[i] = (d, m)
            sims[i] = _cos(qv, e)
    return [Hit(id=i, text=docs[i][0], meta=docs[i][1], similarity=sims.get(i, 0.0),
                bm25=bm_scores.get(i, 0.0), score=fused.get(i, 1.0)) for i in best]


def _wants_duas(where: dict | None) -> bool:
    kind = (where or {}).get("kind")
    return kind == "dua" or (isinstance(kind, dict) and "dua" in kind.get("$in", []))


def dua_chapter_scores(idx: dict, question: str, qv: list[float]) -> dict[str, float]:
    """How well each dua chapter's title (its occasion) fits the question: meaning (cosine) plus the
    share of the question's rarer words that the title contains. "Dua before travelling" -> travel,
    not the short "before sleeping" duas that out-score it on the word "before"."""
    words = set(tokenize(question)) - DUA_WORDS
    idf = idx["bm25"].idf if idx.get("bm25") is not None else {}
    mass = sum(idf.get(w, 0.0) for w in words) or 1.0
    return {t: _cos(qv, c["vec"]) + WORD_WEIGHT * sum(idf.get(w, 0.0) for w in words & set(c["words"])) / mass
            for t, c in idx["duas"].items()}


def _cos(a, b) -> float:
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    return sum(x * y for x, y in zip(a, b)) / (na * nb or 1.0)
