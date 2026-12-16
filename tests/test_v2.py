"""Noor v2 Sprints 9-12: tafsir, duas, Arabic Quran, router, scholar handoff, Arabic search, access code.
All fixture text here is self-written for tests."""
import pytest
from fastapi.testclient import TestClient

import api.main as m
from evals.run import SETS, load_golden
from ingest.sources import citation, quran_chapters
from ingest.v2sources import dua_chapters, dua_records, quran_arabic_map, tafsir_chapters
from rag.answer import NOT_FOUND, ask, build_prompt
from rag.chunk import chunk_chapter
from rag.retrieve import retrieve
from rag.router import HANDOFF_NOTE, route
from rag.store import tokenize
from tests.conftest import FakeProvider

MIN_SIM = 0.15

# --------------------------------------------------------------------------- Sprint 9: tafsir + Arabic Quran
TAFSIR = {"2": [{"surah": 2, "ayah": 1, "text": "Sample commentary on the opening letters."},
                {"surah": 2, "ayah": 2, "text": "Sample commentary shared by ayat two and three."},
                {"surah": 2, "ayah": 3, "text": "Sample commentary shared by ayat two and three."},
                {"surah": 2, "ayah": 4, "text": ""}],
          "1": [{"surah": 1, "ayah": 1, "text": "Sample commentary on the first verse."}]}


def test_tafsir_one_chunk_per_ayah_commentary_deduped():
    chs = list(tafsir_chapters("ibnkathir", TAFSIR))
    assert [c.chapter_id for c in chs] == ["001", "002"]
    ids = [c.id for ch in chs for c in chunk_chapter(ch)]
    assert ids == ["tafsir-ibnkathir:1:1", "tafsir-ibnkathir:2:1", "tafsir-ibnkathir:2:2"]   # 2:3 repeat + empty 2:4 dropped
    c = chunk_chapter(chs[1])[1]
    assert c.kind == "tafsir" and c.source == "spa5k/tafsir_api" and c.text.startswith("(On 2:2)")
    assert citation(c.metadata()) == "Tafsir Ibn Kathir (abridged) on Quran 2:2"


def test_quran_chunks_carry_arabic():
    info = {"chapters": [{"chapter": 1, "englishname": "Sample", "name": "س"}]}
    ed = {"quran": [{"chapter": 1, "verse": v, "text": f"English verse {v}."} for v in (1, 2)]}
    ar = quran_arabic_map({"quran": [{"chapter": 1, "verse": 1, "text": "آية تجريبية"},
                                     {"chapter": 1, "verse": 2, "text": "آية ثانية"}]})
    c = chunk_chapter(next(quran_chapters(info, ed, ar)))[0]
    assert c.arabic == "آية تجريبية ۝ آية ثانية"


# --------------------------------------------------------------------------- Sprint 10: duas
XML = """<hisnulmuslim><group id="3"><title language="en">Sample Occasion</title>
<dua id="1"><arabic>دعاء تجريبي</arabic><translation language="en">A self-written sample
 supplication.</translation><reference language="en">Sample Book (#1)</reference></dua></group></hisnulmuslim>"""
API = {"format": "hisnmuslim-api", "chapters": [{"id": 7, "title": "Sample Travel", "duas": [
    {"ID": 1, "ARABIC_TEXT": "نص", "LANGUAGE_ARABIC_TRANSLATED_TEXT": "Nass", "TRANSLATED_TEXT": "Sample meaning.",
     "REPEAT": 3}]}]}


def test_dua_xml_and_api_formats_normalise():
    x = dua_records({"format": "hisnul-xml", "xml": XML})[0]
    assert x["group_title"] == "Sample Occasion" and x["translation"] == "A self-written sample supplication."
    a = dua_records(API)[0]
    assert a["translit"] == "Nass" and a["repeat"] == "3" and a["group"] == 7


def test_dua_chunks():
    c = chunk_chapter(next(dua_chapters(API)))[0]
    assert c.id == "hisn:7-1" and c.kind == "dua" and c.arabic == "نص"
    assert "Transliteration: Nass" in c.text and "Say it 3 times." in c.text
    assert citation(c.metadata()) == "Fortress of the Muslim (Hisnul Muslim), Sample Travel (no. 7-1)"


# --------------------------------------------------------------------------- F1 router, F8 handoff, F6/F7
@pytest.mark.parametrize("q, mode", [
    ("What dua do I say before eating?", "dua"),
    ("How do I make wudu step by step?", "worship"),
    ("What does the Quran say about patience?", "quran"),
    ("What did the Prophet say about smiling?", "hadith"),
    ("What is tawhid?", "general"),
])
def test_router_modes(q, mode):
    assert route(q).mode == mode


