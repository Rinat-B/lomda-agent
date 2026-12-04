"""Texts the code keeps in English (they also go back to the model in fix prompts) shown to the owner in
Hebrew: illustration notes and browser-check problems. Everything the report or a gate shows goes
through here; a text that is still mostly English (an old model reply) becomes a generic Hebrew line
instead of being shown as is."""

import re

from agent.messages import msg

_LATIN = re.compile(r"[A-Za-z]")
_HEBREW = re.compile(r"[֐-׿]")

# (pattern on the English note, message key, how to take the fields)
_PATTERNS = [
    (re.compile(r"^cap of (\d+)$"), "display.cap", lambda m: {"cap": m.group(1)}),
    (re.compile(r"^cost cap$"), "display.cost_cap", lambda m: {}),
    (re.compile(r"^no writer answered"), "display.no_writer", lambda m: {}),
    (re.compile(r"^not clean after a retry"), "display.not_clean", lambda m: {}),
    (re.compile(r"^removed: "), "display.removed_outside", lambda m: {}),
    (re.compile(r"^not_possible: (.*)$", re.S), "display.not_possible", lambda m: {"reason": m.group(1)}),
    (re.compile(r"^(\d+) px: sideways scrolling \((\d+) px too wide\)"), "display.sideways",
     lambda m: {"width": m.group(1), "extra": m.group(2)}),
    (re.compile(r"^(\d+) px: no control the learner can use"), "display.no_control", lambda m: {"width": m.group(1)}),
    (re.compile(r"^(\d+) px: Tab reaches (\d+) of (\d+) controls"), "display.tab",
     lambda m: {"width": m.group(1), "reached": m.group(2), "count": m.group(3)}),
    (re.compile(r"^(\d+) px: a button looks chosen"), "display.pressed", lambda m: {"width": m.group(1)}),
    (re.compile(r"^(\d+) px: using the controls changes no text"), "display.no_feedback", lambda m: {"width": m.group(1)}),
    (re.compile(r"^(\d+) px: the page did not load"), "display.not_loaded", lambda m: {"width": m.group(1)}),
    (re.compile(r"^(\d+) px: console error"), "display.console_error", lambda m: {"width": m.group(1)}),
    # web research (agent/research.py)
    (re.compile(r"^no quote to check"), "display.web_no_quote", lambda m: {}),
    (re.compile(r"^foreign characters in the fact: (?P<chars>.+)$"), "display.web_foreign",
     lambda m: {"chars": m.group("chars")}),
    (re.compile(r"^page not loaded"), "display.web_not_loaded", lambda m: {}),
    (re.compile(r"^the site blocks automated checks"), "display.web_blocked", lambda m: {}),
    (re.compile(r"^the quote is not on the page"), "display.web_quote_missing", lambda m: {}),
    (re.compile(r"instructions to an AI model"), "display.web_injection", lambda m: {}),
    (re.compile(r"^not a web page"), "display.web_not_page", lambda m: {}),
    (re.compile(r"^([^:]+): social network"), "display.web_social", lambda m: {"site": m.group(1)}),
    (re.compile(r"^([^:]+): .* is used only for"), "display.web_only_for", lambda m: {"site": m.group(1)}),
    (re.compile(r"^([^:]+): not an official"), "display.web_unofficial", lambda m: {"site": m.group(1)}),
]


def mostly_english(text: str) -> bool:
    return len(_LATIN.findall(text or "")) > 2 * len(_HEBREW.findall(text or ""))


def note_he(text: str) -> str:
    """An illustration note or a browser-check problem in Hebrew."""
    text = " ".join(str(text or "").split())
    for pattern, key, fields in _PATTERNS:
        m = pattern.search(text)
        if m:
            values = fields(m)
            if "reason" in values:
                reason = values["reason"]
                return msg(key, reason=reason) if reason and not mostly_english(reason) else msg("display.not_possible_plain")
            return msg(key, **values)
    return msg("display.other") if mostly_english(text) else text
