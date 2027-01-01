"""D2 (0.1.11) with a CLI as the Orchestrator (stand-in CLIs): Send now goes into the turn of a
CLI that takes a word while it works - Claude Code's user line, Codex's `turn/steer` and Copilot's
session.send with mode "immediate", measured on 27 Nov 2026 to be read in that turn - as the
user's own, once; and the turn does not
end before its Orchestrator read it: one that took none is run once more, the word its input.
C2: as its CLI shows it - taken: heard; not sent: a run more reads it; unknown: said in the chat,
never sent again."""

import asyncio

import pytest

from app.agent import STEERED, USER_TOLD, questions_mixin
from app.agent.words import ANSWER_STEERED, WORD_MAYBE_UNREAD
from app.llm import model_native
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_send_now import now
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_steer_at_work import ECHOES, at_work

OWN = {"Origin": "http://127.0.0.1:8790"}
WORD = "use blue"
TOLD = f"{STEERED}\n\n{USER_TOLD.format(words=f'"{WORD}"')}{questions_mixin.ANSWER_NOW}"


def started(client, project_dir, provider, mode="full_auto"):
    """A chat on the CLI, its first message the user's own (a word sent now enters only such a
    turn)."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": mode,
            "provider_id": provider["id"],
        },
        headers=OWN,
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "fix it"}, headers=OWN)
    return cid, run.json()["run"]["id"]


def test_send_now_into_claude_codes_turn_once(claude_app, wait_run, project_dir):  # noqa: F811
    client, provider, _model = claude_app(
        [{"say": "working"}, {"await_steer": 10}, {"say": "done"}], version=ECHOES
    )
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    posted = now(client, cid, WORD)
    assert posted.json()["run"]["id"] == run_id and posted.json()["queued_why"] is None
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (line,) = claude_app.record()["steered"]  # into its turn, once, as the user's own
    assert line["message"]["content"] == TOLD
    assert WORD not in claude_app.record()["stdin"]  # (its prompt: the turn's first message)
    assert client.app.state.runner._unheard.get(run_id) is None
    assert not [m for m in snap["messages"] if m["role"] == "koloni"]  # (taken: its echo)


def test_send_now_claude_code_never_echoes_is_unknown_said_and_never_sent_again(
    claude_app, wait_run, project_dir, monkeypatch
):  # noqa: F811
    monkeypatch.setattr(model_native, "LATE_SECONDS", 0.5)
    client, provider, _model = claude_app(
        [{"say": "working"}, {"await_steer": 10}, {"say": "done"}], echo="none", linger=True
    )
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(snap["runs"]) == 1 and WORD not in claude_app.record()["stdin"]  # (no run more)
    said = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert said == [WORD_MAYBE_UNREAD.format(name="Orchestrator", words=f'"{WORD}"')]
    assert client.app.state.runner._unheard.get(run_id) is None


def test_a_word_claude_code_takes_after_its_result_is_answered_and_not_said_unread(
    claude_app, wait_run, project_dir
):  # noqa: F811
    # Live (23 Dec 2026): "may not have read your word" stood in the chat 3 s before its answer.
    client, provider, _model = claude_app(
        [{"say": "working"}, {"await_steer": 10}, {"say": "done"}],
        version=ECHOES,
        echo="after",
        second_turn_on_steer=True,
    )
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert not [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert not [c for c in snap["tool_calls"] if c["name"] == "steer"]
    said = [m["content"] for m in snap["messages"] if m["role"] == "assistant"]
    assert said[-1].endswith("heard it late"), said  # (its turn more is this run's)
    assert client.app.state.runner._unheard.get(run_id) is None


@pytest.mark.parametrize("ends", ["stop", "crash"])
def test_send_now_written_before_a_stop_or_a_crash_is_unknown_and_never_queued_again(
    claude_app, wait_run, project_dir, ends
):  # noqa: F811
    # C2: what is open as the run ends is unknown before the turn's end puts back what no step
    # read (`_shut_door`): written into its turn, it is said, never a turn of its own.
    end = {"sleep": 30} if ends == "stop" else {"die": 7}
    client, provider, _model = claude_app(
        [{"say": "working"}, {"await_steer": 10}, end], echo="none"
    )
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    until(client, cid, lambda _s: claude_app.record().get("steered"))
    if ends == "stop":
        assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
    snap = wait_run(client, cid, run_id, timeout=30)
    runner = client.app.state.runner
    until(client, cid, lambda _s: run_id in runner._door_shut)
    snap = client.get(f"/api/conversations/{cid}").json()  # (after its door shut: no queue)
    assert [r["status"] for r in snap["runs"]] == ["cancelled" if ends == "stop" else "failed"]
    said = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert WORD_MAYBE_UNREAD.format(name="Orchestrator", words=f'"{WORD}"') in said, said
    assert runner._unheard.get(run_id) is None


def test_send_now_to_codex_by_turn_steer(native_app, wait_run, project_dir):  # noqa: F811
    client, provider, _model = native_app(
        [{"say": "working"}, {"await_steer": True}, {"say": "done"}]
    )
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (steer,) = native_app.record()["steers"]
    assert steer["input"][0]["text"] == TOLD
    assert WORD not in native_app.record()["stdin"]  # (taken: its answer named its turn)


def test_send_now_codex_refuses_is_read_in_a_run_more(native_app, wait_run, project_dir):  # noqa: F811
    # C2: Codex's no (-32600, its turn over) - not sent: the word waits for a step that reads it
    client, provider, _model = native_app(
        [{"say": "working"}, {"await_steer": True}, {"say": "done"}],
        steer="reject",
        later_script=[{"say": "read your word"}],
        later_when=WORD,
    )
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert WORD in native_app.record()["stdin"]  # its run more's input
    words = [m["content"] for m in snap["messages"] if m["role"] == "assistant"]
    assert words[-1] == "read your word", words
    assert not [m for m in snap["messages"] if m["role"] == "koloni"]


def test_send_now_to_a_cli_that_takes_none_while_it_works_is_its_next_runs_input(
    session_app, wait_run, project_dir, tmp_path
):  # noqa: F811
    # A session CLI (as an agy before 1.6.2: measured 27 Nov 2026 on 1.5.18, a word written
    # while their turn runs is taken only after it) hears it in one more run, after its turn.
    go, runs = tmp_path / "go", tmp_path / "runs.log"
    client, provider, _default = session_app(
        [{"wait_for": str(go)}, {"say": "first answer"}],
        later_script=[{"say": "read your word"}],
        later_when=WORD,
        runs=str(runs),
    )
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: s["agents"] and s["agents"][0]["status"] == "running")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert runs.read_text(encoding="utf-8").split() == ["script", "later"]
    assert WORD in session_app.record()["stdin"]  # its next run's input
    assert [m["content"] for m in snap["messages"] if m["role"] == "assistant"][
        -1
    ] == "read your word"


def test_send_now_to_copilot_in_its_running_work(copilot_native, wait_run, project_dir):  # noqa: F811
    # Copilot takes a session.send with mode "immediate" into its running work (measured 27 Nov
    # 2026, 1.0.114 with an empty COPILOT_HOME); with none it would wait for the turn's end.
    client, provider = copilot_native([{"say": "working"}, {"await_send": True}, {"say": "done"}])
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    copilot_native.rescript([{"say": "again"}])  # (a run more's, were there one)
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    (sent,) = until_sent(copilot_native)
    assert (sent["prompt"], sent["mode"]) == (TOLD, "immediate")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert client.app.state.runner._unheard.get(run_id) is None  # heard, in this turn
    # (C2: its user.message named the send before its idle - taken: no run more)
    assert WORD not in copilot_native.record()["prompt"]
    assert not [m for m in snap["messages"] if m["role"] == "koloni"]


ASKS = {"koloni": "ask_user", "args": {"question": "ZZQ: which name?", "options": ["a", "b"]}}


@pytest.mark.parametrize("where", ["the card", "the message box"])
@pytest.mark.parametrize("taken", [True, False], ids=["taken", "no sign"])
def test_the_users_answer_is_copilots_users_word_before_the_questions_result(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    where,
    taken,
):
    # Live (23 Dec 2026): Copilot's own check reads the user's messages, never a tool's result, and
    # refused the edit the user had asked to be asked about first, though they had answered.
    client, provider = copilot_native(
        [ASKS, {"await_send": True, "taken": taken}, {"say": "done"}],
    )
    # (this stand-in reads a word only once its tool call is over: nothing to wait on longer)
    monkeypatch.setattr(model_native, "STEER_SECONDS", 0.5)
    runner, order = client.app.state.runner, []
    steer, ran = runner._steer_sent, runner._run_from_cli

    async def steered(*args, **more):
        order.append("the word")
        return await steer(*args, **more)

    async def result(*args, **more):
        got = await ran(*args, **more)
        order.append("the result")
        return got

    monkeypatch.setattr(runner, "_steer_sent", steered)
    monkeypatch.setattr(runner, "_run_from_cli", result)
    cid, run_id = started(client, project_dir, provider)
    asked = until(client, cid, lambda s: s["questions"])["questions"][0]
    if where == "the card":
        path, body = f"/api/questions/{asked['id']}/answer", {"answer": WORD}
        assert client.post(path, json=body, headers=OWN).status_code == 200
    else:
        assert now(client, cid, WORD, pasted=[]).json()["message"] is None
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (sent,) = copilot_native.record()["sent"]  # once, the user's words alone
    told = f'{STEERED}\n\n{ANSWER_STEERED} "{WORD}"'
    assert (sent["prompt"], sent["mode"]) == (told, "immediate")
    assert order == ["the word", "the result"]
    assert f"The user answered: {WORD}" in str(copilot_native.record()["results"])
    # Nothing of it in the chat but the question's answer - also where Copilot never showed it.
    assert [m["content"] for m in snap["messages"] if m["role"] == "user"] == ["fix it"]
    assert not [m for m in snap["messages"] if m["role"] in ("koloni", "agent")]
    assert [t["name"] for t in snap["tool_calls"]] == ["ask_user"]


def test_the_users_answer_waits_for_another_word_on_its_way_to_copilot_and_goes_in_after_it(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    monkeypatch.setattr(model_native, "STEER_SECONDS", 0.5)
    client, provider = copilot_native([ASKS, {"await_send": True}, {"say": "done"}])
    runner, ran, over = client.app.state.runner, client.app.state.runner._run_from_cli, []

    async def result(*args, **more):
        got = await ran(*args, **more)
        over.append(got)
        return got

    monkeypatch.setattr(runner, "_run_from_cli", result)
    cid, run_id = started(client, project_dir, provider)
    asked = until(client, cid, lambda s: s["questions"])["questions"][0]
    runner._changing.add(asked["agent_id"])  # (a note, say, being written into its turn)
    path = f"/api/questions/{asked['id']}/answer"
    assert client.post(path, json={"answer": WORD}, headers=OWN).status_code == 200
    until(client, cid, lambda s: s["questions"][0]["status"] == "answered")
    assert not over
    client.portal.call(runner._changing.discard, asked["agent_id"])
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (sent,) = copilot_native.record()["sent"]
    assert sent["prompt"] == f'{STEERED}\n\n{ANSWER_STEERED} "{WORD}"'
    assert over


@pytest.mark.parametrize("how", ["hangs", "fails"])
def test_an_answer_not_written_in_time_is_let_go_and_its_question_brings_it(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    caplog,
    how,
):
    # (a CLI that hangs holds the answer up to the bound, past what any one word may take - and it
    # is not written later: that could reach its next turn)
    assert questions_mixin.STEERED_SECONDS > 2 * model_native.STEER_SECONDS
    client, provider = copilot_native([ASKS, {"say": "done"}])
    runner, over = client.app.state.runner, []

    async def sends(*_args, **_more):
        try:
            if how == "fails":
                raise RuntimeError("its pipe is gone")
            await asyncio.Event().wait()
        finally:
            over.append(how)

    if how == "hangs":
        monkeypatch.setattr(questions_mixin, "STEERED_SECONDS", 0.05)
    monkeypatch.setattr(runner, "_steer_sent", sends)
    cid, run_id = started(client, project_dir, provider)
    asked = until(client, cid, lambda s: s["questions"])["questions"][0]
    path = f"/api/questions/{asked['id']}/answer"
    assert client.post(path, json={"answer": WORD}, headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert over == [how] and ("its pipe is gone" in caplog.text) is (how == "fails")
    assert f"The user answered: {WORD}" in str(copilot_native.record()["results"])


@pytest.mark.parametrize("why", ["nobody answered", "no check at Full access"])
def test_no_word_is_written_for_what_the_user_did_not_say_or_no_check_reads(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    why,
):
    client, provider = copilot_native([ASKS, {"say": "done"}])
    minutes = 0 if why == "nobody answered" else 5
    kept = client.patch("/api/settings", json={"when_away": "lead", "away_minutes": minutes})
    assert kept.status_code == 200, kept.text
    mode = "full_auto" if why == "nobody answered" else "full_access"
    steered, steer = [], client.app.state.runner._steer_sent
    client.app.state.runner._steer_sent = lambda *a, **k: steered.append(a) or steer(*a, **k)
    cid, run_id = started(client, project_dir, provider, mode)
    if why != "nobody answered":
        asked = until(client, cid, lambda s: s["questions"])["questions"][0]
        path = f"/api/questions/{asked['id']}/answer"
        assert client.post(path, json={"answer": WORD}, headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert snap["questions"][0]["status"] == ("answered" if minutes else "went_on")
    assert not steered and "sent" not in copilot_native.record()


def until_sent(copilot):
    """What the stand-in Copilot was sent while its turn ran, once it is on its record."""
    from tests.test_backlog_auto import until as until_true

    return until_true(lambda: copilot.record().get("sent"))
