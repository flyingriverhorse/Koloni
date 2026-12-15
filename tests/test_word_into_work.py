"""G53 / G54 (live, F647: a Codex Orchestrator's half-hour answer of two teams): the user's word sent
into the running answer (Send now) - when it is handed to the Orchestrator, and what the step that
reads it may do. Stand-in CLIs and models only. Run with take_in on."""

import pytest

from app.agent import take_in_gates
from app.agent.words import LISTEN
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_send_now import now
from tests.test_send_now_cli import WORD, started
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, step


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def results(snap, name):
    return [(t["status"], t["result"] or "") for t in snap["tool_calls"] if t["name"] == name]


def test_a_word_a_session_cli_takes_none_of_rides_on_its_next_koloni_result(
    session_app, wait_run, project_dir, tmp_path
):  # noqa: F811
    # G54 (live, a Codex Orchestrator over KOLONİ's tools): a word sent while its CLI's run went on
    # was read only in a run more - 12 minutes later, the run calling KOLONİ's tools all along. Its
    # next KOLONİ result carries it, as a note rides there: heard in this run, on record then.
    go = tmp_path / "go"
    client, provider, _default = session_app(
        [{"wait_for": str(go)}, {"call": "list_dir", "args": {"path": "."}}, {"say": "done"}],
        later_script=[{"say": "a run more"}],
        later_when=WORD,
    )
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: s["agents"] and s["agents"][0]["status"] == "running")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (listed,) = [r["content"][0]["text"] for r in session_app.record()["results"]]
    assert WORD in listed, listed
    words = [m["content"] for m in snap["messages"] if m["role"] == "assistant"]
    assert words[-1] == "done" and "a run more" not in words, words
    assert client.app.state.runner._unheard.get(run_id) is None
    (word,) = [m for m in snap["messages"] if m["role"] == "user" and m["content"] == WORD]
    assert word["delivered_at"] is not None  # (on record when it was handed)


def test_a_cli_orchestrator_that_reads_the_word_in_a_run_more_works_with_its_tools(
    session_app, wait_run, project_dir, tmp_path
):  # noqa: F811
    # G53 (live): "not while you answer the user during the turn" refused the Orchestrator's
    # read-only commands 21 and 26 minutes after the word - its whole run more was held to
    # reading. KOLONİ sees no step inside a CLI's run: there the rule is told, not held.
    go = tmp_path / "go"
    client, provider, _default = session_app(
        [{"wait_for": str(go)}, {"say": "first answer"}],
        later_script=[
            {"call": "run_command", "args": {"command": "git status"}},
            {"say": "read your word"},
        ],
        later_when=WORD,
    )
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: s["agents"] and s["agents"][0]["status"] == "running")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((status, said),) = results(snap, "run_command")
    assert LISTEN not in said, said


def test_an_api_orchestrator_answering_the_word_is_held_to_that_one_step(
    make_client, wait_run, project_dir
):
    # G53: the step that reads the word writes nothing (LISTEN); the steps after it are its own
    # work again, with every tool - not held for as long as it keeps working.
    from tests.conftest import Gate
    from tests.test_background_spawn import bg
    from tests.test_claim_scenarios import setup
    from tests.test_parallel import statuses

    coder_end = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1")),
                text("asked"),
                step(call("run_command", {"command": "git status"}, "r1")),  # (reads the word)
                step(call("run_command", {"command": "git log -1"}, "r2")),  # (its next step)
                text("told the user"),
                text("Coder is done"),
            ],
            "Coder": [coder_end.step(text("A done"))],
        },
    )
    until(client, cid, lambda s: statuses(s) == {"Lead": "waiting", "Coder": "running"})
    assert now(client, cid, "how is it going?").status_code == 201
    until(client, cid, lambda s: any(t["name"] == "run_command" for t in s["tool_calls"]))
    until(client, cid, lambda s: [m["content"] for m in s["messages"]][-1:] == ["told the user"])
    coder_end.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    first, second = results(snap, "run_command")
    assert LISTEN in first[1], first
    assert LISTEN not in second[1], second
