import { useCallback, useEffect, useRef, useState } from "react";

// Mobile-first layout from the "Noor mobile app design" canvas: Ask · History · Saved · Daily tabs,
// settings behind the gear. Still a centred column on desktop.

const DISCLAIMER =
  "Noor finds and explains what your books say. It does not issue religious rulings. For a ruling on your own situation, ask a qualified scholar.";
const SUGGESTIONS = [
  ["Dua before travelling", "Dua before travelling"],
  ["How do I pray witr?", "How do I pray witr?"],
  ["Patience in hardship", "What does the Quran say about patience?"],
  ["Hadith about intentions", "Hadith about intentions"],
];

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

const MODE_LABEL = { dua: "Dua", worship: "Worship how-to", quran: "Quran", hadith: "Hadith", library: "Library", general: "" };

// Passage text: drop markdown markers and re-join lines a PDF conversion split mid-sentence.
const clean = (t) => t.replace(/^(## |> )/gm, "").replace(/\n+(?=[a-z,;:)])/g, " ");

// ---- icons (inline stroke SVG) -----------------------------------------------------------------
const Icon = ({ d, size = 22, w = 1.8 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={w}
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
);
const I = {
  ask: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z",
  history: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2",
  saved: "M6 3h12v18l-6-4-6 4z",
  daily: "M4 5h6a2 2 0 0 1 2 2v13a2 2 0 0 0-2-2H4zM20 5h-6a2 2 0 0 0-2 2v13a2 2 0 0 1 2-2h6z",
  up: "M12 19V5M5 12l7-7 7 7",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M18 6L6 18",
  mic: "M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
  thumbUp: "M7 10v11H3V10zM7 10l4-8a3 3 0 0 1 3 3v4h6a2 2 0 0 1 2 2.3l-1.4 8A2 2 0 0 1 18.6 21H7",
  thumbDown: "M17 14V3h4v11zM17 14l-4 8a3 3 0 0 1-3-3v-4H4a2 2 0 0 1-2-2.3l1.4-8A2 2 0 0 1 5.4 3H17",
  arrow: "M9 6l6 6-6 6",
};

// The app icon's eight-point star.
const Logo = ({ size = 28 }) => (
  <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true">
    <polygon points="14.00,2.00 17.51,5.51 22.49,5.51 22.49,10.49 26.00,14.00 22.49,17.51 22.49,22.49 17.51,22.49 14.00,26.00 10.49,22.49 5.51,22.49 5.51,17.51 2.00,14.00 5.51,10.49 5.51,5.51 10.49,5.51" fill="none" stroke="#C96442" strokeWidth="2.4" strokeLinejoin="round" />
    <circle cx="14" cy="14" r="4" fill="#C96442" />
  </svg>
);

// ---- small pieces ------------------------------------------------------------------------------
const Pill = ({ n, onClick, label }) => (
  <button onClick={onClick} title={label} aria-label={`Source ${n}${label ? `: ${label}` : ""}`}
    className="mx-0.5 inline-flex h-[22px] min-w-[22px] items-center justify-center rounded-full bg-gold-400/15 px-1.5 align-[2px] font-ui text-xs font-semibold text-gold-300 hover:bg-gold-400/25">
    {n}
  </button>
);

// "[1, 2]" in the answer becomes tappable source pills.
function AnswerText({ text, citations, onCite }) {
  const parts = text.split(/(\[\d+(?:,\s*\d+)*\])/g);
  return (
    <p dir="auto" className="whitespace-pre-wrap font-body text-[1.19rem] leading-[1.55] text-parchment">
      {parts.map((part, i) => {
        const m = part.match(/^\[(\d+(?:,\s*\d+)*)\]$/);
        if (!m) return <span key={i}>{part}</span>;
        return m[1].split(/,\s*/).map((n) => {
          const c = citations.find((x) => x.n === Number(n));
          return <Pill key={`${i}-${n}`} n={n} label={c?.label} onClick={() => c && onCite(c)} />;
        });
      })}
    </p>
  );
}

// F13 match strength, F20 weak hadith grade.
function Badges({ c }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      {c.confidence && (
        <span title={`similarity ${c.similarity}`}
          className={`rounded-full px-2 py-0.5 font-ui text-[10px] font-semibold uppercase tracking-wide ${c.confidence === "strong"
            ? "bg-sage/15 text-sage" : "bg-ink-800 text-parchment-300"}`}>
          {c.confidence}
        </span>
      )}
      {c.grade_flag === "weak" && (
        <span title={c.grades} className="rounded-full bg-red-600/10 px-2 py-0.5 font-ui text-[10px] font-semibold uppercase tracking-wide text-red-700">
          weak grade
        </span>
      )}
    </span>
  );
}

function SourceCard({ c, onCite }) {
  const sub = [c.chapter_title, c.page_start && `p. ${c.page_start}`].filter(Boolean).join(" · ");
  return (
    <button onClick={() => onCite(c)}
      className="flex min-h-[56px] w-full items-center gap-3 rounded-2xl border border-ink-700 bg-ink-900 px-3.5 py-2.5 text-left active:bg-ink-850">
      <span className="flex h-[26px] w-[26px] shrink-0 items-center justify-center rounded-full bg-gold-400/15 font-ui text-xs font-semibold text-gold-300">{c.n}</span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="truncate font-ui text-sm font-medium text-parchment">{c.label}</span>
        {sub && <span className="truncate font-ui text-xs text-parchment-400">{sub}</span>}
      </span>
      <Badges c={c} />
    </button>
  );
}

function Message({ m, question, onCite }) {
  const [vote, setVote] = useState(0);
  const [saved, setSaved] = useState(false);
  if (m.role === "user") {
    return (
      <div dir="auto" className="fade-in ml-auto max-w-[85%] rounded-[20px] rounded-br-md bg-gold-bubble px-4 py-3 font-ui text-[15px] leading-snug text-gold-200">
        {m.text}
      </div>
    );
  }
  if (m.error) {
    return <div role="alert" className="rounded-2xl border border-red-400/30 bg-red-500/10 px-4 py-3 font-ui text-sm text-red-800">{m.error}</div>;
  }
  const sendVote = (v) => api("feedback", { query_id: m.query_id, question, vote: v, cited_ids: m.citations.map((c) => c.id) })
    .then(() => setVote(v)).catch(() => {});
  const save = () => api("notes", { question, answer: m.answer, citations: m.citations }).then(() => setSaved(true)).catch(() => {});
  const cost = m.cost_usd ? `$${m.cost_usd < 0.01 ? m.cost_usd.toFixed(4) : m.cost_usd.toFixed(2)}` : "$0";
  const meta = m.cached ? "answer cache · $0"
    : m.model ? `${m.model.replace(/^ollama:/, "")} · ${(m.latency_ms / 1000).toFixed(1)} s · ${cost}` : "";
  return (
    <div className="fade-in space-y-4">
      {(MODE_LABEL[m.mode] || m.handoff) && (
        <div className="flex flex-wrap gap-1.5 font-ui text-[10px] font-semibold uppercase tracking-wide">
          {MODE_LABEL[m.mode] && <span className="rounded-full bg-gold-400/15 px-2.5 py-1 text-gold-300">{MODE_LABEL[m.mode]}</span>}
          {m.handoff && <span className="rounded-full bg-ink-800 px-2.5 py-1 text-parchment-300">Ask a scholar for your case</span>}
        </div>
      )}
      <AnswerText text={m.answer} citations={m.citations} onCite={onCite} />
      {m.refused && m.reason && <div className="font-ui text-xs text-parchment-400">({m.reason})</div>}
      {m.citations.length > 0 && (
        <div className="space-y-2">
          <div className="font-ui text-[11px] font-semibold uppercase tracking-[0.12em] text-parchment-400">Sources</div>
          {m.citations.map((c) => <SourceCard key={c.id} c={c} onCite={onCite} />)}
        </div>
      )}
      <div className="flex items-center gap-1 font-ui text-parchment-400">
        <button onClick={() => sendVote(1)} aria-pressed={vote === 1} aria-label="Good answer"
          className={`flex h-11 w-11 items-center justify-center rounded-full ${vote === 1 ? "text-gold-400" : "hover:text-parchment-200"}`}>
          <Icon d={I.thumbUp} size={19} />
        </button>
        <button onClick={() => sendVote(-1)} aria-pressed={vote === -1} aria-label="Bad answer (adds it to the eval candidates)"
          className={`flex h-11 w-11 items-center justify-center rounded-full ${vote === -1 ? "text-red-700" : "hover:text-parchment-200"}`}>
          <Icon d={I.thumbDown} size={19} />
        </button>
        {!m.refused && !m.fromSaved && (
          <button onClick={save} disabled={saved}
            className="ml-1 h-9 rounded-full border border-ink-600 px-3.5 text-[13px] font-medium text-parchment-200 disabled:border-gold-400/40 disabled:text-gold-400">
            {saved ? "Saved" : "Save"}
          </button>
        )}
        {meta && <span className="ml-auto truncate pl-2 text-[11px] text-parchment-500">{meta}</span>}
      </div>
    </div>
  );
}

// Bottom sheet on phones, side panel on wide screens.
function Sheet({ label, onClose, children, wide }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-30" role="dialog" aria-modal="true" aria-label={label}>
      <button className="fade-in absolute inset-0 bg-[#141413]/30" aria-label="Close" onClick={onClose} />
      <section className={`sheet-in absolute inset-x-0 bottom-0 flex max-h-[88dvh] flex-col rounded-t-[28px] border-t border-ink-600 bg-ink-900 md:inset-y-0 md:left-auto md:right-0 md:max-h-none md:rounded-none md:border-l md:border-t-0 ${wide ? "md:w-[32rem]" : "md:w-[26rem]"}`}>
        <div aria-hidden="true" className="mx-auto mt-2.5 h-[5px] w-10 shrink-0 rounded-full bg-ink-500 md:hidden" />
        {children}
      </section>
    </div>
  );
}

const SheetHeader = ({ kicker, title, onClose, children }) => (
  <header className="space-y-2 border-b border-ink-700 px-5 pb-4 pt-4">
    <div className="flex items-center justify-between">
      <span className="font-ui text-[11px] font-semibold uppercase tracking-[0.14em] text-gold-400">{kicker}</span>
      <button onClick={onClose} aria-label="Close" className="-mr-3 flex h-11 w-11 items-center justify-center text-parchment-300">
        <Icon d={I.close} size={20} w={2} />
      </button>
    </div>
    <h2 dir="auto" className="font-serif text-[1.75rem] font-medium leading-tight text-gold-200">{title}</h2>
    {children}
  </header>
);

function SourceSheet({ cite, onClose }) {
  const [chunk, setChunk] = useState(null);
  const [err, setErr] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    setChunk(null); setErr(""); setCopied(false);
    if (cite.text) { setChunk({ text: cite.text }); return; }
    api(`chunk/${encodeURIComponent(cite.id)}`).then(setChunk).catch((e) => setErr(e.message));
  }, [cite]);
  const copy = () => navigator.clipboard?.writeText(cite.label).then(() => setCopied(true)).catch(() => {});
  return (
    <Sheet label={`Source: ${cite.label}`} onClose={onClose} wide>
      <SheetHeader kicker={cite.kicker || `Source ${cite.n}`} title={cite.label} onClose={onClose}>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badges c={cite} />
          {cite.book_title && <span className="rounded-full bg-ink-800 px-2.5 py-0.5 font-ui text-[11px] text-parchment-300">{cite.book_title}</span>}
        </div>
        {cite.grades && <div className="font-ui text-xs text-parchment-400">Grade: {cite.grades}</div>}
      </SheetHeader>
      <div className="flex-1 overflow-y-auto overscroll-contain px-5 py-5">
        {cite.arabic && (
          <p dir="rtl" lang="ar" className="mb-5 border-b border-ink-700 pb-5 text-right font-serif text-2xl leading-loose text-gold-200">
            {cite.arabic}
          </p>
        )}
        <div className="whitespace-pre-wrap font-body text-[1.2rem] leading-relaxed text-parchment/90">
          {err ? <span className="font-ui text-sm text-red-700">{err}</span>
            : chunk ? clean(chunk.text) : <span className="font-ui text-sm text-parchment-400">Loading…</span>}
        </div>
      </div>
      <footer className="pb-safe flex gap-2.5 border-t border-ink-700 px-4 pt-3">
        <button onClick={copy} className="h-12 flex-1 rounded-full border border-ink-600 font-ui text-sm font-medium text-parchment">
          {copied ? "Copied" : "Copy reference"}
        </button>
        {cite.book_reader_url && (
          <a href={cite.book_reader_url} target="_blank" rel="noreferrer"
            className="flex h-12 flex-1 items-center justify-center rounded-full bg-gold-400 font-ui text-sm font-semibold text-ink-950">
            Open in Book Reader
          </a>
        )}
      </footer>
    </Sheet>
  );
}

