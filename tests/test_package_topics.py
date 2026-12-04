"""Finding 17, a lesson without a file (ladder safety): (a) the research stays on the requested subject and
says which aspects it did not cover; (b) facts are merged into learning units, not one topic per fact;
(c) a foreign-jurisdiction fact (HSE, OSHA) is marked, and Israeli sources come first."""

from agent import research
from agent.messages import msg
from agent.nodes import PACKAGE_TOPICS_NOTE
from agent.research import is_foreign_source
from agent.source_package import foreign_mark, format_package, package_markdown, uncovered_aspects


def test_queries_and_facts_are_anchored_to_the_requested_subject():
    assert "requested subject itself" in research.WIDE_IDEAS_PROMPT and "never widen" in research.WIDE_IDEAS_PROMPT
    assert "about the searched subject itself" in research.SEARCH_PROMPT


def test_aspects_without_a_usable_fact_are_reported():
    ideas = [{"idea": "inspection", "query": "בדיקת סולם לפני שימוש"},
             {"idea": "incidents", "query": "תאונות סולמות בישראל"}]
    usable = [{"idea": "inspection"}]
    assert uncovered_aspects(ideas, usable) == ["תאונות סולמות בישראל"]
    text = format_package({"request": "סולמות", "facts": [], "uncovered": ["תאונות סולמות בישראל"]})
    assert msg("package.uncovered", items="תאונות סולמות בישראל") in text


def test_a_lesson_from_web_facts_merges_them_into_learning_units():
    assert "never one topic per fact" in PACKAGE_TOPICS_NOTE and "fewest topics" in PACKAGE_TOPICS_NOTE


def test_foreign_jurisdiction_is_marked_and_israeli_sources_come_first(monkeypatch):
    assert is_foreign_source("https://www.hse.gov.uk/ladders") and is_foreign_source("https://www.osha.gov/x")
    assert not is_foreign_source("https://www.osh.org.il/a") and not is_foreign_source("https://www.gov.il/he/x")
    assert not is_foreign_source("https://www.nevo.co.il/law")
    hse = {"id": "W1", "fact": "סולם בזווית 75 מעלות.", "url": "https://www.hse.gov.uk/l", "site": "hse.gov.uk",
           "foreign": True, "status": "verified", "quote": "q"}
    assert msg("package.foreign", site="hse.gov.uk") in foreign_mark(hse)
    assert msg("package.foreign", site="hse.gov.uk") in package_markdown("סולמות", [hse])

    import agent.nodes as nodes
    from agent import source_package

    il = {**hse, "id": "W2", "url": "https://www.osh.org.il/l", "site": "osh.org.il", "foreign": False}
    monkeypatch.setattr(nodes, "research", lambda state, config: {
        "web_facts": [hse, il], "research": {"searches": 2, "ideas": []}})
    out = source_package.package_research({"question": "סולמות", "package": {}}, {"configurable": {}})
    assert [f["site"] for f in out["package"]["facts"]] == ["osh.org.il", "hse.gov.uk"]
