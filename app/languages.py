"""Languages Saathi supports.

`speech` is the BCP-47 tag the browser's speech recognition and speech synthesis use.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str        # short id used by the API
    name: str        # English name, used in prompts
    native: str      # how the language names itself, shown on buttons
    speech: str      # BCP-47 tag for the browser speech APIs


LANGUAGES: dict[str, Language] = {
    lang.code: lang
    for lang in [
        Language("ta", "Tamil", "தமிழ்", "ta-IN"),
        Language("te", "Telugu", "తెలుగు", "te-IN"),
        Language("hi", "Hindi", "हिन्दी", "hi-IN"),
        Language("kn", "Kannada", "ಕನ್ನಡ", "kn-IN"),
        Language("ml", "Malayalam", "മലയാളം", "ml-IN"),
        Language("mr", "Marathi", "मराठी", "mr-IN"),
        Language("bn", "Bengali", "বাংলা", "bn-IN"),
        Language("gu", "Gujarati", "ગુજરાતી", "gu-IN"),
        Language("pa", "Punjabi", "ਪੰਜਾਬੀ", "pa-IN"),
        Language("or", "Odia", "ଓଡ଼ିଆ", "or-IN"),
        Language("ur", "Urdu", "اردو", "ur-IN"),
        Language("en", "English", "English", "en-IN"),
    ]
}


def get(code: str) -> Language:
    try:
        return LANGUAGES[code]
    except KeyError:
        raise ValueError(f"unsupported language: {code!r}") from None
