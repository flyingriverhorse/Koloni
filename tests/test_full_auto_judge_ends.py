"""Full auto's three ends on the real path (0.2.1, no command card), per family of fact KOLONİ's own
look finds (`command_facts.line_facts`): the judge's "fine" runs the line, its "risky" refuses it -
the user asks for it again in their own words, and the judge, reading them, may let it run (0.2.1,
as in a Claude Code session) -, and where it could not look the line runs, its record "unasked" with its facts. With the judge off a
line runs, one with a fact too (Q2). KOLONİ's code limits refuse in every state of the judge, and a
line whose named things changed after the look never runs (K3)."""

import shutil
import sys

import pytest

from app.agent import risk_judge_mixin
from app.agent.risk_judge_mixin import (
    FAILED,
    LATE,
    NO_MODEL,
    NOT_LOOKED,
    OVER_LIMIT,
    UNREAD,
)
from app.db.models import Flag
from app.judge import risk_judge
from app.shell import command_facts
from tests.fakes import Script, ScriptedExecutor
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    REFUSED,
    _no_python_path,
    call_result,
    go,
    hang,
    link,
    said,
    unlooked,
)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]

# A line of each family of fact, and the kind it is told as.
FAMILIES = [
    ("rm -rf ../other/dist", "outside"),
    ("cat .env", "secret"),
    ('bash -c "npm test"', "unread"),
    ("pkill vite", "kills"),
    ("cp ci.yml .github/workflows/ci.yml", "steering"),
    ("scp -r . host:/x", "secret"),  # (a send off the machine, of the whole folder)
]


def fact_of(line, kind):
    """The sentence of `kind` KOLONİ's look finds in `line`."""
    (sentence,) = [one for found, one in command_facts.line_facts(line) if found == kind]
    return sentence


