"""The project as it was before the candidates, scored once with the same measure command
(`Wish.start`): in a worktree of its own at the commit their branches began from, which goes
whatever comes."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent import chat_candidates
from app.agent.candidates_mixin import OF_THE_START
from app.agent.take_in_texts import TAKE_IN_SCHEMA
from app.checked.ledger import MEASURE_CALL
from app.db.models import ToolCall
from app.git import Refused
from app.shapes.serialize import merge_out
from app.teams import evolve
from app.workspace import copies
from tests.conftest import Gate
from tests.kept_helpers import MEASURE
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import OWN, back, cards, chat, coder, opened, said, send
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import until_true
from tests.test_plain_chat_scenarios import say
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git
from tests.turn_helpers import judge_says

pytestmark = needs_git


def at_work(make_client, wait_run, project_dir, script=None, **more):
    """/candidates 2, both Coders at their report; the client, the chat, the wish, the gates."""
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [opened(2), *(text(f"answer {at}") for at in range(3))],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir, **more)
    if script:
        (project_dir / "measure.py").write_text(script, encoding="utf-8")
        git(project_dir, "commit", "-qam", "another measure")
    wait_run(client, cid, send(client, cid, most=2), 90)
    for gate in gates:
        gate.wait_partial()
    (wish,) = chat_candidates._wishes(client.app.state.runner).values()
    return client, cid, wish, gates


def ordered(client, gates):
    """Both report at once; their order is said."""
    for gate in gates:
        gate.release()
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 60)


def measures(client) -> list[ToolCall]:
    with client.app.state.session_factory() as session:
        calls = session.query(ToolCall).all()
        return [one for one in calls if (one.provider_call_id or "").startswith(MEASURE_CALL)]


def scored(client, cid) -> list[int]:
    """The candidates' scores, as the chat says them."""
    lines = [one for one in said(client, cid) if one.startswith("KOLONİ measured Coder")]
    return sorted(int(one.split("its branch: score ")[1].split(";")[0]) for one in lines)


def left(client, project_dir) -> list[str]:
    """What is still there of the start: its branch, its folder."""
    root = client.app.state.runner.settings.runtime_root
    names = [one.name for held in copies.folders(root) if held.is_dir() for one in held.iterdir()]
    branches = git(project_dir, "branch", "--list", "koloni/before*").split()
    return [*branches, *(name for name in names if name.startswith("before"))]


def take_ins(model) -> list[dict]:
    """take_in's parameters, each time it was offered."""
    tools = [one["function"] for given in model.tool_args for one in given]
    return [one["parameters"] for one in tools if one["name"] == "take_in"]


def test_the_start_is_scored_once_with_what_the_user_had_not_committed(
    make_client, wait_run, project_dir
):
    (project_dir / "a.py").write_text("x", encoding="utf-8")
    later = project_dir / "a.py"
    posted = chat_candidates.asked

    def then_changed(*given, **more):
        later.write_text("x" * 7, encoding="utf-8")  # (the user's own, not committed)
        return posted(*given, **more)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(chat_candidates, "asked", then_changed)
        client, cid, wish, gates = at_work(make_client, wait_run, project_dir)
    ordered(client, gates)
    assert wish.start is not None and wish.start["score"] == 7, wish.start
    results = [one.result or "" for one in measures(client)]
    assert len(results) == 3 and sum(one.startswith(OF_THE_START) for one in results) == 1
    assert scored(client, cid) == [5, 30]
    until_true(lambda: not left(client, project_dir), 60)
    assert later.read_text(encoding="utf-8") == "x" * 7


