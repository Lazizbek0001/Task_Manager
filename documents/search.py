"""Search normalization: SQLite's icontains is ASCII-only, so documents keep a
case-folded, Latin-transliterated copy of their searchable text."""
import re

_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "қ": "q", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ў": "o", "ф": "f", "х": "x", "ҳ": "h",
    "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
}
_APOSTROPHES = re.compile(r"[‘’ʻʼ`']")
_SPACES = re.compile(r"\s+")


def normalize(text):
    text = (text or "").casefold()
    text = "".join(_CYR.get(ch, ch) for ch in text)
    text = _APOSTROPHES.sub("", text)
    return _SPACES.sub(" ", text).strip()
