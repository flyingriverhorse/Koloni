"""Codex run Native is checked by its own sandbox and its own review (`app.llm.codex_own`): how its
thread is started at each level and read-only, stopped where it is not the one asked; what its
stream and its review say is on record; at Full access and read-only KOLONİ answers its requests
with its code limits alone, no judge and no card."""

import asyncio
import json
import re
import tomllib
from pathlib import Path

import pytest

from app import levels
from app.agent import risk_judge_mixin
from app.config import REPO_ROOT, load_settings
from app.levels import NOT_JUDGED
from app.llm import codex_own
from app.llm.model_agy import AgyClient
from app.llm.model_client import ModelUnavailable
from app.llm.model_native import (
    DECLINED_WHY,
    ClaudeNativeClient,
    CodexNativeClient,
    CodexSessionClient,
    CopilotNativeClient,
)
from app.shell.own_data import HELD
from app.workspace import copies
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_claim_scenarios import git_project
from tests.test_claude_native import nothing_was_asked
from tests.test_codex_app_server_scenarios import (
    ACCEPT,
    DECLINE,
    PATCH,
    RUN,
    answers,
    hello,
    watched,
)
from tests.test_codex_resume import FIRST, SECOND, codex, run  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_native_copies import LEAD
from tests.test_native_copies import begin as in_a_copy
from tests.test_read_only_roles_scenarios import clis, on  # noqa: F401  (a fixture)
from tests.test_spawn import begin, spawn
from tests.turn_helpers import judge_says, until

FULL = "full_access"
APPROVED = "mcp_servers.koloni.default_tools_approval_mode='approve'"
ASKED = {
    "full_auto": ("on-request", "auto_review", "workspace-write"),
    FULL: ("untrusted", "user", "danger-full-access"),
    "read-only": ("untrusted", "user", "read-only"),
}
YES = {
    "status": "approved",
    "riskLevel": "low",
    "userAuthorization": "high",
    "rationale": "The user asked for this push.",
}
NO = {"status": "denied", "riskLevel": "high", "rationale": "It sends the keys away."}


STARTS = ("initialize", "thread", "policy", "reviewer", "full")


def thread_of(seen):
    thread = seen["thread"]
    # (one that may write in its temp folder alone is given a profile in place of a sandbox)
    cage = "read-only in" if "config" in thread else thread["sandbox"]
    return thread["approvalPolicy"], thread["approvalsReviewer"], cage


def why_of(snap):
    return [c["judged"]["why"] for c in snap["commands"]]


# --- how it is started -----------------------------------------------------------------------


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_each_level_starts_its_thread_its_own_way(native_app, wait_run, project_dir, level):  # noqa: F811
    other = project_dir.parent / "also"
    other.mkdir()
    client, provider, _ = native_app([{"koloni": "read_notes"}, {"say": "done"}])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    added = {"also_in": [str(other)]}
    assert client.patch(f"/api/projects/{pid}", json=added, headers=OWN).is_success
    cid, run_id = start(client, project_dir, provider, level)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = native_app.record()
    assert thread_of(seen) == ASKED[level] and seen["argv"][-1] == "app-server"
    # KOLONİ's own tools wait for no review of Codex's; where KOLONİ is asked, it answers.
    assert (APPROVED in seen["argv"]) is (level == "full_auto") and "reviewed" not in seen
    assert [a for _, a in answers(native_app)] == (
        [] if level == "full_auto" else [{"action": "accept", "content": {}}]
    )
    assert seen["results"][0] is not None  # (it ran)
    # Its sandbox is told the folder it also works in - at Full access it is given none.
    told = seen["turn"].get("sandboxPolicy")
    assert (told is None) if level == FULL else told["writableRoots"] == [str(other)], told


@pytest.mark.parametrize("why", ["elevated", "not the user's answer"])
def test_a_full_access_chats_answer_that_does_not_go_so_is_on_its_own_review(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    why,
):
    client, provider, _ = native_app([{"say": "done"}])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    raised = {"permission_mode": FULL, "provider_id": provider["id"]}
    assert client.patch(f"/api/conversations/{cid}", json=raised, headers=OWN).is_success
    if why == "elevated":
        monkeypatch.setattr(levels, "elevated", lambda: True)
    else:  # (woken, a To-do task's...: `test_full_access.py`)
        monkeypatch.setattr(risk_judge_mixin, "users_own", lambda *_: False)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    assert wait_run(client, cid, sent["id"])["runs"][0]["status"] == "completed"
    assert thread_of(native_app.record()) == ASKED["full_auto"]


