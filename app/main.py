"""Saathi API: a multilingual help desk for Indian railway stations.

Run:  python -m uvicorn app.main:app --host 127.0.0.1 --port 8090
Then open http://127.0.0.1:8090 in Chrome or Edge (microphone needs localhost or HTTPS).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import languages
from .agents import station, tone, translator
from .llm import LLM, OpenAICompatLLM

STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Saathi", version="0.1.0")
app.state.llm = OpenAICompatLLM()


def llm() -> LLM:
    return app.state.llm


class _LangCheck(BaseModel):
    @field_validator("src", "tgt", "lang", "staff_lang", check_fields=False)
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in languages.LANGUAGES:
            raise ValueError(f"unsupported language {v!r}")
        return v


class TranslateIn(_LangCheck):
    text: str = Field(min_length=1, max_length=600)
    src: str
    tgt: str
    coach: bool = False          # also run the tone agent (traveller -> staff turns)
    staff_lang: str = "en"


class AskIn(_LangCheck):
    text: str = Field(min_length=1, max_length=600)
    lang: str
    staff_lang: str = "en"
    spoken: bool = False         # text came from speech recognition (kiosk): may be phonetic


def _line(obj: dict) -> bytes:
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")


def _ndjson(gen: AsyncIterator[bytes]) -> StreamingResponse:
    return StreamingResponse(gen, media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


@app.get("/api/languages")
def list_languages():
    return [l.__dict__ for l in languages.LANGUAGES.values()]


@app.get("/api/health")
async def health():
    m = llm()
    return {"model": getattr(m, "model", "?"), "llm_reachable": await m.ping() if hasattr(m, "ping") else True,
            "station": station.DATA["station"]}


@app.post("/api/translate")
async def translate(body: TranslateIn):
    async def run():
        t0 = time.perf_counter()
        yield _line({"t": "step", "step": "translate", "agent": "Translator"})
        out = []
        try:
            async for chunk in translator.translate_stream(llm(), body.text, body.src, body.tgt):
                out.append(chunk)
                yield _line({"t": "delta", "text": chunk})
        except Exception as e:
            yield _line({"t": "error", "message": f"Translator unavailable: {type(e).__name__}"})
            return
        text = "".join(out).strip()
        yield _line({"t": "translation", "text": text, "ms": round((time.perf_counter() - t0) * 1000)})
        if body.coach:
            yield _line({"t": "step", "step": "tone", "agent": "Tone coach"})
            english = body.text if body.src == "en" else (text if body.tgt == "en" else "")
            reading = await tone.read(llm(), english or body.text, body.staff_lang, quick_text=english)
            yield _line({"t": "tone", "mood": reading.mood, "tip": reading.tip, "source": reading.source})
        yield _line({"t": "done", "ms": round((time.perf_counter() - t0) * 1000)})

    return _ndjson(run())


@app.post("/api/ask")
async def ask(body: AskIn):
    async def run():
        t0 = time.perf_counter()
        m = llm()
        try:
            # 1. understand
            yield _line({"t": "step", "step": "understand", "agent": "Translator"})
            english = body.text if body.lang == "en" else await translator.translate(
                m, body.text, body.lang, "en", spoken=body.spoken)
            yield _line({"t": "english", "text": english})

            # 2. look up
            yield _line({"t": "step", "step": "lookup", "agent": "Station tools"})
            facts = station.facts_for(english)
            yield _line({"t": "facts", "facts": facts})

            if not facts:
                msg = await translator.translate(
                    m, "Sorry, I could not find that in the station information. A staff member will help you right away.",
                    "en", body.lang)
                yield _line({"t": "final", "answer": msg, "grounded": True, "handover": True,
                             "reason": "no matching train or facility"})
            else:
                # 3. answer in the traveller's language
                yield _line({"t": "step", "step": "answer", "agent": "Answer agent"})
                parts = []
                question = f"{body.text}\n(Meaning in English: {english})" if body.spoken else body.text
                async for chunk in m.stream(station.answer_messages(english, question, body.lang, facts), max_tokens=220):
                    parts.append(chunk)
                    yield _line({"t": "delta", "text": chunk})
                answer = "".join(parts).strip()

                # 4. verify
                yield _line({"t": "step", "step": "verify", "agent": "Verifier"})
                ok, bad = station.verify(answer, facts, english)
                yield _line({"t": "verify", "ok": ok, "unsupported": bad})
                handover = False
                if not ok:
                    # 5. safe fallback: plain facts, translated, then checked again
                    answer = await translator.translate(m, station.fallback_english(facts), "en", body.lang)
                    ok, bad = station.verify(answer, facts, english)
                    handover = not ok
                    if not ok:
                        answer = station.fallback_english(facts)
                yield _line({"t": "final", "answer": answer, "grounded": ok, "handover": handover})

            # tone hint for the staff member, from the English understanding
            yield _line({"t": "step", "step": "tone", "agent": "Tone coach"})
            reading = await tone.read(m, english, body.staff_lang, quick_text=english)
            yield _line({"t": "tone", "mood": reading.mood, "tip": reading.tip, "source": reading.source})
        except Exception as e:
            yield _line({"t": "error", "message": f"Assistant unavailable: {type(e).__name__}"})
            return
        yield _line({"t": "done", "ms": round((time.perf_counter() - t0) * 1000)})

    return _ndjson(run())


MAX_AUDIO = 3 * 1024 * 1024  # about a minute of browser audio


@app.post("/api/listen")
async def listen(request: Request, hint: str | None = None):
    """Kiosk speech in: raw audio body (webm/ogg/wav). Offline Whisper detects the language and transcribes."""
    from . import speech
    if hint is not None and hint not in languages.LANGUAGES:
        raise HTTPException(422, "unsupported language hint")
    audio = await request.body()
    if not audio:
        raise HTTPException(422, "no audio")
    if len(audio) > MAX_AUDIO:
        raise HTTPException(413, "audio too long")
    try:
        result = await run_in_threadpool(speech.transcribe, audio, hint)
    except Exception as e:
        raise HTTPException(500, f"speech recognition failed: {type(e).__name__}") from None
    if result.get("lang"):
        result["native"] = languages.get(result["lang"]).native
    return result


class SpeakIn(_LangCheck):
    text: str = Field(min_length=1, max_length=600)
    lang: str


@app.post("/api/speak")
async def speak(body: SpeakIn):
    """Kiosk speech out: the reply text, voiced by a female neural voice in the traveller's language."""
    from . import voice
    try:
        audio = await voice.synthesize(body.text, body.lang)
    except Exception as e:
        raise HTTPException(503, f"voice unavailable: {type(e).__name__}") from None
    if not audio:
        raise HTTPException(404, "no voice for this language")
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/kiosk")
def kiosk():
    return FileResponse(STATIC / "kiosk.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
