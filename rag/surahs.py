"""Surah names -> numbers, so "Surah Al-Ikhlas" searches Surah 112 (its verses and tafsir).

Names are the standard transliterations (as in the fawazahmed0 Quran API's info.json). Matching folds
spelling variants: Yaseen/Yasin, Al-Ikhlaas/Ikhlas, Al-Baqara/Baqarah, An-Noor/Nur.
"""
from __future__ import annotations

import re

from rag.store import fold

NAMES = [
    "Al-Faatiha", "Al-Baqara", "Aal-i-Imraan", "An-Nisaa", "Al-Maaida", "Al-An'aam", "Al-A'raaf", "Al-Anfaal",
    "At-Tawba", "Yunus", "Hud", "Yusuf", "Ar-Ra'd", "Ibrahim", "Al-Hijr", "An-Nahl",
    "Al-Israa", "Al-Kahf", "Maryam", "Taa-Haa", "Al-Anbiyaa", "Al-Hajj", "Al-Muminoon", "An-Noor",
    "Al-Furqaan", "Ash-Shu'araa", "An-Naml", "Al-Qasas", "Al-Ankaboot", "Ar-Room", "Luqman", "As-Sajda",
    "Al-Ahzaab", "Saba", "Faatir", "Yaseen", "As-Saaffaat", "Saad", "Az-Zumar", "Ghafir",
    "Fussilat", "Ash-Shura", "Az-Zukhruf", "Ad-Dukhaan", "Al-Jaathiya", "Al-Ahqaf", "Muhammad", "Al-Fath",
    "Al-Hujuraat", "Qaaf", "Adh-Dhaariyat", "At-Tur", "An-Najm", "Al-Qamar", "Ar-Rahmaan", "Al-Waaqia",
    "Al-Hadid", "Al-Mujaadila", "Al-Hashr", "Al-Mumtahana", "As-Saff", "Al-Jumu'a", "Al-Munaafiqoon", "At-Taghaabun",
    "At-Talaaq", "At-Tahrim", "Al-Mulk", "Al-Qalam", "Al-Haaqqa", "Al-Ma'aarij", "Nooh", "Al-Jinn",
    "Al-Muzzammil", "Al-Muddaththir", "Al-Qiyaama", "Al-Insaan", "Al-Mursalaat", "An-Naba", "An-Naazi'aat", "Abasa",
    "At-Takwir", "Al-Infitaar", "Al-Mutaffifin", "Al-Inshiqaaq", "Al-Burooj", "At-Taariq", "Al-A'laa", "Al-Ghaashiya",
    "Al-Fajr", "Al-Balad", "Ash-Shams", "Al-Lail", "Ad-Dhuhaa", "Ash-Sharh", "At-Tin", "Al-Alaq",
    "Al-Qadr", "Al-Bayyina", "Az-Zalzala", "Al-Aadiyaat", "Al-Qaari'a", "At-Takaathur", "Al-Asr", "Al-Humaza",
    "Al-Fil", "Quraish", "Al-Maa'un", "Al-Kawthar", "Al-Kaafiroon", "An-Nasr", "Al-Masad", "Al-Ikhlaas",
    "Al-Falaq", "An-Naas",
]

ARTICLE = re.compile(r"^(al|an|ar|as|ash|at|az|ad|adh|ath|aal)(?=[-\s]|$)[-\s]*")
SURAH = re.compile(r"\bsur(?:ah|at|a)\s+(\d{1,3}\b|(?:(?:al|an|ar|as|ash|at|az|ad|adh|ath|aal)[-\s])?[a-z'’]+(?:-[a-z'’]+)*)",
                   re.I)


def key(name: str) -> str:
    """A spelling-tolerant key: no article, letters only, doubled letters and long vowels folded."""
    s = ARTICLE.sub("", fold(name).strip())
    s = s.replace("ee", "i").replace("oo", "u")
    s = re.sub(r"[^a-z]", "", s)
    s = re.sub(r"(.)\1+", r"\1", s)
    return s[:-1] if len(s) > 3 and s.endswith("h") else s


BY_KEY = {key(n): i + 1 for i, n in enumerate(NAMES)}


def find_surah(question: str) -> int:
    """The surah a question names ("Surah Al-Ikhlas", "surat yasin", "surah 112"), or 0."""
    for m in SURAH.finditer(question):
        word = m.group(1)
        if word.isdigit():
            n = int(word)
            if 1 <= n <= 114:
                return n
            continue
        n = BY_KEY.get(key(word))
        if n:
            return n
    return 0