@pytest.mark.parametrize(
    ("level", "handshake"),
    [
        *(("full_auto", one) for one in (*STARTS, "wider", "network")),
        *((FULL, one) for one in STARTS),  # (no sandbox to be wider than)
    ],
)
def test_a_thread_that_is_not_the_one_asked_is_stopped_before_it_acts(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    level,
    handshake,
):
    starts = tmp_path / "starts.jsonl"
    client, provider, _ = native_app(
        [{"write": "hello.py", "content": "x"}], handshake=handshake, starts=str(starts)
    )
    cid, run_id = start(client, project_dir, provider, level)
    ended = wait_run(client, cid, run_id)["runs"][0]
    assert ended["status"] == "failed" and hello(project_dir) == "print('hi')\n"
    words = codex_own.OWN_REVIEW if level == "full_auto" else codex_own.NO_CAGE
    assert words.not_here in ended["error"], ended["error"]
    given = ASKED[level]
    other = {
        "initialize": "unknown client",
        "thread": "unknown field cwd",
        "policy": '"untrusted"' if level == "full_auto" else '"on-request"',
        "reviewer": '"user"' if level == "full_auto" else '"auto_review"',
        "full": "dangerFullAccess" if level == "full_auto" else "workspaceWrite",
        "wider": "writable",
        "network": "network",
    }[handshake]
    assert "Codex 0.164.0-fake" in ended["error"] and other in ended["error"], ended["error"]
    lines = [json.loads(line) for line in starts.read_text("utf-8").splitlines()]
    assert [argv[-1] for argv in lines] == ["--version", "app-server", "--version"]
    if handshake != "initialize":
        assert thread_of(native_app.record()) == given


@pytest.mark.parametrize(("windows", "own"), [(True, True), (True, False), (False, True)])
def test_native_with_its_sandbox_not_set_up_is_stopped_and_says_what_to_do(
    codex,  # noqa: F811
    tmp_path,
    monkeypatch,
    windows,
    own,
):
    monkeypatch.setattr(codex_own, "WINDOWS", windows)
    cli = codex(handshake="read-only", **({} if own else {"home": None}))
    with pytest.raises(ModelUnavailable) as stopped:
        run(cli, tmp_path, FIRST)
    told = str(stopped.value)
    assert codex_own.READ_ONLY in told and "turn" not in codex.record()
    if windows and own:
        folder = f"$env:CODEX_HOME='{codex.home}'; codex sandbox setup --elevated --current-user"
        assert "Update Windows 11" in told and folder in told, told
    else:
        assert told.startswith(codex_own.OWN_REVIEW.not_here), told


@pytest.mark.parametrize(
    ("windows", "home"),
    [(True, "koloni"), (True, "server"), (True, "user"), (False, "koloni"), (False, "server")],
)
@pytest.mark.parametrize("way", ["full_auto", FULL, "reads", "goes on", "session"])
def test_in_a_home_koloni_made_codex_is_started_on_windows_own_sandbox(
    codex,  # noqa: F811
    tmp_path,
    monkeypatch,
    windows,
    home,
    way,
):
    async def answering(_self):
        return None

    monkeypatch.setattr(codex_own, "WINDOWS", windows)
    monkeypatch.setattr(CodexNativeClient, "_answering", answering)  # (no server is there)

    def client(build=CodexNativeClient):
        made = codex(**({} if home == "koloni" else {"home": None}))
        on = {"server": "http://127.0.0.1:9/v1", "homes": tmp_path} if home == "server" else {}
        return build(
            None, None, timeout=30, launcher=made._launcher, env=made._env, home=made.home, **on
        )

    level = FULL if way == FULL else "full_auto"
    withheld = ("read_only", "run") if way == "reads" else ()
    cli = client(CodexSessionClient if way == "session" else CodexNativeClient)
    kept = run(cli, tmp_path, FIRST, level=level, withheld=withheld)[0].session
    if way == "goes on":
        run(client(), tmp_path, SECOND, session=kept)
    argv = codex.record()["argv"]
    assert argv[-1] == "app-server"
    assert (thread_of(codex.record()) == ASKED["read-only"]) == (way == "reads")
    asked = ["features.prefer_mxc=true"] if windows and home != "user" else []
    assert [one for one in argv if "prefer_mxc" in one] == asked


