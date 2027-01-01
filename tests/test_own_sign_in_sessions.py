"""On the user's own sign-in Claude Code and Codex go on in their session from one answer of a topic
to the next too, natively and as a session - and KOLONİ removes nothing from the user's own ~/.claude
or ~/.codex (here a folder of the test's), whatever is deleted or swept."""

from pathlib import Path

import pytest

from app.config import load_settings
from app.llm.kept_sessions import (
    CLAUDE_SESSIONS,
    drop,
    drop_folder,
    forget_session,
    sweep_codex_threads,
    sweep_session_folders,
)
from app.told.clis import RESUMED
from tests.test_codex_resume import link, unlink
from tests.test_session_resume import (
    FIRST,
    HELD,
    ID,
    OWN,
    SECOND,
    Stand,
    chat,  # noqa: F401  (a fixture)
    leads,
    lines,
    native,  # noqa: F401  (a fixture)
    run,
    stand,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)

# (a provider's id, as its sign-in folder is named: `kept_sessions.FOLDER`)
P2 = "2" * 32

WAYS = pytest.mark.parametrize(
    ("kind", "native"),
    [("claude", True), ("claude", False), ("codex", True), ("codex", False)],
)
MINE = pytest.mark.parametrize("users_home", ["user/.cli"])
OTHER = "01a20e24-0000-7000-8000-00000000000f"  # (a session of the user's, none of KOLONİ's)


def files(folder: Path) -> dict[Path, bytes]:
    return {one: one.read_bytes() for one in folder.rglob("*") if one.is_file()}


def users(home: Path) -> dict[Path, bytes]:
    """The user's own folder, with a login and sessions of theirs."""
    for name in (
        "auth.json",
        "history.jsonl",
        f"projects/C--work/{OTHER}.jsonl",
        f"file-history/{ID}/one",
        f"file-history/{OTHER}/one",
        f"sessions/2026/11/24/rollout-x-{OTHER}.jsonl",
    ):
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        (home / name).write_text("theirs", encoding="utf-8")
    return files(home)


@WAYS
@MINE
def test_it_goes_on_in_its_session_and_nothing_is_ever_removed_from_the_users_folder(
    chat,  # noqa: F811
    settings_env,
    native,  # noqa: F811
):
    stand, runtime = chat.stand, load_settings(settings_env).runtime_root  # noqa: F811
    seen = users(stand.home)
    assert any(ID in one.name for one in seen)  # (KOLONİ's first answer's, kept there)
    snap = chat("now the tests")
    told = stand.record()["stdin"]
    assert stand.resumed() == ID and RESUMED in told and not lines(snap)
    assert "now the tests" in told and "what does it print?" not in told
    assert snap["agents"][-1]["compacts_itself"] is True
    # What a run was given - its MCP config, its bridge's port and key - is in neither folder.
    bridge = [p for p in (*files(stand.home), *files(runtime)) if p.name.endswith("ge.json")]
    assert not bridge and not [p for p in files(stand.home) if p.name == "mcp.json"]

    # KOLONİ's own working folder of the session (Claude Code as one session has one) stays for as
    # long as the session is on record - KOLONİ started again too - and goes with the topic.
    folders = lambda: set((runtime / "cli-homes" / CLAUDE_SESSIONS).glob("*"))  # noqa: E731
    first = folders()
    assert len(first) == (stand.kind == "claude" and not native)
    sweep_session_folders(runtime, [one.cli_session for one in leads(chat)])
    assert folders() == first

    second = ID[:-1] + "0"
    stand.plan(**{"thread_id" if stand.kind == "codex" else "session_id": second})
    chat("something else", new_topic=True)
    assert len(folders()) == len(first) and not folders() & first
    assert stand.resumed() is None and RESUMED not in stand.record()["stdin"]
    seen |= files(stand.home)
    assert any(second in one.name for one in seen)
    kept = [one.cli_session for one in leads(chat) if one.cli_session]
    assert kept and not any(one.get("home") for one in kept)

    # The chat deleted, the provider too, and KOLONİ started again.
    done = {"json": {"archived": True}, "headers": OWN}
    assert chat.client.patch(f"/api/conversations/{chat.cid}", **done).status_code == 200
    gone = chat.client.post("/api/conversations/delete", json={"ids": [chat.cid]}, headers=OWN)
    assert gone.json()["deleted"] == [chat.cid]
    assert not folders()
    assert chat.client.delete(f"/api/providers/{chat.provider}", headers=OWN).status_code == 204
    sweep_session_folders(runtime, [])
    sweep_codex_threads(runtime, [], [chat.provider])
    assert files(stand.home) == seen


