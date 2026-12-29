"""K-gitsiz (15 Dec 2026): an Orchestrator that waits for a sub-agent it opened holds no place among
the agents at work - not while the agent works (no card asks before one opens since 0.2.1) - in the
order production runs (take_in on). A spawn that goes on by default (`_goes_on`) is waited for after
all where its agent may not outlive the answer (`_outlives`: one that works in the project itself,
git holding no branch for it); that wait gave up no place, so a second chat of the project sat
"queued" while the first waited, and under a limit of one the turn's own agents stood in line
behind their Orchestrator for ever. In a git project the agent outlives the answer: the
Orchestrator goes on and its answer ends while its agents work."""

import pytest

from app import git
from app.agent import lead_tools_mixin
from tests.conftest import TERMINAL, scaled
from tests.test_board_scenarios import board, talk
from tests.test_parallel import until
from tests.test_places import limited, nobody_holds_anything, say, told  # noqa: F401
from tests.test_take_in_scenarios import LONG, needs_git, repository
from tests.turn_helpers import until as until_true


class Watched(set):
    """The runner's places, with the most ever held at once."""

    most = 0

    def add(self, agent_id):
        super().add(agent_id)
        self.most = max(self.most, len(self))


def watched(client) -> Watched:
    runner = client.app.state.runner
    runner._placed = Watched(runner._placed)
    return runner._placed


def names(snap):
    return {one["name"]: one["status"] for one in snap["agents"]}


def test_a_second_chat_waits_its_turn_while_the_first_waits_for_its_agents(
    told, wait_run, project_dir
):  # noqa: F811
    client, model = told()
    places = watched(client)
    pid = limited(client, project_dir, 1)
    a = talk(client, pid, spawn_max_parallel=3)
    b = talk(client, pid)
    run_a = say(client, a, "[[spawn 2 hold c]]")
    model.gate("c").wait_partial()  # one Coder of A has the one place
    # Its Orchestrator waits for them: no place of the project's one is its.
    snap = until(client, a, lambda s: sorted(names(s).values()) == ["queued", "running", "waiting"])
    assert names(snap)["Lead"] == "waiting" and snap["runs"][0]["status"] == "running"
    run_b = say(client, b, "[[leaf]]")
    until(client, b, lambda s: names(s).get("Lead") == "queued")
    assert board(client, pid)["running"] == 1
    model.gate("c").release()
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "completed"
    snap = wait_run(client, a, run_a)
    assert snap["runs"][0]["status"] == "completed"
    assert set(names(snap).values()) == {"completed"}, names(snap)
    assert places.most == 1  # one at a time, as the limit says: its Coders too
    nobody_holds_anything(client, pid)


@pytest.mark.parametrize(("limit", "parallel"), [(1, 3), (1, 1), (None, 1)])
def test_under_a_limit_of_one_its_own_agent_is_not_kept_waiting_by_it(
    told,  # noqa: F811
    wait_run,
    project_dir,
    limit,
    parallel,
):
    """The project's one place, or the turn's one agent at once: before, the Coder stood `queued`
    for ever - its Orchestrator held that place."""
    client, _model = told()
    places = watched(client)
    pid = limited(client, project_dir, limit)
    a = talk(client, pid, spawn_max_parallel=parallel)
    snap = wait_run(client, a, say(client, a, "[[spawn 1 leaf]]"))
    assert snap["runs"][0]["status"] == "completed"
    assert names(snap) == {"Lead": "completed", "Coder": "completed"}
    assert places.most == 1
    nobody_holds_anything(client, pid)