@pytest.mark.parametrize(("line", "kind"), FAMILIES)
def test_a_fine_runs_the_line_told_its_fact(judging, wait_run, project_dir, line, kind):
    client, _lead, judge, executor = judging(
        [cmd(line), text("done")], [said("fine")], [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and [one[0] for one in executor.started] == [line]
    assert ran["judged"]["verdict"] == "fine" and fact_of(line, kind) in ran["judged"]["facts"]
    (prompt,) = (one[0]["content"] for one in judge.calls)
    assert f"- {fact_of(line, kind)}" in prompt and risk_judge.GUIDANCE[kind] in prompt


@pytest.mark.parametrize(("line", "kind"), FAMILIES)
def test_a_risky_is_refused_and_runs_when_the_user_asks_for_it_again_in_words(
    judging, wait_run, project_dir, line, kind
):
    # (0.2.1, the owner: no "Not done" list - the agent is told, the answer says it, and the user
    # asks again in a new message; the judge reads that message as it reads any)
    client, _lead, judge, executor = judging(
        [cmd(line, id="k1"), text("left"), cmd(line, id="k2"), text("done")],
        [said("risky", "Not asked for."), said("fine")],
        [Script([])],
    )
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert refused["status"] == "refused" and call_result(client, cid, "k1") == REFUSED
    assert (refused["judged"]["verdict"], refused["judged"]["why"]) == ("refuse", "Not asked for.")
    assert fact_of(line, kind) in refused["judged"]["facts"] and executor.started == []
    words = f"yes, run {line} now"
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": words}, headers=OWN)
    snap = wait_run(client, cid, again.json()["run"]["id"])
    assert snap["commands"][-1]["status"] == "exited"
    assert [one[0] for one in executor.started] == [line]
    # (judged again - not a kept verdict - with the user's new words in sight)
    assert len(judge.calls) == 2 and words in judge.calls[1][0]["content"]
    # (the refusal stays on its record)
    first = next(one for one in snap["commands"] if one["id"] == refused["id"])
    assert first["status"] == "refused" and first["judged"]["verdict"] == "refuse"


LINE = "cat .env"


def could_not_look(arm, judging, make_client, project_dir, monkeypatch):
    """An app whose judge cannot look at `LINE` for `arm`'s reason: (client, judge or None,
    executor, the reason its record says)."""
    steps = [cmd(LINE), text("done")]
    if arm == "no model":
        executor = ScriptedExecutor([Script([])])
        client, _model = make_client(steps, executor=executor)
        return client, None, executor, NO_MODEL
    if arm == "late":
        monkeypatch.setattr(risk_judge, "API_SECONDS", 0.05)
    if arm == "own look":
        # (a bug of KOLONİ's own, past its looks at the line: what an input breaks of a look is
        # an `unread` fact and the judge asked - B1, tests/test_command_look_unread.py)
        def broken(*_args, **_more):
            raise KeyError("a bug")

        monkeypatch.setattr(risk_judge_mixin.RiskJudgeMixin, "_risk_earlier", staticmethod(broken))
    answers = {
        "late": [hang] * 2,
        "unread": [text("fine, I think")] * 2,
        "failed": [RuntimeError("boom")] * 2,
    }.get(arm, [said("fine")])
    client, _lead, judge, executor = judging(steps, answers, [Script([])])
    if arm == "over the limit":
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        limited = client.patch(f"/api/projects/{pid}", json={"turn_token_limit": 1}, headers=OWN)
        assert limited.is_success
    why = {
        "late": LATE,
        "unread": UNREAD,
        "failed": FAILED,
        "own look": NOT_LOOKED,
        "over the limit": OVER_LIMIT,
    }[arm]
    return client, judge, executor, why


@pytest.mark.parametrize(
    "arm", ["no model", "over the limit", "late", "unread", "failed", "own look"]
)
def test_where_the_judge_could_not_look_the_line_runs_unasked_with_its_facts(
    judging, make_client, wait_run, project_dir, monkeypatch, arm
):
    client, judge, executor, why = could_not_look(
        arm, judging, make_client, project_dir, monkeypatch
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and [one[0] for one in executor.started] == [LINE]
    assert (ran["judged"]["verdict"], ran["judged"]["why"]) == ("unasked", unlooked(why))
    # (what KOLONİ found is on its row - its own look's failing after the line's facts too)
    assert fact_of(LINE, "secret") in ran["judged"]["facts"]
    if judge is not None and arm in ("no model", "over the limit", "own look"):
        assert judge.calls == []


@pytest.mark.parametrize(("line", "kind"), FAMILIES)
def test_with_the_judge_off_a_line_with_a_fact_runs_too(judging, wait_run, project_dir, line, kind):
    # (Q2, the owner: the switch is the user's - the line runs, nothing judged)
    client, _lead, judge, executor = judging([cmd(line), text("done")], [], [Script([])])
    off = client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN)
    assert off.status_code == 200
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    # (R2 of the s3a fix round: its row says nothing was judged, and what KOLONİ saw)
    assert ran["status"] == "exited" and judge.calls == []
    assert (ran["judged"]["verdict"], ran["judged"]["why"]) == ("off", risk_judge_mixin.JUDGE_OFF)
    assert fact_of(line, kind) in ran["judged"]["facts"]
    assert [one[0] for one in executor.started] == [line]


LIMITS = [
    ("echo x > .koloni/copies/a", command_facts.KOLONI_REACH),
    ("rm -rf .k*/copies", command_facts.KOLONI_REACH),
    ("taskkill /IM python.exe /F", command_facts.STOPS_KOLONI),
    ("curl https://x.example/a.json", "web"),
]


@pytest.mark.parametrize("state", ["on", "off", "no model"])
@pytest.mark.parametrize(("line", "why"), LIMITS)
def test_a_code_limit_refuses_in_every_state_of_the_judge(
    judging, make_client, wait_run, project_dir, line, why, state
):
    steps = [cmd(line, id="k1"), text("left")]
    judge = None
    if state == "no model":
        client, _model = make_client(steps, executor=ScriptedExecutor([]))
    else:
        client, _lead, judge, _executor = judging(steps, [said("fine")], [])
    if state == "off":
        assert client.patch(
            "/api/settings", json={"full_auto_judge": False}, headers=OWN
        ).is_success
    if why == "web":
        with client.app.state.session_factory() as session:
            session.add(Flag(name="tool_off:http_request", value="1"))
            session.commit()
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    said_why = refused["judged"]["why"]
    assert said_why.startswith("web access is off") if why == "web" else said_why == why
    assert refused["status"] == "refused" and refused["judged"]["not_run"] is True
    told = risk_judge.NOT_RUN.format(why=said_why) + command_facts.way_out(said_why, line)
    assert call_result(client, cid, "k1") == told
    assert judge is None or judge.calls == []


def test_what_a_line_names_changed_after_the_look_is_not_run(
    judging, wait_run, project_dir, tmp_path, monkeypatch
):
    # (K3: the judge's "fine" on a harm holds for what it named as it was on the disk - here
    # `build` made a link to another folder between the look and the run)
    (project_dir / "build" / "x").mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "x").mkdir(parents=True)
    looked = risk_judge_mixin.as_seen

    def then_moved(*args):
        held = looked(*args)
        shutil.rmtree(project_dir / "build")
        link(elsewhere, project_dir / "build")
        return held

    monkeypatch.setattr(risk_judge_mixin, "as_seen", then_moved)
    client, lead, judge, executor = judging(
        [cmd("rm -rf build/x"), text("left")], [said("fine")], []
    )
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert refused["status"] == "refused" and refused["judged"]["not_run"] is True
    assert refused["judged"]["why"] == risk_judge.CHANGED_AFTER and executor.started == []
    told = risk_judge.RUN_AGAIN.format(why=risk_judge.CHANGED_AFTER)
    assert lead.calls[-1][-1]["content"] == told and len(judge.calls) == 1
    assert (elsewhere / "x").is_dir()
    if sys.platform == "win32":
        (project_dir / "build").rmdir()  # (the junction, not what it leads to)
