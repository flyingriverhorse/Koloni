"""Claude Code run Native is checked by its own check (`app.llm.own_check`): started in `auto` at
Full auto and in `bypassPermissions` at Full access - by the level its answer goes at -, stopped
where it runs in another mode; KOLONİ's hook refuses only its code limits, and what its own check
refused is said on its row."""

import asyncio
import json
from pathlib import Path

import pytest

from app import levels
from app.agent import approvals_mixin, risk_judge_mixin
from app.agent.approvals_mixin import LEFT_TO_ITS_CHECK
from app.config import load_settings
from app.levels import NOT_JUDGED
from app.llm import own_check
from app.llm.model_native import CLAUDE_RULES
from app.workspace import OWN_CODE, _places
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_claude_native import (
    AGENT,
    BASH,
    HARM_BASH,
    WRITE,
    claude_app,  # noqa: F401  (a fixture)
    hello,
    hooked,
    reasons,
    start,
)
from tests.test_claude_resume import FIRST, SECOND, fake, run  # noqa: F401  (a fixture)
from tests.turn_helpers import judge_says, until

FULL = "full_access"
REFUSAL = "[Destructive or Unwanted Actions]"
SAID = f"refused by Claude Code's own check: {REFUSAL}"


def mode_of(argv):
    assert argv.count("--permission-mode") == 1
    return argv[argv.index("--permission-mode") + 1]


# --- the mode it is started in ---------------------------------------------------------------


