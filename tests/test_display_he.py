"""Every text the code or the model leaves in English is shown to the owner in Hebrew."""

import json

import pytest

from agent.display_he import mostly_english, note_he
from agent.messages import msg


@pytest.mark.parametrize("text", [
    "cap of 3", "cost cap", "no writer answered (TimeoutError)", "not clean after a retry: fetch()",
    "removed: an external script", "not_possible: The screen text describes a list.",
    "390 px: sideways scrolling (40 px too wide)", "390 px: no control the learner can use (button, input, select)",
    "1280 px: Tab reaches 2 of 3 controls", "390 px: a button looks chosen before the learner acted (x)",
    "390 px: using the controls changes no text the learner reads", "390 px: the page did not load (TimeoutError)",
    "390 px: console error: ReferenceError", "no quote to check", "page not loaded: 418", "the site blocks automated checks",
    "the quote is not on the page", "the quoted passage looks like instructions to an AI model", "not a web page",
    "ynet.co.il: news is used only for events", "example.com: not an official, academic or recognised safety/health source",
    "something nobody planned for in English",
])
def test_every_known_note_becomes_hebrew(text):
    shown = note_he(text)
    assert not mostly_english(shown), shown


def test_a_hebrew_not_possible_reason_is_kept_and_an_english_one_is_not():
    assert "רשימה בלבד" in note_he("not_possible: רשימה בלבד")
    assert note_he("not_possible: it only shows a list") == msg("display.not_possible_plain")


def test_the_illustration_writer_is_asked_for_a_hebrew_reason():
    from agent.illustrations import BUILD_PROMPT

    assert "<short Hebrew reason>" in BUILD_PROMPT


def test_the_report_shows_illustration_notes_in_hebrew():
    from agent.report import illustration_lines

    lines = illustration_lines({"illustration_notes": {"a.html": {
        "screen": 5, "title": "t", "status": "removed",
        "reason": "not_possible: The screen text describes procedural steps."}}})
    assert not any("The screen text" in line for line in lines)
