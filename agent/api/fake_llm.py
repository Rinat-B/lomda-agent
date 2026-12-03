"""--fake-llm: the pytest fake model for developing and testing the desktop app. No model call, no
web search, nothing paid. It imports tests/test_lesson_flow.py, so it works from source only."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
GUARD_REPLY = '{"injection": false, "reason": "fake model"}'


BUSY = {"left": 0, "where": "any"}  # a fake 429 for the next calls: "any" model call, or only the "search"


def arm_busy(times: int = 1, where: str = "any") -> None:
    """The next `times` calls (model calls, or web searches only) fail as if every free model were
    rate limited: the desktop's busy modal and a resume after it can be tried without a real 429."""
    BUSY.update(left=max(0, int(times)), where=where if where in ("any", "search") else "any")


def _busy(kind: str, role: str = "writer") -> None:
    from agent.errors import ModelsBusyError

    if BUSY["left"] > 0 and BUSY["where"] in ("any", kind):
        BUSY["left"] -= 1
        raise ModelsBusyError(role, 200, [])


class FakeUnavailable(RuntimeError):
    """The tests folder (and pytest) are not available, e.g. in the exe."""


def install(setattr_fn=setattr):
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    try:
        from tests.conftest import make_result
        from tests.test_lesson_flow import FakeModel
    except ImportError as e:
        raise FakeUnavailable(str(e)) from e

    import agent.llm as llm
    import agent.nodes as nodes
    from agent import research

    model = FakeModel()
    arm_busy(0)

    def fake_call(messages, **kwargs):
        _busy("model", kwargs.get("role", "writer"))
        try:
            return model(messages, **kwargs)
        except AssertionError:  # a prompt the flow fake does not know (the injection guard)
            return make_result(text=GUARD_REPLY)

    def no_search(messages, model, config=None):  # noqa: ARG001 - the real signature
        _busy("search")
        return research.SearchResult('{"facts": []}', [], model)

    def no_fetch(url):
        raise research.FetchError("fake mode does not download pages")

    import agent.cli as cli

    setattr_fn(cli, "BUSY_WAIT_MINUTES", 0)  # choice 1 of the busy modal tries again at once
    setattr_fn(nodes, "call_llm", fake_call)
    setattr_fn(llm, "call_llm", fake_call)
    setattr_fn(research, "openrouter_search", no_search)
    setattr_fn(research, "fetch_page", no_fetch)
    setattr_fn(research, "render_page", no_fetch)
    return model
