"""Speech in, for the entrance kiosk: offline Whisper on the station's own machine.

The traveller does not pick a language. Whisper hears which one it is, limited to
the languages Saathi supports, then writes down what was said. Audio never leaves
the machine and is not stored.

Model size: SAATHI_WHISPER_MODEL (default "small"; "medium" is more accurate, slower on CPU).
"""

from __future__ import annotations

import io
import os
import threading
import time

from .languages import LANGUAGES

MODEL_NAME = os.getenv("SAATHI_WHISPER_MODEL", "small")
_model = None
_lock = threading.Lock()
SUPPORTED = set(LANGUAGES)  # Whisper has no Odia: Odia speakers can still use the Counter Bridge


def model():
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")
        return _model


def pick_language(probs: list[tuple[str, float]], allowed: set[str] = SUPPORTED) -> tuple[str, float]:
    """Best language Whisper heard among the ones Saathi supports (Urdu and Hindi sound alike: keep both)."""
    for code, p in probs:
        if code in allowed:
            return code, p
    return "en", 0.0


def transcribe(audio_bytes: bytes, hint: str | None = None) -> dict:
    """audio_bytes: any format the browser records (webm/opus, wav, ogg). Returns text + detected language."""
    from faster_whisper.audio import decode_audio

    t0 = time.perf_counter()
    audio = decode_audio(io.BytesIO(audio_bytes), sampling_rate=16000)
    if len(audio) < 16000 * 0.4:
        return {"text": "", "lang": hint or "", "confidence": 0.0, "ms": 0, "reason": "too short"}
    m = model()
    if hint in SUPPORTED:
        lang, conf, top = hint, 1.0, []
    else:
        _, _, probs = m.detect_language(audio)
        lang, conf = pick_language(probs)
        top = [(c, round(p, 3)) for c, p in probs if c in SUPPORTED][:3]
    segments, _ = m.transcribe(audio, language=lang, beam_size=1, vad_filter=True,
                               condition_on_previous_text=False, without_timestamps=True)
    text = " ".join(s.text.strip() for s in segments).strip()
    return {"text": text, "lang": lang, "confidence": round(conf, 3), "top": top,
            "ms": round((time.perf_counter() - t0) * 1000)}
