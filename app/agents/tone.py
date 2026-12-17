"""Tone agent: notices when a traveller is worried or upset and coaches the staff member.

A fast keyword check gives an instant first read; the LLM then refines it and writes
one short, practical de-escalation tip in the staff member's own language.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..languages import get
from ..llm import LLM

MOODS = ("calm", "confused", "anxious", "frustrated", "angry")

_SIGNALS = {
    "angry": [r"\bworst\b", r"\bnonsense\b", r"\buseless\b", r"\bshouting\b", r"\bcomplain", r"\bidiot"],
    "frustrated": [r"\bagain\b", r"\bnobody\b", r"\bno one\b", r"\bwhy (is|are|does|do)n?'?t?\b",
                   r"\balready asked\b", r"\bhow many times\b", r"\bwaiting for\b"],
    "anxious": [r"\bmiss(ed|ing)?\b", r"\blate\b", r"\bhurry\b", r"\bquick", r"\bscared\b", r"\bworried\b",
                r"\bafraid\b", r"\bleaving\b", r"\bminutes?\b", r"\blost\b", r"\bchild\b", r"\bhelp\b"],
    "confused": [r"\bwhere\b", r"\bwhich\b", r"\bdon'?t (know|understand)\b", r"\bhow do i\b"],
}


@dataclass
class ToneReading:
    mood: str
    tip: str
    source: str  # "rules" or "llm"


def quick_read(english_text: str) -> str:
    """Instant keyword-based mood from the English translation."""
    t = english_text.lower()
    if t.count("!") >= 2:
        return "frustrated"
    for mood in ("angry", "frustrated", "anxious", "confused"):
        if any(re.search(p, t) for p in _SIGNALS[mood]):
            return mood
    return "calm"


DEFAULT_TIPS = {
    "calm": "Answer simply and confirm they understood.",
    "confused": "Point or show the way; give one step at a time.",
    "anxious": "Say the time left first, then the platform. Reassure them they can make it if true.",
    "frustrated": "Acknowledge the wait before answering: 'Sorry you had to ask again.'",
    "angry": "Stay calm and lower your voice. Acknowledge, then offer one concrete next step.",
}

SYSTEM = """You coach a railway help-desk staff member. Read what the traveller said (it may be in any Indian language).
Reply on ONE line in exactly this format:
MOOD | TIP
MOOD is one of: calm, confused, anxious, frustrated, angry.
TIP is one short, practical sentence in {staff} telling the staff member how to respond kindly. Max 20 words.
Never assume the traveller's gender: say "the traveller" or "them"."""


def parse(line: str, staff_lang: str) -> ToneReading | None:
    m = re.match(r"\s*\**\s*([a-zA-Z]+)\s*\**\s*\|\s*(.+)", line.strip().splitlines()[0] if line.strip() else "")
    if not m or m.group(1).lower() not in MOODS:
        return None
    return ToneReading(m.group(1).lower(), m.group(2).strip().strip('"'), "llm")


async def read(llm: LLM, text: str, staff_lang: str, quick_text: str = "") -> ToneReading:
    """`text` is what the traveller said (any language); `quick_text` is its English form if known."""
    first = quick_read(quick_text) if quick_text else "calm"
    try:
        out = await llm.complete([
            {"role": "system", "content": SYSTEM.format(staff=get(staff_lang).name)},
            {"role": "user", "content": text},
        ], max_tokens=80)
        reading = parse(out, staff_lang)
        if reading:
            return reading
    except Exception:  # the tone hint is a nice-to-have; never block the conversation on it
        pass
    return ToneReading(first, DEFAULT_TIPS[first], "rules")
