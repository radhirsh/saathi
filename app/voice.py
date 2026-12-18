"""Speech out, for the kiosk: Microsoft's neural voices (the ones Edge's Read Aloud uses), free, no key.

Only the reply text is sent to be voiced, never the traveller's audio. Replies are cached in
memory so a repeated "one moment" or a replay costs nothing. Punjabi and Odia have no voice
there: the kiosk shows the text (and tries the browser's own voice).
"""

from __future__ import annotations

from collections import OrderedDict

VOICES = {
    "ta": "ta-IN-PallaviNeural", "te": "te-IN-ShrutiNeural", "hi": "hi-IN-SwaraNeural",
    "kn": "kn-IN-SapnaNeural", "ml": "ml-IN-SobhanaNeural", "mr": "mr-IN-AarohiNeural",
    "bn": "bn-IN-TanishaaNeural", "gu": "gu-IN-DhwaniNeural", "ur": "ur-IN-GulNeural",
    "en": "en-IN-NeerjaNeural",
}
_cache: OrderedDict[tuple[str, str], bytes] = OrderedDict()
CACHE_SIZE = 200


async def synthesize(text: str, lang: str) -> bytes | None:
    voice = VOICES.get(lang)
    if not voice:
        return None
    key = (lang, text)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    import edge_tts

    audio = bytearray()
    async for chunk in edge_tts.Communicate(text, voice, rate="-5%").stream():
        if chunk["type"] == "audio":
            audio += chunk["data"]
    data = bytes(audio)
    _cache[key] = data
    if len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)
    return data
