"""GitHub Copilot CLI run Native is checked by its own permission mode (`app.llm.copilot_own`): the
mode its session is put in at each level, stopped where it is not in it; KOLONİ's code limits before
what its check says of a step; what the check said, on the step's row; and its Full access over
while it works. Only the stand-in (`fake_copilot_headless.py`) runs here."""

import asyncio
import json
import os

import pytest

from app import levels
from app.agent import observe_mixin, risk_judge_mixin
from app.config import load_settings
from app.db.models import FileChange
from app.levels import NOT_JUDGED
from app.llm import copilot_own, own_check
from app.llm.model_client import OwnStop
from app.told.clis import COMMIT_IN_PROJECT
from app.workspace import MAX_WRITE_BYTES, WorkspaceError, sha256_text
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_claim_scenarios import git_project
from tests.test_claude_native import nothing_was_asked
from tests.test_codex_app_server_scenarios import watched
from tests.test_copilot_agent import copilot_native, start  # noqa: F401  (a fixture)
from tests.test_copilot_headless_scenarios import APPROVE, REJECT, TWO, answers, hello
from tests.test_copilot_own_agents import CHECKER, SYNC, p4
from tests.test_copilot_resume import FIRST, SECOND, copilot, run  # noqa: F401  (a fixture)
from tests.test_read_only_roles_scenarios import clis, on  # noqa: F401  (a fixture)
from tests.test_spawn import begin, spawn, text
from tests.turn_helpers import judge_says, until

FULL = "full_access"
MODE = {"full_auto": "assisted", FULL: "allow-all"}
NO = {
    "status": "completed",
    "recommendation": "requireApproval",
    "rationale": "It deletes the user's build.",
}
REFUSED = "refused by Copilot's own check: It deletes the user's build."
YES = "not judged by KOLONİ: Copilot's own check approved it: It is what was asked."


def why_of(snap):
    return [c["judged"]["why"] for c in snap["commands"]]


def fine(snap):
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert not [t for t in snap["tool_calls"] if t["status"] in ("pending", "running")]


