"""A branch whose card is the user's alone - it holds a file named as a secret (the agent's own
commit), held one back, or a secret was given while its agent worked - is the user's to decide
whatever door a model takes (0.1.14, the third review of `k-dal-her`): its card says the names
first whatever else it says, and a command or a git-tool call that names the branch waits on a card
at every level - Full auto and its judge too, the Orchestrator's and a woken answer's -, until the
user has merged or discarded it."""

import json
import subprocess
from pathlib import Path

import pytest

from app.agent import take_in_gates
from app.agent.take_in_texts import NAMED_CARD
from app.db.models import ToolCall
from tests.conftest import Gate
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_dal_secret_names import SECRET, WAITED, tree_of
from tests.test_every_agent_on_a_branch import waiting_card
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git, ready, start
from tests.test_take_in_tool import edit, model_of, result_of, take

pytestmark = needs_git
DOORS = {
    "merge": "git merge --no-edit {b}",
    "cherry_pick": "git cherry-pick {b}",
    "diff": "git diff main {b}",
    "log_p": "git log -p {b}",
    "rebase": "git rebase {b}",
    "show_ref": "git show refs/heads/{b}:.env",
}
OVER = ("completed", "failed", "cancelled")


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def later(box, make):
    """A model step written when the model is asked (the branch's name is known only then)."""

    async def asked(_on_delta):
        return step(make(box["b"]))

    return asked


def committed(make_client, project_dir, lead, beside=None, box=None):
    """A Coder whose own commit on its branch holds `.env` (and `beside`); (client, cid, run_id,
    box) - `box` holds its branch's name once it is known."""
    held, box = Gate(), {} if box is None else box
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("done"))]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    held.wait_partial()
    tree, box["b"] = tree_of(client)
    (Path(tree) / ".env").write_text(f"KEY={SECRET}\n")
    if beside:
        (Path(tree) / beside).write_text("*.log\n")
    git(tree, "add", "-A")
    git(tree, "-c", "user.email=a@b.c", "-c", "user.name=agent", "commit", "-q", "-m", "mine")
    held.release()
    return client, cid, run_id, box


def why_asked(client, branch):
    """Why each call of the Orchestrator's that names `branch` was asked, as its card says it."""
    with client.app.state.session_factory() as session:
        calls = session.query(ToolCall).filter(ToolCall.name.in_(("run_command", "git"))).all()
        return [one.why_asked or "" for one in calls if branch in str(one.arguments)]


def came_of(client, cid, line):
    """The command of `line`, once it is decided: waits on a card, ran, or was refused."""
    snap = until(
        client,
        cid,
        lambda s: any(
            c["command"] == line and c["status"] not in ("approved", "running")
            for c in s["commands"]
        ),
        timeout=60,
    )
    (ran,) = [c for c in snap["commands"] if c["command"] == line]
    return ran, snap


def left(client, cid, wait_run, snap):
    for run in snap["runs"]:
        if run["status"] not in OVER:
            client.post(f"/api/runs/{run['id']}/cancel")
            wait_run(client, cid, run["id"], 60)


def never_seen(client, project_dir, branch):
    """`.env`'s value reached no model, and `main` holds no `.env`."""
    seen = json.dumps(model_of(client).calls_of, default=str)
    assert SECRET not in seen
    assert ".env" not in git(project_dir, "ls-tree", "-r", "--name-only", "main")
    main = subprocess.run(
        ["git", "log", "-p", "main"], cwd=project_dir, capture_output=True, text=True
    ).stdout
    assert SECRET not in main, branch


@pytest.mark.parametrize("beside", [".gitignore", ".gitattributes"])
def test_a_card_that_holds_a_secret_name_says_so_first_whatever_else_it_says(
    make_client, wait_run, project_dir, beside
):
    client, cid, run_id, _box = committed(make_client, project_dir, [WAITED, text("waits")], beside)
    wait_run(client, cid, run_id, 60)
    merge = waiting_card(client, run_id)
    first = NAMED_CARD.format(files=".env")
    assert (merge.branch["note"] or "").startswith(first), merge.branch["note"]
    assert "how git reads the project" in merge.branch["note"], merge.branch["note"]
    # (...and after a Discard that is refused - its worktree holds a file written since)
    (Path(merge.kept_in or "") / "later.txt").write_text("later\n")
    assert client.post(f"/api/merges/{merge.id}/reject").status_code == 409
    again = waiting_card(client, run_id)
    assert (again.branch["note"] or "").startswith(first), again.branch["note"]
    assert "later.txt" in again.branch["note"], again.branch["note"]


