"""K1 (15 Dec 2026): no answer takes its sub-agents' work in by itself any more. The answer a Change
on a noted decision or an Allow on "Not done this turn" starts - KOLONİ's message, neither the
user's own (`Run.by_user`) nor their click's (`Run.users_click`: that one is read for a push) -
opens its agents on branches of their own, and its Orchestrator takes their work in with take_in,
as an answer to the user's own message does. Its agents are waited for: a report left after such
an answer would wake nobody (`_users_chain`). Run with take_in on."""

from types import SimpleNamespace

import pytest

from app.agent import take_in_gates
from app.agent.take_in_texts import MERGED
from app.db.models import Run
from app.nights import not_done
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_note_decision import log, note
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, git, lines, needs_git, start
from tests.test_take_in_tool import LONG, model_of, result_of, take

pytestmark = needs_git

SPAWN = step(call("spawn_agent", {"role": "Coder", "task": "change line two"}, "s"))
CODER = [step(edit("two", "TWO-agent")), text("Done: changed lines.txt.")]


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def first_answer(make_client, wait_run, project_dir, lead):
    """A git project and the user's own message, answered: its client and chat."""
    client, _pid, cid, run_id = start(
        make_client, project_dir, CODER, lead=lead, repo=True, project={"finish_way": "merge"}
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, cid, run_id


def taken_in_by_take_in(client, cid, wait_run, project_dir, later):
    """The answer `later` - neither the user's own nor their click's - opened its Coder on a branch
    and its Orchestrator took the work in with take_in; nothing went in by itself."""
    snap = wait_run(client, cid, later, timeout=LONG)
    run = next(one for one in snap["runs"] if one["id"] == later)
    assert run["status"] == "completed", run["error"]
    with client.app.state.session_factory() as session:
        row = session.get_one(Run, later)
        assert (row.by_user, row.users_click) == (False, False)  # (never the user's word)
    (merge,) = [one for one in snap["merges"] if one["run_id"] == later]
    assert merge["status"] == "applied" and merge["taken"]["by"] == "orchestrator", merge
    branch = merge["branch"]["name"]
    assert branch.startswith("koloni/coder"), merge["branch"]
    sha = git(project_dir, "rev-parse", "HEAD")[:12]
    answer = result_of(model_of(client), "t")
    assert answer == MERGED.format(sha=sha, branch=branch, into="main"), answer
    assert lines(project_dir)[1] == "TWO-agent"
    runner = client.app.state.runner
    runner._take_in_turns.pop(later, None)
    assert runner._takes_in(later) is True and runner._users_chain(later) is False


def test_a_change_on_a_decision_takes_work_in_with_take_in(make_client, wait_run, project_dir):
    lead = [step(note("n1")), text("noted"), SPAWN, take(), text("in")]
    client, cid, _first = first_answer(make_client, wait_run, project_dir, lead)
    (row,) = log(client, cid)
    changed = client.post(f"/api/decisions/{row['link']['id']}/change", json={"words": "Postgres"})
    assert changed.status_code == 201, changed.text
    taken_in_by_take_in(client, cid, wait_run, project_dir, changed.json()["run"]["id"])


def test_not_done_allow_takes_work_in_with_take_in(make_client, wait_run, project_dir, monkeypatch):
    # (the line the judge refused, as `not_done` gives it: what Allow starts is all this tests -
    # `tests/test_not_done.py` has the judge's lines themselves)
    line = SimpleNamespace(id="command:x", key=("command", "curl x", "."))
    monkeypatch.setattr(not_done, "decide", lambda session, run_id, allow, leave: [line])
    monkeypatch.setattr(not_done, "told", lambda allowed: "KOLONİ: the user allows these now")
    lead = [text("left"), SPAWN, take(), text("in")]
    client, cid, first = first_answer(make_client, wait_run, project_dir, lead)
    said = client.post(f"/api/decisions/not-done/{first}", json={"allow": [line.id]}, headers=OWN)
    assert said.status_code == 200, said.text
    taken_in_by_take_in(client, cid, wait_run, project_dir, said.json()["run"]["id"])
