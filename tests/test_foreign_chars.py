"""Characters that are not Hebrew, Latin, digits or punctuation: a web fact with them needs checking
(unverified), and in the lesson they are a language finding. Code only, no model."""

from agent.checkers import CODE_CHECKS, check_foreign_chars
from agent.display_he import note_he
from agent.foreign_chars import foreign_chars, foreign_words
from agent.messages import msg
from agent.research import UNVERIFIED, verify_fact

BAD = "מצايוד"  # two Arabic letters inside a Hebrew word (W11 in the ladders run)


def test_the_check_finds_other_scripts_and_lets_hebrew_latin_digits_and_punctuation_pass():
    assert foreign_chars(BAD) == "اي"
    assert foreign_chars('סולם A-frame, 3 נק\' מגע (75°) – "בטוח"! ‎café ①') == ""
    assert foreign_chars("שָׁלוֹם") == ""  # Hebrew points
    assert foreign_chars("лестница") and foreign_chars("梯子") and foreign_chars("٣")
    assert foreign_words(f"בודקים {BAD} לפני") == [BAD]


def test_a_web_fact_with_foreign_characters_needs_checking():
    fact = {"fact": f"יש לבדוק את ה{BAD} לפני העבודה", "quote": "x" * 40,
            "url": "https://www.osh.org.il/a", "kind": "guide"}
    out = verify_fact(fact, fetch=lambda url: "", small=None)
    assert out["status"] == UNVERIFIED and "foreign characters" in out["reason"]
    assert note_he(out["reason"]) == msg("display.web_foreign", chars="اي")


def test_in_the_lesson_it_is_a_finding():
    lesson = {"title": "t", "screens": [
        {"id": "s1", "title": "ok", "blocks": [{"type": "paragraph", "text": "טקסט תקין."}]},
        {"id": "s2", "title": "bad", "blocks": [{"type": "list", "items": [f"בודקים את ה{BAD}", "שלוש נקודות"]}]}]}
    findings = check_foreign_chars(lesson)
    assert [f.screen for f in findings] == [2] and findings[0].category == "language"
    assert BAD in findings[0].evidence
    assert "foreign_chars" in CODE_CHECKS
