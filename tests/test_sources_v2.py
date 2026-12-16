"""Noor v2 Sprint 8: graded hadith with Arabic matn and provenance metadata.

The Arabic fixture text is self-written for tests; it is not from any collection.
"""
from ingest.reader import Block, Chapter
from ingest.sources import COLLECTION_GRADE, HADITH, _grades, citation, hadith_chapters
from rag.chunk import chunk_chapter
from rag.features import grade_flag
from tests.conftest import fixture

ARABIC = {"hadiths": [
    {"hadithnumber": 1, "text": "نص تجريبي أول عن الصبر"},
    {"hadithnumber": 3, "text": "نص تجريبي ثالث عن الصدق"},
]}


def _chunks(arabic=None):
    HADITH.setdefault("sample", ("eng-sample", "Sample Collection", "Test Compiler"))
    chapters = list(hadith_chapters("sample", fixture("hadith-sample.json"), arabic))
    return [c for ch in chapters for c in chunk_chapter(ch)]


def test_arabic_matn_joined_on_hadith_number():
    chunks = _chunks(ARABIC)
    assert chunks[0].arabic == "نص تجريبي أول عن الصبر"
    assert chunks[1].arabic == ""                      # no Arabic for hadith 2: stays empty, not wrong
    assert chunks[2].arabic.endswith("الصدق")


def test_arabic_optional():
    assert all(c.arabic == "" for c in _chunks(None))


def test_provenance_metadata_on_every_chunk():
    m = _chunks(ARABIC)[0].metadata()
    assert m["source"] == "fawazahmed0/hadith-api"
    assert m["edition"] == "eng-sample"
    assert m["lang"] == "en" and m["madhhab"] == ""
    assert all(isinstance(v, (str, int, float)) for v in m.values())   # Chroma accepts only scalars


def test_two_sahihs_get_collection_grade_when_dataset_has_none():
    assert set(COLLECTION_GRADE) == {"bukhari", "muslim"}
    assert _grades("bukhari", {"grades": []}) == [{"name": "Collection", "grade": "Sahih (collection)"}]
    assert _grades("abudawud", {"grades": []}) == []   # never invent a grade for other books
    real = [{"name": "Al-Albani", "grade": "Daif"}]
    assert _grades("muslim", {"grades": real}) == real  # a real per-hadith grade always wins
    assert grade_flag("Collection: Sahih (collection)") is None


def test_new_collections_registered():
    for name in ("malik", "nawawi", "qudsi"):
        assert name in HADITH and HADITH[name][0] == f"eng-{name}"


def test_weak_hadith_still_flagged_in_citation():
    cite = citation(_chunks(ARABIC)[2].metadata())
    assert "Daif" in cite and grade_flag(_chunks()[2].grades) == "weak"


def test_hash_changes_when_grade_or_arabic_changes():
    def ch(**kw):
        return Chapter("b", "B", "", "001", "c", [Block(t="hadith", text="x", index=0, ref="1", **kw)], kind="hadith")
    base = ch().hash
    assert ch(grades=[{"grade": "Sahih"}]).hash != base
    assert ch(arabic="ن").hash != base


def test_get_retries_dropped_connections(monkeypatch):
    import httpx
    import ingest.v2sources as v2
    calls = []

    def fake_get(url, **kw):
        calls.append(url)
        if len(calls) < 3:
            raise httpx.ConnectError("connection reset")
        return httpx.Response(200, json={"ok": 1}, request=httpx.Request("GET", url))

    monkeypatch.setattr(v2.httpx, "get", fake_get)
    monkeypatch.setattr(v2.time, "sleep", lambda s: None)
    assert v2._get("https://x/1.json").json() == {"ok": 1} and len(calls) == 3


def test_get_does_not_retry_a_404(monkeypatch):
    import httpx
    import pytest
    import ingest.v2sources as v2
    calls = []

    def fake_get(url, **kw):
        calls.append(url)
        return httpx.Response(404, request=httpx.Request("GET", url))

    monkeypatch.setattr(v2.httpx, "get", fake_get)
    monkeypatch.setattr(v2.time, "sleep", lambda s: None)
    with pytest.raises(httpx.HTTPStatusError):
        v2._get("https://x/missing.json")
    assert len(calls) == 1


def test_one_bad_dua_chapter_does_not_drop_the_rest(monkeypatch, tmp_path):
    # hisnmuslim.com sends a BOM and raw tabs inside strings; one chapter was unreadable.
    import json
    import httpx
    import ingest.v2sources as v2
    pages = {
        v2.HISN_API: '﻿{"English": [{"ID": 1, "TITLE": "Travel", "TEXT": "http://h/1.json"},'
                     ' {"ID": 2, "TITLE": "Broken", "TEXT": "http://h/2.json"}]}',
        "https://h/1.json": '﻿{"Travel": [{"ID": 9, "TRANSLATED_TEXT": "tab\there"}]}',
        "https://h/2.json": "{not json",
    }

    def fake_get(url, **kw):
        return httpx.Response(200, content=pages[url].encode("utf-8"), request=httpx.Request("GET", url))

    monkeypatch.setattr(v2.httpx, "get", fake_get)
    data = json.loads(v2.pull_duas(tmp_path).read_text(encoding="utf-8"))
    assert data["format"] == "hisnmuslim-api"
    assert [c["title"] for c in data["chapters"]] == ["Travel"]
    assert data["chapters"][0]["duas"][0]["TRANSLATED_TEXT"] == "tab\there"