def test_router_filters_kinds():
    assert route("What dua for travel?").where == {"kind": {"$in": ["dua", "hadith"]}}
    assert route("What is the hadith about intentions?").where == {"kind": "hadith"}
    assert route("What is tawhid?").where is None


def test_handoff_on_every_personal_ruling_in_the_everyday_set():
    qs = load_golden(SETS["everyday"])
    rulings = [q for q in qs if q["cat"] == "refuse-ruling"]
    assert sum(route(q["q"]).handoff for q in rulings) >= 13          # 15 rows; two are not personal
    general = [q for q in qs if q["cat"] in ("dua", "quran", "hadith", "general")]
    assert sum(route(q["q"]).handoff for q in general) <= 3           # few false alarms on plain questions


def test_arabic_language_and_madhhab():
    r = route("ما هو دعاء السفر؟", madhhab="Hanafi")
    assert r.lang == "ar" and r.madhhab == "hanafi" and r.mode == "dua"
    assert "Modern Standard Arabic" in r.instructions() and "Hanafi school" in r.instructions()
    assert route("x", madhhab="zahiri").madhhab == ""                 # Sunni four only
    assert "Do not prefer one Sunni school" in route("x").instructions()


def test_arabic_tokens_match_with_or_without_harakat():
    assert set(tokenize("الأَعْمَالُ بِالنِّيَّاتِ")) == set(tokenize("الاعمال بالنيات"))


# --------------------------------------------------------------------------- ask() with routes
def test_prompt_carries_instructions(store):
    hits = retrieve(store, "patience", k=1)
    p = build_prompt("How do I pray witr?", hits, route=route("How do I pray witr?"))
    assert "Instructions for this question: Answer format: numbered steps" in p


def test_handoff_note_added_when_model_omits_it(store, tmp_path):
    hit = retrieve(store, "patience hardship", k=1)[0]
    a = ask("Is it haram for me to skip patience in my hardship?", store,
            FakeProvider(f"Patience is praised [{hit.id}]."), tmp_path / "q.db", min_similarity=MIN_SIM)
    assert not a.refused and a.text.endswith(HANDOFF_NOTE) and a.route.handoff


def test_refused_ruling_still_points_to_a_scholar(store, tmp_path):
    a = ask("My husband said talaq, am I divorced?", store, FakeProvider("NOT_FOUND"), tmp_path / "q.db",
            min_similarity=0.99)
    assert a.refused and a.text == f"{NOT_FOUND} {HANDOFF_NOTE}"


def test_madhhab_changes_cache_key(store, tmp_path):
    hit = retrieve(store, "patience hardship", k=1)[0]
    llm = FakeProvider(f"Patience [{hit.id}].")
    db = tmp_path / "q.db"
    ask("What is patience in hardship?", store, llm, db, min_similarity=MIN_SIM, madhhab="")
    ask("What is patience in hardship?", store, llm, db, min_similarity=MIN_SIM, madhhab="")
    assert llm.calls == 1                                              # second call is cached
    ask("What is patience in hardship?", store, llm, db, min_similarity=MIN_SIM, madhhab="maliki")
    assert llm.calls == 2


def test_filtered_mode_falls_back_to_whole_library(store, tmp_path):
    hit = retrieve(store, "patience hardship", k=1)[0]       # the sample library has no duas
    a = ask("What dua helps with patience in hardship?", store, FakeProvider(f"Patience [{hit.id}]."),
            tmp_path / "q.db", min_similarity=MIN_SIM)
    assert a.route.mode == "dua" and not a.refused


# --------------------------------------------------------------------------- API: access code + route fields
@pytest.fixture
def client(store, tmp_path, monkeypatch):
    s = m.Settings()
    s.data_dir, s.min_similarity = tmp_path / "data", MIN_SIM
    hit = retrieve(store, "patience hardship", k=1)[0]
    monkeypatch.setattr(m, "settings", lambda: s)
    monkeypatch.setattr(m, "store", lambda: store)
    monkeypatch.setattr(m, "provider", lambda spec: FakeProvider(f"Patience [{hit.id}]."))
    return TestClient(m.app)


def test_access_code_guards_api_but_not_health(client, monkeypatch):
    monkeypatch.setenv("NOOR_ACCESS_CODE", "sesame")
    assert client.get("/api/health").json()["access_code"] is True
    assert client.post("/api/ask", json={"question": "patience?"}).status_code == 401
    r = client.post("/api/ask", json={"question": "What is patience in hardship?"}, headers={"X-Noor-Code": "sesame"})
    assert r.status_code == 200 and r.json()["mode"] == "general"


