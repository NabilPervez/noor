# Noor: Project Guide

**A product and engineering account of how Noor was built, what went wrong along the way, where it
stands now, and how to use and extend it.**

*Written 2026-10-20 · Repository: [github.com/NabilPervez/noor](https://github.com/NabilPervez/noor) ·
Status: Sprints 0–6 shipped (tags `sprint-0` … `sprint-6`), CI green*

---

## Contents

1. [Executive summary](#1-executive-summary)
2. [The problem and the goals](#2-the-problem-and-the-goals)
3. [The non-negotiable constraint: copyright](#3-the-non-negotiable-constraint-copyright)
4. [How Noor works (plain-language architecture)](#4-how-noor-works)
5. [The build, sprint by sprint](#5-the-build-sprint-by-sprint)
6. [Problems along the way, and how each was handled](#6-problems-along-the-way)
7. [Final result: what exists, and the real numbers](#7-final-result)
8. [How to use Noor](#8-how-to-use-noor)
9. [How to add books (and keep it healthy over time)](#9-how-to-add-books)
10. [Known limitations and open decisions](#10-known-limitations-and-open-decisions)
11. [Recommended next steps](#11-recommended-next-steps)
12. [Appendix: glossary, file map, command reference](#12-appendix)

---

## 1. Executive summary

Noor is a private question-answering assistant over Nabil's own Islamic library: 10 books, the Quran
(The Clear Quran translation) and Sahih al-Bukhari, which is 9,930 searchable passages in total. You ask a
question in plain English. Noor finds the most relevant passages and writes a short answer, and **every
claim carries a numbered citation** to the exact book, chapter and page (or surah:ayah, or hadith number).
If the library doesn't contain the answer, Noor says *"Not found in your library"* instead of guessing.

It runs entirely on Nabil's PC by default. The AI model is local and free (Ollama), and Claude can be
switched in with one setting once an API key exists. Every question is logged with its cost, token counts,
latency and the sources used.

It replaces an earlier no-code (n8n) version that worked but was a black box: no code to show, no cost
tracking, no evaluation, no governance. This version doubles as a portfolio project with three
interview-ready artifacts: an **inference cost model**, an **LLM evaluation harness with go/no-go
thresholds**, and a **NIST AI RMF governance pack**.

**Where it stands:**

| Area | Status |
| --- | --- |
| Core Q&A with citations and refusals | ✅ Working (CLI and web UI) |
| Quran + hadith from open APIs | ✅ Working |
| Cost tracking + caching | ✅ Measured locally; Claude figures projected (no API key yet) |
| Evaluation harness | ✅ Built. Local model scored **NO-GO** on one metric (groundedness) |
| Governance pack | ✅ Model card, NIST mapping, data inventory |
| Web UI | ✅ Chat, source drawer, model picker, follow-up questions |
| 10 "everyday" features (F11–F20) | ✅ 8 complete, 2 partial |
| Copyright protection | ✅ Automated leak gate on every commit and push; zero leaks |

---

## 2. The problem and the goals

**Problem.** The n8n agent answered questions, but nobody (including a hiring manager) could see how. It
had no code on GitHub, no idea what each answer cost, no way to measure whether answers were right, and no
documentation of risks.

**Goals (from the PRD):**

1. Answer only from the ingested texts, citing book, chapter and passage.
2. Swap models easily: Claude (API) or local models (Ollama) behind one interface.
3. Log tokens, cost and latency for every query.
4. Ship an evaluation harness and a governance pack in the repo.
5. A public GitHub repo with a real README, runnable locally in under 10 minutes.

**Non-goals for v1:** issuing religious rulings (fatwas), multi-user accounts or public hosting,
fine-tuning models, and putting any book text in the repo.

**Users.** Nabil as the *reader* ("What do my books say about patience in hardship?") and as the *builder*
(switch models, compare cost and quality), plus an *interviewer* skimming the repo (README, cost report,
eval results and model card visible in 2 minutes).

---

## 3. The non-negotiable constraint: copyright

The corpus is copyrighted. The rule that governed every decision: **no book text, no derived chunk text,
no embeddings, and no query logs quoting passages may ever reach GitHub**, and the repo is public.

The rule is enforced by machinery, not by good intentions:

| Layer | What it does |
| --- | --- |
| `.gitignore` | Excludes `data/` (vector store, query log, caches, downloads), `.env`, any `library/` folder, `*.db`, `chroma/` |
| **Pre-commit hook** | Runs on every `git commit`. It blocks protected paths and "book-shaped" JSON, and it **compares every staged file against every 12-word run of real library text** (1.36 million of them, including the downloaded Quran and hadith). Any match blocks the commit |
| **Pre-push gate** (`scripts/safe_push.sh`) | Before every push it re-checks the ignore rules, checks that the hook is installed and actually blocks, and scans **the entire git history** for any 12-word run from the library. The push happens only if this passes |
| Demo content | Screenshots, the demo GIF and all tests use a short self-written sample book ("The Garden of Patience") and self-written fixtures |
| CI | GitHub Actions runs every check that doesn't need the private library |

**Proof it works:** during Sprint 0 a temporary file containing real book text was deliberately staged.
The hook refused the commit with *"304 12-word runs match the real library"*. The file was deleted and
never committed.

> ⚠️ **Outstanding risk outside Noor:** the separate `NabilPervez/book-reader` repository is public
> and commits its converted library (646 files, the full text of every book). Noor's controls can't fix
> that repo; it needs a decision: make it private, or stop committing `public/library/` and remove it
> from its history.

---

## 4. How Noor works

Think of it as a research assistant with a card catalogue and a strict rule: *show your sources or say
you don't know.*

```
 Your books ──┐
 (JSON per    │     ┌──────────┐    ┌───────────────┐    ┌──────────────┐
  chapter)    ├──▶ │  CHUNK   │──▶ │ EMBED (Ollama │──▶ │ Vector store │
 Quran +      │     │ 400–800  │    │ nomic-embed)  │    │  (Chroma)    │
 hadith APIs ─┘     │  tokens  │    └───────────────┘    └──────┬───────┘
                    └────┬─────┘                                │
                         └──────────▶ Keyword index (BM25) ─────┤
                                                                ▼
 Question ──▶ Hybrid search (meaning + keywords, merged) ──▶ top 6 passages
                                                                │
                      best match too weak (< 0.65)? ── yes ──▶ "Not found in your library"
                                                                │ no
                                                                ▼
                         LLM writes answer citing passage IDs (Ollama or Claude)
                                                                │
                Citations checked: only IDs that were actually retrieved survive
                                                                │
              Answer + numbered sources ──▶ you        Log: model, tokens, $, latency, IDs
```

**The steps in plain language:**

1. **Ingest:** read each chapter file of each book. Books come from the Book Reader app's converted
   library; the Quran and Bukhari come from free open APIs.
2. **Chunk:** cut chapters into passages of about 400–800 tokens (roughly 300–600 words), breaking at
   paragraph boundaries. A passage never ends on a heading. The Quran is grouped into runs of verses, and
   each hadith is its own passage, so citations stay precise.
3. **Embed:** turn each passage into a list of numbers that captures its meaning, so passages about
   similar ideas sit close together, even with different wording. This runs locally and is free.
4. **Hybrid search:** for each question, run two searches and merge them: *meaning* search (finds
   "steadfastness" when you ask about "patience") and *keyword* search (finds exact terms like "Badr" or
   "Al-Wadud").
5. **Refusal gate:** if even the best passage is a weak match, refuse. The threshold was set by
   measurement (section 5, Sprint 1).
6. **Generate:** the model gets the passages and strict rules: answer only from these, cite every
   claim, say NOT_FOUND if they don't answer, never issue rulings.
7. **Validate:** any citation pointing to a passage that wasn't retrieved is removed. If no valid
   citation remains, the answer becomes a refusal. **An invented source can never be shown.**
8. **Log:** every question records model, tokens, cost, latency and the sources used, but never the
   passage text.

**Stack:** Python 3.12, FastAPI, ChromaDB, Ollama (`nomic-embed-text`, `qwen2.5:7b`, `llama3.2:3b`),
Anthropic SDK (Claude Haiku 5.5 / Sonnet 5.5), rank-bm25, SQLite, pytest; React + Vite + Tailwind for the
UI.

---

## 5. The build, sprint by sprint

Before any code, the PRD's one-line sprint goals were expanded into **`SPRINTS.md`**: concrete tasks per
sprint, with a Definition of Done made of *testable* checks (a command that exits 0, a number that's met,
a file that exists). Each sprint ended with the leak gate, a push and a git tag.

### Step 0: Finding the real library (discovery)

The PRD assumed the library lived at `library/<book>/<chapter>.json`. Folder names on the PC had
near-duplicates, so the library was verified **by content, not by name**:

- `D:\Code\book-converter\_out\` turned out to be an **older, different layout**, and was not used.
- **`D:\Code\book-reader\public\library\`** is the real one: 12 books, 633 chapter files, 45,360 text
  blocks, ~1.49 million words.
- The format matched the PRD's intent, with five differences that ingest had to handle: the folder name,
  a wrapper object around the blocks, a separate `book.json` with author and table of contents, 514
  blocks with no page number, and `*italic*` markup in the text.

### Sprint 0: Setup

**Built:** project skeleton, `CLAUDE.md` / `AGENTS.md` (instructions for AI coding agents), `.gitignore`,
the leak gate and pre-commit hook, a CLI skeleton, the self-written sample book, and a public GitHub repo.

**Notable:** git identity was unset globally, so commits use a repo-local identity
(`Nabil Pervez <nabilpervezconsulting@gmail.com>`). Ollama was not installed. With approval it was
installed with **models stored on D:**, not the small C: drive, per the machine's rules.

**Result:** `noor --help` works, tests pass, the leak gate passes, and a fresh clone contains no keys and
no book text. ✅

### Sprint 1: Core RAG

**Built:** the library reader; the Quran + hadith integration (added to this sprint at Nabil's request,
reusing the same open APIs his `quran-reflection`, `hadith-reflection` and `islamic-rag-quran-and-hadith`
projects use); the chunker, embedder, vector store, hybrid search, model providers, the refusal rule, the
citation checker and the SQLite query log; and 26 tests.

**Key decisions:**
- **Duplicates removed.** The library had PDF copies of the Quran and Bukhari; the API versions are the
  same texts with proper verse and hadith numbers, so the PDF copies are skipped (configurable).
- **Refusal threshold calibrated, not guessed.** 10 answerable and 8 off-topic questions were run
  through retrieval. Answerable questions scored 0.683–0.880; off-topic ones scored 0.532–0.614.
  The threshold was set at **0.65**, between the two groups.
- **Re-ingest is incremental.** Each chapter's content is fingerprinted; re-running ingest skips
  unchanged chapters. A full re-run takes 2 seconds instead of 38 minutes.

**Result:** 9,930 passages indexed; cited answers from three different books; *"What is the capital of
Australia?"* refused; works with no API key. ✅ (Only "Claude cost > 0 in the log" waits for a key.)

### Sprint 2: Cost model

**Built:** Claude prompt caching, an answer cache, a 20-question cost benchmark, and an automatic cost
report (`reports/cost.md`) priced from Anthropic's pricing page, read on 2026-10-20.

**Key findings (the kind that make good interview stories):**
- **Prompt caching silently did nothing at first.** Claude only caches prompts of 512 tokens or more, and
  Noor's system prompt was ~300. The prompt was expanded with genuinely useful rules (citation formats,
  hadith grades, how to present differing views) to ~629 tokens, so caching now applies.
- **Prompt caching saves less than people expect in RAG:** about **15%** of Claude input cost while warm,
  because most of each prompt is the retrieved passages, which change every question. At low traffic the
  5-minute cache expires between questions and costs slightly *more* (a 4% write premium). The report
  shows both bounds instead of inventing a hit rate.
- **The answer cache is the big win:** a repeated question came back in **3 ms instead of 9 s, for $0**
  (20 of 20 repeats served).

**Result:** report delivered with measured local numbers and projected Claude numbers. ✅ (Prompt-cache
savings stay projected until Claude runs.)

### Sprint 3: Evaluation

**Built:** a 46-question golden set (37 answerable, each labelled with its correct source; 9 unanswerable,
including 3 Islamic-sounding traps such as a hadith number that doesn't exist); an eval runner measuring
retrieval hit rate, answer rate, refusal accuracy, groundedness (scored by an AI judge), latency and cost;
a rubric with go/no-go thresholds; and an auto-generated report (`reports/eval.md`).

**What the eval found and fixed:**
- First retrieval score: **81.1%**, below the 85% bar.
- The eval exposed a real bug: names with accent marks ("al-Wadūd") were split into nonsense keywords
  ("wad" + "d"), so they never matched. Accent stripping and light word-stemming in keyword search lifted
  retrieval to **86.5%**.
- Two answer labels were legitimately too narrow (for example, Bukhari repeats the "intentions" hadith in
  seven places) and were widened, with the reason documented.

**Result:**

| Metric | Bar | qwen2.5:7b |
| --- | --- | --- |
| Retrieval hit@6 | ≥ 85% | **86.5%** ✅ |
| Refusal on unanswerable | 100% | **100%** ✅ |
| Answer rate | ≥ 80% | **91.9%** ✅ |
| Groundedness (AI judge) | ≥ 90% | **79.4%** ❌ |
| **Verdict** | | **NO-GO** |

The NO-GO is reported honestly instead of being tuned away. Claude hasn't been evaluated yet (no API
key), and the AI judge is lenient and noisy, so a human spot-check of 10 answers is required before any GO.

### Sprint 4: Governance + web UI

**Built:**
- **Governance pack:** a model card (purpose, out-of-scope uses including no fatwas, limits); a NIST AI
  RMF mapping (Govern / Map / Measure / Manage, 8 named risks such as hallucinated hadith,
  misattribution, copyright leak and sectarian bias, each with a control traced to a file); and a data
  inventory (every source, its copyright status, its classification and where it's stored).
- **API** (FastAPI, local only because it serves passage text) and **web UI** (React, dark
  serif-and-gold design): chat, numbered clickable citations, a source drawer showing the full passage,
  a model picker, a "no religious rulings" disclaimer, and follow-up questions that remember the
  conversation.

**Result:** every flow tested in a real browser: answers, citation drawer, switching models (confirmed
in the log), and a follow-up ("What reward is promised for it?") correctly understood in context. ✅

### Sprint 5: Ship

**Built:** a full README (results, architecture diagram, quick start, guide to adding your own books),
screenshots and a demo GIF captured from the sample book only, and GitHub Actions CI.

**The "stranger test":** the repo was cloned fresh and set up following only the README, with a timer.
Clone, install, index and first cited answer took **149 seconds**. Model downloads add ~2.3 GB, so the
README's quick start uses the small 2 GB model to stay inside the 10-minute goal.

**Result:** README, demo and CI green on GitHub. ✅

### Sprint 6: Added features (F11–F20)

| Feature | What it does | Status |
| --- | --- | --- |
| F11 Book Reader links | Open a cited chapter in the Book Reader app | ◐ Link format done; Book Reader needs a small change in its own repo (documented, not applied) |
| F12 Arabic term search | "sabr", "tawakkul" etc. also search their English meanings | ✅ Term questions: 90% → **100%** |
| F13 Confidence badges | Each source marked *strong* or *partial* match | ✅ |
| F14 Thumbs up/down | 👎 answers become candidate eval questions | ✅ |
| F15 Notebook | Save answers; export to Markdown with sources | ✅ (no Notion export) |
| F16 Compare books | How each book treats a topic, side by side | ✅ |
| F17 Study mode | Summary + 5-question quiz from a chapter | ◐ Works; the local model under-cites |
| F18 Daily reflection | A passage + reflection prompt, same for the whole day | ✅ |
| F19 Glossary | 35 Arabic terms, with where your library uses them | ✅ |
| F20 Hadith grades | Weak narrations flagged with a warning | ✅ (Bukhari's source data has no grades) |

---

## 6. Problems along the way

Recorded in full, because how problems were handled matters as much as the features.

| # | Problem | Impact | How it was handled |
| --- | --- | --- | --- |
| 1 | Two candidate library folders with similar names | Risk of building on the wrong data | Verified by content; the older layout was rejected |
| 2 | **The public `book-reader` repo already exposes the full library** | Copyright exposure outside Noor | Flagged to the owner; can't be fixed from Noor |
| 3 | Ollama not installed; C: drive small | Embeddings impossible | Installed with approval; models redirected to D: |
| 4 | No Anthropic API key | Claude can't be measured | Default switched to the free local model; Claude numbers clearly marked as projections; two commands replace them once a key exists |
| 5 | Keyword search scored zero on tiny test collections | A test failure | Switched to a keyword-weighting formula that never goes to zero (Lucene-style) |
| 6 | Windows console crashed on Arabic transliteration ("ḥ") | One answer crashed mid-print | CLI forced to UTF-8 output |
| 7 | Model cited a single verse inside a retrieved passage, and the citation was dropped | Answer text had a gap | Single-verse citations now map to the containing passage (tested) |
| 8 | **Prompt caching would silently never trigger** (prompt below 512 tokens) | Zero caching savings | System prompt expanded with useful rules; a test guards the length |
| 9 | Accent marks broke keyword search ("Al-Wadūd") | Missed passages | Accent stripping + light stemming; retrieval 81.1% → 86.5% |
| 10 | Stemmer treated "love" and "loving" differently | Missed matches | Rule fixed, with a unit test |
| 11 | AI judge returned non-JSON | Unscorable answers | Forced JSON mode on the judge |
| 12 | **Leak gate crashed, and a push went through anyway** (Sprint 3) | A push was made without a confirmed pass | Checked immediately: the published content was clean (GitHub matched local, the gate then passed). Root cause: output was piped, hiding the failure. Fixed the crash, and all pushes now go through `safe_push.sh`, which can't push unless the gate passes |
| 13 | Another app already used the UI's port | UI showed the wrong app | Moved Noor's UI to its own port, 5317 |
| 14 | Retrieval tuned on the same set it's scored on | 86.5% is optimistic | Disclosed in the report; a held-out question set is a next step |
| 15 | Local model groundedness below the bar | NO-GO verdict | Reported as-is; needs Claude evaluation + human spot-check |

---

## 7. Final result

**Codebase:** 79 tracked files, ~3,000 lines of Python, 54 automated tests, 8 commits, tags
`sprint-0` → `sprint-6`, CI passing.

**Corpus indexed (locally):** 10 books + the Quran (746 passages) + Sahih al-Bukhari (7,676 passages)
= **9,930 passages**.

**Quality** (46-question golden set, local model): retrieval 86.5%, refusals 100%, answer rate 91.9%,
groundedness 79.4% → **NO-GO** for the local model as the daily driver until Claude is evaluated and a
human spot-check is done.

**Speed:** about 9 s typical (p50) and 14 s worst-case (p95) per answer on the local model (RTX 2070);
3 ms for repeated questions.

**Cost:**

| Model | Per question | 10,000 questions / month |
| --- | --- | --- |
| Local (qwen2.5:7b) | $0 | $0 |
| Claude Haiku 5.5 (projected) | ~$0.0003 | ~$3.28 |
| Claude Sonnet 5.5 (projected) | ~$0.0066 | ~$65.56 |

Claude API billing is **separate from a Claude subscription**. At Haiku prices, $5 of credit covers
thousands of questions.

**Key documents in the repo:**

| File | What it is |
| --- | --- |
| `README.md` | Public overview, results, quick start |
| `SPRINTS.md` | Every sprint's tasks and Definition of Done, with status |
| `reports/cost.md` | Cost model |
| `reports/eval.md` | Evaluation results and go/no-go |
| `reports/terms.md` | Arabic-term search results |
| `governance/model-card.md` | What Noor is and isn't for |
| `governance/nist-ai-rmf.md` | Risks and controls |
| `governance/data-inventory.md` | Every data source and its copyright status |

---

## 8. How to use Noor

### Everyday use (on the PC)

Open a terminal in `D:\Code\noor`, then activate the environment once per terminal:

```bash
.venv/Scripts/activate
```

**Ask a question:**

```bash
noor ask "What does the Quran say about patience?"
```

You get a short answer with numbered citations, a source list, and the model, tokens, cost and time.
Useful options:

| Option | Effect |
| --- | --- |
| `--passages` | Also print the passages that were retrieved |
| `--model claude-haiku` | Use a different model for this question |
| `--save` | Save the answer to your notebook |
| `--no-cache` | Force a fresh answer even if this was asked before |

**Other commands:**

```bash
noor compare "patience in hardship" --books the-straight-path,trials-and-tribulations
noor study beginning-of-guidance/028-envy        # summary + 5-question quiz
noor daily                                        # today's passage + reflection prompt
noor glossary sabr                                # meaning + where your books use it
noor glossary                                     # list all 35 terms
noor export                                       # notebook -> data/notebook.md
noor books                                        # list indexed book IDs
noor log                                          # recent questions: model, cost, speed
```

### The web app

Two terminals, both in `D:\Code\noor` with the environment activated:

```bash
uvicorn api.main:app --host 127.0.0.1 --port 8000
npm --prefix web run dev
```

Open **http://127.0.0.1:5317**. You can:
- ask questions and follow-ups (Noor remembers the conversation; "New chat" resets it);
- click a citation number or source to open the full passage in the side drawer;
- see *strong* / *partial* match badges and weak-hadith warnings;
- 👍 / 👎 an answer (👎 adds it to the evaluation backlog);
- click *Save*, then *Export notebook* for a Markdown file;
- switch models from the picker (Claude shows "needs key" until one is set).

Tip: a link like `http://127.0.0.1:5317/?q=What%20is%20sabr%3F` asks the question on open.

### Switching on Claude

1. Create a key at **console.anthropic.com** (add a card and buy a few dollars of credit).
2. Put it in `D:\Code\noor\.env` as `ANTHROPIC_API_KEY=...`. That file never goes to GitHub.
3. Optionally set `NOOR_MODEL=claude-haiku` to make it the default.
4. Replace the projections with real numbers:

```bash
python scripts/bench.py --model claude-haiku && python scripts/cost_report.py
python -m evals.run --model claude-haiku --judge claude-sonnet && python -m evals.report
```

### Rules Noor follows (so you know what to expect)

- It answers **only** from your library, and refuses rather than guesses.
- It **doesn't issue rulings**. It reports what sources say and suggests a scholar for personal rulings.
- It flags weak hadith grades and presents differing views side by side without taking sides.
- Translations are translations: Quran citations are to the English translation of meaning.

---

## 9. How to add books

Noor is built to grow. Adding a book takes minutes, and only the new book is processed.

### Step 1: Convert the book (in the Book Reader project)

1. Copy the PDF / EPUB / DOCX into `D:\Code\book-reader\books\`.
2. In `D:\Code\book-reader`, run `npm run import`, or for better metadata:
   `python3 scripts/import_books.py books/<file> --title "…" --author "…"`.
3. Check the result: open `public/library/<book-id>/book.json` and confirm the chapter titles look like
   real chapters (not junk like "CONTENTS", not one giant chapter). Skim two or three chapter files for
   stray page numbers or broken words. If needed, re-run with `--split toc`, `--split headings` or
   `--split words:3000`.

> **Fill in the author.** Three current books have no author in their metadata, and citations and the
> data inventory are better with one.

> ⚠️ Book Reader's own instructions say to commit `public/library/` and push to its public repo.
> **Skip that step** for copyrighted books until the book-reader repo's visibility is decided.

### Step 2: Index it in Noor

```bash
cd D:/Code/noor
.venv/Scripts/activate
noor ingest
```

Only the new book's chapters are embedded; everything else is skipped. A typical book takes a few minutes.

**Your own notes, or other text:** anything can become a "book" if it follows the format. Make a folder
per source and one JSON file per chapter:

```json
{"id": "001-intro", "title": "Introduction",
 "blocks": [{"t": "h2", "text": "Introduction"}, {"t": "p", "text": "Your paragraph…", "page": 1}]}
```

plus a `book.json` with `id`, `title` and `author`. `samples/library/` is a complete working example.
Put it inside the library folder so the leak gate protects it.

**More Quran / hadith collections:**

```bash
noor sources pull muslim,abudawud,tirmidhi,nasai,ibnmajah
noor ingest
```

These collections include hadith grades, so the weak-narration warnings become active.

### Step 3: Tune (keep quality measured as the library grows)

1. **Add 3–5 questions you know the new book answers** to `evals/golden.yaml`, labelled with its chapter,
   for example:

   ```yaml
   - id: b27
     q: What does the book say about keeping ties of kinship?
     expect: [new-book-id/004-chapter-on-family]
   ```

   Questions only, in your own words, with source IDs and never quotes. The leak gate enforces this.
2. **Check retrieval** (about a minute, no AI cost):

   ```bash
   python -m evals.run --retrieval-only
   ```

   Pass: the new questions hit, and the overall hit rate hasn't dropped below 85%.
3. **If off-topic questions start getting answered, or good ones refused,** re-run
   `python scripts/calibrate.py` and adjust `NOOR_MIN_SIMILARITY` in `.env`.
4. **Occasionally run the full eval** (about 30 minutes locally) and regenerate the report:

   ```bash
   python -m evals.run --model ollama:qwen2.5:7b && python -m evals.report
   ```

5. **Use 👎 in the web app** when an answer is wrong, then run `python -m evals.promote`. Bad answers
   become candidate questions in `evals/candidates.yaml` for you to label and move into the golden set.
   Real use steadily makes the evaluation stronger.

### Step 4: Commit safely

Code and eval questions can be committed; book text can't (the hook will stop you). To publish:

```bash
git add evals/golden.yaml
git commit -m "Add eval questions for <book>"
sh scripts/safe_push.sh
```

Never pipe the leak check's output, and don't bypass the hook.

---

## 10. Known limitations and open decisions

**Limitations:**
- **Bukhari dominates the corpus** (77% of passages) and can crowd book passages out of results.
- **Vocabulary mismatch:** a question phrased differently from the translation can miss ("Throne" vs
  the translation's "Seat" for 2:255).
- **Retrieval was tuned on its own test set**, so 86.5% is optimistic.
- **Groundedness is judged by an AI** that is lenient and sometimes wrong. A human check is pending.
- **The local model is slow** (~9–14 s) and weaker at following citation rules than Claude is expected
  to be.
- **English translations only:** nuance in the Arabic can be lost.
- Sectarian-balance and ruling-request behaviour are **controlled by the prompt but not yet measured**
  (gaps listed in the NIST mapping).

**Open decisions for Nabil:**

| Decision | Why it matters |
| --- | --- |
| Get an Anthropic API key | Unlocks measured Claude cost and quality, and probably a GO |
| Do the 10-answer human spot-check (`evals/spotcheck.csv`) | Required before any GO verdict |
| Decide on the public `book-reader` repo | It currently exposes the full library text |
| Final book list | Scope of the corpus and the eval set |
| Keep the name "Noor"? | Repo, CLI and package names |
| Groq as a free cloud model? | Parked; would slot in as another provider |

---

## 11. Recommended next steps

In priority order:

1. **API key → Claude benchmark + eval.** Two commands; turns every projection into a measurement.
2. **Human spot-check** of 10 answers, which completes the evaluation methodology.
3. **Resolve the book-reader repo exposure.**
4. **A held-out question set** (10–15 new questions never used for tuning) for an honest retrieval score.
5. **Reduce Bukhari crowding:** for example, cap results per source, or add a "books first" option.
6. **YouTube halaqas** (Roots Community, Qalam Institute) as a separate *talks* source inside the same
   Noor: timestamped citations that link to the moment in the video, a books/talks toggle, their own eval
   questions. About half a day. Transcripts stay local, like the books.
7. **Remote access** through a private network (Tailscale), so Noor works from a phone at work without
   putting the library on the internet. About 1–2 hours.
8. **Update both resumes** with the real cost and eval numbers, as the PRD planned.

---

## 12. Appendix

### Glossary (for non-engineers)

| Term | Meaning |
| --- | --- |
| **RAG** | Retrieval-augmented generation: find relevant passages first, then have the AI answer only from them |
| **Chunk / passage** | A ~300–600-word piece of a chapter: the unit Noor searches and cites |
| **Embedding** | A list of numbers representing a passage's meaning, so similar ideas can be found |
| **Vector store** | The database of embeddings (Chroma) |
| **BM25** | Classic keyword search, good at exact names and terms |
| **Hybrid search / RRF** | Combining meaning search and keyword search into one ranked list |
| **Refusal threshold** | The minimum match strength below which Noor says "Not found" |
| **Token** | A word-piece (~¾ of a word); AI APIs charge per token |
| **Prompt caching** | Claude reuses a repeated prompt prefix at ~10% of the price for 5 minutes |
| **Answer cache** | Noor stores answers and returns them instantly for repeated questions |
| **Golden set** | A fixed list of questions with known correct sources, used to measure quality |
| **hit@6** | Share of questions where a correct source appears in the top 6 passages |
| **Groundedness** | Share of answers where every claim is supported by the cited passages |
| **GO / NO-GO** | Whether a model meets every quality threshold for daily use |
| **Leak gate** | Automated check that blocks any book text from reaching GitHub |

### Where things live

| Path | Contents |
| --- | --- |
| `D:\Code\noor` | The project (code, docs, tests) |
| `D:\Code\noor\data\` | Local-only: vector store, query log, caches, downloads, eval results (git-ignored) |
| `D:\Code\noor\.env` | Local settings and keys (git-ignored) |
| `D:\Code\book-reader\public\library\` | The converted book library Noor reads |
| `D:\ollama\models` | Local AI models |

### Settings (`.env`)

| Setting | Default | Purpose |
| --- | --- | --- |
| `NOOR_LIBRARY` | `D:/Code/book-reader/public/library` | Where the books are |
| `NOOR_MODEL` | `ollama:qwen2.5:7b` | Answering model |
| `ANTHROPIC_API_KEY` | (empty) | Enables Claude |
| `NOOR_MIN_SIMILARITY` | `0.65` | Refusal threshold |
| `NOOR_TOP_K` | `6` | Passages per answer |
| `NOOR_SKIP_BOOKS` | `the-clear-quran,sahih-al-bukhari` | Library books skipped as API duplicates |
| `NOOR_BOOK_READER_URL` | (empty) | Turns on "Open in Book Reader" links |

### Full command reference

| Command | Purpose |
| --- | --- |
| `noor ingest [path]` | Index the library (incremental) |
| `noor sources pull <names>` | Download Quran / hadith collections |
| `noor ask "…"` | Answer with citations |
| `noor compare "<topic>" --books a,b` | Side-by-side book comparison |
| `noor study <book>/<chapter>` | Summary + quiz |
| `noor daily` | Daily passage + reflection |
| `noor glossary [term]` | Term meanings + library usage |
| `noor export` | Notebook to Markdown |
| `noor books` / `noor log` | List books / recent queries |
| `pytest` | Run the 54 tests |
| `python -m evals.run [--retrieval-only] [--model m]` | Run the evaluation |
| `python -m evals.report` | Regenerate `reports/eval.md` |
| `python -m evals.promote` | Turn 👎 answers into candidate eval questions |
| `python -m evals.terms_eval` | Arabic-term search check |
| `python scripts/bench.py --model m` + `scripts/cost_report.py` | Cost benchmark + report |
| `python scripts/calibrate.py` | Check the refusal threshold |
| `python scripts/leak_check.py` | Full copyright leak check |
| `sh scripts/safe_push.sh [tag]` | Leak check, then push (and tag) |
