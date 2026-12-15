import { useEffect, useRef, useState } from "react";

const DISCLAIMER =
  "Noor finds and explains what your books say. It does not issue religious rulings. For a ruling on your own situation, ask a qualified scholar.";

// Safe localStorage (private mode or a full disk must never crash the app).
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* ignore */ } },
};
const CODE_KEY = "noor.code", HISTORY_KEY = "noor.history", PREFS_KEY = "noor.prefs";
export class NeedCode extends Error {}

async function api(path, body) {
  const headers = { "X-Noor-Code": store.get(CODE_KEY, "") };
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(`/api/${path}`, body ? { method: "POST", headers, body: JSON.stringify(body) } : { headers });
  if (res.status === 401) throw new NeedCode("access code required");
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `HTTP ${res.status}`);
  return res.json();
}

const MODE_LABEL = { dua: "Dua", worship: "Worship how-to", quran: "Quran", hadith: "Hadith", general: "" };

// "[1, 2]" in the answer becomes clickable citation markers.
function AnswerText({ text, citations, onCite }) {
  const parts = text.split(/(\[\d+(?:,\s*\d+)*\])/g);
  return (
    <p dir="auto" className="font-body text-[1.15rem] leading-relaxed text-parchment whitespace-pre-wrap">
      {parts.map((part, i) => {
        const m = part.match(/^\[(\d+(?:,\s*\d+)*)\]$/);
        if (!m) return <span key={i}>{part}</span>;
        return m[1].split(/,\s*/).map((n) => {
          const c = citations.find((x) => x.n === Number(n));
          return (
            <button key={`${i}-${n}`} onClick={() => c && onCite(c)} title={c?.label}
              className="mx-0.5 align-super rounded px-1 font-ui text-[0.7rem] text-gold-400 ring-1 ring-gold-600/50 hover:bg-gold-500/15">
              {n}
            </button>
          );
        });
      })}
    </p>
  );
}

// F13: how well each source matches the question. F20: warn on weak hadith grades.
function Badges({ c }) {
  return (
    <>
      {c.confidence && (
        <span title={`similarity ${c.similarity}`}
          className={`ml-2 rounded-full px-2 py-px text-[0.65rem] uppercase tracking-wide ${c.confidence === "strong"
            ? "bg-gold-500/15 text-gold-300" : "bg-parchment/10 text-parchment/50"}`}>
          {c.confidence} match
        </span>
      )}
      {c.grade_flag === "weak" && (
        <span title={c.grades} className="ml-2 rounded-full bg-red-500/15 px-2 py-px text-[0.65rem] uppercase tracking-wide text-red-300">
          weak grade
        </span>
      )}
    </>
  );
}

function Message({ m, question, onCite }) {
  const [vote, setVote] = useState(0);
  const [saved, setSaved] = useState(false);
  if (m.role === "user") {
    return <div className="font-serif text-xl text-gold-300">{m.text}</div>;
  }
  if (m.error) return <div className="font-ui text-sm text-red-300">Error: {m.error}</div>;
  const sendVote = (v) => api("feedback", { query_id: m.query_id, question, vote: v, cited_ids: m.citations.map((c) => c.id) })
    .then(() => setVote(v)).catch(() => {});
  const save = () => api("notes", { question, answer: m.answer, citations: m.citations }).then(() => setSaved(true)).catch(() => {});
  return (
    <div className="space-y-3">
      {(MODE_LABEL[m.mode] || m.handoff) && (
        <div className="flex flex-wrap gap-2 font-ui text-[0.65rem] uppercase tracking-wide">
          {MODE_LABEL[m.mode] && <span className="rounded-full bg-gold-500/15 px-2 py-px text-gold-300">{MODE_LABEL[m.mode]}</span>}
          {m.handoff && <span className="rounded-full bg-parchment/10 px-2 py-px text-parchment/70">Ask a scholar for your case</span>}
        </div>
      )}
      <AnswerText text={m.answer} citations={m.citations} onCite={onCite} />
      {m.refused && m.reason && <div className="font-ui text-xs text-parchment/50">({m.reason})</div>}
      {m.citations.length > 0 && (
        <ol className="space-y-1">
          {m.citations.map((c) => (
            <li key={c.id}>
              <button onClick={() => onCite(c)}
                className="text-left font-ui text-sm text-parchment/70 hover:text-gold-300">
                <span className="text-gold-500">[{c.n}]</span> {c.label}
              </button>
              <Badges c={c} />
            </li>
          ))}
        </ol>
      )}
      <div className="flex flex-wrap items-center gap-3 font-ui text-[0.7rem] text-parchment/40">
        <span>{m.cached ? "answer cache · $0" : `${m.model} · ${m.tokens_in} in / ${m.tokens_out} out · $${m.cost_usd.toFixed(5)} · ${(m.latency_ms / 1000).toFixed(1)} s`}</span>
        <span className="flex gap-1" aria-label="Rate this answer">
          <button onClick={() => sendVote(1)} aria-pressed={vote === 1} title="Good answer"
            className={`rounded px-1 ${vote === 1 ? "text-gold-300" : "hover:text-gold-300"}`}>👍</button>
          <button onClick={() => sendVote(-1)} aria-pressed={vote === -1} title="Bad answer: adds it to the eval candidates"
            className={`rounded px-1 ${vote === -1 ? "text-red-300" : "hover:text-red-300"}`}>👎</button>
        </span>
        {!m.refused && (
          <button onClick={save} disabled={saved || m.fromHistory} className="hover:text-gold-300 disabled:text-gold-500/70">
            {saved ? "Saved to notebook" : "Save"}
          </button>
        )}
      </div>
    </div>
  );
}

