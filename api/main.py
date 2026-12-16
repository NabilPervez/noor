"""Noor HTTP API + the PWA (web/dist). Bind it to 127.0.0.1: it serves passage text.

  uvicorn api.main:app --host 127.0.0.1 --port 8000
  tailscale serve --bg 8000          # private HTTPS for your own devices (see docs/GUIDE.md)

Optional access code: set NOOR_ACCESS_CODE in .env and every /api call (except /api/health)
must send it in the X-Noor-Code header. The PWA asks for it once and remembers it.
"""
from __future__ import annotations

import os
import threading
import uuid
from datetime import date
from functools import lru_cache

import httpx
import hmac
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ingest.sources import citation
from noor.config import MADHHABS, Settings, default_madhhab
from rag.answer import Answer, ask
from rag.features import citation_json, daily, export_notes, list_notes, record_feedback, save_note
from rag.providers import CLAUDE_ALIASES, get_provider

app = FastAPI(title="Noor", version="2.0.0")
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"


@app.middleware("http")
async def access_code(request: Request, call_next):
    code = os.environ.get("NOOR_ACCESS_CODE", "")
    path = request.url.path
    if code and path.startswith("/api/") and path != "/api/health":
        sent = request.headers.get("x-noor-code", "")
        if not hmac.compare_digest(sent.encode(), code.encode()):
            return JSONResponse({"detail": "access code required"}, status_code=401)
    return await call_next(request)
CONVERSATIONS: dict[str, list[tuple[str, str]]] = {}   # in memory; resets when the server restarts


@lru_cache
def settings() -> Settings:
    return Settings()


@lru_cache
def store():
    from noor.cli import _store
    return _store(settings())


@lru_cache(maxsize=8)
def provider(spec: str):
    return get_provider(spec, settings().ollama_host)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    model: str | None = None
    conversation_id: str | None = None
    madhhab: str | None = None          # F7: hanafi | maliki | shafii | hanbali | "" (none leads)


def cite_json(n: int, h) -> dict:
    m = h.meta
    return {**citation_json(n, h, settings().book_reader_url), "book_id": m.get("book_id"),
            "book_title": m.get("book_title"), "chapter_id": m.get("chapter_id"),
            "chapter_title": m.get("chapter_title"), "page_start": m.get("page_start") or None,
            "refs": m.get("refs") or None}


def answer_json(a: Answer, conversation_id: str) -> dict:
    g = a.generation
    return {"answer": a.text, "refused": a.refused, "reason": a.reason, "cached": a.cached,
            "citations": [cite_json(n, h) for n, h in a.citations],
            "model": g.model if g else None, "tokens_in": g.tokens_in if g else 0,
            "tokens_out": g.tokens_out if g else 0, "cost_usd": g.cost_usd if g else 0.0,
            "latency_ms": g.latency_ms if g else 0, "conversation_id": conversation_id,
            "query_id": a.query_id,
            "mode": a.route.mode if a.route else None, "handoff": bool(a.route and a.route.handoff),
            "lang": a.route.lang if a.route else "en"}


@app.post("/api/ask")
def api_ask(body: AskIn) -> dict:
    s = settings()
    try:
        p = provider(body.model or s.model)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, str(e))
    cid = body.conversation_id or uuid.uuid4().hex
    history = CONVERSATIONS.setdefault(cid, [])
    a = ask(body.question, store(), p, s.db_path, k=s.top_k, min_similarity=s.min_similarity,
            history=list(history), tag="web", madhhab=body.madhhab)
    history.append((body.question, a.text))
    return answer_json(a, cid)


@app.get("/api/chunk/{chunk_id:path}")
def api_chunk(chunk_id: str) -> dict:
    got = store().col.get(ids=[chunk_id], include=["documents", "metadatas"])
    if not got["ids"]:
        raise HTTPException(404, "chunk not found")
    m = got["metadatas"][0]
    return {"id": chunk_id, "text": got["documents"][0], "label": citation(m), "meta": m}


