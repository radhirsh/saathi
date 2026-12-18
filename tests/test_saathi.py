"""Fast offline tests: a scripted fake model stands in for the LLM."""

import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agents import station, tone


class FakeLLM:
    """Returns scripted replies based on what the system prompt asks for."""

    def __init__(self, answer="Platform 4, 14:35. Do not worry, you have time.", tone_line="anxious | Tell them the platform first."):
        self.answer, self.tone_line, self.calls = answer, tone_line, []

    def _reply(self, messages):
        sys = messages[0]["content"]
        self.calls.append(sys[:40])
        if sys.startswith("You coach"):
            return self.tone_line
        if sys.startswith("You are Saathi"):
            return self.answer
        if "into English" in sys:
            return "Which platform is the train to Hyderabad? I am late!"
        return "TRANSLATED"

    async def stream(self, messages, max_tokens=300):
        for word in self._reply(messages).split(" "):
            yield word + " "

    async def complete(self, messages, max_tokens=300):
        return self._reply(messages)

    async def ping(self):
        return True


def events(resp):
    return [json.loads(l) for l in resp.text.splitlines() if l.strip()]


@pytest.fixture
def client():
    main.app.state.llm = FakeLLM()
    return TestClient(main.app)


# ---------------------------------------------------------------- tools
def test_find_train_by_destination_number_and_name():
    assert [t["number"] for t in station.find_trains("which platform for the train to Hyderabad?")] == ["16231"]
    assert [t["number"] for t in station.find_trains("is 12688 late")] == ["12688"]
    assert [t["number"] for t in station.find_trains("Kaveri coast mail status")] == ["12688"]
    assert [t["number"] for t in station.find_trains("train to Bangalore")] == ["17402"]


def test_find_facilities():
    names = {f["name"] for f in station.find_facilities("my bag was stolen, where is the police?")}
    assert {"Railway police (RPF)", "Cloak room"} <= names
    assert station.find_facilities("where is the washroom")[0]["name"] == "Toilets"


# ---------------------------------------------------------------- verifier
def test_verifier_accepts_numbers_from_facts():
    facts = station.facts_for("train to Hyderabad")
    ok, bad = station.verify("ప్లాట్‌ఫామ్ 4, 14:35కు బయలుదేరుతుంది", facts)
    assert ok and bad == []


def test_verifier_catches_invented_platform():
    facts = station.facts_for("train to Hyderabad")
    ok, bad = station.verify("Platform 9 at 14:35", facts)
    assert not ok and bad == ["9"]


def test_verifier_reads_native_digits():
    facts = station.facts_for("train to Hyderabad")
    assert station.verify("प्लेटफॉर्म ४", facts)[0]          # Devanagari 4 is allowed
    assert not station.verify("प्लेटफॉर्म ९", facts)[0]      # Devanagari 9 is not


# ---------------------------------------------------------------- tone
def test_quick_read():
    assert tone.quick_read("I will miss my train, please hurry") == "anxious"
    assert tone.quick_read("Why is nobody answering? I asked again and again") == "frustrated"
    assert tone.quick_read("Where is the waiting room") == "confused"
    assert tone.quick_read("Thank you") == "calm"


def test_tone_parse_rejects_garbage():
    assert tone.parse("anxious | Say the platform first.", "en").mood == "anxious"
    assert tone.parse("**angry** | Stay calm.", "en").mood == "angry"
    assert tone.parse("I think they are sad", "en") is None


# ---------------------------------------------------------------- API
def test_translate_streams_and_coaches(client):
    r = client.post("/api/translate", json={"text": "வணக்கம்", "src": "ta", "tgt": "te", "coach": True, "staff_lang": "te"})
    ev = events(r)
    kinds = [e["t"] for e in ev]
    assert kinds[0] == "step" and "delta" in kinds and "tone" in kinds and kinds[-1] == "done"
    assert next(e for e in ev if e["t"] == "translation")["text"] == "TRANSLATED"


def test_same_language_passes_through(client):
    ev = events(client.post("/api/translate", json={"text": "hello", "src": "en", "tgt": "en"}))
    assert next(e for e in ev if e["t"] == "translation")["text"] == "hello"


def test_ask_grounded_answer(client):
    ev = events(client.post("/api/ask", json={"text": "ஹைதராபாத் ரயில்?", "lang": "ta"}))
    facts = next(e for e in ev if e["t"] == "facts")["facts"]
    final = next(e for e in ev if e["t"] == "final")
    assert facts[0]["number"] == "16231"
    assert final["grounded"] and not final["handover"]