function Drawer({ cite, onClose }) {
  const [chunk, setChunk] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!cite) return;
    setChunk(null); setErr("");
    api(`chunk/${encodeURIComponent(cite.id)}`).then(setChunk).catch((e) => setErr(e.message));
  }, [cite]);
  if (!cite) return null;
  return (
    <aside aria-label="Source passage"
      className="fixed inset-y-0 right-0 z-20 flex w-full max-w-xl flex-col border-l border-gold-600/30 bg-ink-900 shadow-2xl">
      <header className="flex items-start justify-between gap-4 border-b border-gold-600/20 p-5">
        <div>
          <div className="font-ui text-xs uppercase tracking-widest text-gold-500">Source [{cite.n}]</div>
          <h2 className="font-serif text-2xl text-gold-300">{cite.label}</h2>
          {cite.grades && <div className="mt-1 font-ui text-xs text-parchment/60">Grade: {cite.grades}</div>}
          <div className="mt-1 font-ui text-xs"><Badges c={cite} /></div>
          {cite.book_reader_url && (
            <a href={cite.book_reader_url} target="_blank" rel="noreferrer"
              className="mt-2 inline-block font-ui text-xs text-gold-400 underline hover:text-gold-300">Open in Book Reader ↗</a>
          )}
        </div>
        <button onClick={onClose} className="font-ui text-parchment/60 hover:text-gold-300" aria-label="Close">✕</button>
      </header>
      <div className="flex-1 overflow-y-auto p-6 font-body text-lg leading-relaxed text-parchment/90 whitespace-pre-wrap">
        {cite.arabic && (
          <p dir="rtl" lang="ar" className="mb-5 border-b border-gold-600/20 pb-5 text-right font-serif text-2xl leading-loose text-gold-300">
            {cite.arabic}
          </p>
        )}
        {err ? <span className="text-red-300">{err}</span> : chunk ? chunk.text.replace(/^(## |> )/gm, "") : "Loading…"}
      </div>
      <footer className="border-t border-gold-600/20 p-3 font-ui text-[0.7rem] text-parchment/40">{cite.id}</footer>
    </aside>
  );
}

function Sheet({ title, onClose, children }) {
  return (
    <div className="fixed inset-0 z-30 flex items-end justify-center bg-black/60 sm:items-center" onClick={onClose}>
      <div role="dialog" aria-label={title} onClick={(e) => e.stopPropagation()}
        className="max-h-[85vh] w-full max-w-lg overflow-y-auto rounded-t-2xl border border-gold-600/30 bg-ink-900 p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] sm:rounded-2xl">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-serif text-2xl text-gold-300">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="p-2 font-ui text-parchment/60 hover:text-gold-300">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

function CodeScreen({ onDone }) {
  const [code, setCode] = useState("");
  const [err, setErr] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    store.set(CODE_KEY, code.trim());
    try { await api("models"); onDone(); } catch { setErr("That code didn't work. Check NOOR_ACCESS_CODE in your .env."); }
  };
  return (
    <form onSubmit={submit} className="mx-auto mt-24 max-w-sm space-y-4 px-6 text-center">
      <h1 className="font-serif text-4xl text-gold-400">Noor</h1>
      <p className="font-ui text-sm text-parchment/60">Enter your access code. This device will remember it.</p>
      <input type="password" value={code} onChange={(e) => setCode(e.target.value)} aria-label="Access code" autoFocus
        className="w-full rounded-lg border border-gold-600/40 bg-ink-800 px-4 py-3 text-center font-ui text-lg text-parchment focus:border-gold-400 focus:outline-none" />
      {err && <p className="font-ui text-sm text-red-300">{err}</p>}
      <button className="w-full rounded-lg bg-gold-500 py-3 font-ui font-medium text-ink-950">Unlock</button>
    </form>
  );
}

// F10: voice input through the browser's speech recognition (Chrome on Android supports it).
const Speech = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);

export default function App() {
  const prefs0 = store.get(PREFS_KEY, {});
  const [locked, setLocked] = useState(false);
  const [models, setModels] = useState([]);
  const [madhhabs, setMadhhabs] = useState([]);
  const [model, setModel] = useState(prefs0.model || "");
  const [madhhab, setMadhhab] = useState(prefs0.madhhab ?? "");
  const [voiceLang, setVoiceLang] = useState(prefs0.voiceLang || "en-US");
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [cite, setCite] = useState(null);
  const [conversation, setConversation] = useState(null);
  const [sheet, setSheet] = useState("");             // "" | "settings" | "history"
  const [history, setHistory] = useState(() => store.get(HISTORY_KEY, []));
  const [installEvt, setInstallEvt] = useState(null);
  const [listening, setListening] = useState(false);
  const [offline, setOffline] = useState(false);
  const end = useRef(null);

  useEffect(() => { store.set(PREFS_KEY, { model, madhhab, voiceLang }); }, [model, madhhab, voiceLang]);

  const loadModels = () => api("models").then((d) => {
    setModels(d.models); setMadhhabs(d.madhhabs || []);
    setModel((cur) => cur && d.models.some((x) => x.id === cur && x.available) ? cur : d.default);
    if (prefs0.madhhab === undefined) setMadhhab(d.default_madhhab || "");
    setOffline(false); setLocked(false);
  });

  useEffect(() => {
    // The API can still be starting, or the PC can be asleep: retry for ~30 s.
    let tries = 0, timer;
    const load = () => loadModels().catch((e) => {
      if (e instanceof NeedCode) return setLocked(true);
      setOffline(true);
      if (++tries < 15) timer = setTimeout(load, 2000);
    });
    load();
    const onPrompt = (e) => { e.preventDefault(); setInstallEvt(e); };
    window.addEventListener("beforeinstallprompt", onPrompt);
    return () => { clearTimeout(timer); window.removeEventListener("beforeinstallprompt", onPrompt); };
  }, []);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, busy]);

  // Shareable links: ?q=<question> asks it on load; &cite=<n> also opens that source.
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    const q = p.get("q");
    if (!q) return;
    ask(q).then((d) => {
      const n = Number(p.get("cite"));
      const c = d?.citations?.find((x) => x.n === n);
      if (c) setCite(c);
    });
  }, []);

  async function send(e) {
    e.preventDefault();
    const q = input.trim();
    if (!q || busy) return;
    setInput("");
    await ask(q);
  }

  function remember(q, d) {   // F9: history stays on this device (last 100 answers)
    const next = [{ q, d, at: Date.now() }, ...history.filter((h) => h.q !== q)].slice(0, 100);
    setHistory(next); store.set(HISTORY_KEY, next);
  }

  async function ask(q) {
    setBusy(true);
    setMessages((m) => [...m, { role: "user", text: q }]);
    try {
      const d = await api("ask", { question: q, model: model || undefined, conversation_id: conversation,
                                   madhhab: madhhab || "" });
      setConversation(d.conversation_id);
      setMessages((m) => [...m, { role: "assistant", ...d }]);
      if (!d.refused) remember(q, d);
      return d;
    } catch (err) {
      if (err instanceof NeedCode) { setLocked(true); setMessages((m) => m.slice(0, -1)); return; }
      setMessages((m) => [...m, { role: "assistant", error: navigator.onLine ? err.message
        : "You're offline. Connect to the internet and Tailscale, then try again." }]);
    } finally { setBusy(false); }
  }

  function listen() {
    if (!Speech || listening) return;
    const r = new Speech();
    r.lang = voiceLang; r.interimResults = false;
    r.onresult = (e) => setInput(e.results[0][0].transcript);
    r.onend = () => setListening(false);
    r.onerror = () => setListening(false);
    setListening(true); r.start();
  }

  if (locked) return <CodeScreen onDone={() => { setLocked(false); loadModels().catch(() => {}); }} />;

  return (
    <div className="flex h-full flex-col bg-ink-950 bg-[radial-gradient(ellipse_at_top,rgba(201,162,76,0.08),transparent_60%)]">
      <header className="flex items-center justify-between gap-3 border-b border-gold-600/20 px-4 pb-3 pt-[max(0.75rem,env(safe-area-inset-top))] sm:px-6">
        <div className="flex items-baseline gap-3">
          <h1 className="font-serif text-3xl font-semibold tracking-wide text-gold-400">Noor</h1>
          <span className="hidden font-ui text-xs text-parchment/50 sm:inline">answers from your library, with sources</span>
        </div>
        <nav className="flex items-center gap-1 font-ui text-sm text-parchment/70">
          <button onClick={() => { setMessages([]); setConversation(null); }} className="rounded-lg px-3 py-2 hover:text-gold-300">New</button>
          <button onClick={() => setSheet("history")} className="rounded-lg px-3 py-2 hover:text-gold-300">History</button>
          <button onClick={() => setSheet("settings")} aria-label="Settings" className="rounded-lg px-3 py-2 text-lg hover:text-gold-300">⚙</button>
        </nav>
      </header>

      {offline && (
        <div role="status" className="bg-red-500/10 px-4 py-2 text-center font-ui text-xs text-red-200">
          Can't reach Noor. Is the PC on, with Noor started and Tailscale connected on both devices?
        </div>
      )}
      <div role="note" className="border-b border-gold-600/10 bg-gold-500/5 px-4 py-2 text-center font-ui text-xs text-gold-300/80 sm:px-6">
        {DISCLAIMER}
      </div>

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl space-y-8 px-4 py-6 sm:px-6 sm:py-8">
          {messages.length === 0 && (
            <div className="pt-10 text-center sm:pt-16">
              <p className="font-serif text-2xl text-parchment/70">Ask what your sources say.</p>
              <div className="mt-5 flex flex-wrap justify-center gap-2">
                {["Dua before travelling", "How do I pray witr?", "What does the Quran say about patience?",
                  "Hadith about intentions"].map((q) => (
                  <button key={q} onClick={() => ask(q)}
                    className="rounded-full border border-gold-600/40 px-3 py-1.5 font-ui text-xs text-parchment/70 hover:border-gold-400 hover:text-gold-300">
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => <Message key={i} m={m} question={messages[i - 1]?.text} onCite={setCite} />)}
          {busy && <div className="font-ui text-sm text-gold-500/70 animate-pulse">Searching your sources…</div>}
          <div ref={end} />
        </div>
      </main>

      <form onSubmit={send} className="border-t border-gold-600/20 bg-ink-900/80 px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3 sm:px-6">
        <div className="mx-auto flex max-w-3xl gap-2">
          <input value={input} onChange={(e) => setInput(e.target.value)} aria-label="Your question" dir="auto"
            placeholder={listening ? "Listening…" : conversation ? "Ask a follow-up…" : "Ask a question…"}
            className="min-w-0 flex-1 rounded-lg border border-gold-600/40 bg-ink-800 px-4 py-3 font-body text-lg text-parchment placeholder:text-parchment/30 focus:border-gold-400 focus:outline-none" />
          {Speech && (
            <button type="button" onClick={listen} aria-label="Ask by voice" aria-pressed={listening}
              className={`rounded-lg border px-3 text-lg ${listening ? "border-gold-400 text-gold-300 animate-pulse" : "border-gold-600/40 text-parchment/70"}`}>
              🎤
            </button>
          )}
          <button disabled={busy || !input.trim()}
            className="rounded-lg bg-gold-500 px-4 font-ui text-sm font-medium text-ink-950 hover:bg-gold-400 disabled:opacity-40">
            Ask
          </button>
        </div>
      </form>

      {sheet === "settings" && (
        <Sheet title="Settings" onClose={() => setSheet("")}>
          <div className="space-y-5 font-ui text-sm text-parchment/80">
            <label className="block">
              <span className="mb-1 block text-xs uppercase tracking-wide text-gold-500">Model</span>
              <select value={model} onChange={(e) => setModel(e.target.value)}
                className="w-full rounded-lg border border-gold-600/40 bg-ink-800 px-3 py-2 text-parchment">
                {models.map((m) => (
                  <option key={m.id} value={m.id} disabled={!m.available}>{m.label}{m.available ? "" : " (needs key)"}</option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="mb-1 block text-xs uppercase tracking-wide text-gold-500">School of law to lead with</span>
              <select value={madhhab} onChange={(e) => setMadhhab(e.target.value)}
                className="w-full rounded-lg border border-gold-600/40 bg-ink-800 px-3 py-2 text-parchment">
                <option value="">None: show each school's position</option>
                {madhhabs.map((x) => <option key={x} value={x}>{x[0].toUpperCase() + x.slice(1)}</option>)}
              </select>
            </label>
            {Speech && (
              <label className="block">
                <span className="mb-1 block text-xs uppercase tracking-wide text-gold-500">Voice input language</span>
                <select value={voiceLang} onChange={(e) => setVoiceLang(e.target.value)}
                  className="w-full rounded-lg border border-gold-600/40 bg-ink-800 px-3 py-2 text-parchment">
                  <option value="en-US">English</option>
                  <option value="ar-SA">Arabic</option>
                </select>
              </label>
            )}
            <div className="flex flex-wrap gap-2 pt-2">
              {installEvt && (
                <button onClick={() => { installEvt.prompt(); setInstallEvt(null); }}
                  className="rounded-lg bg-gold-500 px-4 py-2 font-medium text-ink-950">Install app</button>
              )}
              <button onClick={async () => {
                const r = await fetch("/api/notes/export", { headers: { "X-Noor-Code": store.get(CODE_KEY, "") } });
                if (!r.ok) return;
                const a = document.createElement("a");
                a.href = URL.createObjectURL(await r.blob()); a.download = "noor-notebook.md"; a.click();
              }} className="rounded-lg border border-gold-600/40 px-4 py-2 hover:text-gold-300">Export notebook</button>
              <button onClick={() => { store.set(CODE_KEY, ""); setSheet(""); setLocked(true); }}
                className="rounded-lg border border-gold-600/40 px-4 py-2 hover:text-gold-300">Change access code</button>
            </div>
          </div>
        </Sheet>
      )}

      {sheet === "history" && (
        <Sheet title="History" onClose={() => setSheet("")}>
          {history.length === 0 ? (
            <p className="font-ui text-sm text-parchment/50">Answers you get are kept here, on this device only.</p>
          ) : (
            <>
              <ul className="divide-y divide-gold-600/15">
                {history.map((h) => (
                  <li key={h.at}>
                    <button onClick={() => {
                      setMessages([{ role: "user", text: h.q }, { role: "assistant", ...h.d, fromHistory: true }]);
                      setConversation(null); setSheet("");
                    }} className="w-full py-3 text-left">
                      <div dir="auto" className="font-body text-lg text-parchment">{h.q}</div>
                      <div className="font-ui text-[0.7rem] text-parchment/40">{new Date(h.at).toLocaleString()}</div>
                    </button>
                  </li>
                ))}
              </ul>
              <button onClick={() => { setHistory([]); store.set(HISTORY_KEY, []); }}
                className="mt-4 font-ui text-xs text-parchment/50 hover:text-red-300">Clear history on this device</button>
            </>
          )}
        </Sheet>
      )}
      <Drawer cite={cite} onClose={() => setCite(null)} />
    </div>
  );
}
