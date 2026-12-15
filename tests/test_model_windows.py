"""A Codex model's context window on the Models page comes from Codex's own catalogue (`codex debug
models`, `own_models.codex_windows`) before models.dev's, which is the vendor API's; neither: null.
Only the stand-in Codex runs here (`tests/fake_codex_app_server.py`, the catalogue in
`tests/data/codex_debug_models.json`, built from the 15 Dec 2026 measurement)."""

import functools
from pathlib import Path

import pytest

from app.api import providers as api
from app.llm import catalog, models_dev, own_models
from tests.conftest import scaled
from tests.test_own_models import FAKE_CODEX, add, marks, nothing_kept  # noqa: F401 - the fixture

FROM_CODEX = "from Codex itself; Codex uses 95 % of it"


@pytest.fixture
def codex(monkeypatch):
    """Codex installed and signed in, read through the stand-in; each catalogue read counted."""
    asked: list[str] = []
    real = own_models.codex_windows

    async def windows(executable, home, **more):
        asked.append("debug models")
        return await real(executable, home, **more)

    async def status(kind, executable, home=None):
        return True, "pro"

    monkeypatch.setattr(own_models, "codex_windows", windows)
    reader = functools.partial(own_models.codex, launcher=FAKE_CODEX)
    monkeypatch.setitem(own_models.READERS, "codex_cli", reader)
    monkeypatch.setattr(api.catalog, "installed", lambda kind, executable: True)
    monkeypatch.setattr(api.catalog, "status", status)
    return asked


def facts(client, made, name) -> dict:
    told = client.get(f"/api/providers/{made['id']}/model-facts?model={name}")
    assert told.status_code == 200, told.text
    return told.json()


def test_the_catalogue_printed_is_read_strictly():
    printed = (Path(__file__).parent / "data" / "codex_debug_models.json").read_text("utf-8")
    assert own_models._windows(printed) == {
        "gpt-6.3-astra": (272000, 95),
        "gpt-6.2-sol": (500000, 95),
        "gpt-6-luna": (272000, 95),
        "gpt-reserve": (272000, None),  # (no share said: none shown)
    }
    for odd in (
        "",
        "not json",
        "[]",
        '{"models": {}}',
        '{"models": [{"slug": "x", "context_window": true}]}',
        '{"models": [{"slug": "x", "context_window": 100000001}]}',  # (past any model's)
    ):
        assert own_models._windows(odd) == {}


def test_codexs_own_window_comes_first_then_models_devs_then_none(client, codex):
    made = add(
        client, "codex_cli", ["gpt-6.3-astra", "gpt-6-luna", "gpt-5.4-nano", "nobody-knows-1"]
    )
    assert marks(client, made)["gpt-6-luna"]["state"] == "usable"
    # models.dev has no gpt-6.3-astra: Codex's own figure alone, and no largest output
    astra = facts(client, made, "gpt-6.3-astra")
    assert (astra["own_window"], astra["sources"]["own_window"]) == (272000, FROM_CODEX)
    assert astra["context_window"] is None  # (what a role's card and a run read: unchanged)
    assert astra["max_output"] is None and "max_output" not in astra["sources"]
    # both know it: Codex's beside models.dev's 1,050,000 (the API's); its largest output models.dev's
    luna = facts(client, made, "gpt-6-luna")
    assert (luna["own_window"], luna["sources"]["own_window"]) == (272000, FROM_CODEX)
    assert (luna["context_window"], luna["sources"]["context_window"]) == (1050000, "models.dev")
    assert (luna["max_output"], luna["sources"]["max_output"]) == (128000, "models.dev")
    # only models.dev knows it: its figure, said to be its
    nano = facts(client, made, "gpt-5.4-nano")
    assert nano["own_window"] is None
    assert (nano["context_window"], nano["sources"]["context_window"]) == (400000, "models.dev")
    # neither: unknown, never another model's
    nobody = facts(client, made, "nobody-knows-1")
    assert nobody["context_window"] is None and nobody["own_window"] is None
    assert not {"context_window", "own_window"} & set(nobody["sources"])
    assert codex == ["debug models"]


def test_the_catalogue_is_read_with_the_list_and_again_on_check(client, codex):
    made = add(client, "codex_cli", ["gpt-6.3-astra"])
    marks(client, made)
    marks(client, made)
    assert codex == ["debug models"]  # (kept with the list)
    marks(client, made, again=True)
    assert codex == ["debug models"] * 2
    assert facts(client, made, "gpt-6.3-astra")["own_window"] == 272000


@pytest.mark.parametrize("how", ["old", "garbage", "hang"])
def test_a_codex_that_will_not_say_its_windows_leaves_models_devs(client, codex, monkeypatch, how):
    monkeypatch.setenv("FAKE_DEBUG_MODELS", how)
    monkeypatch.setattr(own_models, "WINDOW_SECONDS", scaled(2.0))
    made = add(client, "codex_cli", ["gpt-6.3-astra", "gpt-6-luna"])
    seen = marks(client, made)  # (the list is read all the same)
    assert seen["gpt-6-luna"]["state"] == "usable"
    assert facts(client, made, "gpt-6.3-astra")["own_window"] is None
    luna = facts(client, made, "gpt-6-luna")
    assert luna["own_window"] is None
    assert (luna["context_window"], luna["sources"]["context_window"]) == (1050000, "models.dev")


@pytest.mark.anyio
async def test_a_hanging_catalogue_read_is_ended(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_DEBUG_MODELS", "hang")
    monkeypatch.setattr(own_models, "WINDOW_SECONDS", scaled(2.0))
    started: list = []
    real = own_models.CodexCliClient._start

    async def start(self, *args, **kwargs):
        process, job = await real(self, *args, **kwargs)
        started.append(process)
        return process, job

    monkeypatch.setattr(own_models.CodexCliClient, "_start", start)
    assert await own_models.codex_windows(None, tmp_path / "home", launcher=FAKE_CODEX) == {}
    assert len(started) == 1 and started[0].returncode is not None


def test_an_alias_says_whose_figures_it_shows_and_they_are_the_same_figures():
    # (Claude Code's `fable` runs claude-fable-5-2; the shipped copy's newest Fable was 5-1.)
    copy = models_dev.load(None)
    alias, alias_said = catalog.facts("claude_cli", None, "fable", copy)
    label = alias_said["context_window"]
    assert label.startswith("models.dev (figures of claude-fable-") and label.endswith(")")
    whose = label.removeprefix("models.dev (figures of ").removesuffix(")")
    exact, exact_said = catalog.facts("claude_cli", None, whose, copy)
    assert alias == exact and alias["context_window"]  # (the same figures: only the words differ)
    assert alias_said["max_output"] == label and exact_said["context_window"] == "models.dev"