def test_ask_rewrites_hallucinated_answer(client):
    main.app.state.llm = FakeLLM(answer="Platform 9 at 14:35")      # 9 is not in the facts
    ev = events(TestClient(main.app).post("/api/ask", json={"text": "train to Hyderabad?", "lang": "en"}))
    assert next(e for e in ev if e["t"] == "verify")["ok"] is False
    final = next(e for e in ev if e["t"] == "final")
    assert "9" not in final["answer"] and "platform 4" in final["answer"].lower()


def test_ask_unknown_question_hands_over(client):
    main.app.state.llm = FakeLLM()
    main.app.state.llm._reply = lambda m: "What is the cricket score?" if "into English" in m[0]["content"] else "SORRY"
    ev = events(TestClient(main.app).post("/api/ask", json={"text": "cricket score?", "lang": "hi"}))
    assert next(e for e in ev if e["t"] == "final")["handover"] is True


def test_rejects_unknown_language_and_long_input(client):
    assert client.post("/api/translate", json={"text": "hi", "src": "xx", "tgt": "en"}).status_code == 422
    assert client.post("/api/ask", json={"text": "a" * 601, "lang": "en"}).status_code == 422


def test_languages_and_health(client):
    codes = {l["code"] for l in client.get("/api/languages").json()}
    assert {"ta", "te", "hi", "en"} <= codes
    assert client.get("/api/health").json()["llm_reachable"] is True


# ---------------------------------------------------------------- kiosk: speech in
def test_pick_language_keeps_to_supported_languages():
    from app import speech
    assert speech.pick_language([("ja", 0.6), ("te", 0.3), ("hi", 0.1)]) == ("te", 0.3)
    assert speech.pick_language([("ja", 0.9)]) == ("en", 0.0)


def test_spoken_flag_tells_translator_about_phonetic_text():
    from app.agents import translator
    spoken = translator.messages("वेटिंग रूम अकड़ा हूंदी", "te", "en", spoken=True)[0]["content"]
    typed = translator.messages("hello", "te", "en")[0]["content"]
    assert "speech recognition" in spoken and "another script" in spoken
    assert "speech recognition" not in typed


def test_listen_endpoint(client, monkeypatch):
    from app import speech
    seen = {}

    def fake(audio, hint):
        seen["audio"], seen["hint"] = audio, hint
        return {"text": "వెయిటింగ్ రూమ్ ఎక్కడ ఉంది?", "lang": "te", "confidence": 0.9, "top": [], "ms": 5}

    monkeypatch.setattr(speech, "transcribe", fake)
    r = client.post("/api/listen", content=b"fake-webm-bytes", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 200 and r.json()["lang"] == "te" and r.json()["native"] == "తెలుగు"
    assert seen == {"audio": b"fake-webm-bytes", "hint": None}
    assert client.post("/api/listen", content=b"").status_code == 422
    assert client.post("/api/listen?hint=xx", content=b"abc").status_code == 422
    assert client.post("/api/listen", content=b"0" * (main.MAX_AUDIO + 1)).status_code == 413


def test_ask_spoken_passes_meaning_to_answer_agent(client):
    llm = main.app.state.llm
    seen = []
    orig = llm._reply
    llm._reply = lambda msgs: (seen.append(msgs), orig(msgs))[1]
    r = client.post("/api/ask", json={"text": "హైదరాబాద్ ట్రైన్ ఏ ప్లాట్‌ఫామ్?", "lang": "te", "spoken": True})
    ev = events(r)
    assert any(e["t"] == "final" and e["grounded"] for e in ev)
    answer_call = next(m for m in seen if m[0]["content"].startswith("You are Saathi"))
    assert "Meaning in English" in answer_call[1]["content"]
    understand_call = next(m for m in seen if "into English" in m[0]["content"])
    assert "speech recognition" in understand_call[0]["content"]


def test_kiosk_page(client):
    r = client.get("/kiosk")
    assert r.status_code == 200 and "Press and speak" in r.text


def test_speak_endpoint(client, monkeypatch):
    from app import voice

    async def fake(text, lang):
        return None if lang == "pa" else b"ID3-mp3-bytes"

    monkeypatch.setattr(voice, "synthesize", fake)
    r = client.post("/api/speak", json={"text": "ఒక్క నిమిషం", "lang": "te"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == b"ID3-mp3-bytes"
    assert client.post("/api/speak", json={"text": "ਇੱਕ ਪਲ", "lang": "pa"}).status_code == 404
    assert client.post("/api/speak", json={"text": "x" * 601, "lang": "te"}).status_code == 422
    assert set(voice.VOICES) <= set(main.languages.LANGUAGES)
