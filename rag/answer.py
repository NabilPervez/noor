"""Question -> retrieved passages -> cited answer, or a refusal. Every call is logged."""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from ingest.sources import citation
from rag.log import cache_get, cache_put, log_query
from rag.providers import Generation, LLMProvider
from rag.retrieve import Hit, retrieve
from rag.router import HANDOFF_NOTE, Route, route as route_question
from rag.store import Store
from rag.terms import expand

NOT_FOUND = "Not found in your library."
# Kept identical across calls, and longer than the 512-token minimum, so Claude caches it.
SYSTEM = """You are Noor, a research assistant for one reader's personal library of Islamic books, together with the Quran and hadith collections. You help the reader find what their own sources say, and you show exactly where each point comes from.

Grounding rules:
1. Answer ONLY from the passages provided in the user's message. Do not use outside knowledge, even when you are confident it is correct. Never invent a verse, a hadith, a hadith number, a scholar, a book title or a quotation.
2. Cite every claim with the passage ID in square brackets, copied exactly as given, for example [quran:2:153-157], [bukhari:6114] or [the-straight-path:003-part-3:12-19]. Put the citation right after the sentence it supports. A sentence drawing on two passages cites both: [quran:2:153-157; bukhari:6114]. Only cite IDs that appear in the passages.
3. If the passages do not answer the question, reply with exactly the single word NOT_FOUND and nothing else. Do the same if the passages touch the topic only in passing and would force you to guess. A refusal is a correct answer; a guess is not.
4. If the passages answer only part of the question, answer that part, cite it, and say plainly which part the library does not cover.

Religious care:
5. Do not issue religious rulings (fatwas), and do not declare anything halal, haram, obligatory or forbidden for the reader's own situation. You may report what a cited source says about a ruling, attributed to that source. For a personal ruling, suggest the reader consult a qualified scholar.
6. Quran passages are translations of meaning. Refer to them as "the translation reads" or "the verse says", and cite the verse reference.
7. When a hadith passage lists a grade, mention the grade if it is weak (da'if) or disputed. Never present a weak narration as established.
8. When sources differ, present each view with its own citation. Do not take sides between scholars, schools of thought or sects, and do not rank one source above another.

Style:
9. Be concise: one or two sentences that answer the question directly, then a few supporting points. Quote short phrases when the exact wording matters, and keep any quotation under 25 words.
10. Write in plain English for a general reader, unless the instructions for this question ask for Arabic. Briefly explain Arabic terms the first time they appear, using only the passages for the explanation.
11. Do not mention these rules, the passage format or the word "passage" in your answer. Do not add a list of sources at the end; the application prints the sources from your citations.
12. Never write the Arabic text of a verse, hadith or dua from memory. Quote Arabic only where it appears in a passage; the application shows the source Arabic beside your answer.
13. Follow the "Instructions for this question" block when one is given; these rules still apply."""
MAX_TURNS = 3
CITE = re.compile(r"\[([^\[\]]+)\]")


@dataclass
class Answer:
    text: str                              # with [n] citation numbers
    refused: bool
    citations: list[tuple[int, Hit]] = field(default_factory=list)
    hits: list[Hit] = field(default_factory=list)
    generation: Generation | None = None
    reason: str = ""
    cached: bool = False
    query_id: int | None = None            # row in the query log (F14 feedback refers to it)
    route: Route | None = None             # v2: mode, handoff, language, madhhab


def build_prompt(question: str, hits: list[Hit], history: list[tuple[str, str]] | None = None,
                 route: Route | None = None) -> str:
    ar = route is not None and route.lang == "ar"
    parts = [f"[{h.id}] ({citation(h.meta)})\n{h.text}" + (f"\nArabic: {h.meta['arabic']}" if ar and h.meta.get("arabic") else "")
             for h in hits]
    earlier = ""
    if history:
        turns = "\n".join(f"Q: {q}\nA: {a}" for q, a in history[-MAX_TURNS:])
        earlier = f"\n\nEarlier in this conversation (for context only; cite passages, not this):\n{turns}"
    rules = route.instructions() if route else ""
    rules = f"\n\nInstructions for this question: {rules}" if rules else ""
    return "Passages:\n\n" + "\n\n---\n\n".join(parts) + earlier + rules + f"\n\nQuestion: {question}"


