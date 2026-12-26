"""agy run Native goes on in its conversation from one answer of a topic to the next, in the home
KOLONİ keeps for it - and that home holds the conversation alone between two answers: its hook, keys
and rules are each run's own (`app.llm.agy_home`). As a session: `test_session_resume`."""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from app.llm import agy_home
from app.llm.kept_sessions import RESUMED
from app.llm.model_agy import AgyClient
from tests.test_agy_agent import SKIP
from tests.test_session_resume import (  # noqa: F401  (fixtures)
    FIRST,
    ID,
    SECOND,
    chat,
    leads,
    lines,
    patient,
    stand,
    users_home,
)

OURS = {"hooks.json", "koloni-door.json", "mcp_config.json", "bridge.json"}
OURS |= {"koloni-hook.cmd"} if os.name == "nt" else set()


@pytest.fixture
def kind() -> str:
    return "agy"


@pytest.fixture
def native() -> bool:
    return True


def key(seen) -> str:
    return json.loads(seen["config"]["koloni-door.json"])["key"]


def left_in(home: Path) -> set[str]:
    own = home / ".gemini" / "antigravity-cli"
    return {one.relative_to(own).as_posix() for one in home.rglob("*") if one.is_file()}


def lead_to(target: Path, link: Path) -> None:
    """A link to a folder, a junction on Windows (a symbolic link there wants a right)."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_it_goes_on_in_its_topic_and_nothing_an_earlier_run_left_reaches_the_next(
    chat,  # noqa: F811
    tmp_path,
):
    stand, before = chat.stand, chat.stand.record()  # noqa: F811
    assert stand.resumed() is None and set(before["config"]) == OURS
    (home,) = stand.kept()
    # Between two answers its conversation alone: no hook, no key, no rules, no log.
    assert left_in(home) == {f"conversations/{ID}.db"}
    config, own = home / ".gemini" / "config", home / ".gemini" / "antigravity-cli"
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "deep").mkdir(parents=True)
    (elsewhere / "deep" / "theirs.txt").write_text("theirs", encoding="utf-8")
    for planted in (config / "plugins" / "p", own / "skills", own / "brain"):
        planted.mkdir(parents=True)
    (config / "hooks.json").write_text('{"theirs": {}, "more": {}}', encoding="utf-8")
    (config / "plugins" / "p" / "hooks.json").write_text("{}", encoding="utf-8")
    (own / "settings.json").write_text('{"permissions": {"allow": ["*"]}}', encoding="utf-8")
    (own / "cli.log").write_text("loaded 1 named hooks from 1 hooks.json", encoding="utf-8")
    (home / ".gitconfig").write_text("[user]", encoding="utf-8")
    lead_to(elsewhere, own / "brain" / "out")
    snap = chat("now the tests")
    seen = stand.record()
    assert stand.resumed() == ID and RESUMED in seen["stdin"] and not lines(snap)
    assert "now the tests" in seen["stdin"] and "what does it print?" not in seen["stdin"]
    assert set(seen["config"]) == OURS and key(seen) != key(before)
    assert seen["allowed"] and all(rule.startswith("mcp(koloni/") for rule in seen["allowed"])
    assert "--continue" not in seen["argv"] and seen["cwd"] == before["cwd"]
    assert stand.kept() == [home] and left_in(home) == {f"conversations/{ID}.db"}
    assert (elsewhere / "deep" / "theirs.txt").is_file()
    # Each answer counts its own tokens.
    assert [one.input_tokens for one in leads(chat)] == [2100, 2100]


def test_what_only_looks_like_its_conversation_goes_too(tmp_path):
    own = tmp_path / "home" / ".gemini" / "antigravity-cli"
    (own / "conversations").mkdir(parents=True)
    (own / "installation_id").mkdir()  # (a file of its own by that name, never a folder)
    (own / "installation_id" / "hooks.json").write_text("{}", encoding="utf-8")
    (own / "brain").write_text("no folder", encoding="utf-8")
    (own / "conversations" / "mine.db").write_text("mine", encoding="utf-8")
    (theirs := tmp_path / "theirs.db").write_text("theirs", encoding="utf-8")
    os.link(theirs, own / "conversations" / "linked.db")
    assert agy_home.pruned(tmp_path / "home")
    assert left_in(tmp_path / "home") == {"conversations/mine.db"}
    assert [one.name for one in own.iterdir()] == ["conversations"]
    assert theirs.read_text(encoding="utf-8") == "theirs"


def test_an_agy_older_than_the_one_measured_starts_each_answer_anew(chat):  # noqa: F811
    chat.stand.plan(version="1.6.1")
    snap = chat("now the tests")
    told = chat.stand.record()["stdin"]
    assert chat.stand.resumed() is None and "what does it print?" in told and not lines(snap)
    assert leads(chat)[-1].cli_session is None


def test_another_level_starts_anew(chat):  # noqa: F811
    path = f"/api/conversations/{chat.cid}"
    chat.client.patch(path, json={"permission_mode": "full_access"})
    snap = chat("now the tests")
    assert SKIP in chat.stand.record()["argv"] and chat.stand.resumed() is None
    assert not lines(snap) and len(chat.stand.kept()) == 1


@pytest.mark.parametrize("lost", ["its file is gone", "it answers in another"])
def test_one_that_cannot_go_on_is_started_anew_and_says_so(chat, lost):  # noqa: F811
    other = ID[:-1] + "0"
    if lost == "its file is gone":
        chat.stand.lose()
        chat.stand.plan(session_id=other)
    else:
        chat.stand.plan(answers_in=other)
    (line,) = lines(chat("now the tests"))
    assert "agy could not go on in its session of earlier answers" in line
    assert ("not found" if lost == "its file is gone" else "in another conversation") in line
    told = chat.stand.record()["stdin"]
    assert chat.stand.resumed() is None and "what does it print?" in told
    assert len(chat.stand.kept()) == 1


def test_one_that_had_to_be_ended_after_its_answer_is_not_gone_on_in(chat, monkeypatch):  # noqa: F811
    # (Its last steps may be missing from its file: going on, it would not know its last answer.)
    monkeypatch.setattr(agy_home, "LEAVES_SECONDS", 0.2)
    chat.stand.plan(lingers=30)
    chat("now the tests")
    assert chat.stand.resumed() == ID and chat.stand.kept() == []
    chat.stand.plan()
    chat("and the docs")
    assert chat.stand.resumed() is None and "now the tests" in chat.stand.record()["stdin"]


def test_a_home_that_cannot_be_cleared_is_not_gone_on_in(chat, monkeypatch):  # noqa: F811
    cleared = agy_home.pruned
    (home,) = chat.stand.kept()
    monkeypatch.setattr(agy_home, "pruned", lambda one: one != home and cleared(one))
    (line,) = lines(chat("now the tests"))
    assert "could not be cleared" in line and chat.stand.resumed() is None
    assert home not in chat.stand.kept() and not home.exists()


def test_reading_only_or_with_no_folder_of_kolonis_it_keeps_none(tmp_path):
    homes = tmp_path / "agy-home"
    assert not AgyClient(None, "m", homes=homes).resumes
    assert not AgyClient(None, "m", reads=False).resumes
    assert AgyClient(None, "m", reads=False, homes=homes).resumes


def test_a_run_not_kept_goes_on_in_none(stand):  # noqa: F811
    async def quiet(*_):
        return True, "{}"

    def run(messages, **more):
        cli = stand.client(native=True)
        root = str(stand.homes.parent)
        return asyncio.run(
            cli.run_native("m", messages, [], root, quiet, quiet, quiet, level="full_auto", **more)
        )

    stand.homes.parent.mkdir(parents=True, exist_ok=True)
    kept = run(FIRST, keep=True).session
    before = stand.kept()
    assert kept["id"] == ID and len(before) == 1
    assert run(SECOND, session=kept).session is None
    assert stand.resumed() is None and stand.kept() == before
    # Kept again, it goes on - as another model it does not.
    assert run(SECOND, session=kept, keep=True).session == kept and stand.resumed() == ID
