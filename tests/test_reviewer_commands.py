"""A Reviewer (or Security reviewer) runs commands by its role's run_command tile - ticked for the
built-in ones, the user's to untick - and each goes the way any agent's does where it works: the
place's own asks, the harm list, Full auto's judge, a card (k-dokum-21: the list of reads it was
held to, and every exemption, went). What stays is where it works: where the work is - the
project for one the Orchestrator opens, its opener's working copy otherwise - with no copy or
branch of its own (`ReviewMixin._looks_in_place`); in another's copy what its command wrote is put
back after it (`_look_kept`). Where the user gave its role a tool that writes a file, it is an
agent that writes, as any."""

import json
import time
from pathlib import Path

import pytest

from app.agent import review_mixin
from app.agent.risk_judge_mixin import RiskJudgeMixin
from app.db.models import Role
from tests.conftest import TERMINAL, scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_proof_end_scenarios import OWN, begin
from tests.test_spawn import call, role_id, step
from tests.test_take_in_scenarios import git, needs_git, repository

pytestmark = needs_git

BRANCH = "koloni/coder-abc123"
TESTS = "python check.py"


@pytest.fixture
def repo(project_dir, monkeypatch):
    """A repository with a Coder's work committed on its branch, the project itself left as it
    was (nothing of the user's own git settings in it)."""
    empty = project_dir.parent / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (project_dir / "lines.txt").write_text("one\ntwo\n", encoding="utf-8")
    # (the approved tests: they print the line the project holds as it is checked out)
    checks = "print('checked', open('lines.txt').read().split()[1])\n"
    (project_dir / "check.py").write_text(checks, encoding="utf-8")
    repository(project_dir)
    git(project_dir, "checkout", "-q", "-b", BRANCH)
    (project_dir / "lines.txt").write_text("one\nTWO-agent\n", encoding="utf-8")
    git(project_dir, "commit", "-q", "-am", "the coder's change")
    git(project_dir, "checkout", "-q", "main")
    return project_dir


def results(snap, agent_id):
    return {
        c["provider_call_id"]: (c["name"], c["status"], c["result"] or "")
        for c in snap["tool_calls"]
        if c["agent_id"] == agent_id
    }


def test_a_coder_the_orchestrator_opens_is_unchanged(make_client, wait_run, repo):
    steps = {
        "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "look"}, "s")), text("done")],
        "Coder": [text("nothing to do")],
    }
    client, _model = make_client(steps)
    cid, run_id = begin(client, repo)  # (at Ask its spawn is a card)
    snap = wait_run(client, cid, run_id, 30)
    (agent,) = [a for a in snap["agents"] if a["role_name"] == "Coder"]
    assert {"write_file", "edit_file", "run_command"} <= set(agent["tools"]), agent["tools"]
    assert agent["id"] not in client.app.state.runner._review_commands


@pytest.mark.parametrize("tool", ["write_file", "diagram_image"])
def test_a_reviewer_the_user_gave_a_write_tool_writes_on_a_branch_of_its_own(
    make_client, wait_run, repo, tool
):
    # (The user's own setting: their Reviewer now writes - nothing of it is dropped.)
    write = call("write_file", {"path": "x.py", "content": "x = 1\n"}, "w")
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Reviewer", "task": "x"}, "s")), text("ok")],
            "Reviewer": [step(write), text("wrote it")],
        }
    )
    tools = next(r for r in client.get("/api/roles").json() if r["name"] == "Reviewer")["tools"]
    added = client.patch(
        f"/api/roles/{role_id(client, 'Reviewer')}", json={"tools": [*tools, "write_file", tool]}
    )
    assert added.status_code == 200, added.text
    cid, run_id = begin(client, repo)  # (at Ask its spawn is a card)
    snap = wait_run(client, cid, run_id, 30)
    (agent,) = [a for a in snap["agents"] if a["role_name"] == "Reviewer"]
    assert {"write_file", tool} <= set(agent["tools"]), agent["tools"]
    assert agent["id"] not in client.app.state.runner._review_commands
    assert results(snap, agent["id"])["w"][1] == "succeeded", results(snap, agent["id"])
    branch = f"koloni/reviewer-{agent['id'][:6]}"
    assert branch in git(repo, "branch", "--list", branch)
    assert not (repo / "x.py").exists()  # (on its branch, not in the project)


