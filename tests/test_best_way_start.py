"""The project as it was before the ways, measured once with the same command
(`Wish.before`): in a worktree of its own at the commit their branches began from, which goes
whatever comes."""

import asyncio
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import git as core
from app.agent import best_way
from app.agent.best_way_mixin import OF_THE_START
from app.checked.ledger import MEASURE_CALL
from app.db.models import ToolCall
from app.git import Refused
from app.shapes.serialize import merge_out
from app.teams import way_values
from app.teams.way_values import Value
from app.workspace import copies
from tests.conftest import Gate, scaled
from tests.kept_helpers import MEASURE
from tests.test_best_way import OWN, back, cards, chat, coder, measured, opened, said, send
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git
from tests.test_way_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.turn_helpers import judge_says

pytestmark = needs_git


def at_work(make_client, wait_run, project_dir, script=None, opens=measured):
    """/best 2, both Coders at their report; the client, the chat, the wish, the gates."""
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [opens(2), *(text(f"answer {at}") for at in range(3))],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    if script:
        (project_dir / "measure.py").write_text(script, encoding="utf-8")
        git(project_dir, "commit", "-qam", "another measure")
    wait_run(client, cid, send(client, cid, most=2), 90)
    for gate in gates:
        gate.wait_partial()
    (wish,) = best_way._wishes(client.app.state.runner).values()
    return client, cid, wish, gates


def ordered(client, gates):
    """Both report at once; their order is said."""
    for gate in gates:
        gate.release()
    until_true(lambda: not best_way._wishes(client.app.state.runner), 60)


def measures(client) -> list[ToolCall]:
    with client.app.state.session_factory() as session:
        calls = session.query(ToolCall).all()
        return [one for one in calls if (one.provider_call_id or "").startswith(MEASURE_CALL)]


def values(client, cid) -> list[int]:
    """The candidates' values, as the chat says them."""
    lines = [one for one in said(client, cid) if one.startswith("KOLONİ looked at Coder")]
    return sorted(int(one.split('its branch: "Length": "')[1].split('"')[0]) for one in lines)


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


def test_the_start_is_measured_once_with_what_the_user_had_not_committed(
    make_client, wait_run, project_dir
):
    (project_dir / "a.py").write_text("x", encoding="utf-8")
    later = project_dir / "a.py"
    posted = best_way.asked

    def then_changed(*given, **more):
        later.write_text("x" * 7, encoding="utf-8")  # (the user's own, not committed)
        return posted(*given, **more)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(best_way, "asked", then_changed)
        client, cid, wish, gates = at_work(make_client, wait_run, project_dir)
    ordered(client, gates)
    assert wish.before == {MEASURE: Value("7")}, wish.before
    results = [one.result or "" for one in measures(client)]
    assert len(results) == 3 and sum(one.startswith(OF_THE_START) for one in results) == 1
    assert values(client, cid) == [5, 30]
    until_true(lambda: not left(client, project_dir), 60)
    assert later.read_text(encoding="utf-8") == "x" * 7


SHORT = {"number": 1, "why": "it is\n only 5. "}
MISSED = {"number": 1, "what": "a.py is long", "why": "it is only 5"}