@pytest.mark.parametrize("why", ["in the other,\n typing a date erased <b>its</b> day. ", None, 7])
def test_the_step_is_given_why_one_was_taken_and_the_score_before(
    make_client, wait_run, project_dir, why
):
    gates = [Gate(), Gate()]
    given = {} if why is None else {"why": why}
    take = step(call("take_in", {"agent": "Coder 2", **given}, "t"))
    client, model = make_client(
        {
            "Lead": [opened(2), text("at work"), text("one back"), take, text("took Coder 2")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 90)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: cards(client, cid)["Coder 2"].taken.get("by") == "orchestrator", 60)
    tried = {name: merge_out(card)["taken"]["tried"] for name, card in cards(client, cid).items()}
    assert tried["Coder"] == {"score": 5, "round": 1, "rounds": 1, "before": 1}
    kept = {"why": "in the other, typing a date erased <b>its</b> day"} if type(why) is str else {}
    assert tried["Coder 2"] == {"score": 30, "round": 1, "rounds": 1, "before": 1, **kept}
    # take_in asks for it only where there are candidates to choose from, and never as required.
    offers = take_ins(model)
    assert all("why" in one["properties"] and one["required"] == ["agent"] for one in offers)
    assert "why" not in TAKE_IN_SCHEMA["function"]["parameters"]["properties"]


def test_with_no_candidates_take_in_asks_for_no_why(make_client, wait_run, project_dir):
    client, model = make_client([text("hello")])
    cid = chat(client, project_dir)
    wait_run(client, cid, say(client, cid, "hi"), 90)
    (offer,) = take_ins(model)
    assert "why" not in offer["properties"], offer


def test_two_that_end_together_and_later_rounds_measure_it_once():
    """(The one lock and the first round: `measured`.)"""
    asked = []

    async def start(child, _copy):
        asked.append(child.agent_id)
        await asyncio.sleep(0)
        return {"score": 91.0}

    async def score(_child):
        return {"score": 80.0}

    async def none(_child):
        return None

    wish = chat_candidates.Wish("chat", "evolve", None, opened=["a", "b", "c"])
    copy = SimpleNamespace(names={}, base={})
    runner = SimpleNamespace(
        _chat_wishes={"run": wish},
        _copies=dict.fromkeys("abc", copy),
        _seeded={},
        _measure=score,
        _measure_start=start,
        _evidence=none,
    )

    async def ends(*agents):
        children = [SimpleNamespace(agent_id=one) for one in agents]
        await asyncio.gather(*(chat_candidates.measured(runner, one) for one in children))

    asyncio.run(ends("a", "b"))
    assert asked == ["a"] and wish.start == {"score": 91.0}
    wish.round, wish.start = 2, None  # (its branches may begin from an earlier round's work)
    asyncio.run(ends("c"))
    assert asked == ["a"]


def test_a_start_the_command_fails_on_has_no_score_and_the_candidates_have(
    make_client, wait_run, project_dir
):
    (project_dir / "a.py").write_text("bad", encoding="utf-8")
    client, cid, wish, gates = at_work(make_client, wait_run, project_dir)
    ordered(client, gates)
    assert wish.start is not None and wish.start["score"] is None
    assert wish.start["why"] == "the measure command failed (exit code 1)"
    assert scored(client, cid) == [5, 30]
    until_true(lambda: not left(client, project_dir), 60)


def test_the_judges_no_and_a_worktree_git_would_not_make_lose_no_candidate(
    make_client, wait_run, project_dir, monkeypatch
):
    judge_says(monkeypatch, "refuse", only=[MEASURE])
    client, cid, wish, gates = at_work(make_client, wait_run, project_dir)
    ordered(client, gates)
    assert wish.start is not None and wish.start["why"] == evolve.JUDGED, wish.start
    until_true(lambda: not left(client, project_dir), 60)
    # (none has a score, the refused start neither: they are said as they were opened)
    assert any("facts on the 2 candidates" in one for one in said(client, cid)), said(client, cid)


def test_one_that_cannot_be_made_is_not_known(make_client, wait_run, project_dir, monkeypatch):
    real = copies.make_branch

    def refused(*given, at=None, **more):
        if at:
            raise Refused("no room")
        return real(*given, **more)

    monkeypatch.setattr(copies, "make_branch", refused)
    client, cid, wish, gates = at_work(make_client, wait_run, project_dir)
    ordered(client, gates)
    assert wish.start is not None and wish.start["score"] is None
    assert any("order of the 2 candidates" in one for one in said(client, cid))


def test_with_no_measure_command_no_worktree_is_made(
    make_client, wait_run, project_dir, monkeypatch
):
    made, real = [], copies.make_branch
    monkeypatch.setattr(
        copies, "make_branch", lambda *a, **k: made.append(k.get("at")) or real(*a, **k)
    )
    client, _cid, wish, gates = at_work(make_client, wait_run, project_dir, measure=None)
    ordered(client, gates)
    assert made == [None, None] and wish.start is None


def test_stop_while_it_is_measured_leaves_nothing(
    make_client, wait_run, project_dir, tmp_path, caplog
):
    begun = tmp_path / "begun"
    script = (
        "import pathlib, time\n"
        "long = len(pathlib.Path('a.py').read_text())\n"
        f"if long == 1:\n    pathlib.Path({str(begun)!r}).touch()\n    time.sleep(120)\n"
        "print(long)\n"
    )
    client, _cid, wish, gates = at_work(make_client, wait_run, project_dir, script=script)
    gates[0].release()
    until_true(begun.exists, 60)
    assert left(client, project_dir)
    held = client.post("/api/hold", headers=OWN)
    assert held.status_code == 200, held.text
    try:
        try:
            until_true(lambda: not left(client, project_dir), 60)
        except AssertionError:
            raise AssertionError((left(client, project_dir), caplog.text)) from None
        assert wish.start is None
    finally:
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200
        gates[1].release()


def test_a_worktree_at_a_commit_takes_no_snapshot(project_dir, tmp_path):
    from tests.test_take_in_scenarios import repository

    (project_dir / "a.py").write_text("one", encoding="utf-8")
    repository(project_dir)
    first = git(project_dir, "rev-parse", "HEAD").strip()
    (project_dir / "a.py").write_text("two", encoding="utf-8")
    git(project_dir, "commit", "-qam", "two")
    (project_dir / "a.py").write_text("three", encoding="utf-8")
    copy = copies.make_branch(project_dir, tmp_path / "runtime", "before-1", "before-1", at=first)
    assert (Path(copy.root) / "a.py").read_text(encoding="utf-8") == "one"
    assert copy.snapshot_sha is None and copy.start is not None and copy.start[1] == first