@WAYS
@MINE
def test_a_session_the_user_removed_starts_anew_sent_everything_said_once(chat):  # noqa: F811
    for one in files(chat.stand.home):
        one.unlink()
    anew = ID[:-1] + "0"
    chat.stand.plan(**{"thread_id" if chat.stand.kind == "codex" else "session_id": anew})
    snap = chat("now the tests")
    told = chat.stand.record()["stdin"]
    assert chat.stand.resumed() is None and RESUMED not in told
    assert "what does it print?" in told and "now the tests" in told
    (line,) = lines(snap)
    assert "could not go on in its session of earlier answers" in line
    assert lines(chat("and the docs")) == [line] and chat.stand.resumed() == anew


@pytest.mark.parametrize("kind", ["claude", "codex"])
@MINE
def test_a_failed_turn_is_not_gone_on_in_and_its_session_stays_the_users(chat):  # noqa: F811
    ends = {"error": "boom"} if chat.stand.kind == "codex" else {"exit": 3, "stderr": "boom"}
    chat.stand.plan([{"say": "Let me look."}, ends])
    before = files(chat.stand.home)
    chat("now the tests", status="failed")
    assert before and files(chat.stand.home) == before
    chat.stand.plan()
    chat("and the docs")
    assert chat.stand.resumed() is None


@WAYS
def test_another_sign_in_never_goes_on_in_the_others_session(stand, native):  # noqa: F811
    mine, its_own = stand.client(native, signed_in=False), stand.client(native)
    asked = ("a-model", HELD[0], (), (), (), HELD[1])
    if native:
        assert mine._under(*asked) != its_own._under(*asked)
        return
    for one, other in ((mine, its_own), (its_own, mine)):
        kept = run(one, FIRST, keep=HELD)[0].session
        run(other, SECOND, session=kept, keep=HELD)
        assert stand.resumed() is None and "fix the greeting" in stand.record()["stdin"]


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_on_a_model_server_no_session_is_kept(stand):  # noqa: F811
    for own_tools in (True, False):
        cli = stand.client(own_tools, signed_in=False, server="http://127.0.0.1:9/v1")
        assert not cli.resumes and stand.client(own_tools, signed_in=False).resumes


def test_cli_homes_that_is_a_link_to_the_users_home_reaches_nothing_of_theirs(tmp_path):
    # (a FAKE home: `*/projects` of it is ~/.claude/projects)
    user, runtime = tmp_path / "user", tmp_path / "runtime"
    filed = user / ".claude" / "projects" / f"C--{'a' * 32}"
    filed.mkdir(parents=True)
    (user / ".codex" / "projects" / "x").mkdir(parents=True)
    theirs = [filed / "s.jsonl", user / ".codex" / "projects" / "x" / f"{OTHER}.jsonl"]
    for one in theirs:
        one.write_text("{}", encoding="utf-8")
    runtime.mkdir()
    homes = runtime / "cli-homes"
    link(homes, user)
    try:
        folder = homes / CLAUDE_SESSIONS / ("a" * 32)
        folder.mkdir(parents=True)
        drop_folder(folder, homes)
        forget_session({"id": OTHER, "home": str(homes / ".codex"), "cli": "claude"}, runtime)
        assert not folder.exists() and all(one.exists() for one in theirs)
    finally:
        unlink(homes)


def test_nothing_that_removes_a_session_reaches_the_users_folder(tmp_path):
    runtime, home = tmp_path / "runtime", tmp_path / "user" / ".cli"
    homes, before = runtime / "cli-homes", users(home)
    folder = homes / CLAUDE_SESSIONS / ("a" * 32)
    folder.mkdir(parents=True)
    # A client handed the user's folder as KOLONİ's, a record that names it...
    stand = Stand("codex", tmp_path, homes)  # noqa: F811
    codex = stand.client(native=True, home=home)
    codex._drop_thread(OTHER)
    for cli in ("codex", "claude"):
        forget_session({"id": OTHER, "home": str(home), "cli": cli}, runtime)
        forget_session({"id": OTHER, "cli": cli}, runtime)
    drop(home, home.parent)
    drop(home / "auth.json", homes)
    # ... and a sign-in folder of KOLONİ's that is a link to it, or holds links into it.
    provider = "b" * 32
    link(homes / provider, home)
    (homes / P2).mkdir()
    links = [homes / provider]
    for name in ("projects", "sessions", "file-history"):
        link(homes / P2 / name, home / name)
        links.append(homes / P2 / name)
    try:
        for one in (provider, P2):
            for cli in ("codex", "claude"):
                forget_session({"id": OTHER, "home": str(homes / one), "cli": cli}, runtime)
        sweep_codex_threads(runtime, [], [provider, P2])
        (home / "projects" / f"C--{folder.name}").mkdir()
        drop_folder(folder, homes)
        drop(homes / provider, homes)
        drop(homes / P2, homes)
        assert files(home) == before and (home / "projects" / f"C--{folder.name}").is_dir()
        assert not folder.exists()
    finally:
        for one in links:
            if one.exists():
                unlink(one)