@pytest.mark.parametrize(
    ("given", "its", "other"),
    [
        (
            {
                "why": "in the other,\n typing a date erased <b>its</b> day. ",
                "judged": [
                    {"agent": "coder  2", "misses": []},
                    {"agent": "Coder", "misses": [SHORT]},
                ],
            },
            {
                "why": "in the other, typing a date erased <b>its</b> day",
                "looked_for": 1,
                "misses": [],
            },
            {"looked_for": 1, "misses": [MISSED]},
        ),
        ({}, {}, {}),
        # (Said of one alone: nothing is known of the other. A number that is none of them, or no
        # list: not said, never "all hold".)
        (
            {"judged": [{"agent": "Coder", "misses": [{"number": 1}]}]},
            {},
            {"looked_for": 1, "misses": [{**MISSED, "why": None}]},
        ),
        (
            {
                "why": 7,
                "judged": [
                    {"agent": "Coder", "misses": [SHORT, {"number": 9, "why": "x"}]},
                    {"agent": "Coder 2", "misses": "none"},
                    {"agent": "Nobody", "misses": []},
                    {"agent": 3},
                    "Coder",
                ],
            },
            {},
            {},
        ),
        ({"judged": "all hold"}, {}, {}),
    ],
)
def test_the_cards_have_why_one_was_taken_what_each_misses_and_the_values(
    make_client, wait_run, project_dir, given, its, other
):
    gates = [Gate(), Gate()]
    take = step(call("take_in", {"agent": "Coder 2", **given}, "t"))
    client, model = make_client(
        {
            "Lead": [measured(2), text("at work"), text("one back"), take, text("took Coder 2")],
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
    value = {"what": "Length", "before": "1"}
    of = {"round": 1, "rounds": 4}
    assert tried["Coder"] == {"values": [{**value, "now": "5"}], **of, **other}
    assert tried["Coder 2"] == {"values": [{**value, "now": "30"}], **of, **its}
    # take_in takes it in every answer (a CLI's tools stay as at its start), never as required.
    offers = take_ins(model)
    assert all({"why", "judged"} <= {*one["properties"]} for one in offers)
    assert all(one["required"] == ["agent"] for one in offers)


def test_two_that_end_together_are_measured_one_at_a_time_and_the_start_once():
    """(Side by side, each slowed the other: a time measured so says nothing of either.)"""
    asked, at_once, most = [], 0, 0

    async def run(value):
        nonlocal at_once, most
        at_once, most = at_once + 1, max(most, at_once + 1)
        try:
            await asyncio.sleep(0)
        finally:
            at_once -= 1
        return Value(value)

    async def start(child, _copy, _command):
        asked.append(child.agent_id)
        return await run("91")

    async def value(child, _copy, _command):
        if child.agent_id == "d":
            asyncio.current_task().cancel()  # (Stop, as its command runs)
        return await run("80")

    async def none(_child):
        return None

    wish = best_way.Wish("chat", None, opened=[*"abcd"], measure=[("Length", "by")])
    copy = SimpleNamespace(names={}, base={})
    runner = SimpleNamespace(
        _copies=dict.fromkeys("abcd", copy),
        _seeded={},
        _measure_in=value,
        _measure_start=start,
        _evidence=none,
    )

    async def ends(*agents):
        children = [SimpleNamespace(agent_id=one) for one in agents]
        ended = [asyncio.ensure_future(best_way.measured(runner, one, wish)) for one in children]
        await asyncio.wait(ended, timeout=scaled(10))
        return [one.cancelled() or one.result()["evidence"] for one in ended]

    async def rounds():
        assert await ends("a", "b") == [None, None]
        assert asked == ["a"] and wish.before == {"by": Value("91")}
        wish.round = 2  # (one stopped as it is measured holds up no other)
        assert await ends("d", "c") == [True, None]

    asyncio.run(rounds())
    assert most == 1
    assert asked == ["a"] and wish.values == dict.fromkeys("abc", {"by": Value("80")})


def test_a_start_the_command_fails_on_has_no_value_and_the_candidates_have(
    make_client, wait_run, project_dir
):
    (project_dir / "a.py").write_text("bad", encoding="utf-8")
    client, cid, wish, gates = at_work(make_client, wait_run, project_dir)
    ordered(client, gates)
    assert wish.before[MEASURE] == Value(why="its command failed (exit code 1)")
    assert values(client, cid) == [5, 30]
    until_true(lambda: not left(client, project_dir), 60)


def test_the_judges_no_and_a_worktree_git_would_not_make_lose_no_candidate(
    make_client, wait_run, project_dir, monkeypatch
):
    judge_says(monkeypatch, "refuse", only=[MEASURE])
    client, cid, wish, gates = at_work(make_client, wait_run, project_dir)
    ordered(client, gates)
    assert wish.before[MEASURE] == Value(why=way_values.JUDGED), wish.before
    until_true(lambda: not left(client, project_dir), 60)
    assert any("As they were opened: " in one for one in said(client, cid)), said(client, cid)


def test_one_that_cannot_be_made_is_not_known(make_client, wait_run, project_dir, monkeypatch):
    real = copies.make_branch

    def refused(*given, at=None, **more):
        if at:
            raise Refused("no room")
        return real(*given, **more)

    monkeypatch.setattr(copies, "make_branch", refused)
    client, cid, wish, gates = at_work(make_client, wait_run, project_dir)
    ordered(client, gates)
    assert wish.before[MEASURE] == Value(why=way_values.NOT_STARTED)
    assert any(", two ways tried" in one for one in said(client, cid))


def test_with_nothing_measured_no_worktree_is_made(make_client, wait_run, project_dir, monkeypatch):
    made, real = [], copies.make_branch
    monkeypatch.setattr(
        copies, "make_branch", lambda *a, **k: made.append(k.get("at")) or real(*a, **k)
    )
    client, _cid, wish, gates = at_work(make_client, wait_run, project_dir, opens=opened)
    ordered(client, gates)
    assert made == [None, None] and not wish.before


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
    client, cid, wish, gates = at_work(make_client, wait_run, project_dir, script=script)
    gates[0].release()
    until_true(begun.exists, 60)
    assert left(client, project_dir)
    # An answer that ends meanwhile does not say its worktree as one "not reported": it is KOLONİ's.
    (run, *_) = client.get(f"/api/conversations/{cid}").json()["runs"]
    trees, merged = client.app.state.runner._koloni_git(run["id"])
    seen = core.where(project_dir)
    began = {**seen, "worktrees": seen["worktrees"][:1]}
    assert len(seen["worktrees"]) == 4, seen
    koloni = ([*trees, *map(os.path.realpath, trees)], merged)
    assert core.turn_note(project_dir, began, seen, None, [], (), koloni) is None
    held = client.post("/api/hold", headers=OWN)
    assert held.status_code == 200, held.text
    try:
        try:
            until_true(lambda: not left(client, project_dir), 60)
        except AssertionError:
            raise AssertionError((left(client, project_dir), caplog.text)) from None
        assert not wish.before
    finally:
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200
        gates[1].release()


def test_stop_while_a_way_is_measured_leaves_its_branch_as_the_way_made_it(
    make_client, wait_run, project_dir, tmp_path
):
    begun = tmp_path / "begun"
    script = (
        "import pathlib, time\n"
        "long = len(pathlib.Path('a.py').read_text())\n"
        "if long == 5:\n"
        "    pathlib.Path('left.txt').write_text('of the measure')\n"
        "    pathlib.Path('a.py').write_text('of the measure')\n"
        f"    pathlib.Path({str(begun)!r}).touch()\n    time.sleep(120)\n"
        "print(long)\n"
    )
    client, cid, wish, gates = at_work(make_client, wait_run, project_dir, script=script)
    copy = client.app.state.runner._copies[wish.opened[0]]
    gates[0].release()
    until_true(begun.exists, 60)
    assert (copy.root / "left.txt").exists()
    assert client.post("/api/hold", headers=OWN).status_code == 200
    try:
        until_true(lambda: all(one.status != "running" for one in measures(client)), 60)
        assert [one.status for one in measures(client)] == ["succeeded", "interrupted"]
        until_true(lambda: "Coder" in cards(client, cid), 60)
        files = cards(client, cid)["Coder"].files
        assert [one["path"] for one in files] == ["a.py"], files
        tree = copy.root if copy.root.exists() else None
        assert tree is None or (tree / "a.py").read_text() == "x" * 5
        assert tree is None or not (tree / "left.txt").exists()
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
