"""manifest.json (appendix 1): valid JSON with every field, the right release links, the models from
models.yaml and the features that really exist."""

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
FIELDS = ("name", "version", "description", "creator_name", "contact_information", "release_date",
          "repository_url", "download_url", "target_audience", "professional_fields",
          "tasks_capable_of_performing", "examples_of_suitable_questions", "technical_specifications")
SPECS = ("framework", "llm_provider", "supported_models", "features_enabled", "required_permissions")


def models_in_yaml() -> set[str]:
    found: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, str) and "/" in node and " " not in node:
            found.add(node)

    walk(yaml.safe_load((ROOT / "agent" / "models.yaml").read_text(encoding="utf-8")))
    return found


def test_every_field_is_there_and_not_empty():
    for field in FIELDS:
        assert MANIFEST.get(field), field
    for field in SPECS:
        assert MANIFEST["technical_specifications"].get(field), field


def test_identity_and_links():
    assert MANIFEST["version"] == "1.0.0"
    assert MANIFEST["creator_name"] == "Rinat-B"
    assert MANIFEST["contact_information"] == "https://github.com/Rinat-B" and "@" not in json.dumps(MANIFEST)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", MANIFEST["release_date"])
    assert MANIFEST["repository_url"] == "https://github.com/Rinat-B/lomda-agent"
    assert MANIFEST["download_url"] == "https://github.com/Rinat-B/lomda-agent/releases/download/v1.0.0/agent.exe"


def test_examples_are_hebrew_and_three_to_five():
    examples = MANIFEST["examples_of_suitable_questions"]
    assert 3 <= len(examples) <= 5
    assert all(re.search(r"[\u0590-\u05FF]", e) for e in examples)


def test_models_and_features_match_the_code():
    spec = MANIFEST["technical_specifications"]
    assert spec["framework"] == "LangGraph" and spec["llm_provider"] == "OpenRouter"
    assert set(spec["supported_models"]) == models_in_yaml()
    assert spec["features_enabled"] == {"rag": True, "web_search": True, "code_execution": True, "mcp_support": True}
    for module in ("tools.py", "research.py", "illustrations.py", "mcp_client.py"):  # rag, web, code, mcp
        assert (ROOT / "agent" / module).is_file()