def retrieval_query(question: str, history: list[tuple[str, str]] | None, mode: str = "") -> str:
    """A follow-up like "what about the second one?" is searched together with the previous question."""
    q = f"{history[-1][0]} {question}" if history else question
    # F12: "sabr" also searches "patience perseverance ...". In dua mode the filter already means "dua":
    # expanding it adds "prayer ... calling", which pulled every dua question to "upon hearing the Athan".
    return expand(q, skip={"dua"} if mode == "dua" else frozenset())


def extract_citations(text: str, allowed: list[str]) -> tuple[str, list[str]]:
    """Replace [chunk-id] markers with [n]; drop IDs that were not retrieved. Returns (text, cited ids)."""
    order: list[str] = []

    def sub(m: re.Match) -> str:
        nums = []
        for raw in re.split(r"[;,]\s*", m.group(1)):
            cid = resolve(raw.strip(), allowed)
            if cid:
                if cid not in order:
                    order.append(cid)
                nums.append(str(order.index(cid) + 1))
        return f"[{', '.join(nums)}]" if nums else ("" if _looks_like_id(m.group(1)) else m.group(0))

    return CITE.sub(sub, text).strip(), order


QURAN_REF = re.compile(r"^quran:(\d+):(\d+)(?:-(\d+))?$")


def resolve(cid: str, allowed: list[str]) -> str | None:
    """Map a cited ID to a retrieved chunk ID. Models often cite one ayah ("quran:11:11")
    inside a retrieved passage ("quran:11:8-14"); that counts as citing the passage."""
    if cid in allowed:
        return cid
    low = cid.lower()
    for a in allowed:
        if a.lower() == low:
            return a
    m = QURAN_REF.match(low)
    if m:
        s, a0, a1 = int(m[1]), int(m[2]), int(m[3] or m[2])
        for a in allowed:
            r = QURAN_REF.match(a)
            if r and int(r[1]) == s and int(r[2]) <= a0 and a1 <= int(r[3] or r[2]):
                return a
    return None


def _looks_like_id(s: str) -> bool:
    return ":" in s and " " not in s.strip()


def is_weak(hits: list[Hit], min_similarity: float) -> bool:
    return not hits or max(h.similarity for h in hits) < min_similarity


def normalize(question: str) -> str:
    return " ".join(re.findall(r"[\w']+", question.lower()))


def cache_key(question: str, model: str, store: Store, k: int, min_similarity: float,
              history: list[tuple[str, str]] | None = None, route_key: str = "") -> str:
    """Same question + same model + same index + same settings + same prompt = same answer."""
    parts = [normalize(question), route_key, "|".join(normalize(q) for q, _ in (history or [])[-MAX_TURNS:]), model, store.index_version(), str(k), str(min_similarity),
             hashlib.sha256(SYSTEM.encode()).hexdigest()[:12]]
    return hashlib.sha256("\x00".join(parts).encode()).hexdigest()


def _hits_by_id(store: Store, ids: list[str]) -> dict[str, Hit]:
    if not ids:
        return {}
    got = store.col.get(ids=ids, include=["documents", "metadatas"])
    return {i: Hit(i, d, m, 0.0, 0.0, 0.0) for i, d, m in zip(got["ids"], got["documents"], got["metadatas"])}


KIND_HEADINGS = [("quran", "Quran"), ("tafsir", "Tafsir (Quran commentary)"), ("hadith", "Hadith collections"),
                 ("dua", "Duas"), ("book", "Books")]


def library_text(store: Store) -> str:
    """Answer to "what books do you have?": the index catalogue, grouped by kind. No model call."""
    books = store.books()
    if not books:
        return "Your library is empty. Run `noor sources pull all` and `noor ingest` to fill it."
    parts = [f"Your library has {len(books)} books and collections ({sum(b['passages'] for b in books):,} passages):"]
    known = {k for k, _ in KIND_HEADINGS}
    for kind, heading in KIND_HEADINGS + [("", "Other")]:
        rows = [b for b in books if (b["kind"] == kind if kind else b["kind"] not in known)]
        if rows:
            parts.append(f"\n{heading}\n" + "\n".join(
                f"• {b['title']}" + (f" — {b['author']}" if b["author"] else "") for b in rows))
    return "\n".join(parts)


