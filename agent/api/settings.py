"""The desktop app's settings file (the OpenRouter key). It lives in the app's config folder, never in
the repo: LOMDA_SETTINGS_FILE (set by Tauri to <app config dir>/settings.json), else
%APPDATA%/lomda-desktop/settings.json."""

import json
import os
from pathlib import Path

KEY_ENV = "OPENROUTER_API_KEY"
APP_FOLDER = "lomda-desktop"


def settings_file() -> Path:
    explicit = os.getenv("LOMDA_SETTINGS_FILE")
    if explicit:
        return Path(explicit)
    base = os.getenv("APPDATA") or str(Path.home() / ".config")
    return Path(base) / APP_FOLDER / "settings.json"


def load() -> dict:
    try:
        data = json.loads(settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_key_into_env() -> None:
    """At start: the saved key, unless the environment (Tauri, .env) already has one."""
    key = load().get("openrouter_api_key")
    if key and not os.getenv(KEY_ENV):
        os.environ[KEY_ENV] = key


def save_key(key: str) -> None:
    """Write the key to the settings file and use it in this process from now on."""
    path = settings_file()
    data = load()
    data["openrouter_api_key"] = key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.environ[KEY_ENV] = key


def key_hint() -> str | None:
    """The key's last four characters, to show that one is set."""
    key = os.getenv(KEY_ENV) or ""
    return key[-4:] if key else None