@app.get("/api/models")
def api_models() -> dict:
    s = settings()
    models = []
    try:
        tags = httpx.get(f"{s.ollama_host}/api/tags", timeout=3).json().get("models", [])
        models += [{"id": f"ollama:{t['name']}", "label": f"{t['name']} (local, free)", "available": True}
                   for t in tags if "embed" not in t["name"]]
    except httpx.HTTPError:
        pass
    has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    models += [{"id": alias, "label": f"{alias.replace('-', ' ').title()} (API)", "available": has_key}
               for alias in CLAUDE_ALIASES]
    return {"default": s.model, "models": models, "madhhabs": list(MADHHABS),
            "default_madhhab": default_madhhab(), "access_code": bool(os.environ.get("NOOR_ACCESS_CODE"))}


class FeedbackIn(BaseModel):
    query_id: int | None = None
    question: str = Field(min_length=1, max_length=2000)
    vote: int = Field(ge=-1, le=1)
    cited_ids: list[str] = []
    comment: str = Field("", max_length=500)


@app.post("/api/feedback")
def api_feedback(body: FeedbackIn) -> dict:
    """F14: thumbs up/down. Thumbs-down rows become golden-set candidates (evals/promote.py)."""
    if body.vote == 0:
        raise HTTPException(422, "vote must be 1 or -1")
    fid = record_feedback(settings().db_path, query_id=body.query_id, question=body.question,
                          vote=body.vote, cited_ids=body.cited_ids, comment=body.comment)
    return {"ok": True, "id": fid}


class NoteIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str
    citations: list[dict] = []


@app.post("/api/notes")
def api_save_note(body: NoteIn) -> dict:
    """F15: save an answer to the local notebook."""
    return {"ok": True, "id": save_note(settings().db_path, body.question, body.answer, body.citations)}


@app.get("/api/notes/export", response_class=PlainTextResponse)
def api_export_notes() -> str:
    return export_notes(settings().db_path)


@app.get("/api/notes")
def api_list_notes() -> dict:
    """Saved answers for the phone's Saved tab, newest first."""
    return {"notes": list_notes(settings().db_path)}


@app.get("/api/daily")
def api_daily() -> dict:
    """F18 for the phone: today's passage and reflection prompt."""
    try:
        h, prompt = daily(store())
    except ValueError as e:
        raise HTTPException(404, str(e))
    return {"date": date.today().isoformat(), "prompt": prompt, "citation": cite_json(1, h), "text": h.text}


@app.on_event("startup")
def warm_up() -> None:
    """Load the index, the embedder and the default model in the background, so the first question
    from the phone doesn't wait a minute for models to load from the hard drive."""
    def run():
        try:
            from rag.retrieve import retrieve
            retrieve(store(), "patience", k=1)
            p = provider(settings().model)
            if hasattr(p, "warm"):
                p.warm()
        except Exception:                      # best effort; a real question reports real errors
            pass
    threading.Thread(target=run, daemon=True).start()


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "chunks": store().count(), "access_code": bool(os.environ.get("NOOR_ACCESS_CODE"))}


ROOT = Path(__file__).resolve().parent.parent


def _run(*cmd: str, timeout: int = 300) -> str:
    import subprocess
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout,
                       shell=os.name == "nt" and cmd[0] == "npm")
    if r.returncode:
        raise HTTPException(500, f"{' '.join(cmd[:3])} failed: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout.strip()


@app.post("/api/update")
def update() -> dict:
    """Settings > Get latest update: git pull, rebuild the PWA if web/ changed, say if a restart is needed."""
    before = _run("git", "rev-parse", "HEAD")
    _run("git", "pull", "--ff-only", timeout=120)
    after = _run("git", "rev-parse", "HEAD")
    if before == after:
        return {"updated": False, "commits": [], "rebuilt": False, "restart_needed": False}
    files = _run("git", "diff", "--name-only", before, after).splitlines()
    commits = _run("git", "log", "--format=%s", f"{before}..{after}").splitlines()
    rebuilt = any(f.startswith("web/") for f in files)
    if rebuilt:
        if any(f in ("web/package.json", "web/package-lock.json") for f in files):
            _run("npm", "--prefix", "web", "install")
        _run("npm", "--prefix", "web", "run", "build")
    restart = any(f.endswith(".py") or f == "pyproject.toml" for f in files)
    return {"updated": True, "commits": commits[:20], "rebuilt": rebuilt, "restart_needed": restart}


# The PWA (npm --prefix web run build). Mounted last so every /api route above wins.
if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
