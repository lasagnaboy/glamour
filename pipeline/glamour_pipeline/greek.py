"""Greek text utilities: Beta Code conversion, normalization, search keys, transliteration.

The search-key rules here are mirrored in ``web/src/greek.ts``; the shared test
cases in ``shared/search-key-cases.json`` keep the two implementations in step.
"""

from __future__ import annotations

import re
import unicodedata
import warnings

with warnings.catch_warnings():
    warnings.simplefilter("ignore", SyntaxWarning)
    import beta_code as _beta_code

_GREEK_RE = re.compile(r"[Ͱ-Ͽἀ-῿]")


def beta_to_greek(text: str) -> str:
    """Convert Perseus Beta Code to precomposed (NFC) polytonic Unicode Greek."""
    if not text:
        return ""
    return unicodedata.normalize("NFC", _beta_code.beta_code_to_greek(text))


def is_greek(text: str) -> bool:
    return bool(_GREEK_RE.search(text))


def strip_diacritics(text: str) -> str:
    """Remove accents, breathings, iota subscripts and diaeresis; keep base letters."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def monotonic(text: str) -> str:
    """Lower-case Greek with all diacritics removed (a lookup form, not orthographic monotonic)."""
    return strip_diacritics(text).lower().replace("ς", "σ")


# Collapse distinctions that users cannot reliably express in Latin letters.
_COLLAPSE = str.maketrans({"η": "ε", "ω": "ο", "ς": "σ", "ϐ": "β", "ϑ": "θ", "ϕ": "φ"})

# Latin → Greek, longest match first. "h" alone is a breathing and is dropped.
_LATIN_RULES: list[tuple[str, str]] = [
    ("nch", "γχ"), ("nkh", "γχ"),
    ("rh", "ρ"), ("th", "θ"), ("ph", "φ"), ("ch", "χ"), ("kh", "χ"), ("ps", "ψ"), ("ks", "ξ"),
    ("ng", "γγ"), ("nk", "γκ"), ("nx", "γξ"),
    ("a", "α"), ("b", "β"), ("g", "γ"), ("d", "δ"), ("e", "ε"), ("z", "ζ"), ("i", "ι"),
    ("j", "ι"), ("k", "κ"), ("c", "κ"), ("q", "κ"), ("l", "λ"), ("m", "μ"), ("n", "ν"),
    ("x", "ξ"), ("o", "ο"), ("p", "π"), ("r", "ρ"), ("s", "σ"), ("t", "τ"), ("u", "υ"),
    ("y", "υ"), ("f", "φ"), ("v", "β"), ("w", "ω"), ("h", ""),
]


def latin_to_greek(text: str) -> str:
    s = strip_diacritics(text).lower()
    out: list[str] = []
    i = 0
    while i < len(s):
        for latin, greek in _LATIN_RULES:
            if s.startswith(latin, i):
                out.append(greek)
                i += len(latin)
                break
        else:
            i += 1  # drop anything we can't map (digits, punctuation)
    return "".join(out)


def search_key(text: str) -> str:
    """Normalize Greek (polytonic or monotonic) or Latin transliteration to one lookup key.

    The key is unaccented lower-case Greek with η→ε, ω→ο and final sigma folded,
    so "λόγος", "λογος", "logos" and "lógos" all map to "λογοσ".
    """
    text = text.strip()
    greek = monotonic(text) if is_greek(text) else latin_to_greek(text)
    greek = greek.translate(_COLLAPSE)
    return "".join(ch for ch in greek if "α" <= ch <= "ω")


# ---------------------------------------------------------------------------
# Display transliteration (ALA-LC-like, with macrons for η and ω)

_TRANSLIT = {
    "α": "a", "β": "b", "γ": "g", "δ": "d", "ε": "e", "ζ": "z", "η": "ē", "θ": "th",
    "ι": "i", "κ": "k", "λ": "l", "μ": "m", "ν": "n", "ξ": "x", "ο": "o", "π": "p",
    "ρ": "r", "σ": "s", "ς": "s", "τ": "t", "υ": "y", "φ": "ph", "χ": "ch", "ψ": "ps",
    "ω": "ō",
}
_ROUGH = "̔"
_DIAERESIS = "̈"


def transliterate(text: str) -> str:
    """Transliterate polytonic Greek, e.g. ψυχή → psychē, ὕβρις → hybris, εὐδαιμονία → eudaimonia."""
    out: list[str] = []
    words = unicodedata.normalize("NFD", text.lower())
    # Group each base letter with its combining marks.
    letters: list[tuple[str, str]] = []
    for ch in words:
        if unicodedata.combining(ch) and letters:
            base, marks = letters[-1]
            letters[-1] = (base, marks + ch)
        else:
            letters.append((ch, ""))
    for i, (base, marks) in enumerate(letters):
        prev = letters[i - 1][0] if i else ""
        nxt = letters[i + 1] if i + 1 < len(letters) else ("", "")
        word_start = not prev or not ("α" <= prev <= "ω" or prev == "ς")
        rough = _ROUGH in marks
        # Breathing sits on the second vowel of a diphthong: αὑ → hau
        if word_start and base in "αεηιουω" and nxt[0] in "ιυ" and _ROUGH in nxt[1] and _DIAERESIS not in nxt[1]:
            rough = True
        if base == "ρ" and (rough or word_start):
            out.append("rh")
            continue
        if base == "γ" and nxt[0] in "γκξχ":
            out.append("n")
            continue
        if base == "υ":
            in_diphthong = prev in "αεηο" and _DIAERESIS not in marks
            if rough and word_start:
                out.append("hy")
            else:
                out.append("u" if in_diphthong else "y")
            continue
        piece = _TRANSLIT.get(base, base)
        if rough and word_start and base in "αεηιοω":
            piece = "h" + piece
        out.append(piece)
    return "".join(out)


def slugify(lemma: str, homograph: int | None = None) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", strip_diacritics(transliterate(lemma)).lower()).strip("-")
    return f"{slug}-{homograph}" if homograph else slug