const Field = ({ label, children }) => (
  <label className="block">
    <span className="mb-1.5 block font-ui text-[11px] font-semibold uppercase tracking-[0.12em] text-parchment-400">{label}</span>
    {children}
  </label>
);
const selectCls = "h-12 w-full rounded-2xl border border-ink-600 bg-ink-850 px-3.5 font-ui text-base text-parchment focus:border-gold-400/70 focus:outline-none";

function CodeScreen({ onDone }) {
  const [code, setCode] = useState("");
  const [err, setErr] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    store.set(CODE_KEY, code.trim());
    try { await api("models"); onDone(); } catch { setErr("That code didn't work. Check NOOR_ACCESS_CODE in your .env."); }
  };
  return (
    <div className="flex h-[100dvh] items-center justify-center bg-ink-950 px-6">
      <form onSubmit={submit} className="w-full max-w-sm space-y-5 text-center">
        <div className="flex justify-center"><Logo size={48} /></div>
        <h1 className="font-serif text-4xl text-parchment">Noor</h1>
        <p className="font-ui text-sm text-parchment-300">Enter your access code. This device will remember it.</p>
        <label htmlFor="code" className="sr-only">Access code</label>
        <input id="code" type="password" value={code} onChange={(e) => setCode(e.target.value)} autoFocus
          className="h-14 w-full rounded-full border border-ink-600 bg-ink-850 px-5 text-center font-ui text-lg text-parchment focus:border-gold-400/70 focus:outline-none" />
        {err && <p role="alert" className="font-ui text-sm text-red-700">{err}</p>}
        <button className="h-14 w-full rounded-full bg-gold-400 font-ui font-semibold text-ink-950">Unlock</button>
      </form>
    </div>
  );
}

