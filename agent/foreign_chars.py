"""Characters that are not Hebrew, Latin, digits or punctuation, in learner text and web facts.

A model sometimes slips a letter of another script into a Hebrew word ("מצايוד": two Arabic letters
inside a Hebrew word). No checker model is needed to see it: letters outside the Hebrew and Latin
blocks, digits that are not 0-9, and combining marks that are not Hebrew points are flagged in code.
Punctuation, symbols and spaces of any kind are fine.
"""

import unicodedata

_LATIN = ((0x0041, 0x005A), (0x0061, 0x007A), (0x00C0, 0x024F), (0x1E00, 0x1EFF))
_HEBREW = ((0x0590, 0x05FF), (0xFB1D, 0xFB4F))


def _in(code: int, ranges) -> bool:
    return any(lo <= code <= hi for lo, hi in ranges)


def is_foreign(ch: str) -> bool:
    category = unicodedata.category(ch)
    code = ord(ch)
    if category.startswith("L"):
        return not (_in(code, _HEBREW) or _in(code, _LATIN) or ch in "ªº")
    if category == "Nd":
        return not ("0" <= ch <= "9")
    if category.startswith("M"):
        return not _in(code, _HEBREW)
    return False


def foreign_chars(text: str) -> str:
    """The foreign characters in the text, in order, each once ("" when there are none)."""
    return "".join(dict.fromkeys(ch for ch in str(text or "") if is_foreign(ch)))


def foreign_words(text: str) -> list[str]:
    """The words that hold a foreign character (the evidence a finding shows)."""
    return list(dict.fromkeys(w for w in str(text or "").split() if foreign_chars(w)))
