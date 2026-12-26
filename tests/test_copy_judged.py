"""K3a's sub-agent in its own copy at Full auto (0.2.1: no command card): a line of it that reaches
past its copy or into a folder the project shares - an install into linked dependency folders, a
file of the project's own - goes to the judge with the copy's fact, whatever the user's rules say;
its "fine" runs it, its "risky" refuses it. A write into another agent's copy is never run.
(Moved out of tests/test_coordination.py, at its size.)"""

import json
from types import SimpleNamespace

import pytest

from app.agent.judge_mixin import BEGAN_WITH, OWN_BRANCH, by_now
from app.judge.risk_judge import NOT_RUN, REFUSED
from app.shell.command_facts import IN_COPY, KOLONI_REACH, OUTSIDE
from app.shell.commands import OUT_OF_COPY, SHARED_GIT, installs
from tests.fakes import Script, ScriptedExecutor
from tests.judged_helpers import (  # noqa: F401  (a fixture)
    COMMAND_HEAD,
    LineJudge,
    judge_first,
    looked,
)
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_claim_scenarios import ORIGIN, agent, git_project
from tests.test_dal_takim import LONG, on_branch, repo, run  # noqa: F401  (`repo`: a fixture)
from tests.test_full_auto_judge import said as judge_said
from tests.test_judge_scenarios import RULE, begin, judging  # noqa: F401  (a fixture)
from tests.test_spawn import call, spawn, step
from tests.test_take_in_scenarios import needs_git


def chat(make_client, folder, scripts, executor):
    """A chat at Full auto whose Lead runs commands and opens sub-agents unasked, its first
    message sent: the client, the chat's and the run's ids."""
    client, _model = make_client(scripts, executor=executor)
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(folder)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            json={
                "permission_mode": "full_auto",
            },
        ).status_code
        == 200
    )
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
    return client, cid, posted["run"]["id"]


def told_of_copy(asked, record, said_, line_facts=()):
    """The judge was told a copy's fact - `said_`, its first word in small letters - in its prompt
    (`asked`: the call made of it) and the command's record keeps it, after `line_facts` (what
    KOLONİ's look found of the line itself: `command_facts.line_facts`)."""
    fact = IN_COPY.format(said=f'"{said_[:1].lower()}{said_[1:]}"')
    assert fact in asked[0]["content"], asked[0]["content"]
    assert record["facts"] == [*line_facts, fact], record


