"""Build gettext catalogs and the JS dictionary from locale/src/*.json.

Each JSON file maps an English msgid to {"uz": ..., "ru": ..., "js": bool}.
Uzbek Cyrillic (uz-cyrl) is transliterated automatically from Uzbek Latin;
an explicit "uz_cyrl" value overrides the transliteration.

Usage: venv/Scripts/python.exe scripts/build_translations.py
"""
import json
import re
from pathlib import Path

import polib

BASE_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = BASE_DIR / "locale" / "src"
LOCALE_DIR = BASE_DIR / "locale"
JS_OUT = BASE_DIR / "static" / "js" / "i18n.js"

# Django language code -> (gettext locale dir, plural forms)
TARGETS = {
    "uz": ("uz", "nplurals=2; plural=(n != 1);"),
    "uz-cyrl": ("uz_Cyrl", "nplurals=2; plural=(n != 1);"),
    "ru": ("ru", "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);"),
}

# ---------------------------------------------------------------------------
# Uzbek Latin -> Cyrillic
# ---------------------------------------------------------------------------

APOSTROPHES = "'‘’ʻʼ`"
VOWELS = set("aeiouAEIOU") | set("аеиоуўэяюёАЕИОУЎЭЯЮЁ")

SINGLE = {
    "a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ",
    "i": "и", "j": "ж", "k": "к", "l": "л", "m": "м", "n": "н", "o": "о",
    "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у", "v": "в",
    "x": "х", "y": "й", "z": "з", "c": "с", "w": "в",
}
DIGRAPHS = {"sh": "ш", "ch": "ч", "yo": "ё", "yu": "ю", "ya": "я", "ye": "е"}

# Tokens that must stay untouched: placeholders, JS/HTML fragments, brand, URLs.
PROTECT = re.compile(
    r"%\([^)]+\)[sd]|%[sd]|\{[^}]*\}|<[^>]+>|&[a-z]+;|https?://\S+|W-coin|Telegram|\b[A-Z]{2,4}\b"
)


def _case(src, dst):
    return dst[0].upper() + dst[1:] if src[0].isupper() else dst


def _translit_chunk(text):
    out = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        low = ch.lower()
        nxt = text[i + 1] if i + 1 < n else ""
        prev = text[i - 1] if i > 0 else ""

        # o‘ / g‘
        if low in "og" and nxt and nxt in APOSTROPHES:
            out.append(_case(ch, "ў" if low == "o" else "ғ"))
            i += 2
            continue

        # tutuq belgisi
        if ch in APOSTROPHES:
            out.append("ъ" if prev.isalpha() else ch)
            i += 1
            continue

        pair = text[i:i + 2]
        if pair.lower() in DIGRAPHS and len(pair) == 2:
            dst = DIGRAPHS[pair.lower()]
            if pair.lower() == "ye" and prev.isalpha():
                dst = "йе"
            out.append(dst.upper() if ch.isupper() else dst)
            i += 2
            continue

        if low == "e":
            dst = "э" if (not prev.isalpha() or prev in VOWELS) else "е"
            out.append(_case(ch, dst))
            i += 1
            continue

        if low in SINGLE:
            out.append(_case(ch, SINGLE[low]))
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def to_cyrillic(text):
    result = []
    pos = 0
    for m in PROTECT.finditer(text):
        result.append(_translit_chunk(text[pos:m.start()]))
        result.append(m.group(0))
        pos = m.end()
    result.append(_translit_chunk(text[pos:]))
    return "".join(result)


# ---------------------------------------------------------------------------


def load_sources():
    merged = {}
    for path in sorted(SRC_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            print(f"skip {path.name}: not a msgid dictionary")
            continue
        for msgid, entry in data.items():
            if not msgid.strip():
                continue
            prev = merged.get(msgid)
            if prev:
                entry = {**prev, **{k: v for k, v in entry.items() if v}, "js": prev.get("js") or entry.get("js")}
            merged[msgid] = entry
    return merged


def main():
    entries = load_sources()
    js_dict = {code: {} for code in TARGETS}

    for code, (locale_name, plural) in TARGETS.items():
        po = polib.POFile()
        po.metadata = {
            "Project-Id-Version": "W-coin",
            "Language": locale_name,
            "MIME-Version": "1.0",
            "Content-Type": "text/plain; charset=UTF-8",
            "Content-Transfer-Encoding": "8bit",
            "Plural-Forms": plural,
        }
        for msgid, entry in entries.items():
            if code == "uz-cyrl":
                value = entry.get("uz_cyrl") or (to_cyrillic(entry["uz"]) if entry.get("uz") else "")
            else:
                value = entry.get(code, "")
            if not value:
                continue
            po.append(polib.POEntry(msgid=msgid, msgstr=value))
            if entry.get("js"):
                js_dict[code][msgid] = value

        out_dir = LOCALE_DIR / locale_name / "LC_MESSAGES"
        out_dir.mkdir(parents=True, exist_ok=True)
        po.save(str(out_dir / "django.po"))
        po.save_as_mofile(str(out_dir / "django.mo"))
        print(f"{code}: {len(po)} strings")

    JS_OUT.write_text(
        "// Generated by scripts/build_translations.py — do not edit by hand.\n"
        "(function () {\n"
        f"    var DICT = {json.dumps(js_dict, ensure_ascii=False)};\n"
        "    var lang = (document.documentElement.lang || 'en').toLowerCase();\n"
        "    var table = DICT[lang] || {};\n"
        "    window.t = function (s) { return Object.prototype.hasOwnProperty.call(table, s) ? table[s] : s; };\n"
        "})();\n",
        encoding="utf-8",
    )
    print(f"js: {sum(len(v) for v in js_dict.values())} entries -> {JS_OUT.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