def test_a_role_of_the_users_own_named_reviewer_is_no_built_in_reviewer(
    make_client, wait_run, repo
):
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Reviewer", "task": "x"}, "s")), text("ok")],
            "Reviewer": [text("read it")],
        }
    )
    with client.app.state.session_factory() as session:
        builtin = session.query(Role).filter(Role.name == "Reviewer").one()
        builtin.builtin = False  # (as a role the user made and named so)
        session.commit()
    cid, run_id = begin(client, repo, mode="full_auto")
    snap = wait_run(client, cid, run_id, 30)
    (agent,) = [a for a in snap["agents"] if a["role_name"] == "Reviewer"]
    with client.app.state.session_factory() as session:
        tools = session.query(Role).filter(Role.name == "Reviewer").one().tools
    assert set(agent["tools"]) == set(tools), (agent["tools"], tools)  # (its tiles alone)
    assert agent["id"] not in client.app.state.runner._review_commands


def test_the_orchestrator_is_told_its_reviewer_is_asked_as_any_agent_and_is_named_the_branch():
    from app.agent.words import REVIEW_YOURS

    assert "asked about as any agent's" in REVIEW_YOURS and "name the branch" in REVIEW_YOURS
    assert "only read" not in REVIEW_YOURS and "approved tests" not in REVIEW_YOURS
    # (its commands run on the project as it is checked out: no word on work not taken in)
    assert "not on the agent's branch" in REVIEW_YOURS and "git diff" in REVIEW_YOURS


# --- its tile, its place --------------------------------------------------------------------


@pytest.mark.usefixtures("_this_python_first")
@pytest.mark.parametrize("role", review_mixin.REVIEWERS)
def test_an_opened_reviewer_has_run_command_by_its_tile_and_reads_the_branch_in_the_project(
    make_client, wait_run, repo, role
):
    # (its tile, ticked as it comes; no tool that writes a file; git's reads of the Coder's branch
    # and the tests run in the project as it is checked out, on no branch of its own)
    lines = [f"git diff main...{BRANCH}", f"git log -p {BRANCH}", TESTS]
    runs = [call("run_command", {"command": line}, f"r{i}") for i, line in enumerate(lines)]
    write = call("write_file", {"path": "x.py", "content": "x = 1\n"}, "w")
    task = f"Review the Coder's work on branch {BRANCH}."
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": role, "task": task}, "s")), text("done")],
            role: [step(*runs, write), text("Verdict: MERGE\n\nFindings: none")],
        }
    )
    tools = next(r for r in client.get("/api/roles").json() if r["name"] == role)["tools"]
    assert "run_command" in tools, tools
    cid, run_id = begin(client, repo, mode="full_auto")
    snap = wait_run(client, cid, run_id, 30)
    (agent,) = [a for a in snap["agents"] if a["role_name"] == role]
    assert "run_command" in agent["tools"], agent["tools"]
    assert not {"write_file", "edit_file", "diagram_image"} & set(agent["tools"]), agent["tools"]
    assert agent["id"] in client.app.state.runner._review_commands
    said = results(snap, agent["id"])
    diff, log, tests = (said[f"r{i}"] for i in range(3))
    assert diff[1] == "succeeded" and "+TWO-agent" in diff[2], diff
    assert log[1] == "succeeded" and "the coder's change" in log[2], log
    assert tests[1] == "succeeded" and "checked two" in tests[2], tests  # (the project's line)
    assert said["w"][1] == "failed" and "not available" in said["w"][2], said["w"]
    assert not (repo / "x.py").exists()
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/koloni") == BRANCH