function Thinking() {
  const [s, setS] = useState(0);
  useEffect(() => { const t = setInterval(() => setS((x) => x + 1), 1000); return () => clearInterval(t); }, []);
  return (
    <div className="flex items-center gap-3 font-ui text-sm text-gold-400/80" role="status">
      <span className="flex gap-1">
        {[0, 1, 2].map((i) => <span key={i} className="h-1.5 w-1.5 animate-pulse rounded-full bg-gold-400" style={{ animationDelay: `${i * 180}ms` }} />)}
      </span>
      Searching your sources{s >= 3 ? ` · ${s} s` : "…"}
    </div>
  );
}

// ---- tabs --------------------------------------------------------------------------------------
function AskHome({ onAsk, daily, go }) {
  return (
    <div className="flex min-h-full flex-col justify-center gap-7 px-6 py-8">
      <div>
        <p className="mb-2.5 font-ui text-xs font-medium uppercase tracking-[0.14em] text-gold-400">Assalamu alaikum</p>
        <h1 className="font-serif text-[2.35rem] font-normal leading-[1.12] text-parchment">What do your sources say about…</h1>
      </div>
      <div className="flex flex-col gap-2.5">
        {SUGGESTIONS.map(([label, q]) => (
          <button key={q} onClick={() => onAsk(q)}
            className="flex min-h-[52px] items-center justify-between rounded-2xl border border-ink-700 bg-ink-900 px-4 py-3.5 text-left font-ui text-[15px] text-parchment-200 active:bg-ink-850">
            {label}<span className="text-parchment-500"><Icon d={I.arrow} size={18} /></span>
          </button>
        ))}
      </div>
      {daily && (
        <button onClick={() => go("daily")} className="rounded-[18px] border border-ink-600 bg-gradient-to-b from-ink-850 to-ink-900 p-4 text-left">
          <span className="mb-1.5 block font-ui text-[11px] font-semibold uppercase tracking-[0.12em] text-parchment-400">Today's reflection</span>
          <span className="block font-serif text-[17px] italic leading-snug text-parchment-200">{daily.prompt}</span>
        </button>
      )}
      <p className="font-ui text-xs leading-relaxed text-parchment-500">{DISCLAIMER}</p>
    </div>
  );
}

