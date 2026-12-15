# Noor — instructions for Claude Code

Noor is a local-first Islamic RAG assistant. It answers questions from a personal library of
Islamic books plus the Quran and hadith, and cites a source chunk for every claim.
The PRD and the sprint plan live in `SPRINTS.md`.

## The one rule

**Never commit book text.** That means no `data/`, no `.env`, no `library/`, no chunk text, no
embeddings, no query logs and no Quran or hadith API downloads. The library is copyrighted and
stays on this machine. Demo and test text lives in `samples/` and must be self-written.
Before every push, run `python scripts/leak_check.py`. If it fails, do not push.

## Stack

Python 3.11+ (3.12 on this PC), Typer CLI, FastAPI, ChromaDB, Ollama (`nomic-embed-text`),
Anthropic SDK, rank-bm25, SQLite, pytest. Front end (Sprint 4): React + Vite + Tailwind.

## Commands

```
python -m venv .venv && .venv/Scripts/activate      # Windows; source .venv/bin/activate elsewhere
pip install -e ".[dev]"
python scripts/install_hooks.py                      # installs the pre-commit leak hook
noor --help
noor sources pull quran,bukhari                      # Quran/hadith into data/sources/
noor ingest [library path]                           # default NOOR_LIBRARY; only changed chapters
noor ask "question"                                  # add --passages to see what was retrieved
noor log                                             # recent queries: model, tokens, cost, latency
noor compare|study|daily|glossary|export|books       # Sprint 6 features (see README)
pytest
python scripts/leak_check.py                         # before every push
sh scripts/safe_push.sh sprint-N "msg"               # gate + push + tag (never pipe the gate)
uvicorn api.main:app --host 127.0.0.1 --port 8000    # API (local only: it serves passage text)
npm --prefix web install && npm --prefix web run dev # UI at http://127.0.0.1:5317
python -m evals.run --model <m> && python -m evals.report
python -m evals.run --set everyday --model <m> && python -m evals.report --set everyday   # v2
start-noor.bat [-Setup|-Update|-AddToStartup]         # Windows launcher (start-noor.ps1); docs/GUIDE.md
.\scripts\release.ps1                                 # full leak gate, then merge a sprint branch to main
```

## Layout

- `noor/cli.py`: CLI entry point
- `ingest/`: reads the Book Converter / Book Reader library and the Quran/hadith APIs
- `rag/`: chunk, embed, store, retrieve, providers, answer, log; `features.py` (F11–F20), `terms.py` (Arabic terms)
- `api/main.py`: FastAPI for the UI (`/api/ask`, `/api/chunk/{id}`, `/api/models`)
- `web/`: React + Vite + Tailwind chat with citation drawer
- `evals/`, `reports/`, `governance/`: Sprints 2–4
- `samples/library/`: self-written fake book used by tests and the demo
- `data/`: git-ignored. Chroma, the SQLite log and API caches go here

## Library format

`<lib>/<book-id>/book.json` (title, author, toc) and `<lib>/<book-id>/<NNN-chapter>.json` =
`{id, title, blocks: [{t, text, page?, n?}]}`. `t` is one of `p h2 h3 quote li bullet`.
The real library is at `D:\Code\book-reader\public\library`. Set it with `NOOR_LIBRARY` in `.env`.

## v2 (Dec 2026)

v2 expands Noor toward a Qaf-style daily companion; plan and status at the end of `SPRINTS.md`.
Chunk metadata schema v2 (`ingest/reader.py: SCHEMA`) adds `arabic, source, edition, lang, madhhab`.
Bump `SCHEMA` whenever chunk metadata changes. Sunni sources only; no default madhhab.
Never invent a hadith grade: only the dataset's grades, or the collection grade for Bukhari and Muslim.
New source kinds: `tafsir` and `dua` (`ingest/v2sources.py`). `rag/router.py` picks the mode, filter and
per-question instructions; keep `SYSTEM` in `rag/answer.py` constant (prompt caching) and put
per-question rules in the router. The API also serves the PWA (`web/dist`) and checks
`NOOR_ACCESS_CODE`. Reach it from the phone with `tailscale serve --bg 8000`; never bind to 0.0.0.0.

## Guardrails

Every answer cites chunk IDs, and those IDs must have been retrieved. Noor refuses with
"Not found in your library" when retrieval is weak. It never issues rulings (fatwas).