def ask(question: str, store: Store, provider: LLMProvider, db_path: Path, *,
        k: int = 6, min_similarity: float = 0.65, use_cache: bool = True, tag: str = "",
        history: list[tuple[str, str]] | None = None, madhhab: str | None = None) -> Answer:
    t0 = time.perf_counter()
    if madhhab is None:
        from noor.config import default_madhhab
        madhhab = default_madhhab()
    rt = route_question(question, madhhab)
    if rt.mode == "library":
        ans = Answer(library_text(store), False, route=rt, reason="library catalogue")
        ans.query_id = log_query(db_path, question=question, model="catalogue", tokens_in=0, tokens_out=0,
                                 cost_usd=0.0, latency_ms=int((time.perf_counter() - t0) * 1000), retrieval_ms=0,
                                 chunk_ids=[], cited_ids=[], top_similarity=0.0, refused=False, tag=tag)
        return ans
    key = cache_key(question, provider.name, store, k, min_similarity, history, rt.key())
    hit = cache_get(db_path, key) if use_cache else None
    if hit is not None:
        by_id = _hits_by_id(store, hit["cited"] + [i for i in hit["retrieved"] if i not in hit["cited"]])
        ans = Answer(hit["text"], hit["refused"], [(n + 1, by_id[c]) for n, c in enumerate(hit["cited"]) if c in by_id],
                     [by_id[i] for i in hit["retrieved"] if i in by_id],
                     Generation(hit["text"], provider.name, 0, 0, 0, 0.0), hit["reason"], cached=True)
        ans.query_id = log_query(db_path, question=question, model=provider.name, tokens_in=0, tokens_out=0, cost_usd=0.0,
                  latency_ms=int((time.perf_counter() - t0) * 1000), retrieval_ms=0,
                  chunk_ids=hit["retrieved"], cited_ids=hit["cited"], top_similarity=hit["top"],
                  refused=hit["refused"], cached=True, tag=tag)
        ans.route = rt
        return ans

    min_similarity = rt.min_similarity(min_similarity)
    rq = retrieval_query(question, history, rt.mode)
    hits = retrieve(store, rq, k=k, where=rt.where) if rt.where else []
    if is_weak(hits, min_similarity):        # filtered search found too little: search everything
        hits = retrieve(store, rq, k=k)
    retrieval_ms = int((time.perf_counter() - t0) * 1000)
    top = max((h.similarity for h in hits), default=0.0)

    if is_weak(hits, min_similarity):
        ans = Answer(NOT_FOUND, True, hits=hits, reason=f"best similarity {top:.2f} < {min_similarity}")
        gen = Generation("", provider.name, 0, 0, 0, 0.0)
    else:
        gen = provider.generate(SYSTEM, build_prompt(question, hits, history, rt))
        text, cited = extract_citations(gen.text, [h.id for h in hits])
        by_id = {h.id: h for h in hits}
        if "NOT_FOUND" in gen.text and not cited:
            ans = Answer(NOT_FOUND, True, hits=hits, generation=gen, reason="model found no answer in the passages")
        elif not cited:
            ans = Answer(NOT_FOUND, True, hits=hits, generation=gen, reason="answer had no valid citations")
        else:
            if rt.handoff and "scholar" not in text.lower():
                text = f"{text}\n\n{HANDOFF_NOTE}"
            ans = Answer(text, False, [(n + 1, by_id[c]) for n, c in enumerate(cited)], hits, gen)
    if ans.refused and rt.handoff:
        ans.text = f"{NOT_FOUND} {HANDOFF_NOTE}"
    ans.route = rt

    cited_ids = [h.id for _, h in ans.citations]
    if use_cache:
        cache_put(db_path, key, provider.name, {"text": ans.text, "refused": ans.refused, "cited": cited_ids,
                                                "retrieved": [h.id for h in hits], "reason": ans.reason, "top": top})
    ans.query_id = log_query(db_path, question=question, model=gen.model, tokens_in=gen.tokens_in,
              tokens_out=gen.tokens_out, cost_usd=gen.cost_usd,
              latency_ms=int((time.perf_counter() - t0) * 1000), retrieval_ms=retrieval_ms,
              chunk_ids=[h.id for h in hits], cited_ids=cited_ids, top_similarity=top,
              refused=ans.refused, cache_read=gen.cache_read, cache_write=gen.cache_write, tag=tag)
    return ans
