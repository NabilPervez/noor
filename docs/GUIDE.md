# Noor: start it and use it

Noor runs on your PC, and your phone reaches it privately over Tailscale. Nothing is public: the
app and your library never leave your own devices.

```
Phone (Noor app) ──Tailscale (private HTTPS)──> PC: Noor server :8000 ──> your library, Quran, hadith,
                                                                              tafsir, duas (local index)
                                                                         └──> Ollama (local) or Claude API
```

## 1. One-time setup on the PC

Install these first (all free):

| Tool | Why | Get it |
| --- | --- | --- |
| Python 3.11+ | runs Noor | python.org (tick "Add to PATH") |
| Node.js LTS | builds the phone app | nodejs.org |
| Ollama | search embeddings (and a free local model) | ollama.com/download |
| Tailscale | lets your phone reach the PC privately | tailscale.com/download |
| Git | updates | git-scm.com |

Then:

1. In the Tailscale admin console, open **DNS** and turn on **MagicDNS** and **HTTPS Certificates**.
   This gives the PC an address like `https://nabil-pc.tail1234.ts.net`.
2. Double-click **`start-noor.bat`**. On the first run it:
   - creates the Python environment and installs packages,
   - opens `.env` in Notepad. Set at least:
     - `NOOR_LIBRARY=D:/Code/book-reader/public/library`
     - `NOOR_ACCESS_CODE=` a code only you know (the phone asks for it once)
     - `NOOR_MODEL=claude-haiku` and `ANTHROPIC_API_KEY=...` for the best answers. Leave
       `ollama:qwen2.5:7b` for free, offline answers, which are less reliable.
   - downloads the Quran (English + Arabic), 10 hadith collections, Tafsir Ibn Kathir and the duas,
   - indexes everything. **The first index is slow (an hour or more).** Later starts take seconds.
   - builds the app, turns on `tailscale serve`, and starts the server.
3. Leave the window open. It prints two addresses:
   - On this PC: `http://127.0.0.1:8000`
   - On your phone: `https://<pc-name>.<tailnet>.ts.net`

Optional: `start-noor.bat -AddToStartup` starts Noor every time you sign in to Windows, so the
phone app works whenever the PC is on.

## 2. Install the app on your phone (Galaxy S26 Ultra)

1. Install **Tailscale** from the Play Store and sign in with the same account. Turn it on.
2. In Chrome, open the phone address from step 1.3.
3. Enter your access code.
4. Chrome menu (⋮) > **Add to home screen** > **Install**. (Or Noor's ⚙ > **Install app**.)

Noor now opens like a normal app. It needs Tailscale on and the PC awake.

## 3. Using Noor

Ask in plain English or Arabic, by typing or with the 🎤 button. Noor picks the right kind of answer:

| You ask | Noor answers with | Searches |
| --- | --- | --- |
| "Dua before travelling" | the dua's meaning and source; tap the citation for the Arabic | Hisnul Muslim, hadith |
| "How do I pray witr?" | numbered steps, each cited, school differences noted | your books, hadith |
| "What does the Quran say about patience?" | key verses, then what Tafsir Ibn Kathir says | Quran, tafsir |
| "Hadith about intentions" | the hadith, collection and number, and its grade | hadith |
| anything else | a short cited answer | everything |

- **Tap a number** like [1] to open the source, with the Arabic text where there is one.
- **Badges** show the mode, weak hadith grades, and "Ask a scholar for your case".
- **Personal rulings** ("am I divorced?", "is my mortgage halal?") get the general positions from
  the sources plus a reminder to ask a qualified scholar. Noor never gives a verdict.
- **"Not found in your library"** means the sources don't cover it. Noor won't guess.
- **⚙ Settings:** model, the school of law to lead with (default: none, each school shown), voice language.
- **History** keeps your last 100 answers on the phone only.
- 👍 / 👎 rate an answer; 👎 adds it to the evaluation candidates. **Save** adds it to your notebook
  (⚙ > Export notebook).

The command line still works on the PC: `noor ask "dua for anxiety" --madhhab hanafi`.

## 4. Everyday commands (PC)

| Task | Command |
| --- | --- |
| Start | double-click `start-noor.bat` |
| Get updates, rebuild, re-index | `start-noor.bat -Update` |
| Re-download sources and rebuild everything | `start-noor.bat -Setup` |
| Added books to the library | `start-noor.bat -Update` (only changed chapters re-index) |
| Score Noor on the 230 everyday questions | `.venv\Scripts\python -m evals.run --set everyday --model claude-haiku --judge claude-sonnet` then `python -m evals.report --set everyday` |
| Merge a sprint branch to main (runs the full leak gate) | `.\scripts\release.ps1` |

## 5. If something doesn't work

| Problem | Fix |
| --- | --- |
| Phone: "Can't reach Noor" | The PC is asleep or Noor isn't running, or Tailscale is off on one device. Turn off sleep while plugged in (Settings > Power) or use `-AddToStartup`. |
| `tailscale serve failed` | Turn on MagicDNS and HTTPS Certificates (setup step 1), then start again. |
| Install option missing | You must use the `https://…ts.net` address, not an IP; the install needs HTTPS. |
| Access code rejected | It must match `NOOR_ACCESS_CODE` in `.env` exactly. Restart Noor after editing `.env`. |
| Every answer is "Not found" | Indexing hasn't finished, or Ollama is off. Run `start-noor.bat -Update`. |
| Model shows "(needs key)" | Add `ANTHROPIC_API_KEY` to `.env` and restart. |
| Duas: only 64 found | hisnmuslim.com was unreachable during download, so Noor used the partial open copy. Run `.venv\Scripts\python -m noor.cli sources pull duas`, then `-Update`. |
