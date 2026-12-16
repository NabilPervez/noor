"""Noor v2 sources: tafsir (Sprint 9), Arabic Quran text (Sprint 9/11) and duas (Sprint 10).

Raw downloads go to data/sources/ (git-ignored), like the Quran and hadith in sources.py.

- Tafsir: spa5k/tafsir_api on GitHub, one JSON per surah. Default Ibn Kathir (abridged, English).
- Arabic Quran: fawazahmed0 quran-api, Uthmani Hafs text, joined to each ayah.
- Duas (Hisnul Muslim, "Fortress of the Muslim"): the hisnmuslim.com API (full English book) when
  reachable, else the open hisnulMuslimDB XML (partial, 64 duas). Both keep the Arabic.
"""
from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterator

import httpx

from ingest.reader import Block, Chapter

TAFSIR_BASE = "https://raw.githubusercontent.com/spa5k/tafsir_api/main/tafsir"
TAFSIRS = {  # short name -> (spa5k slug, display title)
    "ibnkathir": ("en-tafisr-ibn-kathir", "Tafsir Ibn Kathir (abridged)"),
    "jalalayn": ("en-al-jalalayn", "Tafsir al-Jalalayn"),
}
QURAN_ARABIC = "ara-quranuthmanihaf"
HISN_API = "https://www.hisnmuslim.com/api/en/husn_en.json"
HISN_XML = "https://raw.githubusercontent.com/khalid-hussain/hisnulMuslimDB/master/hisnul.xml"
HISN_TITLE = "Fortress of the Muslim (Hisnul Muslim)"
TAFSIR_SOURCE = "spa5k/tafsir_api"


def _get(url: str, timeout: float = 60, tries: int = 5) -> httpx.Response:
    """GET with retries: tafsir is 114 requests, and one dropped connection must not stop the pull."""
    for attempt in range(tries):
        try:
            r = httpx.get(url, timeout=timeout, follow_redirects=True)
            if r.status_code < 500:
                r.raise_for_status()
                return r
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            if e.response.status_code < 500 or attempt == tries - 1:
                raise
        except httpx.TransportError:
            if attempt == tries - 1:
                raise
        time.sleep(min(2 ** attempt, 20))
    raise RuntimeError("unreachable")


# ---------------------------------------------------------------- tafsir
def pull_tafsir(name: str, dest: Path, surahs=range(1, 115)) -> Path:
    slug = TAFSIRS[name][0]
    out = {}
    for s in surahs:
        body = _get(f"{TAFSIR_BASE}/{slug}/{s}.json").json()
        out[str(s)] = body if isinstance(body, list) else body.get("ayahs", [])     # a bare list per surah
    p = dest / f"tafsir-{name}.json"
    p.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return p


def tafsir_chapters(name: str, data: dict) -> Iterator[Chapter]:
    """One chapter per surah; one block per ayah. Commentary repeated for a group of ayahs is kept once,
    on the first ayah of the group (the citation still points at that ayah)."""
    title = TAFSIRS[name][1]
    for s, ayahs in sorted(data.items(), key=lambda kv: int(kv[0])):
        blocks, prev = [], None
        for a in sorted(ayahs, key=lambda x: int(x.get("ayah", 0))):
            text = (a.get("text") or "").strip()
            if not text or text == prev:
                continue
            prev = text
            blocks.append(Block(t="tafsir", text=text, index=len(blocks), ref=f"{int(s)}:{int(a['ayah'])}"))
        if blocks:
            yield Chapter(book_id=f"tafsir-{name}", book_title=title, author="", chapter_id=f"{int(s):03d}",
                          chapter_title=f"Surah {int(s)}", blocks=blocks, kind="tafsir")


# ---------------------------------------------------------------- Arabic Quran
def quran_arabic_map(edition: dict) -> dict[str, str]:
    return {f"{int(v['chapter'])}:{int(v['verse'])}": v["text"].strip() for v in edition.get("quran", [])}


# ---------------------------------------------------------------- duas
def _loose_json(r: httpx.Response):
    """hisnmuslim.com JSON has a BOM and, in places, raw tabs or newlines inside strings."""
    return json.loads(r.content.decode("utf-8-sig"), strict=False)