def test_a_reviewer_whose_run_command_tile_is_unticked_runs_no_command(make_client, wait_run, repo):
    # (no hidden grant: the tile decides)
    run = call("run_command", {"command": "git status"}, "r")
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Reviewer", "task": "x"}, "s")), text("ok")],
            "Reviewer": [step(run), text("Findings: none")],
        }
    )
    tools = next(r for r in client.get("/api/roles").json() if r["name"] == "Reviewer")["tools"]
    off = [tool for tool in tools if tool != "run_command"]
    assert client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"tools": off}).is_success
    cid, run_id = begin(client, repo, mode="full_auto")
    snap = wait_run(client, cid, run_id, 30)
    (agent,) = [a for a in snap["agents"] if a["role_name"] == "Reviewer"]
    assert "run_command" not in agent["tools"], agent["tools"]
    assert results(snap, agent["id"])["r"][1] == "failed", results(snap, agent["id"])
    assert not [c for c in snap["commands"] if c["agent_id"] == agent["id"]]


# (i) of k-dokum-21: each line as a Reviewer and as the agent beside it in the same place.
LINES = [
    "git stash",
    "git commit -am x",
    "git checkout main",
    "git reset --hard",
    "pip install x",
    "npm install x",
    "echo x > notes.txt",
    "sed -i s/a/b/ lines.txt",
    "ruff format .",
    "rm -rf build",
    "curl https://example.com",
]


def _go(client, repo):
    """A chat at Full auto on `repo` whose sub-agents open with no card; its message sent."""
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "full_auto", "spawn_approval": "never", "lead_hands_code": False}
    assert client.patch(f"/api/conversations/{cid}", json=settings, headers=OWN).is_success
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    return cid, sent.json()["run"]["id"]


def _through(client, cid, run_id):
    """The run to its end, each command's card said no to as it comes (a card is no failure)."""
    snap, deadline = {}, time.monotonic() + scaled(60)
    while time.monotonic() < deadline:
        snap = client.get(f"/api/conversations/{cid}").json()
        for one in snap["commands"]:
            if one["status"] == "proposed":
                client.post(f"/api/commands/{one['id']}/reject")
        if next(r for r in snap["runs"] if r["id"] == run_id)["status"] in TERMINAL:
            return snap
        time.sleep(0.02)
    raise AssertionError(f"run never ended: {snap.get('runs')}")


def _ways(snap, agent_id, prefix):
    """Each line's way for one agent, by its call's index: how its command ended (exited: it ran;
    rejected: a card; refused: the judge) and why it was asked."""
    calls = {c["id"]: c["provider_call_id"] for c in snap["tool_calls"]}
    return {
        int(calls[c["tool_call_id"]].removeprefix(prefix)): (c["status"], c["danger"])
        for c in snap["commands"]
        if c["agent_id"] == agent_id
    }


@pytest.mark.parametrize("place", ["project", "worktree"])
def test_each_line_goes_the_same_way_for_a_reviewer_as_for_the_agent_beside_it(
    make_client, repo, monkeypatch, place
):
    # In the project the Reviewer the Orchestrator opens is beside the Orchestrator's own command
    # (no Coder works there: each gets a branch); in a working copy, the Reviewer its Coder opens
    # is beside that Coder. The project holds the folders a copy links, so an install there asks.
    for name in (".venv", "node_modules"):
        (repo / name).mkdir()
    judged: list[tuple[str, str, bool]] = []

    async def judge(_self, ctx, command, _cwd, _root, found, **more):
        judged.append((ctx.role, command, bool(more.get("exempt"))))
        return found  # (it stands aside: only the asks before it show)

    monkeypatch.setattr(RiskJudgeMixin, "_risk_judged", judge)
    mine = [call("run_command", {"command": line}, f"m{i}") for i, line in enumerate(LINES)]
    looks = [call("run_command", {"command": line}, f"r{i}") for i, line in enumerate(LINES)]
    opens = step(call("spawn_agent", {"role": "Reviewer", "task": "look"}, "s"))
    beside = "Lead" if place == "project" else "Coder"
    steps = {beside: [step(*mine), opens, text("done")], "Reviewer": [step(*looks), text("ok")]}
    if place == "worktree":
        steps["Lead"] = [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "c")), text("ok")]
    client, _model = make_client(steps, executor=ScriptedExecutor([Script(["ok\n"])] * 60))
    cid, run_id = _go(client, repo)
    snap = _through(client, cid, run_id)
    agents = {a["role_name"]: a for a in snap["agents"]}
    reviewer, other = agents["Reviewer"], agents[beside]
    assert reviewer["id"] in client.app.state.runner._review_commands
    ways = _ways(snap, reviewer["id"], "r")
    assert ways == _ways(snap, other["id"], "m"), (ways, _ways(snap, other["id"], "m"))
    assert len(ways) == len(LINES), ways
    assert sorted((c, e) for r, c, e in judged if r == "Reviewer") == sorted(
        (c, e) for r, c, e in judged if r == beside
    ), judged
    if place == "worktree":  # (the copy's own asks reach it: git's shared state, the links)
        assert ways[0][0] == ways[4][0] == "rejected", ways
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"