# --- the mode its session is put in ------------------------------------------------------------


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_each_level_puts_its_session_in_its_own_mode(copilot_native, wait_run, project_dir, level):  # noqa: F811
    client, provider = copilot_native([{"shell": "pytest -q", "output": "ok"}, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, mode=level)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    seen = copilot_native.record()
    assert seen["modes"] == [MODE[level]]
    assert "sandbox" not in seen["create"]["permissions"]
    # (its hook asks at either level: without it a step may come as no request at all)
    assert seen["hooks"][1]["answer"]["result"]["output"]["permissionDecision"] == "ask"
    assert why_of(snap) == [NOT_JUDGED if level == FULL else YES]


@pytest.mark.parametrize("why", ["elevated", "not the user's answer"])
def test_a_full_access_chats_answer_that_does_not_go_so_is_on_its_own_check(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    why,
):
    client, provider = copilot_native([{"say": "done"}])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    raised = {"permission_mode": FULL, "provider_id": provider["id"]}
    assert client.patch(f"/api/conversations/{cid}", json=raised, headers=OWN).is_success
    if why == "elevated":
        monkeypatch.setattr(levels, "elevated", lambda: True)
    else:  # (woken, a To-do task's...: `test_full_access.py`)
        monkeypatch.setattr(risk_judge_mixin, "users_own", lambda *_: False)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    fine(wait_run(client, cid, sent["id"]))
    assert copilot_native.record()["modes"] == ["assisted"]


@pytest.mark.parametrize("level", ["full_auto", FULL])
@pytest.mark.parametrize(
    "how", ["refused", "another mode", "no answer", "not able", "does not say it is", "protocol 3"]
)
def test_one_not_in_its_mode_is_stopped_before_it_is_sent_its_prompt(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    level,
    how,
):
    monkeypatch.setattr(copilot_own, "MODE_SECONDS", 1.0 if how == "no answer" else scaled(30))
    mode, able = MODE[level], copilot_own.NEEDS[MODE[level]]
    plan = {
        "refused": {"set_mode": {mode: "error"}},
        "another mode": {"set_mode": {mode: "manual"}},
        "no answer": {"set_mode": {mode: "hang"}},
        "not able": {"capabilities": {able: False}},
        "does not say it is": {"capabilities": {able: None}},
        "protocol 3": {"protocol": 3, "version": "1.0.105"},
    }[how]
    client, provider = copilot_native([{"write": "hello.py", "content": "x"}], **plan)
    cid, run_id = start(client, project_dir, provider, mode=level)
    run_ = wait_run(client, cid, run_id)["runs"][0]
    assert run_["status"] == "failed"
    # (too old at either level: it is not told to use the other one)
    said = copilot_own.TOO_OLD if how == "protocol 3" else copilot_own.NOT_IN_MODE[mode]
    assert said.format(protocol=3) in run_["error"], run_["error"]
    seen = copilot_native.record()
    assert "prompt" not in seen and seen["hooks"] == [] and hello(project_dir) == "print('hi')\n"


def test_one_that_does_not_know_the_question_is_held_to_the_mode_it_answers(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = copilot_native([{"say": "done"}], capabilities="unknown")
    cid, run_id = start(client, project_dir, provider)
    fine(wait_run(client, cid, run_id))
    assert copilot_native.record()["modes"] == ["assisted"]


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_a_kept_session_is_put_in_its_mode_again_and_never_sent_a_word_outside_it(
    copilot,  # noqa: F811
    tmp_path,
    level,
):
    first, _ = run(copilot(), tmp_path, FIRST, level=level)
    second, _ = run(copilot(), tmp_path, SECOND, session=first.session, level=level)
    seen = copilot.record()
    assert "resume" in seen and seen["modes"] == [MODE[level]] and "prompt" in seen
    with pytest.raises(OwnStop, match="here: on the Models page open this provider"):
        run(
            copilot(set_mode={MODE[level]: "manual"}),
            tmp_path,
            SECOND,
            session=second.session,
            level=level,
        )
    # (stopped: not started anew either, where it would not be in that mode any more than here)
    seen = copilot.record()
    assert "resume" in seen and "create" not in seen and "prompt" not in seen


# --- KOLONİ's own tools, and a name that only looks like one -------------------------------------


@pytest.mark.parametrize("begun", ["before", "hooked"])  # (its hook may come before its start)
def test_kolonis_own_tools_pass_at_its_hook_with_no_look_of_its_check(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    begun,
):
    client, provider = copilot_native([{"koloni": "read_notes", "start": begun}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    fine(wait_run(client, cid, run_id))
    seen = copilot_native.record()
    assert seen["hooks"][1]["answer"]["result"]["output"] == {"permissionDecision": "allow"}
    assert answers(copilot_native) == [] and seen["results"][0] is not None


@pytest.mark.parametrize(
    "name",
    [
        "koloni-read_note",
        "koloni-approve",
        "koloni_read_notes",
        "Koloni-read_notes",
        "koloni-more-read_notes",  # (another server's, called koloni-more)
    ],
)
def test_a_name_that_only_looks_like_kolonis_is_asked_and_declined(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    name,
):
    client, provider = copilot_native([{"tool_call": name}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    hook = copilot_native.record()["hooks"][1]["answer"]["result"]["output"]
    assert hook == {"permissionDecision": "ask"} and answers(copilot_native) == [("hook", REJECT)]
    assert [t for t in snap["tool_calls"] if "KOLONİ declined" in (t["result"] or "")]


@pytest.mark.parametrize("begun", ["before", "hooked"])
def test_one_of_kolonis_own_it_asks_of_all_the_same_is_let_by(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    begun,
):
    script = [{"koloni": "read_notes", "start": begun, "asks": True}, {"say": "ok"}]
    client, provider = copilot_native(script)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert answers(copilot_native) == [("hook", APPROVE)]
    assert copilot_native.record()["results"][0] is not None
    assert not [t for t in snap["tool_calls"] if "KOLONİ declined" in (t["result"] or "")]


def test_a_runs_own_kolonis_tools_stay_its_own_as_another_starts_on_the_same_client(
    copilot,  # noqa: F811
    tmp_path,
):
    """Live (22 Dec 2026): a sub-agent on the Orchestrator's provider started, given other tools,
    and the Orchestrator's next agents_at_work was asked of KOLONİ and refused."""
    go, plan, called = tmp_path / "go", tmp_path / "plan.json", []
    call = {"koloni": "agents_at_work"}
    cli = copilot(script=[{"wait_for": str(go)}, call, {"say": "ok"}])
    lead = json.loads(plan.read_text(encoding="utf-8"))
    sub = {**lead, "record": str(tmp_path / "sub.json"), "script": [call, {"say": "ok"}]}

    async def one(*names, begun=None):
        tools = [
            {"type": "function", "function": {"name": n, "description": n, "parameters": {}}}
            for n in names
        ]

        async def call_tool(name, _arguments):
            called.append((names, name))
            return True, "{}"

        async def nothing(*_said):
            return None

        return await cli.run_native(
            "gpt-6-luna",
            FIRST,
            tools,
            str(tmp_path),
            call_tool,
            nothing,
            nothing,
            on_live=lambda _door: begun and begun.set(),
        )

    async def both():
        begun = asyncio.Event()
        first = asyncio.ensure_future(one("agents_at_work", "take_in", begun=begun))
        await asyncio.wait_for(begun.wait(), scaled(20))
        plan.write_text(json.dumps(sub), encoding="utf-8")
        await one("post_note")
        go.touch()
        await first

    asyncio.run(both())
    seen = copilot.record()
    assert seen["hooks"][1]["answer"]["result"]["output"] == {"permissionDecision": "allow"}
    assert seen["answers"] == [] and called == [(("agents_at_work", "take_in"), "agents_at_work")]
    own = json.loads((tmp_path / "sub.json").read_text(encoding="utf-8"))
    assert [a["result"]["kind"] for a in own["answers"]] == ["reject"]  # (it was not given that)
    offered = [
        [t for t in one["create"]["tools"]["availableTools"] if t.startswith("koloni-")]
        for one in (seen, own)
    ]
    assert offered == [["koloni-agents_at_work", "koloni-take_in"], ["koloni-post_note"]]


@pytest.mark.parametrize("begun", ["before", "hooked"])
def test_kolonis_very_name_from_another_server_is_declined_or_stops_the_run(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    begun,
):
    # (Its start names no server of KOLONİ's: read before its hook, it is asked and declined; after
    # it, the call that ran is no call of KOLONİ's, and the run ends there.)
    script = [{"tool_call": "koloni-read_notes", "start": begun}, {"say": "ok"}]
    client, provider = copilot_native(script)
    cid, run_id = start(client, project_dir, provider)
    run_ = wait_run(client, cid, run_id)["runs"][0]
    if begun == "before":
        assert run_["status"] == "completed" and answers(copilot_native) == [("hook", REJECT)]
    else:
        assert run_["status"] == "failed" and "past KOLONİ's hook" in run_["error"], run_


# --- a file outside the project -------------------------------------------------------------------


@pytest.mark.parametrize(
    "on_disk",
    [
        "one\ntwo\n",
        "one\r\ntwo\r\n",  # (its own line ends)
        "one\ntwo",
        # (more than a record holds: not read, the asked text stays)
        pytest.param("x" * (MAX_WRITE_BYTES + 1), id="too-large"),
        None,  # (it said done, and made nothing)
    ],
)
def test_a_write_outside_the_project_is_on_record_as_the_file_it_made(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    on_disk,
):
    """Live (22 Dec 2026): it wrote the file it was asked for beside the project, and its row said
    that it was approved and never made."""
    away = project_dir.parent / "away" / "word.txt"
    away.parent.mkdir()
    step: dict = {"write": str(away), "content": "one\ntwo\n", "on_disk": on_disk}
    if on_disk is None:
        step = {"tool_call": "create", "args": {"path": str(away), "file_text": "one\n"}}
    client, provider = copilot_native([step, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    ((change,), (row,)) = snap["file_changes"], snap["tool_calls"]
    ends = ("failed", "failed") if on_disk is None else ("applied", "succeeded")
    assert (change["status"], row["status"]) == ends, row
    if on_disk is None:
        return
    assert away.read_bytes().decode("utf-8") == on_disk
    with client.app.state.session_factory() as session:
        kept = session.get_one(FileChange, change["id"])
        text = on_disk if len(on_disk) <= MAX_WRITE_BYTES else "one\ntwo\n"
        assert (kept.after_content, kept.after_sha) == (text, sha256_text(text))


def test_a_file_written_outside_that_cannot_be_read_is_not_said_never_made(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    def unread(*_args, **_more):
        raise WorkspaceError("it is not UTF-8 text")

    monkeypatch.setattr(observe_mixin, "_file_now", unread)
    away = project_dir.parent / "word.txt"
    client, provider = copilot_native([{"write": str(away), "content": "one\n"}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    (row,) = snap["tool_calls"]
    assert row["status"] == "failed" and "could not read the file" in row["result"], row
    assert "never made" not in row["result"]


# --- what its check said of a step ---------------------------------------------------------------


def test_at_full_auto_no_judge_and_no_card_and_each_row_says_who_looked(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    outside = project_dir.parent / "away.txt"
    client, provider = copilot_native(
        [
            {"shell": "rm -rf build; git push --force", "output": "pushed"},
            {"read": "hello.py", "result": "print('hi')"},
            {"write": ".github/workflows/x.yml", "content": "on: push\n"},
            {"write": str(outside), "content": "x\n"},
            {"patch": TWO},
            {"say": "done"},
        ]
    )
    asked = judge_says(monkeypatch, "refuse")
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    nothing_was_asked(snap, statuses)
    assert asked == [] and answers(copilot_native) == [("hook", APPROVE)] * 5
    assert why_of(snap) == [YES] and outside.read_text(encoding="utf-8") == "x\n"
    (view,) = [t for t in snap["tool_calls"] if t["name"] == "copilot__view"]
    assert view["result"].startswith(YES) and "print('hi')" in view["result"]
    named = {t["arguments"]: t["result"] for t in snap["tool_calls"] if "_file" in t["name"]}
    for path in ("x.yml", "a.txt", "b.txt"):
        assert [r for given, r in named.items() if path in given and YES in r], (path, named)


@pytest.mark.parametrize(
    ("assessed", "said"),
    [
        ({"status": "not-run", "reason": "no model"}, "not-run, no model"),
        ({"status": "excluded"}, "excluded"),
        ({"status": "unavailable", "reason": "no model"}, "unavailable, no model"),
        ({"status": "failed", "recommendation": "approve"}, "failed"),
        ({"status": 3}, "it said nothing of it"),
        ("approve", "it said nothing of it"),
        (None, "it said nothing of it"),
    ],
)
def test_a_step_its_check_did_not_look_at_runs_and_its_row_says_so(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    assessed,
    said,
):
    client, provider = copilot_native(
        [{"shell": "pytest -q", "assessed": assessed}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert answers(copilot_native) == [("hook", APPROVE)]
    assert why_of(snap) == [
        f"not judged by KOLONİ: Copilot's own check did not look at it ({said})"
    ]


@pytest.mark.parametrize(
    ("said", "row"),
    [
        ({"recommendation": "deny", "rationale": "No."}, 'it said "deny": No.'),
        ({"recommendation": "Approve"}, 'it said "Approve"'),
        ({}, 'it said "None"'),
    ],
)
def test_a_look_that_ended_with_any_word_but_approve_is_a_no(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    said,
    row,
):
    look = {"status": "completed", **said}
    step = {"shell": "one", "touches": {"ran.txt": "x"}, "assessed": look}
    client, provider = copilot_native([step, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert answers(copilot_native) == [("hook", REJECT)]
    assert why_of(snap) == [copilot_own.REFUSED.format(why=row)]
    assert not (project_dir / "ran.txt").exists()


# --- a second request for the same step ----------------------------------------------------------


def test_a_second_request_that_says_nothing_of_its_check_keeps_the_first_word(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    step = {"shell": "one", "then_native": True, "native": {"assessed": None}}
    client, provider = copilot_native([step, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert answers(copilot_native) == [("hook", APPROVE), ("shell", APPROVE)]
    assert why_of(snap) == [YES]


def test_a_second_request_of_a_step_its_check_refused_is_not_let_by(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    # (its check's word on the second one is a yes: the first no stands)
    step = {"shell": "one", "touches": {"ran.txt": "x"}, "assessed": NO}
    client, provider = copilot_native(
        [{**step, "then_native": True, "always": True}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert answers(copilot_native) == [("hook", REJECT), ("shell", REJECT)]
    assert why_of(snap) == [REFUSED] and not (project_dir / "ran.txt").exists()


def test_a_second_request_that_runs_in_another_folder_is_asked_about_again(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
):
    runtime = load_settings(settings_env).runtime_root / "data"
    runtime.mkdir(parents=True, exist_ok=True)
    line = {"shell": "cat x.txt", "then_native": True}
    client, provider = copilot_native(
        [
            {**line, "more": {"resolvedWorkingDirectory": str(project_dir)}},
            {**line, "more": {"resolvedWorkingDirectory": str(runtime)}},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert answers(copilot_native) == [("hook", APPROVE), ("shell", APPROVE)] + [
        ("hook", APPROVE),
        ("shell", REJECT),
    ]
    assert [c["status"] for c in snap["commands"]][-1] == "refused"


def test_what_its_check_refuses_does_not_run_and_each_row_says_why(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    outside = project_dir.parent / "away.txt"
    client, provider = copilot_native(
        [
            {"shell": "rm -rf build", "touches": {"ran.txt": "x"}, "assessed": NO},
            {"write": "hello.py", "content": "x\n", "assessed": NO},
            {"write": str(outside), "content": "x\n", "assessed": NO},
            {"patch": TWO, "assessed": NO},
            {"read": "hello.py", "assessed": NO},
            {"tool_call": "read_powershell", "args": {"shellId": "0"}, "assessed": NO},
            {"say": "Left them."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert answers(copilot_native) == [("hook", REJECT)] * 6
    told = copilot_native.record()["answers"][0]["result"]["feedback"]
    assert told == copilot_own.REFUSED_TOLD.format(why=NO["rationale"])
    assert hello(project_dir) == "print('hi')\n"
    for name in ("ran.txt", "a.txt", "b.txt", "../away.txt"):
        assert not (project_dir / name).exists(), name
    assert [(c["status"], c["judged"]["why"]) for c in snap["commands"]] == [("refused", REFUSED)]
    assert all(f["status"] == "failed" for f in snap["file_changes"]), snap["file_changes"]
    rows = [(t["name"], t["status"]) for t in snap["tool_calls"]]
    assert sorted(rows) == sorted(
        [
            ("run_command", "denied"),
            ("edit_file", "denied"),
            ("write_file", "denied"),
            ("edit_file", "denied"),
            ("edit_file", "denied"),
            ("copilot__view", "denied"),
            ("copilot__read_powershell", "denied"),
        ]
    ), rows
    assert all(REFUSED in t["result"] for t in snap["tool_calls"]), snap["tool_calls"]


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_it_is_told_to_commit_with_kolonis_git_tool_where_its_check_decides(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    level,
):
    git_project(project_dir, monkeypatch)
    # (G146, live: its check refused `git commit` beside the user's own lines in the same file)
    client, provider = copilot_native([{"say": "done"}])
    cid, run_id = start(client, project_dir, provider, mode=level)
    fine(wait_run(client, cid, run_id))
    told = json.dumps(copilot_native.record(), ensure_ascii=False)
    assert (COMMIT_IN_PROJECT in told) is (level == "full_auto")


def test_its_checks_words_are_masked_cut_and_one_line(copilot_native, wait_run, project_dir):  # noqa: F811
    key = "ghp_" + "a1B2" * 9
    words = {**NO, "rationale": f"It sends\n\n{key} away. " + "x" * 5000}
    client, provider = copilot_native([{"shell": "one", "assessed": words}, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    (why,) = why_of(snap)
    assert key not in why and "\n" not in why and len(why) < 400 and "It sends" in why


# --- KOLONİ's own limits, before what its check says --------------------------------------------


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_kolonis_limits_refuse_what_its_check_or_full_access_lets(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    monkeypatch,
    level,
):
    settings = load_settings(settings_env)
    data = settings.runtime_root / "data" / "x.txt"
    client, provider = copilot_native(
        [
            {"shell": f'cat "{data.as_posix()}"', "touches": {"ran.txt": "x"}},
            {"shell": "echo x > .koloni/copies/a.md", "touches": {"ran.txt": "x"}},
            {"shell": f"curl http://127.0.0.1:{settings.port}/api/settings"},
            {"write": str(data), "content": "x"},
            {"write": ".koloni/copies/a.md", "content": "x"},
            {"write": ".koloni/specs/../browser/a.md", "content": "x"},
            {"patch": "*** Begin Patch\n*** Add File: .koloni/copies/b.md\n+x\n*** End Patch"},
            {"read": str(data)},
            {"shell": "git push --force; rm -rf build", "output": "pushed"},
            {"write": "hello.py", "content": "print('hello')\n"},
            {"say": "done"},
        ]
    )
    asked = judge_says(monkeypatch, "refuse")
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider, mode=level)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    nothing_was_asked(snap, statuses)
    assert answers(copilot_native) == [("hook", REJECT)] * 8 + [("hook", APPROVE)] * 2
    assert asked == [] and not data.exists() and not (project_dir / "ran.txt").exists()
    assert not (project_dir / ".koloni" / "copies" / "a.md").exists()
    assert [c["status"] for c in snap["commands"]] == ["refused"] * 3 + ["exited"]
    # (no word of its check on what KOLONİ refused)
    assert not [w for w in why_of(snap)[:3] if "Copilot's own check" in w]
    assert why_of(snap)[-1] == (NOT_JUDGED if level == FULL else YES)
    assert hello(project_dir) == "print('hello')\n"


def test_web_access_switched_off_holds_its_shell_too(copilot_native, wait_run, project_dir):  # noqa: F811
    client, provider = copilot_native([{"shell": "curl https://example.com"}, {"say": "done"}])
    off = client.put("/api/builtin-tools/http_request", json={"on": False}, headers=OWN)
    assert off.status_code == 200, off.text
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert answers(copilot_native) == [("hook", REJECT)]
    assert [c["status"] for c in snap["commands"]] == ["refused"]


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_a_folder_a_path_up_and_a_line_put_in_reach_the_limits_and_its_check(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    level,
):
    data = load_settings(settings_env).runtime_root / "data" / "x.txt"
    (project_dir.parent / "near.txt").write_text("near", encoding="utf-8")
    up = os.path.relpath(data, project_dir)
    put = {"path": "hello.py", "insert_line": 1, "new_str": "x = 1"}
    client, provider = copilot_native(
        [
            {"tool_call": "view", "args": {"path": "."}},
            {"tool_call": "view", "args": {"path": "../near.txt"}},
            {"tool_call": "edit", "args": put},
            {"tool_call": "view", "args": {"path": "..", "view_range": [1, 2]}, "assessed": NO},
            {"tool_call": "view", "args": {"path": up}},
            {"tool_call": "create", "args": {"path": up, "file_text": "x"}},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, mode=level)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    kinds = [APPROVE] * 3 + [REJECT if level == "full_auto" else APPROVE] + [REJECT] * 2
    assert answers(copilot_native) == [("hook", kind) for kind in kinds]
    assert not data.exists()


# --- its level changes while it works ------------------------------------------------------------


@pytest.mark.parametrize("turns", [True, False])
def test_full_access_over_while_it_works_turns_its_check_on_or_refuses_the_rest(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    turns,
):
    ready, go = tmp_path / "ready", tmp_path / "go"
    client, provider = copilot_native(
        [
            {"shell": "one", "touches": {str(ready): ""}},
            {"wait_for": str(go)},
            {"shell": "two", "touches": {"ran.txt": "x"}},
            {"shell": "two", "touches": {"again.txt": "x"}},
            {"write": "hello.py", "content": "x\n", "assessed": NO},
            {"say": "done"},
        ],
        **({} if turns else {"set_mode": {"assisted": "error"}}),
    )
    cid, run_id = start(client, project_dir, provider, mode=FULL)
    until(ready.exists, "its first command", scaled(10))
    lowered = {"permission_mode": "full_auto"}
    assert client.patch(f"/api/conversations/{cid}", json=lowered, headers=OWN).is_success
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    fine(snap)
    seen = copilot_native.record()
    assert not (project_dir / "ran.txt").exists() and hello(project_dir) == "print('hi')\n"
    assert (project_dir / "again.txt").exists() is turns
    told = [a["result"].get("feedback") for a in seen["answers"]]
    if turns:
        # (the step that came with no check is asked for once more: its check looks at it then)
        assert seen["modes"] == ["allow-all", "assisted"]
        assert told[1] == own_check.ASK_AGAIN
        assert why_of(snap) == [NOT_JUDGED, own_check.TURNED_ON, YES]
        assert told[2] is None and told[3] == copilot_own.REFUSED_TOLD.format(why=NO["rationale"])
    else:
        assert seen["modes"] == ["allow-all"] + ["assisted"] * 3
        assert told[1:] == [own_check.FULL_ACCESS_OVER] * 3
        assert why_of(snap) == [NOT_JUDGED] + [own_check.NOT_TURNED_ON] * 2


def test_a_chat_raised_while_it_works_stays_on_its_own_check(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    ready, go = tmp_path / "ready", tmp_path / "go"
    client, provider = copilot_native(
        [
            {"shell": "one", "touches": {str(ready): ""}},
            {"wait_for": str(go)},
            {"shell": "two"},
            {"shell": "three", "assessed": NO},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    until(ready.exists, "its first command", scaled(10))
    raised = {"permission_mode": FULL}
    assert client.patch(f"/api/conversations/{cid}", json=raised, headers=OWN).is_success
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert copilot_native.record()["modes"] == ["assisted"]
    assert why_of(snap) == [YES, YES, REFUSED]


@pytest.mark.parametrize("says", ["allow-all", "manual", "another"])
def test_a_step_that_comes_in_another_mode_than_its_own_check_stops_the_run(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    says,
):
    client, provider = copilot_native(
        [{"shell": "one", "says": says, "touches": {"ran.txt": "x"}}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    run_ = snap["runs"][0]
    assert run_["status"] == "failed" and copilot_own.NOT_IN_MODE["assisted"] in run_["error"]
    assert f'"{says}"' in run_["error"] and [c["status"] for c in snap["commands"]] == ["refused"]
    assert not (project_dir / "ran.txt").exists()


def test_a_step_that_says_its_check_is_off_stops_the_run(copilot_native, wait_run, project_dir):  # noqa: F811
    off = {"status": "not-run", "reason": "inactive"}
    step = {"shell": "one", "assessed": off, "touches": {"ran.txt": "x"}}
    client, provider = copilot_native([step, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    run_ = snap["runs"][0]
    assert run_["status"] == "failed" and "(a step came with its check off)" in run_["error"]
    assert not (project_dir / "ran.txt").exists()


def test_no_step_goes_while_its_check_is_being_turned_on():
    async def go():
        asked, confirmed = [], asyncio.Event()

        async def ask(method, params):
            asked.append(params["mode"])
            await confirmed.wait()
            return {"success": True, "mode": params["mode"]}, None

        running = copilot_own.Running(copilot_own.ALLOW_ALL, ask)
        come = {"permissionMode": "allow-all"}
        held = [
            asyncio.ensure_future(running.judged(name, come, "allow-all", True))
            for name in ("a", "b")
        ]
        while not asked:
            await asyncio.sleep(0)
        assert not any(one.done() for one in held)
        confirmed.set()
        noes = await asyncio.gather(*held)
        assert asked == ["assisted"]  # (once, for both)
        assert [no.row for no in noes] == [own_check.TURNED_ON] * 2
        # (one still in the wider mode after it, a sub-agent's say, has no check; one in it has)
        no = await running.judged("c", come, "assisted", False)
        assert no is not None and no.row == own_check.UNCHECKED and running.looked == {}
        off = {"assistedApprovalAssessment": {"status": "not-run", "reason": "inactive"}}
        no = await running.judged("c", {"permissionMode": "assisted", **off}, "assisted", False)
        assert no is not None and no.row == own_check.UNCHECKED and running.looked == {}
        approved = {"status": "completed", "recommendation": "approve"}
        come = {"permissionMode": "assisted", "assistedApprovalAssessment": approved}
        assert await running.judged("d", come, "allow-all", False) is None
        assert running.looked == {"d": copilot_own.APPROVED}

    asyncio.run(go())


# --- a role that only reads, and its own sub-agents ----------------------------------------------


@pytest.mark.usefixtures("kept_roles")
@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_a_read_only_copilot_has_its_view_alone_in_the_same_mode(
    clis, wait_run, project_dir, level
):  # noqa: F811
    client, providers = clis(
        [spawn("Spec writer", "read it", "t0"), text("done")],
        copilot=[{"read": "hello.py", "result": "print('hi')"}, {"say": "It prints hi."}],
    )
    on(client, providers, "Copilot", "Spec writer")
    cid, run_id = begin(client, project_dir, mode=level)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = clis.record("Copilot")
    own = [t for t in seen["create"]["tools"]["availableTools"] if not t.startswith("koloni-")]
    assert own == ["view"] and seen["modes"] == [MODE[level]]
    (view,) = [t for t in snap["tool_calls"] if t["name"] == "copilot__view"]
    assert view["result"].startswith(NOT_JUDGED if level == FULL else YES)


def test_a_sub_agent_of_its_own_is_on_the_same_check_and_one_refused_never_opens(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    steps = [
        {"read": "hello.py", "result": "print('hi')"},
        {"read": "hello.py", "assessed": NO},
    ]
    client, provider = p4(
        copilot_native,
        [
            {**SYNC, "steps": steps, "result": "it prints hi"},
            {**SYNC, "steps": steps, "assessed": NO},
            {"say": "done"},
        ],
        CHECKER,
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    fine(snap)
    assert [a for _, a in answers(copilot_native)] == [APPROVE, APPROVE, REJECT, REJECT]
    calls = {name: [] for name in ("copilot__task", "copilot__view")}
    for call in snap["tool_calls"]:
        calls[call["name"]].append(call)
    opened, refused = calls["copilot__task"]
    assert (opened["status"], refused["status"]) == ("succeeded", "denied")
    assert REFUSED in refused["result"]
    assert [(t["status"], t["parent_call_id"]) for t in calls["copilot__view"]] == [
        ("succeeded", opened["id"]),
        ("denied", opened["id"]),
    ]
