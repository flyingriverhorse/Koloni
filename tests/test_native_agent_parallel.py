"""Slice 9 of `test_native_agent`: a Codex Lead's Coders on Codex work at the same time, each on a
branch of its own in a git project (0.1.14), the chat's two at once and a third in line. The Lead's
answer ends meanwhile; their reports are read in a woken answer. (Here: `test_native_agent`'s size.)"""

import pytest

from app.agent import take_in_gates
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_native_agent import _names, _roles_on, native_app, start, wait_run  # noqa: F401
from tests.test_parallel import until
from tests.test_take_in_scenarios import LONG, needs_git
from tests.test_wake_scenarios import settled

pytestmark = needs_git


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def test_a_codex_leads_two_spawns_on_codex_work_at_the_same_time(
    native_app, wait_run, repo, tmp_path
):
    project_dir = repo
    # B-199 (live, 29 Oct): a Codex Lead's Coders on Codex ran one after another, each call
    # lasting till its Coder was done. The stand-in calls KOLONİ's tools one after another.
    go = tmp_path / "go"
    client, provider, _default = native_app(
        [
            {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "task-1"}},
            {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "task-2"}},
            {"say": "Both at work."},
        ],
        task_scripts={
            f"task-{n}": [{"wait_for": str(go)}, {"say": f"kid-{n} done"}] for n in (1, 2)
        },
        later_script=[{"say": "Both done."}],
        later_when="Message from Coder",
    )
    _roles_on(client, provider, "Coder")
    cid, run_id = start(client, project_dir, provider)
    until(
        client,
        cid,
        lambda s: _names(s) == {"Lead": "completed", "Coder": "running", "Coder 2": "running"},
        timeout=LONG,  # (two branch worktrees made first)
    )
    go.write_text("")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (their reports, read in a woken answer: its words waited for, not read once)
    snap = until(client, cid, lambda s: s["messages"][-1]["content"] == "Both done.", LONG)
    snap = settled(client, cid, LONG)
    coder, other = (next(x for x in snap["agents"] if x["name"] == n) for n in ("Coder", "Coder 2"))
    assert other["started_at"] < coder["ended_at"] and coder["started_at"] < other["ended_at"]
    assert snap["messages"][-1]["content"] == "Both done."


def test_a_third_codex_coder_waits_in_line_at_the_chats_two(native_app, wait_run, repo, tmp_path):
    project_dir = repo
    go = tmp_path / "go"
    client, provider, _default = native_app(
        [
            *(
                {"koloni": "spawn_agent", "args": {"role": "Coder", "task": f"task-{n}"}}
                for n in (1, 2, 3)
            ),
            {"say": "All at work."},
        ],
        task_scripts={
            f"task-{n}": [{"wait_for": str(go)}, {"say": f"kid-{n} done"}] for n in (1, 2, 3)
        },
        later_script=[{"say": "All done."}],
        later_when="Message from Coder",
    )
    _roles_on(client, provider, "Coder")
    cid, run_id = start(client, project_dir, provider)
    until(
        client,
        cid,
        lambda s: (
            _names(s)
            == {"Lead": "completed", "Coder": "running", "Coder 2": "running", "Coder 3": "queued"}
        ),
        timeout=LONG,  # (two branch worktrees made first)
    )
    go.write_text("")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (its Coders work on past its answer; their reports read in a woken answer)
    until(client, cid, lambda s: s["messages"][-1]["content"] == "All done.", LONG)
    snap = settled(client, cid, LONG)
    assert set(_names(snap).values()) == {"completed"}