@needs_git
def test_in_a_git_project_the_orchestrator_goes_on_and_its_answer_frees_the_place(
    told,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    """Each agent has a branch of its own there and outlives the answer: the Orchestrator is not
    waiting at all - it answers, and its answer ends while its agents still work."""
    (project_dir / "a.txt").write_text("a\n")
    repository(project_dir)
    # (The turn's first look at git gives up after LOOK_SECONDS: at 100% load here it took 5.03 s
    # and the turn read the repository as no git - its agents then waited for, as in a folder.)
    monkeypatch.setattr(git, "LOOK_SECONDS", scaled(60))
    client, model = told()
    pid = limited(client, project_dir, 1)
    a = talk(client, pid, spawn_max_parallel=3)
    say(client, a, "[[spawn 2 hold c]]")
    until_true(model.gate("c")._partial_seen.is_set, "a Coder at its step", scaled(3 * LONG))
    # (Its turn reads the project's git at its start and end: seconds on a busy Windows machine.
    # A failure says where each agent stood.)
    snap = until(client, a, lambda s: s["runs"][0]["status"] in TERMINAL, timeout=3 * LONG)
    assert snap["runs"][0]["status"] == "completed"
    # (its answer is over; its Coders work on - one in the one place, the other in line)
    assert names(snap)["Lead"] == "completed"
    assert sorted(names(snap).values())[1:] in (["queued", "running"], ["running", "running"])
    model.gate("c").release()
    # (Their ends wake an answer of A's: every turn of it over, and nothing held.)
    until(
        client,
        a,
        lambda s: (
            len(s["runs"]) > 1
            and all(r["status"] == "completed" for r in s["runs"])
            and {x["status"] for x in s["agents"]} == {"completed"}
        ),
        timeout=3 * LONG,
    )
    runner = client.app.state.runner
    # (The woken answer's run is on record as over a moment before its turn is tidied away.)
    until_true(lambda: not runner._ctxs, "the woken answer's turn tidied away", scaled(10))
    nobody_holds_anything(client, pid)


class GivesUpOnce:
    """`app.git` as the turn's start reads it, whose first look at the project gives up - as one past
    LOOK_SECONDS does on a busy machine (5.03 s, measured) - and whose next answers."""

    def __init__(self):
        self.looks = 0

    def __getattr__(self, name):
        return getattr(git, name)

    def looked(self, project, *seconds):
        self.looks += 1
        if self.looks == 1:
            raise git.NotInTime
        return git.looked(project, *seconds)


@needs_git
def test_a_turn_whose_first_look_at_git_gives_up_looks_once_more(
    told,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    """Read as git all the same: its Orchestrator goes on and its answer ends while its agent still
    works. (Read as none, it waited for it as in a folder git cannot branch.)"""
    (project_dir / "a.txt").write_text("a\n")
    repository(project_dir)
    looking = GivesUpOnce()
    monkeypatch.setattr(lead_tools_mixin, "git", looking)
    client, model = told()
    pid = limited(client, project_dir, None)
    a = talk(client, pid)
    say(client, a, "[[spawn 1 hold c]]")
    model.gate("c").wait_partial()  # (its Coder at work, at its first step)
    snap = until(client, a, lambda s: s["runs"][0]["status"] in TERMINAL, timeout=3 * LONG)
    assert snap["runs"][0]["status"] == "completed"
    assert names(snap) == {"Lead": "completed", "Coder": "running"}
    assert looking.looks == 2
    model.gate("c").release()


def test_under_one_agent_at_once_a_word_first_ends_the_wait_not_the_answer(
    make_client, wait_run, project_dir
):
    """Send now while the Orchestrator waits for its in-project Coder (16 Dec): it answers the word,
    and its answer still waits for the Coder, which writes in the project after that answer."""
    from tests.conftest import Gate
    from tests.test_chat_flow import text
    from tests.test_claim_scenarios import setup, write
    from tests.test_send_now import now
    from tests.test_spawn import call, step

    gate = Gate()
    spawned = call("spawn_agent", {"role": "Coder", "task": "do A", "background": None}, "s1")
    client, _model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [step(spawned), text("Coder is still at work."), text("Coder is done")],
            "Coder": [gate.step(step(write("a.py", "x = 1\n"))), text("A done")],
        },
        spawn_max_parallel=1,
    )
    until(client, cid, lambda s: names(s) == {"Lead": "waiting", "Coder": "running"})
    assert now(client, cid, "how is it going?").json()["run"]["id"] == run_id
    snap = until(client, cid, lambda s: s["messages"][-1]["content"] == "Coder is still at work.")
    assert snap["runs"][0]["status"] == "running" and not (project_dir / "a.py").exists()
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x = 1\n"
    assert names(snap) == {"Lead": "completed", "Coder": "completed"}
    # (its last word read the Coder's report; KOLONİ's line of what changed in the project after it)
    assert "Coder is done" in [m["content"] for m in snap["messages"]]
