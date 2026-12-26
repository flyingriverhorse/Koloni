"""What Codex signs in by."""

import tomllib
from pathlib import Path

# Codex's own sign-in's secret variables (codex-rs/login/src/auth/manager.rs, Apache-2.0).
# shortcut: a Native Codex is not given what a model provider of the user's config.toml signs in
# by (`provider_logins`), as its commands could read it; give it once one is used there.
CODEX_LOGINS = frozenset({"OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"})
# Bedrock's, as codex.exe names them (read in the program, 26 Dec 2026; no search run on it).
BEDROCK_LOGINS = frozenset(
    {
        "AWS_BEARER_TOKEN_BEDROCK",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_CONTAINER_AUTHORIZATION_TOKEN",
        "AWS_CONTAINER_CREDENTIALS_FULL_URI",
        "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
    }
)


def provider_logins(config: Path) -> frozenset[str]:
    """The secret variables, in capitals, the model provider Codex's config.toml sets signs in by:
    the one it names (`env_key`), or Bedrock's. None for no such provider or no readable file.
    shortcut: a key it sends in a header (`env_http_headers`) is not read; add it once met."""
    try:
        settings = tomllib.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    profile = _table(settings, "profiles", settings.get("profile"))
    name = profile.get("model_provider") or settings.get("model_provider")
    provider = _table(settings, "model_providers", name)
    if name == "amazon-bedrock" or "aws" in provider:
        return BEDROCK_LOGINS
    key = provider.get("env_key")
    return frozenset({key.upper()}) if isinstance(key, str) else frozenset()


def _table(settings: dict, of: str, name: object) -> dict:
    tables = settings.get(of)
    found = tables.get(name) if isinstance(tables, dict) and isinstance(name, str) else None
    return found if isinstance(found, dict) else {}