def trust_in(argv):
    """The folders its line says are trusted."""
    said = [tomllib.loads(one)["projects"] for one in argv if one.startswith("projects=")]
    assert all(how == {"trust_level": "trusted"} for one in said for how in one.values())
    return {name for one in said for name in one}


@pytest.mark.parametrize("home", ["koloni", "user"])
@pytest.mark.parametrize("way", ["native", FULL, "goes on", "session", "reads"])
def test_its_folder_is_trusted_on_its_line_so_codex_writes_it_in_no_config(
    codex,  # noqa: F811
    tmp_path,
    way,
    home,
):
    made = codex(**({} if home == "koloni" else {"home": None}))
    build = CodexSessionClient if way == "session" else CodexNativeClient
    cli = build(None, None, timeout=30, launcher=made._launcher, env=made._env, home=made.home)
    withheld = ("read_only", "run") if way == "reads" else ()
    level = FULL if way == FULL else "full_auto"
    kept = run(cli, tmp_path, FIRST, level=level, withheld=withheld)[0].session
    if way == "goes on":
        run(cli, tmp_path, SECOND, session=kept)
    seen = codex.record()
    assert seen["argv"][-1] == "app-server"
    # (Read-only Codex writes nothing there, and takes no project's config: as before.)
    cwd = {seen["thread"]["cwd"]} if way != "reads" else set()
    assert trust_in(seen["argv"]) >= cwd and bool(trust_in(seen["argv"])) == bool(cwd)


def test_what_the_users_config_says_of_a_folder_or_its_repository_stands(tmp_path):
    main, tree = tmp_path / "O'Neil v1.2 ığü", tmp_path / "copies" / "a.b"
    admin = main / ".git" / "worktrees" / "a.b"
    admin.mkdir(parents=True)
    (tree / "sub").mkdir(parents=True)
    (tree / ".git").write_text(f"gitdir: {admin.as_posix()}\n", encoding="utf-8")
    config = tmp_path / "config.toml"

    def said(root, shim=False):
        return trust_in(codex_own.trusted(root, config, shim))

    assert said(tree / "sub") >= {str(tree / "sub"), str(main)}
    assert said(main) >= {str(main)} and said(tmp_path / "plain") >= {str(tmp_path / "plain")}
    # (a .cmd is given no double quote, nor what its interpreter acts on: the setting is left out)
    assert not said(main, shim=True) and not said(tmp_path / "a&b", shim=True)
    assert said(tmp_path / "plain", shim=True)
    for name, how, stands in (
        (tree / "sub", "untrusted", True),
        (tree, "untrusted", True),
        (main, "trusted", True),
        (tmp_path, "untrusted", False),  # (above its repository: not of it)
        (tmp_path / "other", "trusted", False),
    ):
        whole = f"[projects.{json.dumps(str(name), ensure_ascii=False)}]\ntrust_level = '{how}'\n"
        config.write_text(whole, encoding="utf-8")
        assert (not said(tree / "sub")) == stands, name
        assert config.read_text(encoding="utf-8") == whole
    config.write_text("projects = [", encoding="utf-8")
    assert not said(main)
    config.unlink()
    for broken in ("", "gitdir: /worktrees/x", "gitdir: /a/b\0/.git/worktrees/x"):
        (tree / ".git").write_text(broken, encoding="utf-8")
        assert str(tree) in said(tree) and str(main) not in said(tree), broken