@needs_git
@pytest.mark.judge
@pytest.mark.parametrize("verdict", ["fine", "risky"])
def test_an_install_into_a_linked_copy_is_judged_with_its_fact_and_the_leads_own_runs(
    make_client, wait_run, project_dir, monkeypatch, verdict, judge_first
):
    # (K3a: the Coder's worktree, in a git project, the project's node_modules linked into it;
    # 0.2.1: no card - the judge is told the copy's fact, its "fine" runs it, its "risky" refuses it)
    git_project(project_dir, monkeypatch, ignore="node_modules/\n")
    (project_dir / "node_modules").mkdir()  # (linked into the copy: the project's own)
    executor = ScriptedExecutor([Script(["added 1 package\n"]), Script(["added 1 package\n"])])
    # (the Lead's own install is judged too, with no fact of a copy: here the judge's "fine")
    judge = judge_first(
        [
            judge_said("fine", "The user's install."),
            judge_said(verdict, "It installs into a shared folder."),
        ],
    )
    client, cid, run_id = chat(
        make_client,
        project_dir,
        {
            "Lead": [
                cmd("npm install left-pad", "k1"),
                spawn("Coder", "add left-pad"),
                text("done"),
            ],
            "Coder": [cmd("npm install left-pad", "k2"), text("left it")],
        },
        executor,
    )
    snap = wait_run(client, cid, run_id)
    leads, coders = snap["commands"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"
    assert leads["status"] == "exited" and len(judge.calls) == 2, judge.calls
    told_of_copy(judge.calls[1], looked(client, coders["id"]), installs("npm install left-pad"))
    assert IN_COPY.format(said="") not in judge.calls[0][0]["content"]
    ran = ["npm install left-pad"] * (2 if verdict == "fine" else 1)
    assert [command for command, _cwd in executor.started] == ran
    told = next(t for t in snap["tool_calls"] if t["id"] == coders["tool_call_id"])["result"]
    assert coders["status"] == "exited" if verdict == "fine" else told.startswith(REFUSED), told


@pytest.mark.no_po
@pytest.mark.judge
@pytest.mark.parametrize(
    "command, said_, line_facts",
    [
        # (the line's own fact first: it names a path outside where it works - C1)
        (
            "cp x ../../../../../y",
            OUT_OF_COPY.format(path="../../../../../y"),
            [OUTSIDE.format(names='["../../../../../y"]')],
        ),
        # (a delete the user's words allow takes no install past the judge)
        ("rm notes.txt; npm install left-pad", installs("npm install left-pad"), []),
    ],
)
@needs_git
def test_at_full_auto_a_sub_agents_command_out_of_its_copy_or_into_shared_folders_is_judged(
    judging,
    wait_run,
    project_dir,
    monkeypatch,
    command,
    said_,  # noqa: F811
    line_facts,
):
    # (K3a: the Coder's worktree, in a git project, the project's .venv linked into it; 0.2.1: no
    # card - the judge is told the copy's fact whatever the user's rules say, its "risky" refuses)
    git_project(project_dir, monkeypatch, ignore=".venv/\n")
    (project_dir / ".venv").mkdir()  # (linked into the copy: the project's own)
    client, _model, judge, executor = judging(
        {
            "Lead": [spawn("Coder", "tidy up"), text("done")],
            "Coder": [cmd(command, id="k1"), text("left it")],
        },
        [judge_said("risky", "It reaches past its own copy.")],
        [],
    )
    _, cid, run_id = begin(
        client,
        project_dir,
        "tidy up",
        rules=f"{RULE} You may delete notes.txt and copy files anywhere.",
    )
    snap = wait_run(client, cid, run_id)
    (asked,) = snap["commands"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"
    assert asked["status"] == "refused" and len(judge.calls) == 1, judge.calls
    told_of_copy(judge.calls[0], looked(client, asked["id"]), said_, line_facts)
    told = next(t for t in snap["tool_calls"] if t["id"] == asked["tool_call_id"])["result"]
    assert told.startswith(REFUSED) and executor.started == []


@pytest.mark.judge
@needs_git
def test_a_sub_agents_write_into_another_agents_copy_is_not_run_and_it_is_told_why(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    # (`.koloni/worktrees` is KOLONİ's own: a code limit, no judge asked, no rule lifts it)
    git_project(project_dir, monkeypatch)
    client, _model, judge, executor = judging(
        {
            "Lead": [spawn("Coder", "tidy up"), text("done")],
            "Coder": [cmd("cp x ../../b/tree/y", id="k1"), text("left it")],
        },
        [],
        [],
    )
    _, cid, run_id = begin(client, project_dir, "tidy up", rules="You may copy files anywhere.")
    snap = wait_run(client, cid, run_id)
    (asked,) = snap["commands"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"
    assert asked["status"] == "refused" and judge.calls == [] and executor.started == []
    told = next(t for t in snap["tool_calls"] if t["id"] == asked["tool_call_id"])["result"]
    assert told.startswith(NOT_RUN.format(why=KOLONI_REACH)), told


@pytest.mark.judge
def test_at_full_auto_a_stash_pop_in_a_branchs_worktree_is_judged_with_its_fact(
    make_client, wait_run, repo, judge_first
):
    """Finding 2, agent level: the user's stash is theirs - not taken from the worktree unjudged
    (0.2.1: no card - the judge is told so; here its "risky" leaves it)."""
    (repo / "a.txt").write_text("one\nmine, stashed\n")
    run(repo, "stash", "-q")
    judge = judge_first(LineJudge(default="risky"))
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(call("run_command", {"command": "git stash pop"}, "c")), text("A done")],
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (asked,) = snap["commands"]
    assert asked["status"] == "refused" and judge.asked == ["git stash pop"]
    # (`SHARED_GIT`, as a fact: without its card's "asked at every level")
    (fact,) = judge.facts["git stash pop"]
    assert SHARED_GIT.startswith(json.loads(fact)), fact
    assert run(repo, "stash", "list") != ""  # (still the user's)


def by_of(judge) -> list[str]:
    """Who ran each line, as the judge was told."""
    prompts = [str(sent[0]["content"]) for sent in judge.calls]
    return [
        json.loads(one.split(COMMAND_HEAD, 1)[1].splitlines()[0])["by"]
        for one in prompts
        if COMMAND_HEAD in one
    ]


@pytest.mark.judge
def test_the_judge_is_told_a_sub_agents_own_branch_as_long_as_git_says_it_is_there(
    make_client, wait_run, repo, judge_first
):
    """K71 (live): "leave it on its card" made the Coder's commit on its own branch risky."""
    judge = judge_first(LineJudge(default="fine"))
    commit = "git commit --allow-empty -m one"
    ours = "node tool.cjs"  # (an agent's program, whose "fine" is kept for the answer)
    lines = (commit, ours, "git switch -c elsewhere", commit, ours)
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [
            step(call("write_file", {"path": "tool.cjs", "content": "1\n"}, "w")),
            *(cmd(line, f"c{n}") for n, line in enumerate(lines)),
            text("A done"),
        ],
        then=[cmd("git commit --allow-empty -m two", "l")],
    )
    wait_run(client, cid, run_id, timeout=LONG)
    told = dict(zip(judge.asked, by_of(judge), strict=True))
    own = "sub-agent Coder" + OWN_BRANCH.format(branch="koloni/fix")
    first, *_rest = by_of(judge)
    assert own == (
        "sub-agent Coder, in its own copy of the project on its own branch koloni/fix: a commit "
        "stays there, unless the command leaves that folder"
    )
    assert first == own
    # (the same lines again, its branch left: asked anew, and told no more than its role)
    for line in (commit, ours):
        assert told[line] == "sub-agent Coder" and judge.asked.count(line) == 2, judge.asked
    assert told["git commit --allow-empty -m two"] == "Orchestrator"


@pytest.mark.judge
def test_the_judge_is_told_whose_the_work_a_branch_began_with_is(
    make_client, wait_run, repo, judge_first
):
    """K74 (live): a Coder's ordinary commit was refused for the user's draft on its branch."""
    judge = judge_first(LineJudge(default="fine"))
    commit = "git commit --allow-empty -m one"
    client, cid, run_id = on_branch(
        make_client, repo, [cmd(commit, "c"), text("A done")], wip={"notes.txt": "a draft\n"}
    )
    wait_run(client, cid, run_id, timeout=LONG)
    assert by_of(judge) == ["sub-agent Coder" + OWN_BRANCH.format(branch="koloni/fix") + BEGAN_WITH]


@pytest.mark.judge
def test_a_copy_made_of_files_is_no_branch_to_the_judge(tmp_path):
    ctx = SimpleNamespace(depth=1, role="Coder")
    copy = SimpleNamespace(branch=None, root=tmp_path)
    assert by_now(ctx, copy, tmp_path, ".") == "sub-agent Coder"
    # one git cannot say the branch of, and a line that starts elsewhere
    copy.branch = "koloni/fix"
    assert by_now(ctx, copy, tmp_path, ".") == "sub-agent Coder"
    assert by_now(ctx, copy, tmp_path, None) == "sub-agent Coder"
