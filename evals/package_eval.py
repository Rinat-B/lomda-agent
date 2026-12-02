r"""Finding 14(e): a lesson with no file, on the real (free) models and the real web search.

    .venv\Scripts\python -m evals.package_eval ["request"] [--searches N]

The request goes through the CLI graph in a throwaway data folder: the search offer is answered Y, and the
source package gate N (no lesson is built: only the facts are counted). --searches caps the searches below
the product's 12 to stay within an eval budget (about $0.007 a search). Results, with every fact's site and
status, go to evals/results/package_eval.md (the progress lines are on the console).
"""

import argparse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evals" / "results"
REQUEST = "בנה לומדת הכשרה על בטיחות בעבודה עם סולמות"


def main() -> int:
    from agent.config import configure_stdio, load_env

    configure_stdio()
    load_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("request", nargs="?", default=REQUEST)
    parser.add_argument("--searches", type=int, default=None)
    args = parser.parse_args()

    import agent.persistence as persistence
    import agent.source_package as sp
    from agent import cli
    from agent.commands import CommandHandler
    from agent.graph import build_graph
    from agent.mcp_client import MCPManager
    from agent.messages import msg
    from agent.session import Session

    folder = Path(tempfile.mkdtemp(prefix="package_eval_"))
    persistence.data_dir = lambda: folder / "data"
    persistence.output_dir = lambda: folder / "output"
    if args.searches:
        sp.PACKAGE_SEARCHES = args.searches
    def ask(prompt: str) -> str:
        if prompt == msg("gate.package.ask"):
            return "Y"
        if prompt == msg("package.ask"):
            return "N"
        return ""

    session, graph = Session(), build_graph()
    handler = CommandHandler(session, mcp=MCPManager(), graph=graph)
    started = time.monotonic()
    cli.run_turn(args.request, handler, graph, ask_fn=ask)
    state = graph.get_state(cli.graph_config(session)).values
    facts = state.get("web_facts") or []
    usage = session.usage
    count = {s: sum(f["status"] == s for f in facts) for s in ("verified", "unverified", "rejected")}
    out = [f"# Finding 14(e): a lesson with no file, real models and search ({time.strftime('%d.%m.%Y %H:%M')})", "",
           f"Request: \"{args.request}\". Searches allowed: {sp.PACKAGE_SEARCHES} (product: 12).", "",
           f"- Searches made: {(state.get('research') or {}).get('searches', 0)}",
           f"- Facts: {count['verified']} verified, {count['unverified']} unverified, {count['rejected']} rejected",
           f"- Source package gate reached: {'yes' if count['verified'] + count['unverified'] >= sp.PACKAGE_MIN_FACTS else 'no'}",
           f"- Model calls: {len(usage)}, cost ${sum(r.cost for r in usage):.4f}, {round(time.monotonic() - started)} s",
           "", "## Facts", ""]
    out += [f"- {f['id']} {f['status']} ({f.get('site')}, {f.get('tier') or '-'}): {f['fact']}"
            + (f" | {f.get('reason')}" if f.get("reason") else "") + f" | {f['url']}" for f in facts] or ["- none"]
    out += ["", "## Ideas searched", ""]
    out += [f"- [{i.get('round')}] {i.get('query')}" for i in (state.get("research") or {}).get("ideas") or []]
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / "package_eval.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(path.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