const TabHeader = ({ title, children }) => (
  <header className="flex items-end justify-between px-1 pb-3.5 pt-2">
    <h1 className="font-serif text-[2.1rem] font-normal text-parchment">{title}</h1>
    {children}
  </header>
);
const Empty = ({ children }) => <p className="px-4 pt-12 text-center font-ui text-sm leading-relaxed text-parchment-400">{children}</p>;
const stripCites = (t) => t.replace(/\s*\[\d+(?:,\s*\d+)*\]/g, "");

function HistoryTab({ history, onOpen, onClear }) {
  return (
    <div className="px-4 pb-6">
      <TabHeader title="History">
        {history.length > 0 && (
          <button onClick={onClear} className="flex h-9 items-center rounded-full border border-ink-600 px-3.5 font-ui text-[13px] font-medium text-parchment-300">Clear</button>
        )}
      </TabHeader>
      {history.length === 0
        ? <Empty>Answers you get are kept here, on this device only.</Empty>
        : (
          <div className="flex flex-col gap-2">
            {history.map((h) => (
              <button key={h.at} onClick={() => onOpen(h)}
                className="flex min-h-[56px] flex-col gap-1 rounded-2xl border border-ink-700 bg-ink-900 px-4 py-3 text-left active:bg-ink-850">
                <span dir="auto" className="font-serif text-[17px] leading-snug text-parchment">{h.q}</span>
                <span className="font-ui text-xs text-parchment-500">
                  {new Date(h.at).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}
                  {h.d.citations?.length ? ` · ${h.d.citations.length} source${h.d.citations.length === 1 ? "" : "s"}` : ""}
                </span>
              </button>
            ))}
          </div>
        )}
    </div>
  );
}

