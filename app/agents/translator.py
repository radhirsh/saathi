"""Translator agent: speech-to-speech meaning, not word-for-word.

Railway words that travellers already say in English (PNR, platform, Tatkal, coach,
berth...) are kept as they are, and every number stays in plain digits so a train
number or platform can never be mistranslated.
"""

from __future__ import annotations

from typing import AsyncIterator

from ..languages import get
from ..llm import LLM

KEEP_AS_IS = [
    "PNR", "platform", "Tatkal", "RAC", "waiting list", "coach", "berth", "AC", "sleeper",
    "general", "TTE", "chart", "IRCTC", "cloak room", "waiting room", "enquiry",
]

SYSTEM = """You are the voice interpreter at an Indian railway station help desk.
Translate what the speaker said from {src} into {tgt}, the way a kind local person would say it out loud.

Rules:
- Keep the meaning and the feeling (worry, hurry, politeness). Do not add or drop facts.
- Write every number with the digits 0-9: train numbers, platform numbers, times, coach and seat numbers.
- Keep these railway words as commonly spoken in {tgt}, usually unchanged: {keep}.
- Keep names of trains, stations and people; write them in {tgt} script if that is natural.
- Reply with ONLY the {tgt} sentence(s). No quotes, notes, or transliteration."""

SPOKEN_NOTE = """
The text comes from automatic speech recognition of someone speaking {src}. Words may be misheard or
written phonetically in another script (for example Telugu written in Devanagari or Latin letters).
Read it as spoken {src} and translate what they meant."""


def messages(text: str, src: str, tgt: str, spoken: bool = False) -> list[dict]:
    s, t = get(src), get(tgt)
    system = SYSTEM.format(src=s.name, tgt=t.name, keep=", ".join(KEEP_AS_IS))
    if spoken:
        system += SPOKEN_NOTE.format(src=s.name)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": text},
    ]


async def translate_stream(llm: LLM, text: str, src: str, tgt: str, spoken: bool = False) -> AsyncIterator[str]:
    if src == tgt:
        yield text
        return
    async for chunk in llm.stream(messages(text, src, tgt, spoken), max_tokens=250):
        yield chunk


async def translate(llm: LLM, text: str, src: str, tgt: str, spoken: bool = False) -> str:
    return "".join([c async for c in translate_stream(llm, text, src, tgt, spoken)]).strip()