# A path at another host, past the project, and words no disk holds: the list of reads refused them
# before any look; now they go as any agent's - never a look at the host, never a crash, each to the
# judge (none is a plain read: `commands.only_reads`).
FAR = [
    "cat //evil-host/share/f.txt",
    "rg x \\\\evil-host\\share\\f.txt",
    "git diff file://evil-host/share/x",
    "rg x ../evil-host",
    "cat " + "a" * 3000,
    "cat a\x00b",
]


def test_a_reviewers_far_or_odd_read_looks_nothing_up_and_goes_to_the_judge(
    make_client, repo, monkeypatch
):
    import os
    import pathlib

    looked: list[str] = []
    for name in ("resolve", "is_file", "is_dir", "exists"):
        real = getattr(pathlib.Path, name)

        def look(self, *args, _real=real, **more):
            if "evil-host" in str(self):
                looked.append(str(self))
            return _real(self, *args, **more)

        monkeypatch.setattr(pathlib.Path, name, look)
    lexists = os.path.lexists
    monkeypatch.setattr(
        os.path,
        "lexists",
        lambda path: (
            looked.append(str(path)) or lexists(path) if "evil-host" in str(path) else lexists(path)
        ),
    )
    judged: list[tuple[str, bool]] = []

    async def judge(_self, ctx, command, _cwd, _root, found, **more):
        judged.append((command, bool(more.get("exempt"))))
        return found

    monkeypatch.setattr(RiskJudgeMixin, "_risk_judged", judge)
    runs = [call("run_command", {"command": line}, f"r{i}") for i, line in enumerate(FAR)]
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Reviewer", "task": "x"}, "s")), text("ok")],
            "Reviewer": [step(*runs), text("Findings: none")],
        },
        executor=ScriptedExecutor([Script(["ok\n"])] * 10),
    )
    cid, run_id = _go(client, repo)
    snap = _through(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert looked == [], looked
    assert sorted(judged) == sorted((line, False) for line in FAR), judged


@pytest.mark.judge
def test_full_auto_s_judge_holds_a_reviewers_line_as_the_orchestrators(judging, repo):
    # (the real judge's path, not stood aside: its "risky" is a card for both, said as the judge's)
    from tests.test_judge_scenarios import begin as judged_begin

    risky = text(json.dumps({"verdict": "risky", "why": "It installs a package."}), i=30, o=10)
    line = "pip install x"
    client, _model, _judge, _executor = judging(
        {
            "Lead": [
                step(call("run_command", {"command": line}, "m0")),
                step(call("spawn_agent", {"role": "Reviewer", "task": "x"}, "s")),
                text("ok"),
            ],
            "Reviewer": [step(call("run_command", {"command": line}, "r0")), text("ok")],
        },
        [risky, risky],
        [Script(["ok\n"])] * 4,
    )
    _pid, cid, run_id = judged_begin(client, repo, "go", risky="ask")
    snap = _through(client, cid, run_id)
    agents = {a["role_name"]: a["id"] for a in snap["agents"]}
    ways = (_ways(snap, agents["Reviewer"], "r"), _ways(snap, agents["Lead"], "m"))
    assert ways[0] == ways[1] and ways[0][0][0] == "rejected", ways


def test_a_reviewers_output_in_the_project_is_on_record_as_the_orchestrators_is(make_client, repo):
    # (what a command writes in the project is no take-in: a made file shows beside the chat)
    run = call("run_command", {"command": "python report.py"}, "r")
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Reviewer", "task": "x"}, "s")), text("ok")],
            "Reviewer": [step(run), text("Findings: none")],
        },
        executor=ScriptedExecutor([Script(["ok\n"], writes={"report.html": "<p>r</p>\n"})]),
    )
    cid, run_id = _go(client, repo)
    snap = _through(client, cid, run_id)
    (agent,) = [a for a in snap["agents"] if a["role_name"] == "Reviewer"]
    views = client.get(f"/api/conversations/{cid}/views").json()
    assert [(v["path"], v["agent_id"]) for v in views] == [("report.html", agent["id"])], views
    assert (repo / "report.html").exists()  # (in the project, as any agent's command's)


