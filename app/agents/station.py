"""Station assistant: answers a traveller directly in their language, grounded in station data.

Flow (each step is visible in the UI trace):
  1. translate the question to English          (translator agent)
  2. look up trains and facilities              (deterministic tools, no LLM)
  3. write a short, calm answer in their language (answer agent)
  4. check every number in the answer is in the facts (verifier)
  5. if the check fails, or nothing was found: safe fallback + hand over to staff
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from ..languages import get
from ..llm import LLM

DATA = json.loads((Path(__file__).resolve().parent.parent / "data" / "station_demo.json").read_text(encoding="utf-8"))
_ALIASES = {"bangalore": "bengaluru", "trivandrum": "thiruvananthapuram", "delhi": "new delhi"}


# ---------------------------------------------------------------- tools
def find_trains(english: str, data: dict = DATA) -> list[dict]:
    t = english.lower()
    hits: list[dict] = []
    nums = set(re.findall(r"\b\d{5}\b", t))
    cities = {(_ALIASES.get(c.lower(), c.lower())) for c in data["cities"] if re.search(rf"\b{re.escape(c.lower())}\b", t)}
    for tr in data["trains"]:
        name_words = [w for w in re.findall(r"[a-z]+", tr["name"].lower()) if w not in {"express", "mail", "superfast", "link"}]
        if (tr["number"] in nums
                or any(re.search(rf"\b{w}\b", t) for w in name_words)
                or (tr["to"].lower() in cities and tr["to"].lower() != "chennai")):
            hits.append(tr)
    return hits


def find_facilities(english: str, data: dict = DATA) -> list[dict]:
    t = english.lower()
    return [f for f in data["facilities"] if any(re.search(rf"\b{re.escape(k)}", t) for k in f["keywords"])]


# ---------------------------------------------------------------- verifier
def _digits(text: str) -> str:
    """Turn any Unicode digit (Devanagari, Bengali, Tamil...) into 0-9."""
    return "".join(str(unicodedata.digit(ch)) if ch.isdigit() else ch for ch in text)


def numbers_in(text: str) -> set[str]:
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+", _digits(text))}


def verify(answer: str, facts: list[dict], question: str = "") -> tuple[bool, list[str]]:
    """Grounding guard: every number the answer states must come from the facts (or the question)."""
    allowed = numbers_in(json.dumps(facts, ensure_ascii=False)) | numbers_in(question)
    unsupported = sorted(numbers_in(answer) - allowed)
    return (not unsupported, unsupported)


# ---------------------------------------------------------------- answer agent
SYSTEM = """You are Saathi, a patient help-desk assistant at {station}, an Indian railway station.
A traveller asked a question. Answer in {lang}, warmly and simply, like a kind local person.

Rules:
- Use ONLY the FACTS below. Never guess a platform, time or train number.
- Put the most urgent fact first (platform and time for trains).
- Write all numbers with digits 0-9. Keep words like platform, coach, PNR as commonly spoken.
- 2 to 3 short sentences. If the traveller seems worried, add one short reassuring phrase.

FACTS (JSON):
{facts}"""


@dataclass
class Answer:
    english_question: str
    facts: list[dict]
    answer: str
    grounded: bool
    unsupported: list[str] = field(default_factory=list)
    handover: bool = False


def facts_for(english: str) -> list[dict]:
    facts = [{"type": "train", **t} for t in find_trains(english)]
    facts += [{"type": "facility", "name": f["name"], "where": f["where"]} for f in find_facilities(english)]
    return facts


def answer_messages(english_q: str, original_q: str, lang: str, facts: list[dict]) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM.format(station=DATA["station"], lang=get(lang).name,
                                                    facts=json.dumps(facts, ensure_ascii=False, indent=1))},
        {"role": "user", "content": original_q},
    ]


def fallback_english(facts: list[dict]) -> str:
    """Plain template used when the model's answer fails the grounding check."""
    parts = []
    for f in facts:
        if f["type"] == "train":
            parts.append(f"{f['name']} ({f['number']}) to {f['to']} leaves at {f['departs']} from platform "
                         f"{f['platform']}, {f['status']}.")
        else:
            parts.append(f"{f['name']}: {f['where']}")
    return " ".join(parts)