def pull_duas(dest: Path) -> Path:
    """Full English Hisnul Muslim from hisnmuslim.com, or the partial open XML as a fallback."""
    p = dest / "duas-hisn.json"
    try:
        index = _loose_json(_get(HISN_API, 30))
        chapters = []
        for ch in _first_list(index):
            url = ch.get("TEXT") or ch.get("text")
            try:     # one malformed chapter must not throw away the other 131
                body = _loose_json(_get(url.replace("http://", "https://"), 30)) if url else {}
            except ValueError:
                continue
            chapters.append({"id": ch.get("ID") or ch.get("id"), "title": ch.get("TITLE") or ch.get("title"),
                             "duas": _first_list(body)})
        data = {"format": "hisnmuslim-api", "chapters": chapters}
    except (httpx.HTTPError, ValueError, AttributeError):
        data = {"format": "hisnul-xml", "xml": _get(HISN_XML).text}
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def _first_list(obj) -> list:
    """The API wraps lists in a one-key object ({"English": [...]}, {"<title>": [...]})."""
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for v in obj.values():
            if isinstance(v, list):
                return v
    return []


def _k(d: dict, *names: str) -> str:
    for n in names:
        for key in (n, n.upper(), n.lower()):
            if d.get(key):
                return str(d[key]).strip()
    return ""


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def dua_records(data: dict) -> list[dict]:
    """Normalise either format to [{group, group_title, n, arabic, translit, translation, reference, repeat}]."""
    out = []
    if data.get("format") == "hisnul-xml":
        root = ET.fromstring(data["xml"].encode("utf-8"))
        for g in root.iter("group"):
            t = g.find("title")
            gtitle = _clean("".join(t.itertext())) if t is not None else ""
            for n, d in enumerate(g.findall("dua"), 1):
                txt = lambda tag: _clean("".join(d.find(tag).itertext())) if d.find(tag) is not None else ""
                out.append({"group": int(g.get("id")), "group_title": gtitle, "n": n, "arabic": txt("arabic"),
                            "translit": "", "translation": txt("translation"), "reference": txt("reference"),
                            "repeat": ""})
        return out
    for ch in data.get("chapters", []):
        for n, d in enumerate(ch.get("duas", []), 1):
            out.append({"group": int(ch.get("id") or 0), "group_title": _clean(ch.get("title") or ""), "n": n,
                        "arabic": _clean(_k(d, "ARABIC_TEXT", "arabic")),
                        "translit": _clean(_k(d, "LANGUAGE_ARABIC_TRANSLATED_TEXT", "transliteration")),
                        "translation": _clean(_k(d, "TRANSLATED_TEXT", "translation")),
                        "reference": _clean(_k(d, "REFERENCE", "reference")), "repeat": _k(d, "REPEAT", "repeat")})
    return out


def dua_chapters(data: dict) -> Iterator[Chapter]:
    groups: dict[int, list[dict]] = {}
    for r in dua_records(data):
        if r["translation"] or r["arabic"]:
            groups.setdefault(r["group"], []).append(r)
    for gid, rows in sorted(groups.items()):
        title = rows[0]["group_title"] or f"Chapter {gid}"
        blocks = []
        for r in rows:
            parts = [f"Dua for: {title}.", r["translation"]]
            if r["translit"]:
                parts.append(f"Transliteration: {r['translit']}")
            if r["repeat"] and r["repeat"] not in ("1", "0"):
                parts.append(f"Say it {r['repeat']} times.")
            if r["reference"]:
                parts.append(f"Reference: {r['reference']}")
            blocks.append(Block(t="dua", text=" ".join(p for p in parts if p), index=len(blocks),
                                ref=f"{gid}-{r['n']}", arabic=r["arabic"] or None))
        yield Chapter(book_id="hisn", book_title=HISN_TITLE, author="Sa'id al-Qahtani", chapter_id=f"{gid:03d}",
                      chapter_title=title, blocks=blocks, kind="dua")


# ---------------------------------------------------------------- read everything pulled
def read_v2_sources(src_dir: Path) -> Iterator[Chapter]:
    for name in TAFSIRS:
        p = src_dir / f"tafsir-{name}.json"
        if p.exists():
            yield from tafsir_chapters(name, json.loads(p.read_text(encoding="utf-8")))
    p = src_dir / "duas-hisn.json"
    if p.exists():
        yield from dua_chapters(json.loads(p.read_text(encoding="utf-8")))