def test_a_reviewer_that_runs_commands_owns_no_copy_and_works_where_its_opener_does(make_client):
    # (`_copy_owner`: one the Orchestrator opens works in the project - so, as any agent there, it
    # is waited for (`_outlives`); one an agent opens works in that agent's copy; one whose tile is
    # unticked makes no copy at all)
    from app.agent.ctx import Ctx

    client, _model = make_client([])
    runner = client.app.state.runner
    lead = Ctx("r", "c", "x", "lead", "Lead", ("run_command",), 0)
    coder = Ctx("r", "c", "x", "coder", "Coder", ("write_file", "run_command"), 1, parent_id="lead")
    looks = Ctx(
        "r", "c", "x", "look", "Reviewer", ("read_file", "run_command"), 1, parent_id="lead"
    )
    below = Ctx("r", "c", "x", "below", "Reviewer", ("run_command",), 2, parent_id="coder")
    reads = Ctx("r", "c", "x", "reads", "Reviewer", ("read_file",), 1, parent_id="lead")
    for ctx in (lead, coder, looks, below, reads):
        runner._ctxs[ctx.agent_id] = ctx
    runner._review_commands |= {"look", "below", "reads"}
    try:
        assert runner._copy_owner(looks) is None
        assert runner._copy_owner(below) == "coder"
        assert runner._copy_owner(reads) == "reads"  # (as any agent that only reads: none made)
        runner._on_branch["look"] = "koloni/coder-abc123"  # (as before 0.2.1's: still none)
        assert runner._copy_owner(looks) is None
    finally:
        for one in ("lead", "coder", "look", "below", "reads"):
            runner._ctxs.pop(one, None)
            runner._on_branch.pop(one, None)
        runner._review_commands -= {"look", "below", "reads"}


@pytest.mark.usefixtures("_this_python_first")
def test_a_reviewer_opened_on_a_named_branch_still_works_in_the_project(make_client, repo):
    # (live in 0.2.1's review: `on_branch` made it a new branch from main, and its command's write
    # waited on a card as work - a Reviewer looks where the work is, named branch or not)
    tests = call("run_command", {"command": TESTS}, "r")
    made = call("run_command", {"command": "python -c \"open('made.txt','w').write('x')\""}, "w")
    spawn = {"role": "Reviewer", "task": "x", "on_branch": BRANCH}
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", spawn, "s")), text("ok")],
            "Reviewer": [step(tests), step(made), text("Findings: none")],
        }
    )
    cid, run_id = _go(client, repo)
    snap = _through(client, cid, run_id)
    (agent,) = [a for a in snap["agents"] if a["role_name"] == "Reviewer"]
    said = results(snap, agent["id"])
    assert said["r"][1] == "succeeded" and "checked two" in said["r"][2], said
    assert "worktree" not in said["r"][2], said["r"]
    assert (repo / "made.txt").exists()  # (in the project, as the Orchestrator's would be)
    assert git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/koloni") == BRANCH
    assert not snap.get("merges"), snap.get("merges")


