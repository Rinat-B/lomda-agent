"""--fake-llm: the pytest fake model for developing and testing the desktop app. No model call, no
web search, nothing paid. It imports tests/test_lesson_flow.py, so it works from source only."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
GUARD_REPLY = '{"injection": false, "reason": "fake model"}'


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

    def fake_call(messages, **kwargs):
        try:
            return model(messages, **kwargs)
        except AssertionError:  # a prompt the flow fake does not know (the injection guard)
            return make_result(text=GUARD_REPLY)

    def no_search(messages, model, config=None):  # noqa: ARG001 - the real signature
        return research.SearchResult('{"facts": []}', [], model)

    def no_fetch(url):
        raise research.FetchError("fake mode does not download pages")

    setattr_fn(nodes, "call_llm", fake_call)
    setattr_fn(llm, "call_llm", fake_call)
    setattr_fn(research, "openrouter_search", no_search)
    setattr_fn(research, "fetch_page", no_fetch)
    setattr_fn(research, "render_page", no_fetch)
    return model