function SavedTab({ onOpen, onExport }) {
  const [notes, setNotes] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("notes").then((d) => setNotes(d.notes)).catch((e) => setErr(e.message)); }, []);
  return (
    <div className="px-4 pb-6">
      <TabHeader title="Saved">
        <button onClick={onExport}
          className="flex h-9 items-center rounded-full border border-ink-600 px-3.5 font-ui text-[13px] font-medium text-parchment-200">Export .md</button>
      </TabHeader>
      {err && <p className="px-1 font-ui text-sm text-red-700">{err}</p>}
      {notes && notes.length === 0 && <Empty>Nothing saved yet. Tap <b>Save</b> under an answer to keep it here.</Empty>}
      <div className="flex flex-col gap-2.5">
        {notes?.map((n) => (
          <button key={n.id} onClick={() => onOpen(n)}
            className="flex flex-col gap-2 rounded-[18px] border border-ink-700 bg-ink-900 p-4 text-left active:bg-ink-850">
            <span dir="auto" className="font-serif text-[19px] leading-snug text-gold-200">{n.question}</span>
            <span dir="auto" className="line-clamp-2 font-ui text-sm leading-snug text-parchment-300">{stripCites(n.answer)}</span>
            <span className="font-ui text-xs text-parchment-500">
              {n.citations.length} source{n.citations.length === 1 ? "" : "s"} · {n.ts.slice(0, 10)}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

function DailyTab({ daily, err, onCite }) {
  if (err) return <Empty>{err}</Empty>;
  if (!daily) return <Empty>Loading…</Empty>;
  const c = { ...daily.citation, text: daily.text, kicker: "Today's passage" };
  const when = new Date(`${daily.date}T12:00:00`).toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
  return (
    <div className="space-y-6 px-6 pb-8 pt-2">
      <header>
        <p className="font-ui text-xs font-medium uppercase tracking-[0.14em] text-gold-400">{when}</p>
        <h1 className="mt-1 font-serif text-[2.1rem] font-normal text-parchment">Daily reflection</h1>
      </header>
      <article className="rounded-[20px] border border-ink-700 bg-ink-900 p-5">
        <p dir="auto" className="line-clamp-[12] whitespace-pre-wrap font-body text-[1.15rem] leading-relaxed text-parchment/90">{clean(daily.text)}</p>
        <button onClick={() => onCite(c)} className="mt-4 min-h-[44px] text-left font-ui text-sm font-medium text-gold-400">{daily.citation.label} →</button>
      </article>
      <div className="rounded-[20px] border border-gold-400/25 bg-gold-400/5 p-5">
        <p className="mb-2 font-ui text-[11px] font-semibold uppercase tracking-[0.12em] text-gold-400">Sit with this</p>
        <p className="font-serif text-xl italic leading-snug text-gold-200">{daily.prompt}</p>
      </div>
    </div>
  );
}

// F10: voice input through the browser's speech recognition (Chrome on Android supports it).
const Speech = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);

const TABS = [["ask", "Ask", I.ask], ["history", "History", I.history], ["saved", "Saved", I.saved], ["daily", "Daily", I.daily]];
const tabFromHash = () => (TABS.some(([t]) => `#${t}` === window.location.hash) ? window.location.hash.slice(1) : "ask");

// ---- app ---------------------------------------------------------------------------------------
export default function App() {
  const prefs0 = useRef(store.get(PREFS_KEY, {})).current;
  const [locked, setLocked] = useState(false);
  const [tab, setTab] = useState(tabFromHash);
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
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [history, setHistory] = useState(() => store.get(HISTORY_KEY, []));
  const [installEvt, setInstallEvt] = useState(null);
  const [listening, setListening] = useState(false);
  const [offline, setOffline] = useState(false);
  const [daily, setDaily] = useState(null);
  const [dailyErr, setDailyErr] = useState("");
  const scroller = useRef(null);
  const end = useRef(null);
  const retry = useRef(null);

  useEffect(() => { store.set(PREFS_KEY, { model, madhhab, voiceLang }); }, [model, madhhab, voiceLang]);
  useEffect(() => {
    const onHash = () => setTab(tabFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  useEffect(() => { scroller.current?.scrollTo(0, 0); }, [tab]);

  const loadModels = () => api("models").then((d) => {
    setModels(d.models); setMadhhabs(d.madhhabs || []);
    setModel((cur) => cur && d.models.some((x) => x.id === cur && x.available) ? cur : d.default);
    if (prefs0.madhhab === undefined) setMadhhab(d.default_madhhab || "");
    setOffline(false); setLocked(false);
    api("daily").then(setDaily).catch((e) => setDailyErr(e.message));
  });

  // Reach the PC. The API can still be starting, or the PC can be asleep: retry for ~30 s.
  const connect = useCallback(() => {
    clearTimeout(retry.current);
    let tries = 0;
    const load = () => loadModels().catch((e) => {
      if (e instanceof NeedCode) return setLocked(true);
      setOffline(true);
      if (++tries < 15) retry.current = setTimeout(load, 2000);
    });
    load();
  }, []);

  useEffect(() => {
    connect();
    const onPrompt = (e) => { e.preventDefault(); setInstallEvt(e); };
    window.addEventListener("beforeinstallprompt", onPrompt);
    return () => { clearTimeout(retry.current); window.removeEventListener("beforeinstallprompt", onPrompt); };
  }, [connect]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages, busy]);

  // Shareable links: ?q=<question> asks it on load; &cite=<n> also opens that source.
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    const q = p.get("q");
    if (!q) return;
    ask(q).then((d) => {
      const c = d?.citations?.find((x) => x.n === Number(p.get("cite")));
      if (c) setCite(c);
    });
  }, []);

  const go = (t) => { window.location.hash = t === "ask" ? "" : t; setTab(t); };

  function remember(q, d) {   // F9: history stays on this device (last 100 answers)
    setHistory((h) => {
      const next = [{ q, d, at: Date.now() }, ...h.filter((x) => x.q !== q)].slice(0, 100);
      store.set(HISTORY_KEY, next);
      return next;
    });
  }

  async function ask(q) {
    go("ask");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", text: q }]);
    try {
      const d = await api("ask", { question: q, model: model || undefined, conversation_id: conversation, madhhab: madhhab || "" });
      setOffline(false);
      setConversation(d.conversation_id);
      setMessages((m) => [...m, { role: "assistant", ...d }]);
      if (!d.refused) remember(q, d);
      return d;
    } catch (err) {
      if (err instanceof NeedCode) { setLocked(true); setMessages((m) => m.slice(0, -1)); return; }
      const unreachable = err instanceof TypeError;     // fetch itself failed: PC off or Tailscale down
      if (unreachable) setOffline(true);
      setMessages((m) => [...m, { role: "assistant", error: !navigator.onLine
        ? "You're offline. Connect to the internet and Tailscale, then try again."
        : unreachable ? "Can't reach Noor on your PC." : `Error: ${err.message}` }]);
    } finally { setBusy(false); }
  }

  function send(e) {
    e.preventDefault();
    const q = input.trim();
    if (!q || busy) return;
    setInput("");
    document.activeElement?.blur?.();                 // drop the phone keyboard so the answer is visible
    ask(q);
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

  function newChat() { setMessages([]); setConversation(null); go("ask"); }

  // History and saved answers reopen as a read-only thread.
  function openPast(q, d, fromSaved) {
    setMessages([{ role: "user", text: q }, { role: "assistant", refused: false, ...d, fromSaved }]);
    setConversation(null);
    go("ask");
  }

  const [updating, setUpdating] = useState(false);
  const [updateMsg, setUpdateMsg] = useState("");
  // Pull the newest code on the PC, then drop the cached app so this device loads the new build.
  async function getUpdate() {
    setUpdating(true); setUpdateMsg("");
    try {
      const r = await api("update", {});
      if (!r.updated) setUpdateMsg("You already have the latest version.");
      else setUpdateMsg(`Updated: ${r.commits.slice(0, 3).join("; ")}${r.commits.length > 3 ? "…" : ""}`
        + (r.restart_needed ? " Restart Noor on your PC to finish." : " Reloading…"));
      if (r.updated && !r.restart_needed) {
        if ("caches" in window) await Promise.all((await caches.keys()).map((k) => caches.delete(k)));
        const reg = await navigator.serviceWorker?.getRegistration();
        await reg?.update().catch(() => {});
        setTimeout(() => location.reload(), 1200);
      }
    } catch (e) {
      if (e instanceof NeedCode) setLocked(true); else setUpdateMsg(`Update failed: ${e.message}`);
    } finally { setUpdating(false); }
  }

  async function exportNotes() {
    const r = await fetch("/api/notes/export", { headers: { "X-Noor-Code": store.get(CODE_KEY, "") } }).catch(() => null);
    if (!r?.ok) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await r.blob()); a.download = "noor-notebook.md"; a.click();
  }

  if (locked) return <CodeScreen onDone={() => { setLocked(false); connect(); }} />;

  const inThread = tab === "ask" && messages.length > 0;
  const shortModel = (model || "model").replace(/^ollama:/, "");

  return (
    <div className="flex h-[100dvh] flex-col bg-ink-950 md:items-center">
      <div className="relative flex h-full w-full flex-col overflow-hidden md:max-w-2xl md:border-x md:border-ink-800">
        <div aria-hidden="true" className="pointer-events-none absolute -top-36 left-1/2 h-[360px] w-[520px] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,rgba(217,119,87,0.10),transparent)]" />

        <header className={`pt-safe relative flex items-center justify-between gap-2 px-4 pb-2 ${inThread ? "border-b border-ink-800" : ""}`}>
          <button onClick={newChat} className="flex min-h-[44px] items-center gap-2.5 px-1" aria-label="Noor home">
            <Logo />
            <span className="font-serif text-2xl font-medium tracking-wide text-parchment">Noor</span>
          </button>
          <div className="flex items-center gap-0.5">
            <button onClick={() => setSettingsOpen(true)} aria-label={`Model ${shortModel}. Open settings`}
              className="flex h-9 max-w-[9.5rem] items-center gap-1.5 rounded-full border border-ink-600 bg-ink-900 px-3 font-ui text-xs font-medium text-parchment-300">
              <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${offline ? "bg-red-500" : "bg-sage"}`} aria-hidden="true" />
              <span className="truncate">{shortModel}</span>
            </button>
            {inThread && (
              <button onClick={newChat} aria-label="New chat" className="flex h-11 w-11 items-center justify-center text-parchment-300">
                <Icon d={I.plus} size={20} w={2} />
              </button>
            )}
            <button onClick={() => setSettingsOpen(true)} aria-label="Settings" className="flex h-11 w-11 items-center justify-center text-parchment-300">
              <Icon d={I.gear} size={20} />
            </button>
          </div>
        </header>

        {offline && (
          <div role="alert" className="relative mx-4 mb-1 flex items-center justify-between gap-3 rounded-2xl border border-red-400/30 bg-red-500/10 px-4 py-2.5 font-ui text-[13px] text-red-900">
            <span>Can't reach Noor. Is the PC on, with Noor started and Tailscale connected?</span>
            <button onClick={connect} className="h-9 shrink-0 rounded-full bg-red-600/10 px-3 font-medium">Retry</button>
          </div>
        )}

        <main ref={scroller} className="relative flex-1 overflow-y-auto overscroll-contain">
          {tab === "ask" && (messages.length === 0
            ? <AskHome onAsk={ask} daily={daily} go={go} />
            : (
              <div className="space-y-6 px-5 py-5">
                {messages.map((m, i) => <Message key={i} m={m} question={messages[i - 1]?.text} onCite={setCite} />)}
                {busy && <Thinking />}
                <div ref={end} />
              </div>
            ))}
          {tab === "history" && (
            <HistoryTab history={history} onOpen={(h) => openPast(h.q, h.d, false)}
              onClear={() => { setHistory([]); store.set(HISTORY_KEY, []); }} />
          )}
          {tab === "saved" && <SavedTab onExport={exportNotes} onOpen={(n) => openPast(n.question, { answer: n.answer, citations: n.citations }, true)} />}
          {tab === "daily" && <DailyTab daily={daily} err={dailyErr} onCite={setCite} />}
        </main>

        {tab === "ask" && (
          <form onSubmit={send} className={`relative px-4 pb-3 pt-2 ${inThread ? "border-t border-ink-800 bg-ink-925" : ""}`}>
            <div className="flex min-h-[54px] items-center gap-1 rounded-full border border-ink-600 bg-ink-850 py-1 pl-5 pr-1 focus-within:border-gold-400/70">
              <label htmlFor="question" className="sr-only">Your question</label>
              <input id="question" value={input} onChange={(e) => setInput(e.target.value)} dir="auto"
                placeholder={listening ? "Listening…" : conversation ? "Ask a follow-up…" : "Ask your sources…"}
                autoComplete="off" enterKeyHint="send"
                className="min-w-0 flex-1 bg-transparent font-ui text-base text-parchment placeholder:text-parchment-500 focus:outline-none" />
              {Speech && (
                <button type="button" onClick={listen} aria-label="Ask by voice" aria-pressed={listening}
                  className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full ${listening ? "animate-pulse bg-gold-400/15 text-gold-300" : "text-parchment-300"}`}>
                  <Icon d={I.mic} size={20} />
                </button>
              )}
              <button disabled={busy || !input.trim()} aria-label="Ask"
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-gold-400 text-ink-950 disabled:opacity-35">
                <Icon d={I.up} size={18} w={2.2} />
              </button>
            </div>
          </form>
        )}

        <nav aria-label="Main" className="pb-safe relative grid grid-cols-4 border-t border-ink-800 bg-ink-925 px-2 pt-1.5">
          {TABS.map(([t, label, d]) => (
            <button key={t} onClick={() => go(t)} aria-current={tab === t ? "page" : undefined}
              className={`flex min-h-[48px] flex-col items-center justify-center gap-1 font-ui text-[11px] font-medium ${tab === t ? "text-gold-400" : "text-parchment-500"}`}>
              <Icon d={d} />{label}
            </button>
          ))}
        </nav>
      </div>

      {cite && <SourceSheet cite={cite} onClose={() => setCite(null)} />}

      {settingsOpen && (
        <Sheet label="Settings" onClose={() => setSettingsOpen(false)}>
          <SheetHeader kicker="Noor" title="Settings" onClose={() => setSettingsOpen(false)} />
          <div className="pb-safe flex-1 space-y-5 overflow-y-auto px-5 py-5">
            <Field label="Model">
              <select value={model} onChange={(e) => setModel(e.target.value)} className={selectCls}>
                {models.map((m) => (
                  <option key={m.id} value={m.id} disabled={!m.available}>{m.label}{m.available ? "" : " (needs key)"}</option>
                ))}
              </select>
            </Field>
            <Field label="School of law to lead with">
              <select value={madhhab} onChange={(e) => setMadhhab(e.target.value)} className={selectCls}>
                <option value="">None: show each school's position</option>
                {madhhabs.map((x) => <option key={x} value={x}>{x[0].toUpperCase() + x.slice(1)}</option>)}
              </select>
            </Field>
            {Speech && (
              <Field label="Voice input language">
                <select value={voiceLang} onChange={(e) => setVoiceLang(e.target.value)} className={selectCls}>
                  <option value="en-US">English</option>
                  <option value="ar-SA">Arabic</option>
                </select>
              </Field>
            )}
            <div className="flex flex-col gap-2.5 pt-1 font-ui text-sm font-medium">
              {installEvt && (
                <button onClick={() => { installEvt.prompt(); setInstallEvt(null); }}
                  className="h-12 rounded-full bg-gold-400 font-semibold text-ink-950">Install app</button>
              )}
              <button onClick={getUpdate} disabled={updating}
                className="h-12 rounded-full border border-gold-400/70 text-gold-400 disabled:opacity-50">
                {updating ? "Getting the latest update…" : "Get latest update"}</button>
              {updateMsg && <p role="status" className="px-1 text-xs leading-relaxed text-parchment-300">{updateMsg}</p>}
              <button onClick={exportNotes} className="h-12 rounded-full border border-ink-600 text-parchment">Export saved answers</button>
              <button onClick={() => { store.set(CODE_KEY, ""); setSettingsOpen(false); setLocked(true); }}
                className="h-12 rounded-full border border-ink-600 text-parchment">Change access code</button>
            </div>
            <p className="font-ui text-xs leading-relaxed text-parchment-500">{DISCLAIMER}</p>
          </div>
        </Sheet>
      )}
    </div>
  );
}
