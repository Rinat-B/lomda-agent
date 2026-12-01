"""The final check on unseen material (Shaked clinics): the two lessons the agent built, their key
points and their findings, as fixtures. The report must not call taught points missing, must not list
as open a finding whose quoted text is gone when no checker looked again, and must name the screen."""

import json
from pathlib import Path

import pytest

from agent.evaluation import KEY_POINTS_PROMPT, coverage_summary, key_point_coverage
from agent.messages import msg
from agent.report import build_report, maybe_fixed

HOLDOUT = Path(__file__).parent / "fixtures" / "holdout"


def load(name: str, part: str):
    return json.loads((HOLDOUT / f"{name}_{part}.json").read_text(encoding="utf-8"))


def find(points, start: str) -> dict:
    return next(p for p in points if p["text"].startswith(start))


@pytest.mark.parametrize("name", ["privacy", "service"])
def test_the_report_used_the_saved_lesson(name):
    lesson = load(name, "lesson")
    assert lesson["screens"] and lesson["title"]


def test_privacy_points_the_lesson_teaches_in_other_words_are_taught():
    data, lesson = load("privacy", "coverage"), load("privacy", "lesson")
    taught, missing = key_point_coverage(data["points"], lesson, data["matches"])
    assert missing == []  # the six the old report called missing are all in the lesson
    need_to_know = find(data["points"], "עובד רשאי לעיין במידע רפואי רק")
    two_hours = find(data["points"], "עובד המגלה חשד לאירוע דליפת מידע")
    assert need_to_know in taught and two_hours in taught
    # the two-hour report is found by the words alone (dual form, stems), with no model quote
    words_only, _ = key_point_coverage([two_hours], lesson, {})
    assert words_only == [two_hours]


def test_service_two_hours_is_taught_and_the_dropped_table_column_is_missing():
    data, lesson = load("service", "coverage"), load("service", "lesson")
    taught, missing = key_point_coverage(data["points"], lesson, data["matches"])
    assert find(data["points"], "יש להשיב להודעה שהושארה תוך שעתיים") in taught  # "2 שעות עבודה", screen 2
    # a real gap: the table's "what to do when the target is not met" column was left out
    assert find(data["points"], "יש להעביר פנייה בכתב לממונה פניות הציבור") in missing


def test_details_about_the_training_are_not_key_points():
    assert "details about the training itself" in KEY_POINTS_PROMPT


@pytest.mark.parametrize("name, open_left, maybe", [("privacy", 0, 10), ("service", 2, 2)])
def test_open_findings_whose_quote_is_gone_are_listed_apart(name, open_left, maybe):
    data, lesson = load(name, "findings"), load(name, "lesson")
    open_ = [f for f in data["findings"] if f["status"] == "open"]
    gone = maybe_fixed(open_, lesson)
    assert len(gone) == maybe and len(open_) - len(gone) == open_left
    state = {"lesson": lesson, "findings": data["findings"], "cost_stop": data["cost_stop"], "review": data["review"]}
    report = build_report(state, [], lambda loc: "src")
    assert msg("report.maybe_fixed_title") in report and msg("report.counts_maybe", count=maybe) in report
    # without a stop, every finding was checked again: nothing is moved
    assert msg("report.maybe_fixed_title") not in build_report({**state, "cost_stop": None}, [], lambda loc: "src")


def test_a_whole_lesson_finding_says_so_instead_of_a_dash():
    data, lesson = load("service", "findings"), load("service", "lesson")
    report = build_report({"lesson": lesson, "findings": data["findings"]}, [], lambda loc: "src")
    assert "**מסך -**" not in report
    assert "**" + msg("report.fixed_item_lesson", category="x", round=1, problem="y").split("**")[1] + "**" in report


def test_coverage_summary_with_matches():
    data, lesson = load("privacy", "coverage"), load("privacy", "lesson")
    assert coverage_summary(data["points"], lesson, data["matches"])["percent"] == 100


def test_list_intros_must_be_whole_sentences_ending_with_a_colon():
    from agent.checkers import check_list_intros

    found = {(f.screen, f.evidence) for f in check_list_intros(load("privacy", "lesson"))}
    evidence = " | ".join(e for _, e in found)
    for fragment in ("כל עובד", "הציעו לו", "לשם כך", "אין"):
        assert fragment in evidence
    lesson = {"screens": [{"blocks": [
        {"type": "paragraph", "text": "לפני כל יציאה בודקים שלושה דברים:"}, {"type": "list", "items": ["a", "b"]},
        {"type": "paragraph", "text": "כל עובד:"}, {"type": "list", "items": ["a", "b"]},
        {"type": "paragraph", "text": "פסקה שלא לפני רשימה"}]}]}
    assert [f.evidence for f in check_list_intros(lesson)] == ["כל עובד:"]


def test_the_writer_is_told_about_list_intros_tables_and_inviting_illustrations():
    from agent.illustrations import BUILD_PROMPT
    from agent.writer import WRITE_PROMPT

    assert "ends with a colon" in WRITE_PROMPT and "keeps every column" in WRITE_PROMPT
    assert "every row" in WRITE_PROMPT
    assert "inviting and colourful" in BUILD_PROMPT and "4.5:1" in BUILD_PROMPT


def test_points_about_the_training_itself_are_dropped():
    from agent.evaluation import about_the_training, parse_key_points

    assert about_the_training("עובד קבלה חדש חייב להשתתף בהדרכת שירות בחודש הראשון לעבודתו.")
    assert about_the_training("ההדרכה כוללת תרגול מעשי בזוגות ונמשכת כ-45 דקות.")
    assert not about_the_training("יש להשיב להודעה שהושארה תוך שעתיים עבודה.")
    reply = '{"points": [{"text": "ההדרכה נמשכת 45 דקות", "source": "s"}, {"text": "מעדכנים בדקה ה-15", "source": "s"}]}'
    assert [p["text"] for p in parse_key_points(reply)] == ["מעדכנים בדקה ה-15"]


def test_list_intros_of_four_words_or_more_get_a_colon_in_code():
    from agent.checkers import check_list_intros, colon_list_intros

    lesson = load("privacy", "lesson")
    before = check_list_intros(lesson)
    screens, fixed = colon_list_intros(lesson["screens"])
    after = check_list_intros({**lesson, "screens": screens})
    assert fixed > 0 and len(after) < len(before)
    assert all(len(f.evidence.split()) < 4 for f in after)  # only short fragments ("כל עובד") stay findings
    assert any(f.evidence == "כל עובד" for f in after)
    first = next(b for b in screens[0]["blocks"] if b["type"] == "paragraph")
    assert first["text"].endswith(":")


def test_a_list_intro_fixed_in_code_says_so():
    """examples/internet_compliance (evals/rebuild_example.py): a colon set in code, not in a review round."""
    data, lesson = load("service", "findings"), load("service", "lesson")
    finding = {"id": "F99", "check": "list_intro", "category": "list_intro", "screen": 2, "status": "fixed",
               "fixed_round": "code", "problem": "intro"}
    report = build_report({"lesson": lesson, "findings": data["findings"] + [finding]}, [], lambda loc: "src")
    assert msg("report.fixed_item_code", screen=2, category=msg("report.category.list_intro"), problem="intro") \
        in report
