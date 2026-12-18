# Saathi: every traveller heard in their own language

**Saathi** (साथी, "companion") is a multilingual help desk for Indian railway stations.
A traveller speaks Tamil, the staff member hears Telugu, and both get a calm, correct answer.

▶️ **[Watch the voice kiosk demo on YouTube](https://youtu.be/Z5RlDZH0iJY)** (3:48, with sound): four travellers speak Tamil, Hindi, Telugu and Malayalam, and Saathi answers aloud. A real run on a local model; only the model's thinking time is sped up, and the video says so.

![Counter Bridge](docs/01_counter_bridge.png)

## Why I built this

I was at a railway station asking for help in Tamil. The lady at the counter spoke Telugu.
We tried Hindi; neither of us was comfortable in it. I couldn't get a clear answer, she
couldn't explain, and both of us got frustrated. Nobody did anything wrong: we just didn't
share a language.

India has 22 scheduled languages and millions of people travel between states every day.
Station staff answer the same anxious questions all day, often in a language that isn't
theirs. Saathi sits on the counter and makes that conversation easy for both sides.

## What it does

### 1. Counter Bridge: staff and traveller talk, each in their own language

- Each side picks a language and taps the mic (or types).
- The **Translator agent** turns speech into natural speech in the other language. It keeps
  train numbers, platforms and times as digits so they can never be mistranslated, and keeps
  railway words people already use (PNR, platform, Tatkal, coach).
- The translation is **read aloud** in the listener's language.
- The **Tone coach** notices when the traveller is anxious, confused or upset and gives the
  staff member one short tip in *their own language*, e.g. "Reassure them, give the platform
  number first."
- **Face-to-face mode** turns the traveller's half of the screen upside down, so a phone or
  tablet lying flat on the counter reads correctly for both people.

### 2. Ask Saathi: a traveller asks the station directly

![Ask Saathi](docs/03_ask_saathi.png)

```mermaid
flowchart LR
    Q[Traveller speaks<br/>any of 12 languages] --> T[Translator agent<br/>understand in English]
    T --> L[Station tools<br/>trains + facilities lookup]
    L -->|facts| A[Answer agent<br/>reply in traveller's language]
    A --> V{Verifier<br/>every number in facts?}
    V -->|yes| S[Speak answer]
    V -->|no| F[Rewrite from facts only] --> V2{Check again}
    V2 -->|yes| S
    V2 -->|no| H[Hand over to staff]
    L -->|nothing found| H
    T --> C[Tone coach<br/>mood + tip for staff]
```

- **Grounded answers.** The answer agent may only use facts returned by the station tools.
- **Verifier guard.** Every number in the answer (platform, time, train number, helpline)
  must appear in those facts. Native digits (४, ৪, ௪…) are normalised before checking. If the
  model invents a platform, the answer is rewritten from the facts; if that still fails, a
  person takes over.
- **Hand-over, not guesswork.** Questions the station data can't answer go to staff with
  the English understanding and the traveller's mood, instead of a made-up reply.
- The staff panel shows exactly what was understood, which facts were used, and every agent
  step with timings.

### 3. Kiosk: a talking standee at the station entrance

For travellers who cannot read, or cannot type in their script, there is nothing to read and
nothing to choose. Open http://127.0.0.1:8090/kiosk on a screen at the entrance.

- A welcoming figure greets people in many languages. One big button: **press and speak**.
- **Whisper, running offline on the station's machine, hears which language it is.** The
  traveller never picks a language. Audio stays on the machine and is not stored.
- The moment the language is known, she says "one moment, let me check" in that language,
  while the agents look up the answer (same grounded flow and verifier as Ask Saathi).
- The answer is **spoken aloud** in the traveller's language by a female neural voice, and
  shown with a **big icon and platform sign** (🚆 + PLATFORM 4, 👮, 🚻, 🪑…) anyone can read.
- Works on a landscape TV or a portrait standee screen. To use your own figure, save it as
  `static/kiosk/lady.png` (transparent or plain background); until then a placeholder shows.

Measured on a CPU-only laptop: Whisper `small` recognised the language correctly for Tamil,
Hindi, Telugu and Malayalam test clips (79–99% confidence) in about 7 s each. For Telugu and
Malayalam it sometimes writes the words in another script; the translator agent is told the
text is speech and reads it phonetically, and understood "where is the waiting room?"
correctly from a Telugu clip transcribed in Devanagari.

## Languages

Tamil, Telugu, Hindi, Kannada, Malayalam, Marathi, Bengali, Gujarati, Punjabi, Odia, Urdu
and English. In the Counter Bridge and Ask Saathi, speech uses the browser's built-in
speech services (Chrome or Edge). The kiosk uses offline Whisper to listen (no Odia in
Whisper) and Microsoft neural voices to speak (none for Punjabi or Odia: text is shown).

## Runs locally and free

- The default model is **Gemma 4 (12B) via Ollama**, on your own machine: no API cost, and
  travellers' questions are understood on the station's own machine (see Privacy for the kiosk voice).
- Any OpenAI-compatible endpoint works too: set `SAATHI_LLM_BASE_URL`, `SAATHI_LLM_MODEL`
  and `SAATHI_LLM_API_KEY` (see `.env.example`).
- On a CPU-only laptop a full Ask round trip takes about 30–40 s with the 12B model. A GPU
  or a hosted model brings that down to a few seconds. Translations stream word by word so
  people see progress straight away.

## Run it

```bash
# 1. a local model
ollama pull gemma4:12b

# 2. the app
python -m venv .venv
.venv\Scripts\activate            # Windows   (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8090
```

Open http://127.0.0.1:8090 in Chrome or Edge and allow the microphone.

## Tests

```bash
python -m pytest -q
```

20 offline tests with a scripted fake model: train and facility lookup, the verifier catching
an invented platform (including in Devanagari digits), tone parsing, streaming events, the
rewrite-from-facts path, hand-over on unknown questions, input validation, and the kiosk's
speech endpoints (language picking, size limits, the "spoken text" hint to the translator).

## Project layout

```
app/
  main.py               FastAPI: /api/translate and /api/ask stream NDJSON events;
                        /api/listen (speech in) and /api/speak (speech out) for the kiosk
  speech.py             offline Whisper: detect the language, transcribe
  voice.py              spoken replies with female neural voices, cached
  llm.py                OpenAI-compatible client (Ollama by default)
  languages.py          12 languages with speech codes
  agents/
    translator.py       meaning-preserving translation with railway glossary rules
    tone.py             mood detection + de-escalation tip in the staff's language
    station.py          lookup tools, answer agent, verifier, safe fallback
  data/station_demo.json
static/                 index.html, app.js, style.css; kiosk.html, kiosk.js, kiosk.css (no framework)
tests/test_saathi.py
```

## Limits and next steps

- Station data is a **made-up demo station**. A real deployment would read live train
  running status and platform allocation from the railway's own systems.
- Whisper `small` is fast on a CPU but weaker for Telugu and Malayalam; a GPU with
  Whisper `large-v3` or AI4Bharat's Indian-language speech models would be more accurate.
- The kiosk's spoken replies need internet (Microsoft neural voices). A fully offline voice
  (for example Meta's MMS voices) is possible but sounds more robotic.
- Next: a shared screen at enquiry counters, announcements translated into every regional
  language, and a feedback button so staff can correct a translation.

## Privacy

Saathi listens only while the mic button is active and keeps no recordings or transcripts.
In the kiosk, the traveller's voice is recognised on the station's own machine; only the
reply text is sent to Microsoft's voice service to be spoken. The server binds to 127.0.0.1
by default.