def test_what_a_reviewers_command_writes_in_its_coders_worktree_stays_on_its_card(
    make_client, repo
):
    # (its opener's copy: the work it looks at. Nothing puts its command's writes back - as in a
    # Claude Code session, a review is told not to change files: what it writes there is the
    # Coder's branch's, on the Coder's card, and it is told so as any agent there)
    coder = call("run_command", {"command": "python make.py"}, "m")
    look = call("run_command", {"command": "python make.py"}, "r")
    opens = step(call("spawn_agent", {"role": "Reviewer", "task": "look"}, "s"))
    client, model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "c")), text("ok")],
            "Coder": [step(coder), opens, text("done")],
            "Reviewer": [step(look), text("Findings: none")],
        },
        executor=ScriptedExecutor(
            [
                Script(["ok\n"], writes={"made.txt": "the coder's\n"}),
                Script(["ok\n"], writes={"report.xml": "<r/>\n", "made.txt": "the look's\n"}),
            ]
        ),
    )
    cid, run_id = _go(client, repo)
    snap = _through(client, cid, run_id)
    agents = {a["role_name"]: a for a in snap["agents"]}
    branch = agents["Coder"]["copy"]["on_branch"]
    places = git(repo, "worktree", "list", "--porcelain").split("\n\n")
    (tree,) = [one.split("\n")[0].removeprefix("worktree ") for one in places if branch in one]
    assert (Path(tree) / "made.txt").read_text(encoding="utf-8") == "the look's\n"
    assert (Path(tree) / "report.xml").exists()
    (card,) = [m for m in snap["merges"] if m["agent_id"] == agents["Coder"]["id"]]
    assert {f["path"] for f in card["files"]} == {"made.txt", "report.xml"}, card["files"]
    told = json.dumps(model.calls_of["Reviewer"][-1], ensure_ascii=False)
    assert f"the changes are committed on {branch} and wait on a card" in told, told[-3000:]


def secret_in(folder, kind):
    """A `.env` in `folder`: one git ignores, one it does not track nor ignore, or one it tracks."""
    if kind == "ignored":
        (folder / ".gitignore").write_text(".env\n", encoding="utf-8")
        git(folder, "add", ".gitignore")
        git(folder, "commit", "-q", "-m", "ignore .env")
    (folder / ".env").write_text("KEY=1\n", encoding="utf-8")
    if kind == "tracked":
        git(folder, "add", ".env")
        git(folder, "commit", "-q", "-m", "a secret committed")


GIT_READS = [f"git diff main...{BRANCH}", f"git log -p {BRANCH}", "git status"]
TRACKS = "this repository tracks a file named as a secret (.env)"
PLAIN_SECRET_READS = ["cat .env", "type .env", "grep -r KEY ."]  # (the secret shield on reads)


@pytest.mark.parametrize("kind", ["ignored", "untracked", "tracked"])
def test_git_reads_run_unasked_unless_git_tracks_a_secret_and_plain_reads_of_one_never(repo, kind):
    from app.shell.commands import reads_here

    secret_in(repo, kind)
    assert [reads_here(line, repo, True) for line in GIT_READS] == [kind != "tracked"] * 3
    assert not any(reads_here(line, repo, True) for line in PLAIN_SECRET_READS)


def test_where_git_cannot_say_what_it_tracks_its_reads_are_refused(repo, monkeypatch):
    from app import git as core
    from app.shell.commands import reads_here

    secret_in(repo, "ignored")

    def silent(*_args, **_more):
        raise core.Refused("git did not answer in time")

    monkeypatch.setattr("app.shell.git_looks.repository", silent)
    assert not any(reads_here(line, repo, True) for line in GIT_READS)


# --- the last round: history, --no-index, the reviewer's own words, a folder with no .git -----


def untracked_since(folder):
    """A `.env` committed once, then taken out of git (`git rm --cached`) and ignored: still on
    disk, and still in history - `git log -p` prints its lines."""
    secret_in(folder, "tracked")
    (folder / ".gitignore").write_text(".env\n", encoding="utf-8")
    git(folder, "rm", "-q", "--cached", ".env")
    git(folder, "add", ".gitignore")
    git(folder, "commit", "-q", "-m", "untrack .env")