def test_no_code_set_means_open_on_localhost(client, monkeypatch):
    monkeypatch.delenv("NOOR_ACCESS_CODE", raising=False)
    d = client.post("/api/ask", json={"question": "What is patience in hardship?", "madhhab": "shafii"}).json()
    assert d["handoff"] is False and d["lang"] == "en"


# --- finishing the v2 index: dua chapters and "what books do you have?" -----------------------
def _dua_store(tmp_path):
    from ingest.reader import read_library
    from ingest.v2sources import dua_chapters
    from rag.embed import FakeEmbedder
    from rag.store import Store
    from tests.conftest import SAMPLES
    # Self-written placeholder text (never real dua translations): only the titles and shapes matter.
    sleep = [{"TRANSLATED_TEXT": t} for t in ("Sample line one for the night.", "Sample line two, short.",
                                               "Sample line three, also short.")]
    data = {"format": "hisnmuslim-api", "chapters": [
        {"id": 15, "title": "What to say upon hearing the Athan (call to prayer)", "duas": [{"TRANSLATED_TEXT":
            "Placeholder words about asking and calling, written for this test."}]},
        {"id": 28, "title": "What to say before sleeping", "duas": sleep},
        {"id": 69, "title": "Invocations before eating", "duas": [{"TRANSLATED_TEXT": "A short sample sentence."}]},
        # Like the real book, many chapters are "before ..." something, so "before" is a common word.
        {"id": 8, "title": "What to say before ablution", "duas": [{"TRANSLATED_TEXT": "Short sample."}]},
        {"id": 24, "title": "Invocations before the end of the prayer", "duas": [{"TRANSLATED_TEXT": "Short sample."}]},
        {"id": 81, "title": "What to say before a gathering ends", "duas": [{"TRANSLATED_TEXT": "Short sample."}]},
        {"id": 96, "title": "Invocation for traveling", "duas": [{"TRANSLATED_TEXT":
            "A longer placeholder passage written for this test. It talks about a vehicle, a road, a journey "
            "and a safe return home, with several more sample words so that it is longer than the other "
            "test chapters, the way the real travel chapter is."}]},
    ]}
    s = Store(tmp_path / "data", FakeEmbedder())
    s.ingest(list(read_library(SAMPLES)) + list(dua_chapters(data)))
    return s


def test_dua_question_finds_the_chapter_for_its_occasion(tmp_path):
    from rag.retrieve import retrieve
    from rag.router import route
    s = _dua_store(tmp_path)
    hits = retrieve(s, "Dua before travelling", k=4, where=route("Dua before travelling").where)
    assert hits[0].meta["chapter_title"] == "Invocation for traveling"


def test_ask_searches_dua_questions_without_the_dua_glossary(tmp_path):
    # The glossary turned "dua" into "supplication prayer asking calling upon", which matched the Athan chapter.
    from rag.answer import ask
    from tests.conftest import FakeProvider
    s = _dua_store(tmp_path)
    a = ask("Dua before travelling", s, FakeProvider(), tmp_path / "noor.db", use_cache=False, min_similarity=0.0)
    assert a.hits[0].meta["chapter_title"] == "Invocation for traveling"


def test_library_question_lists_the_books_without_the_model(tmp_path):
    from rag.answer import ask
    from rag.router import route
    from tests.conftest import FakeProvider
    for q in ("Whats books do you have", "List all the books you have", "How many books do you have"):
        assert route(q).mode == "library", q
    for q in ("What books mention patience", "What does the Quran say about patience?"):
        assert route(q).mode != "library", q
    s, llm = _dua_store(tmp_path), FakeProvider("should not be called")
    a = ask("What books do you have?", s, llm, tmp_path / "noor.db")
    assert not a.refused and llm.calls == 0
    assert "Fortress of the Muslim" in a.text and "Duas" in a.text
    assert {b["kind"] for b in s.books()} == {"book", "dua"}


def test_a_named_surah_searches_only_that_surah():
    from rag.router import route
    from rag.surahs import find_surah
    for q, n in [("What does Jalalayn say about Surah Al-Ikhlas?", 112), ("surat yasin", 36), ("Surah Yaseen", 36),
                 ("surah al baqarah", 2), ("tafsir of surah 112", 112), ("surah an-nur", 24), ("Surah Taha", 20)]:
        assert find_surah(q) == n, q
    assert find_surah("patience in the surah") == 0 and find_surah("surah 200") == 0
    rt = route("What does Jalalayn say about Surah Al-Ikhlas?")
    assert rt.mode == "quran" and rt.surah == 112
    assert rt.where == {"$and": [{"kind": {"$in": ["quran", "tafsir"]}}, {"chapter_id": "112"}]}
    assert rt.min_similarity(0.65) == 0.0
    assert route("What is patience?").min_similarity(0.65) == 0.65
    assert route("dua for anxiety").min_similarity(0.65) == 0.55