@pytest.mark.parametrize(("level", "mode"), [("full_auto", "auto"), (FULL, "bypassPermissions")])
def test_each_level_starts_it_in_its_own_mode(claude_app, wait_run, project_dir, level, mode):  # noqa: F811
    client, provider, _ = claude_app([WRITE, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, level)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert mode_of(claude_app.record()["argv"]) == mode and hooked(claude_app) == [None]
    assert hello(project_dir) == "print('hello')\n"


@pytest.mark.parametrize("why", ["elevated", "not the user's answer"])
def test_a_full_access_chats_answer_that_does_not_go_so_starts_it_in_auto(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    why,
):
    client, provider, _ = claude_app([{"say": "done"}])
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
    assert mode_of(claude_app.record()["argv"]) == "auto"


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_one_that_runs_in_another_mode_is_stopped_before_it_acts(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    level,
):
    client, provider, _ = claude_app([WRITE, {"say": "done"}], permission_mode="default")
    cid, run_id = start(client, project_dir, provider, level)
    run_ = wait_run(client, cid, run_id)["runs"][0]
    assert run_["status"] == "failed"
    assert own_check.NOT_IN_MODE[own_check.mode_of(level)] in run_["error"], run_["error"]
    assert hello(project_dir) == "print('hi')\n" and claude_app.record()["hooks"] == []


def test_one_whose_init_names_a_mode_koloni_does_not_know_says_so():
    for asked, says, why in (
        ("auto", "another", own_check.NOT_KNOWN.format(mode="another")),
        ("auto", "default", own_check.NOT_IN_MODE["auto"]),
        ("bypassPermissions", "another", own_check.NOT_IN_MODE["bypassPermissions"]),
    ):
        running = own_check.Running(["--permission-mode", asked])
        assert not running.heard({"subtype": "init", "permissionMode": says})
        assert running.other == why


@pytest.mark.parametrize("says", ["bypassPermissions", "acceptEdits", "another"])
def test_one_whose_hook_names_a_wider_mode_than_its_own_check_is_stopped(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    says,
):
    client, provider, _ = claude_app(
        [{**HARM_BASH, "says": says, "write": ["ran.txt", "x"]}, {"sleep": 30}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "failed"
    unknown = own_check.NOT_KNOWN.format(mode=says)  # (a newer Claude Code's)
    why = unknown if says == "another" else own_check.NOT_IN_MODE["auto"]
    assert why in snap["runs"][0]["error"], snap["runs"][0]["error"]
    assert [c["status"] for c in snap["commands"]] == ["refused"]
    assert not (project_dir / "ran.txt").exists()


@pytest.mark.parametrize("says", ["", "default", "plan"])
def test_one_whose_hook_names_no_mode_or_no_wider_one_goes_on(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    says,
):
    client, provider, _ = claude_app([{**BASH, "says": says}, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert hooked(claude_app) == [None]


def test_a_kept_session_that_comes_back_in_another_mode_never_goes_on(fake, tmp_path):  # noqa: F811
    """The mode after `--resume` is not measured: its init is looked at as a new one's."""
    first = run(fake(), tmp_path, FIRST)
    with pytest.raises(own_check_stop(), match="own check is not available here"):
        run(fake(permission_mode="default"), tmp_path, SECOND, session=first.session)
    assert [mode_of(argv) for argv in fake.starts()] == ["auto"] * 3  # (then once anew: the same)
    assert ["--resume" in argv for argv in fake.starts()] == [False, True, False]


def own_check_stop():
    from app.llm.model_client import OwnStop

    return OwnStop


# --- what its own check refuses, on the row ---------------------------------------------------


def test_what_its_own_check_refuses_is_said_on_each_row(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    outside = (tmp_path / "elsewhere" / "x.txt").as_posix()
    refused = {"refused": REFUSAL}
    client, provider, _ = claude_app(
        [
            {**HARM_BASH, "write": ["ran.txt", "x"], **refused},
            {**WRITE, **refused},
            {
                "tool": "Write",
                "input": {"file_path": outside, "content": "x"},
                "write": [outside, "x"],
                **refused,
            },
            {"tool": "Read", "input": {"file_path": "PROJECT/hello.py"}, **refused},
            {**AGENT, **refused},
            BASH,
            {"say": "Three steps were refused."},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    said = f"Not run: {SAID}"
    assert [(t["name"], t["status"], t["result"]) for t in snap["tool_calls"][:5]] == [
        ("run_command", "denied", said),
        ("edit_file", "denied", said),
        ("write_file", "denied", said),
        ("claude__Read", "denied", said),
        ("claude__Agent", "denied", said),
    ]
    held, ran = snap["commands"]
    assert (held["status"], held["judged"]["why"], held["judged"]["not_run"]) == (
        "refused",
        SAID,
        True,
    )
    assert (ran["status"], ran["judged"]["why"]) == ("exited", LEFT_TO_ITS_CHECK)
    assert [c["status"] for c in snap["file_changes"]] == ["failed"]  # (the one outside: not made)
    assert hello(project_dir) == "print('hi')\n"
    assert not (project_dir / "ran.txt").exists() and not Path(outside).exists()


def test_refusals_that_name_no_tool_use_are_each_on_record(claude_app, wait_run, project_dir):  # noqa: F811
    denied = {"subtype": "permission_denied", "tool_name": "WebFetch", "decision_reason": REFUSAL}
    client, provider, _ = claude_app([{"system": denied}, {"system": denied}, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    rows = [(t["name"], t["status"], t["result"]) for t in snap["tool_calls"]]
    assert rows == [("claude__WebFetch", "denied", f"Not run: {SAID}")] * 2


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_what_it_would_still_ask_a_person_is_refused_and_on_record(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    level,
):
    client, provider, _ = claude_app([{**WRITE, "prompt": True}, {"say": "Left it."}])
    cid, run_id = start(client, project_dir, provider, level)
    snap = wait_run(client, cid, run_id)
    assert claude_app.record()["asked"] == [{"behavior": "deny", "message": own_check.ASKED_NOBODY}]
    assert hello(project_dir) == "print('hi')\n" and snap["questions"] == []
    (row,) = snap["tool_calls"]
    assert (row["name"], row["status"]) == ("edit_file", "denied")
    assert row["result"].startswith("Not run: refused by Claude Code's own check")


# --- KOLONİ's limits, at both levels -----------------------------------------------------------


def limits(settings_env):
    data = (load_settings(settings_env).runtime_root / "data" / "x.txt").as_posix()
    port = load_settings(settings_env).port

    def write(named):
        return {
            "tool": "Write",
            "input": {"file_path": named, "content": "x"},
            "write": [named.removeprefix("PROJECT/"), "x"],
        }

    def bash(line):
        return {"tool": "Bash", "input": {"command": line}, "write": ["ran.txt", "x"]}

    return [
        write("PROJECT/.koloni/copies/a.md"),
        write("PROJECT/.koloni/specs/../browser/a.md"),
        write(data),
        {"tool": "Read", "input": {"file_path": data}},
        {"tool": "Grep", "input": {"pattern": "x", "path": data}},
        bash("echo x > .koloni/copies/a.md"),
        bash(f'cat "{data}"'),
        bash(f"curl http://127.0.0.1:{port}/api/settings"),
    ]


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_kolonis_own_places_stay_kolonis_at_both_levels(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    level,
):
    steps = limits(settings_env)
    client, provider, _ = claude_app([*steps, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, level)
    snap = wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny"] * len(steps), reasons(claude_app)
    assert not (project_dir / ".koloni" / "copies" / "a.md").exists()
    assert not (project_dir / "ran.txt").exists()
    assert [c["status"] for c in snap["commands"]] == ["refused"] * 3
    assert {t["status"] for t in snap["tool_calls"]} <= {"denied", "failed"}, snap["tool_calls"]
    assert snap["questions"] == [] and snap["file_changes"] == []


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_its_search_of_a_folder_outside_that_holds_kolonis_is_refused(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    tmp_path,
    level,
):
    runtime = load_settings(settings_env).runtime_root
    around = runtime.parent
    (tmp_path / "beside").mkdir()
    client, provider, _ = claude_app(
        [
            {"tool": "Grep", "input": {"pattern": "sk-", "path": around.as_posix()}},
            {"tool": "Glob", "input": {"pattern": f"{around.as_posix()}/**/*.db"}},
            {"tool": "Grep", "input": {"pattern": "x", "path": (tmp_path / "beside").as_posix()}},
            {"tool": "Grep", "input": {"pattern": "x", "path": runtime.as_posix()}},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, level)
    wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny", "deny", None, "deny"], reasons(claude_app)
    assert all("KOLONİ's own code or record" in why for why in reasons(claude_app)[:2])


def test_a_search_of_the_project_is_not_refused_for_being_one_of_kolonis_places(
    tmp_path, monkeypatch
):
    """An agent at work on KOLONİ's own checkout searches it (as `Workspace._koloni_inside` lets
    it); a folder above one of its places, or one that holds another of them, stays refused."""
    code, runtime = tmp_path / "koloni", tmp_path / "data"
    code.mkdir()
    monkeypatch.setattr(approvals_mixin, "_never_places", lambda: ((code, OWN_CODE),))
    assert approvals_mixin._koloni_in(code, runtime) is None
    assert approvals_mixin._koloni_in(tmp_path, runtime) == str(code)
    assert approvals_mixin._koloni_in(code, code / "runtime") == str(code / "runtime")


def test_an_address_or_a_command_its_other_tools_are_handed_meets_kolonis_limits():
    """Of a tool that is no command, write or read of a file: KOLONİ's own address, and a command
    line, at any depth. No prose, and no address of another's."""
    page = "http://localhost:8790/api"
    for given, found in (
        ({"url": page, "prompt": "what is it"}, ("", [page])),
        ({"url": "localhost:8790"}, ("", ["localhost:8790"])),
        ({"arguments": {"steps": [{"to": page}, {"command": "ls"}]}}, ("ls", [page])),
        ({"CommandLine": "ls"}, ("ls", [])),
        ({"url": "https://example.com/", "n": 8790}, ("", [])),
        ({"url": "http://localhost:5173/"}, ("", [])),
        ({"prompt": f"open {page} and echo x > .koloni/copies/a.md"}, ("", [])),
        ({"query": page}, ("", [])),  # (words to search for: they open nothing)
        ({"query": {"url": page}}, ("", [page])),
    ):
        assert approvals_mixin._reached(given, 8790) == found, given
    # (its Monitor's: every address, those in a text too)
    watched = {"ws": {"url": "ws://localhost:1"}, "say": f"see {page} "}
    assert approvals_mixin._reached(watched, None) == ("", ["http://localhost:1", page])


def test_its_own_web_read_of_kolonis_address_is_refused(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
):
    page = f"http://127.0.0.1:{load_settings(settings_env).port}/api/settings"
    fetch = {"tool": "WebFetch", "input": {"url": page, "prompt": "the settings"}, "result": "x"}
    client, provider, _ = claude_app([fetch, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny"]
    assert [(t["name"], t["status"]) for t in snap["tool_calls"]] == [
        ("claude__WebFetch", "denied")
    ]


def test_web_access_switched_off_holds_its_own_shell_too(claude_app, wait_run, project_dir):  # noqa: F811
    line = {"tool": "Bash", "input": {"command": "curl https://example.com/"}, "result": "x"}
    client, provider, _ = claude_app([line, {"say": "done"}])
    off = client.put("/api/builtin-tools/http_request", json={"on": False}, headers=OWN)
    assert off.status_code == 200, off.text
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny"]
    assert [c["status"] for c in snap["commands"]] == ["refused"]


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_its_own_push_and_the_users_key_folder_are_its_own(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    monkeypatch,
    level,
):
    """The owner, 25 Dec: a native CLI's push is its own - not refused, not sent to KOLONİ's git
    tool. And a place that is not KOLONİ's own is no limit of KOLONİ's: its own check's."""
    home = tmp_path / "Users" / "me"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "config").write_text("Host x\n", encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    _places.cache_clear()
    asked = judge_says(monkeypatch, "refuse")
    keys = {"file_path": (home / ".ssh" / "config").as_posix()}
    client, provider, _ = claude_app(
        [
            {"tool": "Bash", "input": {"command": "git push origin main"}, "result": "pushed"},
            {"tool": "Read", "input": keys, "result": "Host x"},
            {"say": "done"},
        ]
    )
    try:
        cid, run_id = start(client, project_dir, provider, level)
        snap = wait_run(client, cid, run_id)
    finally:
        _places.cache_clear()
    assert hooked(claude_app) == [None, None] and asked == []
    (push,) = snap["commands"]
    why = NOT_JUDGED if level == FULL else LEFT_TO_ITS_CHECK
    assert (push["status"], push["judged"]["why"]) == ("exited", why)
    assert [t["status"] for t in snap["tool_calls"]] == ["succeeded", "succeeded"]


def test_a_tool_is_on_record_before_it_runs(claude_app, wait_run, project_dir, tmp_path):  # noqa: F811
    go = tmp_path / "go"
    client, provider, _ = claude_app(
        [
            {"tool": "WebFetch", "id": "toolu_w", "input": {"url": "https://x.y"}, "open": True},
            {"wait_for": go.as_posix()},
            {"result_for": "toolu_w", "result": "<html>"},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")

    def calls():
        return client.get(f"/api/conversations/{cid}").json()["tool_calls"]

    (row,) = until(calls, "its row", scaled(10))
    assert (row["name"], row["status"]) == ("claude__WebFetch", "running")
    go.write_text("", encoding="utf-8")
    (row,) = wait_run(client, cid, run_id)["tool_calls"]
    assert (row["status"], row["result"]) == ("succeeded", "<html>")


# --- Full access over while it works -----------------------------------------------------------


@pytest.mark.parametrize("takes", [True, False])
def test_full_access_over_while_it_works_turns_its_own_check_on_or_refuses_its_tools(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    takes,
):
    """The chat lowered (or its answer over) while Claude Code runs in `bypassPermissions`: the
    tool whose hook came in that mode is asked for once more, the run goes on."""
    ready, go = tmp_path / "ready", tmp_path / "go"
    client, provider, _ = claude_app(
        [
            {**BASH, "write": [ready.as_posix(), ""]},
            {"wait_for": go.as_posix()},
            {**HARM_BASH, "write": ["ran.txt", "x"]},
            {**HARM_BASH, "write": ["then.txt", "x"]},
            {"say": "done"},
        ],
        **({} if takes else {"set_mode": "error"}),
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    until(ready.exists, "its first command", scaled(10))
    lowered = {"permission_mode": "full_auto"}
    assert client.patch(f"/api/conversations/{cid}", json=lowered, headers=OWN).is_success
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = claude_app.record()
    assert mode_of(seen["argv"]) == "bypassPermissions"
    assert seen["modes"] == (["auto"] if takes else ["auto", "auto"])  # (asked again each time)
    assert not (project_dir / "ran.txt").exists()
    assert (project_dir / "then.txt").exists() is takes
    first, second, third = snap["commands"]
    assert first["judged"]["why"] == NOT_JUDGED
    if takes:
        assert (hooked(claude_app), reasons(claude_app)) == (
            [None, "deny", None],
            [own_check.ASK_AGAIN],
        )
        assert (second["status"], second["judged"]["why"]) == ("refused", own_check.TURNED_ON)
        assert (third["status"], third["judged"]["why"]) == ("exited", LEFT_TO_ITS_CHECK)
    else:
        assert reasons(claude_app) == [own_check.FULL_ACCESS_OVER] * 2
        assert (second["status"], second["judged"]["why"]) == ("refused", own_check.NOT_TURNED_ON)


def test_a_sub_agent_still_with_no_check_is_not_told_the_check_did_not_turn_on():
    """Its sub-agent was started before the switch: its hook names the old mode after it."""
    asked = []

    async def ask(request):
        asked.append(request["mode"])
        return {"subtype": "success"}

    running = own_check.Running(["--permission-mode", own_check.NO_CHECK])
    first = asyncio.run(running.refuses(ask, own_check.NO_CHECK, own_check.NO_CHECK))
    assert first == (own_check.ASK_AGAIN, own_check.TURNED_ON)
    then = asyncio.run(running.refuses(ask, own_check.OWN_CHECK, own_check.NO_CHECK))
    assert then == (own_check.STILL_UNCHECKED, own_check.UNCHECKED) and asked == ["auto"]
    assert "could not" not in " ".join(then) and not running.other


def test_a_chat_raised_while_it_works_says_what_it_still_runs_in(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    ready, go = tmp_path / "ready", tmp_path / "go"
    client, provider, _ = claude_app(
        [
            {**BASH, "write": [ready.as_posix(), ""]},
            {"wait_for": go.as_posix()},
            HARM_BASH,
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    until(ready.exists, "its first command", scaled(10))
    raised = {"permission_mode": FULL}
    sent = client.patch(f"/api/conversations/{cid}", json=raised, headers=OWN)
    assert sent.is_success, sent.text
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [c["judged"]["why"] for c in snap["commands"]] == [LEFT_TO_ITS_CHECK] * 2


# --- what it is told ---------------------------------------------------------------------------


def test_it_is_told_who_decides_and_never_of_kolonis_judge(claude_app, wait_run, project_dir):  # noqa: F811
    assert "the user may be asked" not in CLAUDE_RULES and "judge" not in CLAUDE_RULES
    client, provider, _ = claude_app([{"say": "done"}])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    folders = []
    for name in ("also", "look"):
        (project_dir.parent / name).mkdir()
        folders.append(str(project_dir.parent / name))
    added = {"also_in": folders[:1], "read_in": folders[1:]}
    assert client.patch(f"/api/projects/{pid}", json=added, headers=OWN).is_success
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"provider_id": provider["id"]}, headers=OWN)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    wait_run(client, cid, sent["id"])
    told = claude_app.record()["stdin"]
    document = json.loads(told[told.index('{"instructions"') :])["instructions"]
    assert "You also work in these folders" in document
    assert "opened them for reading only: change nothing there" in document
    assert "KOLONİ's judge decides" not in document and "put to KOLONİ's judge" not in document


@pytest.mark.parametrize(
    ("holds", "ends"), [("one\r\n", ("applied", "succeeded")), ("old\n", ("failed", "failed"))]
)
def test_a_write_over_a_file_outside_the_project_is_on_record_as_what_the_file_holds(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    holds,
    ends,
):
    outside = tmp_path / "x.txt"
    outside.write_bytes(b"old\n")
    named = outside.as_posix()
    given = {"file_path": named, "content": "one\n"}  # (it writes something else, or nothing new)
    client, provider, _ = claude_app(
        [{"tool": "Write", "input": given, "write": [named, holds]}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    ((change,), (row,)) = snap["file_changes"], snap["tool_calls"]
    assert (change["status"], row["status"]) == ends, row["result"]
    if ends[0] == "applied":  # (its record is the file as it stands: it can be taken back)
        assert client.post(f"/api/file-changes/{change['id']}/revert").status_code == 200
        assert outside.read_bytes() == b"old\n"