def test_a_secret_once_committed_then_untracked_still_stops_git_reads_said_so(repo):
    from app.shell.commands import reads_here
    from app.shell.git_looks import git_secret

    untracked_since(repo)
    assert not any(reads_here(line, repo, True) for line in [*GIT_READS, "git log -p -3"])
    said = git_secret(repo)
    assert said == "this repository's history holds a file named as a secret (.env)", said


def test_a_folder_with_no_git_of_its_own_says_its_secret_is_in_the_folder(tmp_path):
    from app.shell.git_looks import git_secret

    (tmp_path / ".env").write_text("KEY=1\n", encoding="utf-8")
    assert git_secret(tmp_path) == "this folder holds a file named as a secret (.env)"


def test_git_diff_no_index_is_no_read_of_git(repo):
    from app.shell.commands import only_reads

    assert not only_reads("git diff --no-index a.txt b.txt")
    assert only_reads("git diff a.txt")


# What a reviewer here runs freely (the owner's rule): each only reads.
ADMITTED = [
    "git show HEAD~1",
    "git diff HEAD~1",
    "git show HEAD^",
    "git log -3 --format=%H",
    'git log -2 --pretty="format:%h %s"',
    "git branch",
    "git branch --list",
    "git branch -a",
    "git for-each-ref",
    "git rev-parse HEAD",
    f"git merge-base main {BRANCH}",
    "git blame lines.txt",
    "git ls-files",
    "git remote",
    "wc -l lines.txt",
]
# ...and their siblings that write, or a shell's trick: still no read.
STILL_REFUSED = [
    "git branch new-one",
    "git branch -d x",
    "git branch -D x",
    "git branch -m x y",
    "git branch --set-upstream-to=origin/main",
    "git branch -u origin/main",
    "git remote add o https://x",
    "git remote set-url origin https://x",
    "git remote show origin",
    "git remote -v",  # (a remote's URL may hold a token: .git/config's)
    "git remote get-url origin",
    "git log --format=%PATH%",
    "git log --format=%H%n%s",
    "git show HEAD^&calc",
    "git show ~/x",
    "git log --format=~/x",
    "git show HEAD~1 > out.txt",
    "git diff --no-index a b",
    "wc -l lines.txt > n.txt",
]


@pytest.mark.parametrize("line", ADMITTED)
def test_a_plain_read_a_reviewer_needs_only_reads(line):
    from app.shell.commands import only_reads

    assert only_reads(line), line


@pytest.mark.parametrize("line", STILL_REFUSED)
def test_its_writing_siblings_and_shell_tricks_are_still_no_read(line):
    from app.shell.commands import only_reads

    assert not only_reads(line), line


def test_the_admitted_reads_run_for_a_reviewer_and_it_is_told_where_its_tests_run(
    make_client, wait_run, repo
):
    git(repo, "commit", "-q", "--allow-empty", "-m", "a second commit")
    runs = [call("run_command", {"command": line}, f"a{i}") for i, line in enumerate(ADMITTED)]
    task = f"Review the Coder's work on branch {BRANCH}."
    client, model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Reviewer", "task": task}, "s")),
                text("done"),
            ],
            "Reviewer": [step(*runs), text("Verdict: MERGE\n\nFindings: none")],
        }
    )
    cid, run_id = begin(client, repo, mode="full_auto", check_command=TESTS)
    snap = wait_run(client, cid, run_id, 60)
    (agent,) = [a for a in snap["agents"] if a["role_name"] == "Reviewer"]
    said = results(snap, agent["id"])
    assert [said[f"a{i}"][1] for i in range(len(ADMITTED))] == ["succeeded"] * len(ADMITTED), said
    assert not [c for c in snap["commands"] if c["status"] in ("proposed", "rejected")]
    sent = json.dumps(model.calls_of["Reviewer"][0], ensure_ascii=False)
    assert "not on the agent's branch" in sent, sent[:2000]