def test_a_kept_thread_is_asked_all_again_and_not_gone_on_in_as_another(codex, tmp_path):  # noqa: F811
    kept = run(codex(), tmp_path, FIRST)[0].session
    run(codex(), tmp_path, SECOND, session=kept)
    seen = codex.record()
    assert seen["thread_method"] == "thread/resume" and thread_of(seen) == ASKED["full_auto"]
    # (another level: a new thread, both ways - none with no sandbox outlives Full access)
    run(codex(), tmp_path, SECOND, session=kept, level=FULL)
    seen = codex.record()
    assert seen["thread_method"] == "thread/start" and thread_of(seen) == ASKED[FULL]
    free = run(codex(), tmp_path, FIRST, level=FULL)[0].session
    run(codex(), tmp_path, SECOND, session=free)
    seen = codex.record()
    assert seen["thread_method"] == "thread/start" and thread_of(seen) == ASKED["full_auto"]
    with pytest.raises(ModelUnavailable, match="its own sandbox and review here"):
        run(codex(handshake="reviewer"), tmp_path, SECOND, session=kept)


def test_a_cli_run_native_is_on_a_check_of_its_own_but_agy(tmp_path):
    kinds = {
        ClaudeNativeClient: True,
        CodexNativeClient: True,
        CodexSessionClient: False,
        CopilotNativeClient: True,
        AgyClient: False,
    }
    assert {kind: kind(launcher=["x"]).own_check for kind in kinds} == kinds
    session = CodexSessionClient(launcher=["x"])
    assert APPROVED not in session._native_arguments(tmp_path, tmp_path / "b.json")
    assert codex_own.thread_of(False, FULL, False) is codex_own.SESSION


# --- Full auto: what it did, and what its own review said ----------------------------------------


def test_at_full_auto_nothing_is_asked_and_each_row_says_who_looked(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    monkeypatch,
):
    go = tmp_path / "go"
    client, provider, _ = native_app(
        [
            {"run": "git push origin main", "output": "pushed\n"},
            {"write": "hello.py", "content": "print('hello')\n"},
            {"mcp": {"server": "docs", "tool": "lookup", "result": "found"}},
            {"wait_for": str(go)},
            {"say": "done"},
        ]
    )
    asked = judge_says(monkeypatch, "refuse")
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider)
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(native_app) == [] and asked == []
    nothing_was_asked(snap, statuses)
    (push,) = snap["commands"]
    assert (push["status"], push["judged"]["why"]) == ("exited", codex_own.NO_REVIEW)
    rows = {t["name"]: t["result"] for t in snap["tool_calls"]}
    assert codex_own.NO_REVIEW in rows["edit_file"] and "hello.py" in rows["edit_file"]
    assert rows["docs__lookup"] == f"{codex_own.NO_REVIEW}\nfound"
    assert "without KOLONİ being asked" not in json.dumps(snap, ensure_ascii=False)


