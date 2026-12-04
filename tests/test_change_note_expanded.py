"""Finding 19: a topic that gained a web source and kept its earlier sources is "expanded", not
"new topic" plus "removed"."""

from agent.messages import msg
from agent.nodes import topics_change_note

FILE = {"file": "deck.pptx", "slide": 2, "paragraph": 1}
FILE2 = {"file": "deck.pptx", "slide": 3, "paragraph": 1}
WEB = {"file": "osh.org.il", "url": "https://www.osh.org.il/ladders", "title": "סולמות", "paragraph": 1}
BEFORE = [{"name": "הצבת סולם", "objective": "x", "sources": [FILE]},
          {"name": "בדיקה", "objective": "y", "sources": [FILE2]}]
FOCUS = [{"site": "osh.org.il"}]


def test_same_name_with_a_web_source_is_expanded():
    after = [{**BEFORE[0], "sources": [FILE, WEB]}, BEFORE[1]]
    note = topics_change_note(BEFORE, after, "תחפש באינטרנט", FOCUS)
    assert msg("gate.change.expanded", name="הצבת סולם", sites="osh.org.il") in note
    assert msg("gate.change.added", items="הצבת סולם") not in note
    assert "הוצא" not in note and "removed" not in note


def test_a_new_name_over_kept_sources_and_a_web_source_is_expanded_not_new_and_removed():
    after = [{"name": "הצבה נכונה של סולם", "objective": "x", "sources": [FILE, WEB]}, BEFORE[1]]
    note = topics_change_note(BEFORE, after, "תחפש באינטרנט", FOCUS)
    assert msg("gate.change.expanded", name="הצבה נכונה של סולם", sites="osh.org.il") in note
    assert msg("gate.change.added", items="הצבה נכונה של סולם") not in note
    assert msg("gate.change.removed", items="הצבת סולם") not in note


def test_a_topic_with_only_web_sources_is_still_new():
    after = BEFORE + [{"name": "שלוש נקודות מגע", "objective": "z", "sources": [WEB]}]
    note = topics_change_note(BEFORE, after, "תחפש באינטרנט", FOCUS)
    assert msg("gate.change.added", items="שלוש נקודות מגע") in note
    assert "הרחבתי" not in note