def ignored_env(folder):
    (folder / ".gitignore").write_text(".env\n", encoding="utf-8")
    git(folder, "add", ".gitignore")
    git(folder, "commit", "-q", "-m", "ignore .env")


def test_a_secret_a_merged_side_branch_added_then_removed_stops_git_reads(repo):
    from app.shell.commands import reads_here

    ignored_env(repo)
    git(repo, "checkout", "-q", "-b", "side")
    (repo / ".env").write_text("KEY=made-up\n", encoding="utf-8")
    git(repo, "add", "-f", ".env")
    git(repo, "commit", "-q", "-m", "a secret")
    git(repo, "rm", "-q", "--cached", ".env")
    git(repo, "commit", "-q", "-m", "gone again")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "side in", "side")
    git(repo, "branch", "-q", "-D", "side")
    assert (repo / ".env").exists()  # (ignored, on disk)
    assert not any(reads_here(line, repo, True) for line in ["git log -p", "git log -p --all"])


def test_a_secret_in_a_stash_stops_git_reads(repo):
    from app.shell.commands import reads_here

    ignored_env(repo)
    (repo / ".env").write_text("KEY=made-up\n", encoding="utf-8")
    git(repo, "stash", "push", "-q", "--all")
    (repo / ".env").write_text("KEY=another\n", encoding="utf-8")
    assert not any(reads_here(line, repo, True) for line in ["git log -p", "git log -p --all"])


def test_a_clean_ignored_secret_still_lets_git_read(repo):
    from app.shell.commands import reads_here

    ignored_env(repo)
    (repo / ".env").write_text("KEY=made-up\n", encoding="utf-8")
    assert all(reads_here(line, repo, True) for line in ["git log -p", "git log -p --all"])


def test_a_secret_only_the_reflog_keeps_is_said_so(repo):
    # G19 (c): no ref holds it - a commit reset away - so "history holds" sent the user looking in
    # vain; `git reflog` shows it.
    from app.shell.git_looks import tracked_secret

    ignored_env(repo)
    (repo / ".env").write_text("KEY=made-up\n", encoding="utf-8")
    git(repo, "add", "-f", ".env")
    git(repo, "commit", "-q", "-m", "a secret")
    git(repo, "reset", "-q", "--hard", "HEAD~1")
    (repo / ".env").write_text("KEY=another\n", encoding="utf-8")  # (ignored, on disk again)
    said = tracked_secret(repo)
    assert said == "a commit git still keeps in its reflog holds a file named as a secret (.env)"
    git(repo, "add", "-f", ".env")  # (now a ref's commit holds one too)
    git(repo, "commit", "-q", "-m", "a secret again")
    git(repo, "rm", "-q", "--cached", ".env")
    git(repo, "commit", "-q", "-m", "gone again")
    assert tracked_secret(repo) == "this repository's history holds a file named as a secret (.env)"


def test_the_refusal_names_what_the_commit_holds_not_the_folder(repo):
    # G36: the reflog's commit held `.env` alone; the refusal named the folder's other secret-named
    # files too - KOLONİ's own browser profile's `Login Data` among them, in no commit.
    from app.shell.git_looks import tracked_secret

    ignored_env(repo)
    (repo / ".env").write_text("KEY=made-up\n", encoding="utf-8")
    git(repo, "add", "-f", ".env")
    git(repo, "commit", "-q", "-m", "a secret")
    git(repo, "reset", "-q", "--hard", "HEAD~1")
    (repo / ".env").write_text("KEY=another\n", encoding="utf-8")
    (repo / "id_rsa").write_text("made-up\n", encoding="utf-8")  # (never committed)
    profile = repo / ".koloni" / "tmp" / "browser" / "profile-ab12" / "Default"
    profile.mkdir(parents=True)
    (profile / "Login Data").write_text("made-up\n", encoding="utf-8")
    assert tracked_secret(repo) == (
        "a commit git still keeps in its reflog holds a file named as a secret (.env)"
    )
