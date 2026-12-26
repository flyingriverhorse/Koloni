"""What Codex signs in by."""

# Codex's own sign-in's secret variables (codex-rs/login/src/auth/manager.rs, Apache-2.0).
# shortcut: a model provider of the user's config.toml signs in by a variable it names
# (env_key), Bedrock by AWS's: those are held back; keep them once one is used.
CODEX_LOGINS = frozenset({"OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"})