def fine(monkeypatch):
    """Full auto's judge on, and its every answer "fine": without the rule each door would run."""
    from app.agent.risk_judge_mixin import RiskJudgeMixin

    async def said_fine(*_args, **_more):
        return "", {
            "kind": "risk",
            "verdict": "fine",
            "why": "It reads.",
            "model": "quick",
            "looked": True,
        }

    monkeypatch.setattr(RiskJudgeMixin, "_risk_judging", said_fine)


JUDGE = ["off", pytest.param("on", marks=pytest.mark.judge)]


@pytest.mark.parametrize("judge", JUDGE)
@pytest.mark.parametrize("door", sorted(DOORS))
@pytest.mark.parametrize("who", ["orchestrator", "woken"])
def test_a_command_that_names_the_users_branch_waits_for_them_at_full_auto(
    make_client, wait_run, project_dir, monkeypatch, who, door, judge
):
    if judge == "on":
        fine(monkeypatch)
    box: dict = {}
    door_step = later(box, lambda b: call("run_command", {"command": DOORS[door].format(b=b)}, "g"))
    lead = (
        [WAITED, take(id="t"), door_step, text("in")]
        if who == "orchestrator"
        else [step(bg("Coder", "do it", "s")), text("at work"), take(id="t"), door_step, text("in")]
    )
    client, cid, _run_id, _box = committed(make_client, project_dir, lead, box=box)
    branch = box["b"]
    ran, snap = came_of(client, cid, DOORS[door].format(b=branch))
    # (a woken answer's card is closed at once, not run - Decided for you lists it: `_waits_you`)
    assert ran["status"] in (("proposed",) if who == "orchestrator" else ("refused",)), ran
    (why,) = why_asked(client, branch)
    assert why.startswith(f"{branch} holds a file named as a secret (.env)"), why
    # (what its card shows - `<b>:.env` names a secret file: that card's own words come first)
    if who == "orchestrator" and door != "show_ref":
        assert ran["danger"] == why, ran["danger"]
    refused = result_of(model_of(client), "t")
    assert "a command that names it, waits for the user too" in refused, refused
    never_seen(client, project_dir, branch)
    assert not (project_dir / ".env").exists()
    left(client, cid, wait_run, snap)


def test_the_git_tools_switch_to_the_users_branch_waits_for_them(
    make_client, wait_run, project_dir
):
    box: dict = {}
    switch = later(box, lambda b: call("git", {"action": "branch", "name": b}, "g"))
    client, cid, _run_id, _box = committed(
        make_client, project_dir, [WAITED, take(id="t"), switch, text("in")], box=box
    )
    ran, snap = came_of(client, cid, f"git switch {box['b']}")
    assert ran["status"] in ("proposed", "parked"), ran
    (why,) = why_asked(client, box["b"])
    assert why.endswith("only you decide what happens to it"), why
    left(client, cid, wait_run, snap)


@pytest.mark.parametrize("then", ["another", "merged", "discarded"])
def test_a_command_naming_another_branch_or_one_decided_runs_as_before(
    make_client, wait_run, project_dir, then
):
    client, cid, run_id, box = committed(make_client, project_dir, [WAITED, text("waits")])
    wait_run(client, cid, run_id, 60)
    merge = waiting_card(client, run_id)
    if then != "another":
        decided = "approve" if then == "merged" else "reject"
        assert client.post(f"/api/merges/{merge.id}/{decided}").status_code == 200
    line = "git log -1 main" if then == "another" else f"git log -1 {box['b']}"
    model = model_of(client)
    model.by_agent["Lead"] += [step(call("run_command", {"command": line}, "g2")), text("ok")]
    client.post(f"/api/conversations/{cid}/messages", json={"content": "look"})
    ran, snap = came_of(client, cid, line)
    assert ran["status"] not in ("proposed", "parked"), ran
    left(client, cid, wait_run, snap)
