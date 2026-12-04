"""Finding 16: a lesson without a file names each web fact by its site (and the report also gives the
link), not as "web_sources.md, paragraph N"."""

from agent.mcp_servers.source_reader import read_text
from agent.messages import msg
from agent.nodes import source_label
from agent.source_package import package_markdown, web_locators
from agent.writer import source_line

FACTS = [
    {"id": "W1", "fact": "בודקים את הסולם לפני כל שימוש.", "quote": "inspect before use",
     "url": "https://www.osh.org.il/ladders", "title": "סולמות: הנחיות בטיחות", "status": "verified"},
    {"id": "W2", "fact": "שומרים על שלוש נקודות מגע.", "quote": "three points of contact",
     "url": "https://www.hse.gov.uk/ladders", "title": "Safe use of ladders", "status": "verified"},
]


def package_chunks(tmp_path):
    path = tmp_path / "web_sources.md"
    path.write_text(package_markdown("בטיחות בעבודה עם סולמות", FACTS), encoding="utf-8")
    _, chunks = read_text(path)
    return web_locators(chunks)


def test_each_fact_is_named_by_its_site_title_and_link(tmp_path):
    chunks = package_chunks(tmp_path)
    facts = [c for c in chunks if c["locator"].get("url")]
    assert {c["locator"]["file"] for c in facts} == {"osh.org.il", "hse.gov.uk"}
    first = next(c for c in facts if "בודקים" in c["text"])
    assert first["locator"]["url"] == FACTS[0]["url"] and first["locator"]["title"] == FACTS[0]["title"]
    assert all("web_sources.md" not in source_label(c["locator"]) for c in facts)


def test_the_title_line_stays_a_plain_paragraph(tmp_path):
    chunks = package_chunks(tmp_path)
    assert chunks[0]["locator"]["file"] == "web_sources.md"  # "# Web sources: ..." belongs to no fact


def test_gate_lesson_and_report_say_the_site(tmp_path):
    loc = next(c["locator"] for c in package_chunks(tmp_path) if c["locator"].get("url"))
    assert source_label(loc) == msg("rag.source.web", site="osh.org.il", title=FACTS[0]["title"])  # gates
    assert source_line([loc]) == "osh.org.il"  # the learner's source line
    from agent.report import web_lines

    lesson = {"screens": [{"id": "s1", "title": "t", "blocks": [{"sources": [loc]}]}]}
    lines = "\n".join(web_lines({"web_facts": [], "research": {"searches": 1}}, lesson))
    assert FACTS[0]["url"] in lines and "osh.org.il" in lines  # the report: site and link