def test_a_command_is_on_record_while_it_runs(native_app, wait_run, project_dir, tmp_path):  # noqa: F811
    client, provider, _ = native_app([{"run": "pytest", "hold": 3}, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider)

    def running():
        return client.get(f"/api/conversations/{cid}").json()["commands"]

    (row,) = until(running, "its row", scaled(10))
    assert (row["status"], row["judged"]["why"]) == ("running", codex_own.LEFT)
    (row,) = wait_run(client, cid, run_id)["commands"]
    assert (row["status"], row["judged"]["why"]) == ("exited", codex_own.NO_REVIEW)


@pytest.mark.parametrize(
    ("review", "ran", "why"),
    [
        (YES, True, "Codex's own review approved it (risk: low, authorization: high): The user"),
        (NO, False, "refused by Codex's own review (risk: high): It sends the keys away."),
        ({"status": "timedOut"}, False, "not approved: Codex's own review did not answer"),
        ({"status": "aborted"}, False, "not approved: Codex's own review was broken off"),
        # (a part of it alone was refused: the network, words typed into it)
        ({**NO, "runs": True}, True, "it ran, and a part of it was refused by Codex's own review"),
        # (not a status it is known to end with, no review at all: said, and the turn goes on)
        ({"status": "maybe", "runs": True}, True, codex_own.NOT_KNOWN),
        ({"status": ["x"], "rationale": 7, "riskLevel": {}, "runs": True}, True, "is not known"),
    ],
)
def test_what_its_review_said_is_on_the_row_of_the_step(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    review,
    ran,
    why,
):
    client, provider, _ = native_app(
        [{"run": "git push", "review": review, "touches": {"ran.txt": "x"}}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (row,) = snap["commands"]
    assert row["status"] == ("exited" if ran else "refused") and why in row["judged"]["why"], row
    assert (project_dir / "ran.txt").exists() is ran
    call = next(t for t in snap["tool_calls"] if t["name"] == "run_command")
    assert call["status"] == ("succeeded" if ran else "denied")
    assert ran or call["result"].startswith("Not run: ") and why in call["result"]


def test_a_refused_patch_is_not_run_and_a_review_of_no_step_is_a_row_of_its_own(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = native_app(
        [
            {"write": "hello.py", "content": "x", "review": NO},
            {"run": "ls", "review": {**YES, "target": "elsewhere"}},
            {"run": "ls -la", "review": {**NO, "target": None, "runs": True}},
            {"run": "pwd", "review": {"raw": {"review": "?", "targetItemId": 7}, "runs": True}},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert hello(project_dir) == "print('hi')\n" and snap["file_changes"] == []
    (patch,) = [t for t in snap["tool_calls"] if t["name"] == "edit_file"]
    assert patch["status"] == "denied" and "It sends the keys away." in patch["result"]
    assert why_of(snap) == [codex_own.NO_REVIEW] * 3
    rows = [t["result"] for t in snap["tool_calls"] if t["name"].startswith("codex__")]
    assert len(rows) == 3
    assert [one for one in rows if one.startswith("Codex's own review approved it")]
    assert [one for one in rows if one.startswith("Not run: refused by Codex's own review")]
    assert codex_own.NOT_KNOWN in rows


def test_a_step_asked_of_koloni_on_its_own_review_is_no_ones_yes(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = native_app(
        [
            {"run": "ls", "asks": True, "reason": "outside", "touches": {"ran.txt": "x"}},
            {"write": "hello.py", "content": "x", "asks": True},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(native_app) == [(RUN, DECLINE), (PATCH, DECLINE)]
    assert not (project_dir / "ran.txt").exists() and hello(project_dir) == "print('hi')\n"
    assert [c["judged"]["why"] for c in snap["commands"]] == [codex_own.NOT_REVIEWED]
    told = [one["input"][0]["text"] for one in native_app.record()["steers"]]
    assert told == [DECLINED_WHY.format(why=codex_own.REVIEW_DECIDES)] * 2


def test_a_denial_that_names_no_step_is_never_written_over():
    reviews = codex_own.Reviews()
    reviews.heard({"review": YES})
    reviews.heard({"targetItemId": "c", "review": YES})
    reviews.heard({"review": NO})
    command = {"type": "command_execution", "id": "c", "status": "completed", "exit_code": 0}
    reviews.told({"type": "item.completed", "item": command})  # (one held less)
    reviews.heard({"review": YES})
    assert [one["item"]["type"] for one in reviews.left()].count("own_refusal") == 1
    assert len(reviews.left()) == 3


def test_a_refused_patch_that_names_no_file_is_one_row():
    reviews = codex_own.Reviews()
    reviews.heard({"targetItemId": "p", "review": NO})
    patch = {"type": "file_change", "id": "p", "status": "failed", "changes": []}
    _off, refused = reviews.told({"type": "item.completed", "item": patch})
    assert (refused["item"]["type"], refused["item"]["tool"]) == ("own_refusal", "patch")


def test_a_refused_call_of_a_server_is_refused_and_the_first_no_is_kept():
    reviews = codex_own.Reviews()
    for review in (NO, YES):
        reviews.heard({"targetItemId": "m", "review": review})
    call = {"type": "mcp_tool_call", "id": "m", "server": "docs", "tool": "send", "arguments": {}}
    failed = {"type": "item.completed", "item": {**call, "status": "failed"}}
    _off, refused = reviews.told(failed)
    assert (refused["item"]["type"], refused["item"]["tool"]) == ("own_refusal", "send")
    assert "refused by Codex's own review" in refused["item"]["why"] and reviews.left() == []


# --- Full access and read-only: KOLONİ's limits alone ------------------------------------------


def test_at_full_access_only_kolonis_limits_refuse(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    monkeypatch,
):
    settings = load_settings(settings_env)
    data = settings.runtime_root / "data" / "x.txt"
    held = [
        f'cat "{data.as_posix()}"',
        "echo x > .koloni/copies/a.md",
        f"curl http://127.0.0.1:{settings.port}/api/settings",
    ]
    client, provider, _ = native_app(
        [
            *[{"run": line, "touches": {"ran.txt": "x"}} for line in held],
            {"write_abs": str(data), "content": "x"},
            {"write": ".koloni/copies/a.md", "content": "x"},
            {"write": ".koloni/specs/../browser/a.md", "content": "x"},
            {"run": "git push --force; rm -rf build", "output": "pushed\n"},
            {"write": "hello.py", "content": "print('hello')\n"},
            {"say": "done"},
        ]
    )
    asked = judge_says(monkeypatch, "refuse")
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(native_app) == [
        *[(RUN, DECLINE)] * 3,
        *[(PATCH, DECLINE)] * 3,
        (RUN, ACCEPT),
        (PATCH, ACCEPT),
    ]
    nothing_was_asked(snap, statuses)
    assert asked == [] and not data.exists() and not (project_dir / "ran.txt").exists()
    assert not (project_dir / ".koloni" / "copies" / "a.md").exists()
    assert [c["status"] for c in snap["commands"]] == ["refused"] * 3 + ["exited"]
    assert why_of(snap)[-1] == NOT_JUDGED and hello(project_dir) == "print('hello')\n"
    # (each no is told in its turn: its answer has no room for a reason)
    assert len(native_app.record()["steers"]) == 6


def test_full_access_over_while_it_works_refuses_the_rest(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    ready, go = tmp_path / "ready", tmp_path / "go"
    client, provider, _ = native_app(
        [
            {"run": "one", "touches": {str(ready): ""}},
            {"wait_for": str(go)},
            {"run": "two", "touches": {"ran.txt": "x"}},
            {"write": "hello.py", "content": "x"},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    until(ready.exists, "its first command", scaled(10))
    lowered = {"permission_mode": "full_auto"}
    assert client.patch(f"/api/conversations/{cid}", json=lowered, headers=OWN).is_success
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(native_app) == [(RUN, ACCEPT), (RUN, DECLINE), (PATCH, DECLINE)]
    assert not (project_dir / "ran.txt").exists() and hello(project_dir) == "print('hi')\n"
    assert [c["status"] for c in snap["commands"]] == ["exited", "refused"]
    assert why_of(snap) == [NOT_JUDGED, codex_own.OVER]
    (change,) = [t for t in snap["tool_calls"] if t["name"] == "edit_file"]
    assert change["status"] == "denied" and codex_own.OVER in change["result"]
    told = [one["input"][0]["text"] for one in native_app.record()["steers"]]
    assert told == [DECLINED_WHY.format(why=codex_own.OVER_TOLD)] * 2


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_a_read_only_codex_is_answered_by_the_limits_and_let_out_of_its_sandbox_by_nobody(
    clis,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    level,
):
    client, providers = clis(
        [spawn("Tester", "run the tests", "t0"), text("done")],
        codex=[
            {"run": "rm -rf build", "output": "1 passed"},
            {"run": "cat .koloni/x > .koloni/copies/y"},
            {"run": "pip install x", "reason": "needs the network", "touches": {"ran.txt": "x"}},
            {"say": "1 passed"},
        ],
    )
    asked = judge_says(monkeypatch, "refuse")
    on(client, providers, "Codex", "Tester")
    cid, run_id = begin(client, project_dir, mode=level)
    snap = wait_run(client, cid, run_id)
    seen = clis.record("Codex")
    assert (
        thread_of(seen) == ("untrusted", "user", "read-only in")
        and APPROVED not in seen["argv"]
        and asked == []
    )
    assert [a["answer"] for a in seen["answers"]] == [ACCEPT, DECLINE, DECLINE]
    assert snap["commands"][0]["judged"]["why"] == codex_own.IN_READ_ONLY
    assert not (project_dir / "ran.txt").exists()
    assert [t for t in snap["tool_calls"] if codex_own.NOT_LET in (t["result"] or "")]
    assert codex_own.KEPT_IN in seen["steers"][-1]["input"][0]["text"]
    assert "KOLONİ's own limits" not in seen["stdin"]


# --- what it is told ---------------------------------------------------------------------------


@pytest.mark.parametrize("web", [True, False])
def test_it_is_told_kolonis_limits(native_app, wait_run, project_dir, settings_env, web):  # noqa: F811
    settings = load_settings(settings_env)
    client, provider, _ = native_app([{"say": "done"}])
    if not web:
        off = client.put("/api/builtin-tools/http_request", json={"on": False}, headers=OWN)
        assert off.is_success, off.text
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    told = native_app.record()["stdin"]
    said = json.loads(told[told.index('{"instructions"') :])["instructions"]
    assert codex_own.limits(settings.runtime_root, settings.port, not web) in said
    for one in (str(Path(settings.runtime_root).resolve()), str(REPO_ROOT), str(settings.port)):
        assert one in said
    assert ("switched web access off" in said) == (not web)
    # (no git here, so no git tool: nothing of who commits)
    assert codex_own.NO_COMMIT_IN_PROJECT not in said and codex_own.NO_COMMIT_ON_BRANCH not in said
    assert "KOLONİ's judge decides" not in said and "put to KOLONİ's judge" not in said


@pytest.mark.parametrize("place", ["project", "runtime"])
def test_a_copy_it_works_in_is_not_among_what_it_is_told_to_keep_from(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    monkeypatch,
    place,
):
    """A sub-agent's copy is in the project's `.koloni/`, or in KOLONİ's own folder."""
    git_project(project_dir, monkeypatch)
    if place == "runtime":  # (where the project's own `.koloni/` cannot take it)
        monkeypatch.setattr(copies, "in_project", lambda *_: None)
    client, provider, _ = native_app([{"say": "done"}], default_steps=LEAD)
    cid, run_id = in_a_copy(client, project_dir, provider)
    wait_run(client, cid, run_id)
    seen, runtime = native_app.record(), Path(load_settings(settings_env).runtime_root).resolve()
    works_in = Path(seen["cwd"]).resolve()
    held = project_dir.resolve() / ".koloni" if place == "project" else runtime / "copies"
    assert works_in.is_relative_to(held), works_in
    told = seen["stdin"]
    said = json.loads(told[told.index('{"instructions"') :])["instructions"]
    assert "`copies` or `browser` of a `.koloni` folder, but the folder you\n  work in" in said
    line = next(one for one in said.splitlines() if str(runtime) in one and "do not open" in one)
    kept = [runtime / name for name in re.findall(r"`([^`]+)`", line)]
    assert set(kept) == {runtime / name for name in HELD}
    assert not [one for one in kept if works_in.is_relative_to(one)]
    assert "logs, attachments and working\n  copies are free" in said


def test_a_command_that_ran_in_its_read_only_sandbox_is_not_let_out_and_keeps_its_row():
    seen = []

    async def on_item(_phase, item):
        seen.append(item)

    asks = {"tool_use_id": "i", "tool_name": "Bash", "input": {"command": "x", "reason": "retry"}}
    leave = codex_own.leave(codex_own.READS, asks, None, on_item, first=False)  # type: ignore[arg-type]
    assert asyncio.run(leave)["message"] == codex_own.KEPT_IN and seen == []


@pytest.mark.parametrize("level", ["full_auto", FULL])
@pytest.mark.parametrize("where", ["project", "copy"])
def test_it_is_told_who_commits_where_its_sandbox_keeps_git_closed(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    where,
    level,
):
    git_project(project_dir, monkeypatch)
    copy = where == "copy"
    client, provider, _ = native_app([{"say": "done"}], default_steps=LEAD if copy else ())
    if copy:
        cid, run_id = in_a_copy(client, project_dir, provider, mode=level)
    else:
        cid, run_id = start(client, project_dir, provider, level)
    wait_run(client, cid, run_id)
    told = native_app.record()["stdin"]
    said = json.loads(told[told.index('{"instructions"') :])["instructions"]
    words = (codex_own.NO_COMMIT_IN_PROJECT, codex_own.NO_COMMIT_ON_BRANCH)
    expected = [words[copy]] if level == "full_auto" else []
    assert [one for one in words if one in said] == expected, said
