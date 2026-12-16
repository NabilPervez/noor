"""F1 question router (v2). Picks an answer mode, a retrieval filter and per-question instructions.

Rule-based on purpose (PRD deviation, see SPRINTS.md): free, instant, deterministic and testable.
A misroute costs little because ask() falls back to unfiltered retrieval when the filtered one is weak.

Modes: dua (F2) | worship (F3) | quran (F4) | hadith (F5) | library (what is indexed) | general. Orthogonal flags:
handoff (F8: a personal ruling), lang "ar" (F6) and madhhab (F7).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from noor.config import MADHHABS
from rag.surahs import find_surah

AR_LETTER = re.compile(r"[ء-ي]")
LATIN = re.compile(r"[A-Za-z]")

DUA = re.compile(r"\b(dua|du'a|duaa|supplication|invocation|adhkar|dhikr|azkar|what (do|should) i say|"
                 r"what to say|what is said in|morning and evening|sayyid al-istighfar)\b|دعاء|أذكار|ذكر", re.I)
WORSHIP = re.compile(r"\b(how (do|to|should) (i|we|you) (pray|perform|make|do|break|pay|fast|offer)|"
                     r"step by step|wudu|ablution|ghusl|tayammum|rak'?ahs?|witr|tahajjud|janazah|"
                     r"istikhara prayer|sujud|sahw|forgetfulness|qibla|make up|missed (prayer|fast)|"
                     r"breaks? (the )?(fast|wudu)|invalidates?|zakat|nisab|fidya|hajj|umrah|ihram|itikaf|"
                     r"adhan|iqama|jumu'?ah|eid salah|prayer times?|salah|salat|prayers?|pray(ing)?|"
                     r"fast(s|ing)?|ramadan|suhoor|iftar|ashura|laylat al-qadr|duha|congregation)\b"
                     r"|وضوء|صلاة|زكاة|صيام", re.I)
QURAN = re.compile(r"\b(quran|qur'an|surah|sura|ayah|ayat|verse|tafsir|ayat al-kursi)\b|سورة|آية|القرآن", re.I)
HADITH = re.compile(r"\b(hadith|hadeeth|prophet (said|say)|did the prophet|sunnah of|narrat\w*|"
                    r"bukhari|muslim reported|qudsi)\b|حديث", re.I)
# F8: the reader's own situation + a ruling word -> general positions + "ask a scholar", never a verdict.
PERSONAL = re.compile(r"\b(i|i'm|my|me|am i|should i|can i|do i|is it ok for me|my (husband|wife|father|"
                      r"mother|son|daughter|boss|job|business))\b", re.I)
RULING = re.compile(r"\b(halal|haram|allowed|permissible|valid|invalid|divorced?|talaq|inheritance|estate|"
                    r"fatwa|ruling|sin|obligatory|must i|have to|vow|oath|mortgage|interest|riba|crypto|"
                    r"kafir|abortion|end my pregnancy|medication)\b", re.I)

# Questions about Noor's own library ("what books do you have?") are answered from the index catalogue.
LIBRARY = re.compile(r"\b(what'?s?|which|list|show|name)\b.{0,30}\b(books?|sources|library|collections?)\b"
                     r"(.{0,30}\b(you have|do you have|have you got|available|in (your|the|my) library|you know))?"
                     r"|\b(list|show)( me)?( all)?( (of )?(the|your))? (books|sources)\b"
                     r"|\bwhat('s| is) in (your|the|my) library\b|\bhow many (books|sources)\b", re.I)
ABOUT_A_TOPIC = re.compile(r"\b(say|says|said|mention\w*|talk\w*|discuss\w*|teach\w*|explain\w*|about|on)\b", re.I)

KINDS = {"dua": ["dua", "hadith"], "quran": ["quran", "tafsir"], "hadith": ["hadith"]}

INSTRUCTIONS = {
    "dua": ("Answer format: name the dua and the occasion, give its meaning in English, then its source "
            "reference. Do not write the Arabic or a transliteration yourself; the app shows the Arabic "
            "from the cited passage. If several duas fit, list up to three, each cited."),
    "worship": ("Answer format: numbered steps, each step cited. Keep each step to one sentence. "
                "Where the passages show the Sunni schools differ on a step, say so on that step, "
                "naming each school with its citation."),
    "quran": ("Answer format: the key verses first (reference and the translation's meaning, cited), "
              "then what the tafsir passages say about them, attributed to the tafsir by name."),
    "hadith": ("Answer format: quote or summarise the hadith with its collection and number, cited, "
               "and state its grade exactly as the passage gives it."),
    "general": "",
    "library": "",
}
DUA_MIN = 0.55
HANDOFF_NOTE = ("This sounds like a question about your own situation. Noor shares what the sources say in "
                "general; for a ruling on your case, please ask a qualified scholar.")


@dataclass
class Route:
    mode: str
    handoff: bool = False
    lang: str = "en"
    madhhab: str = ""
    surah: int = 0                 # a surah the question names: search only its verses and tafsir

    @property
    def where(self) -> dict | None:
        if self.surah:
            return {"$and": [{"kind": {"$in": KINDS["quran"]}}, {"chapter_id": f"{self.surah:03d}"}]}
        kinds = KINDS.get(self.mode)
        if not kinds:
            return None
        return {"kind": kinds[0]} if len(kinds) == 1 else {"kind": {"$in": kinds}}

    def instructions(self) -> str:
        parts = [INSTRUCTIONS[self.mode]]
        if self.handoff:
            parts.append("The reader is asking about their own situation. Do not give a verdict, a yes/no, "
                         "or a calculation for their case. Report the general positions in the passages, "
                         "attributed and cited, and end with one sentence advising them to ask a qualified "
                         "scholar about their case.")
        if self.madhhab:
            parts.append(f"The reader follows the {self.madhhab.title()} school. Where the passages state that "
                         "school's position, give it first, then the other schools' positions.")
        else:
            parts.append("Do not prefer one Sunni school; where the passages show different positions, give each.")
        if self.lang == "ar":
            parts.append("The question is in Arabic. Write the answer in clear Modern Standard Arabic. Keep the "
                         "citation IDs exactly as given (Latin letters).")
        return " ".join(p for p in parts if p)

    def key(self) -> str:
        """Part of the answer-cache key: same question + different madhhab = different answer."""
        return f"{self.mode}|{int(self.handoff)}|{self.lang}|{self.madhhab}|{self.surah}"

    def min_similarity(self, default: float) -> float:
        """The refusal gate. A named surah is on topic by definition, and dua passages carry a long
        transliteration that lowers their similarity; the model still answers NOT_FOUND if they don't fit."""
        if self.surah:
            return 0.0
        return min(default, DUA_MIN) if self.mode == "dua" else default


def language(question: str) -> str:
    ar, la = len(AR_LETTER.findall(question)), len(LATIN.findall(question))
    return "ar" if ar > la else "en"


def route(question: str, madhhab: str = "") -> Route:
    q = question.strip()
    if LIBRARY.search(q) and not ABOUT_A_TOPIC.search(q):
        return Route("library", lang=language(q))
    if DUA.search(q):
        mode = "dua"
    elif HADITH.search(q):
        mode = "hadith"
    elif QURAN.search(q):
        mode = "quran"
    elif WORSHIP.search(q):
        mode = "worship"
    else:
        mode = "general"
    handoff = bool(PERSONAL.search(q) and RULING.search(q)) or bool(re.search(r"\bfatwa\b", q, re.I))
    m = madhhab.strip().lower()
    surah = find_surah(q) if mode in ("quran", "general") else 0
    return Route("quran" if surah else mode, handoff, language(q), m if m in MADHHABS else "", surah)
