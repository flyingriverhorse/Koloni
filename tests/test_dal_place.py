"""Where an agent the Orchestrator opens works is decided once, before its opener hears it began
(0.2.0, the second review of `k-dal-her`): its own branch - a new one where its old one cannot be
opened again - or, where git holds none, the project itself; it and its opener are told, never
silently. A branch KOLONİ made a moment ago for a worktree git then could not make is removed."""

import subprocess

import pytest

from app import git as core
from app.agent.take_in_mixin import NO_PLACE_TOLD
from app.db.models import Merge
from app.git.copies import PATH_TOO_LONG
from tests.judged_helpers import judge_first  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_every_agent_on_a_branch import coder_of, waiting_card
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, lines, needs_git, ready, start
from tests.test_take_in_tool import again, edit, model_of

pytestmark = needs_git
WAITED = step(call("spawn_agent", {"role": "Coder", "task": "do it", "background": False}, "s"))
GO_ON = step(call("message_agent", {"to": "Coder", "message": "go on"}, "m"))


def last_coder(client):
    """The newest Coder's record (a go-on in a later turn is a record of its own)."""
    from app.db.models import Agent

    with client.app.state.session_factory() as session:
        return (
            session.query(Agent)
            .filter(Agent.role_name == "Coder")
            .order_by(Agent.created_at.desc())
            .first()
        )


def told_to_coder(client, words):
    return [
        str(m.get("content"))
        for calls in model_of(client).calls_of.get("Coder", [])
        for m in calls
        if words in str(m.get("content"))
    ]


def first_branch(make_client, wait_run, project_dir):
    """A Coder whose work waits on its branch's card, its worktree and branch on record."""
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), text("Done.")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=[WAITED, text("waits")])
    wait_run(client, cid, run_id, 60)
    record = last_coder(client).copy
    assert record["on_branch"].startswith("koloni/coder-"), record
    return client, cid, record["tree"], record["on_branch"]


@pytest.mark.parametrize("how", ["gone", "elsewhere"])
def test_a_go_on_whose_branch_cannot_be_opened_again_gets_a_new_branch_and_both_are_told(
    make_client, wait_run, project_dir, tmp_path, how
):
    client, cid, tree, branch = first_branch(make_client, wait_run, project_dir)
    git(project_dir, "worktree", "remove", "-f", "-f", tree)
    if how == "gone":
        git(project_dir, "branch", "-D", branch)
    else:
        git(project_dir, "worktree", "add", str(tmp_path / "elsewhere"), branch)
    model = model_of(client)
    model.by_agent["Lead"] += [GO_ON, text("ok")]
    model.by_agent["Coder"] += [step(edit("three", "THREE-fresh", "e2")), text("done again")]
    snap = again(client, cid, "go on", wait_run)
    assert lines(project_dir)[2] == "three"  # (never in the project: on its new branch)
    (said,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert f"could not go on on its branch {branch}" in said, said
    record = last_coder(client).copy
    new = record["on_branch"]
    assert new.startswith("koloni/coder-"), record
    assert record["tip"] == git(project_dir, "rev-parse", new), record  # (the new branch's own)
    assert f"a new branch of its own, {new}" in said, said
    assert told_to_coder(client, f"you are on a new branch, {new}")
    # (...and the user sees it under the agent, as "no git branch here" is shown: its record)
    (shown,) = [a["copy"] for a in snap["agents"] if a["id"] == last_coder(client).id]
    assert shown["new_branch"].startswith(f"Coder could not go on on its branch {branch}"), shown
    assert f"a new branch of its own, {new}" in shown["new_branch"], shown
    run_id = snap["runs"][-1]["id"]
    merge = waiting_card(client, run_id)
    assert merge.branch["name"] == new and "THREE-fresh" in git(
        project_dir, "show", f"{new}:lines.txt"
    )


@pytest.mark.parametrize("same", [True, False])
def test_a_branch_made_anew_under_the_gone_ones_name_is_said_so(tmp_path, monkeypatch, same):
    # G31 (live, F636): the same agent going on (its name and id the same: an outliving lead) got a
    # branch of the gone one's name - "there is no branch X any more ... a new branch of its own, X"
    # read as a contradiction. Said as what it is: made anew. (Another name: as before.)
    from types import SimpleNamespace

    from app.agent import living_mixin
    from app.agent.living_mixin import LivingMixin
    from app.agent.take_in_mixin import own_branch

    old = own_branch("Web app lead", "a1b2c3d4")
    new = old if same else own_branch("Web app lead", "ffffff00")
    monkeypatch.setattr(
        living_mixin.copies, "make_branch", lambda *_a, **_k: SimpleNamespace(branch=new)
    )
    lead = SimpleNamespace(
        agent_id="a1b2c3d4", name="Web app lead", role="Web app lead", folder=str(tmp_path)
    )
    runner = SimpleNamespace(
        _branch_only={"a1b2c3d4"},
        _ctxs={"a1b2c3d4": lead},
        _new_branch={},
        _nudges={},
        settings=SimpleNamespace(runtime_root=tmp_path),
    )
    runner._told_anew = lambda *args: LivingMixin._told_anew(runner, *args)  # (K3b-1's helper)
    why = f"there is no branch {old} any more: merged or deleted"
    left = {"branch": old, "at": None}
    LivingMixin._branch_refused(runner, lead, "a1b2c3d4", "c", left, why)
    said, (_at, nudge) = runner._new_branch["a1b2c3d4"], runner._nudges["a1b2c3d4"][0]
    gone = f"could not go on on its branch {old} (there is no branch {old} any more)"
    assert gone in said, said
    if same:
        assert f"it went on on {old}, made anew, from the project" in said, said
        assert f"you are on {old}, made anew" in nudge, nudge
    else:
        assert f"a new branch of its own, {new}" in said and f"a new branch, {new}" in nudge


def test_a_go_on_where_no_branch_can_be_made_works_in_the_project_and_both_are_told(
    make_client, wait_run, project_dir, monkeypatch
):
    client, cid, tree, branch = first_branch(make_client, wait_run, project_dir)
    git(project_dir, "worktree", "remove", "-f", "-f", tree)
    git(project_dir, "branch", "-D", branch)

    def refused(*_a, **_k):
        raise core.Refused("git worktree add failed: no room")

    monkeypatch.setattr(core, "add_worktree", refused)
    model = model_of(client)
    model.by_agent["Lead"] += [GO_ON, text("ok")]
    model.by_agent["Coder"] += [step(edit("three", "THREE-here", "e2")), text("done again")]
    snap = again(client, cid, "go on", wait_run)
    assert lines(project_dir)[2] == "THREE-here"
    (said,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert NO_PLACE_TOLD.split("{why}")[0] in said and "works in the project itself" in said, said
    assert told_to_coder(client, "you work in the project itself"), model.calls_of.get("Coder")


def test_a_background_agent_with_no_branch_is_waited_for_and_its_opener_hears_it_at_once(
    make_client, wait_run, project_dir
):
    # (no repository: decided before the opener hears it began - waited for, never stopped)
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "do it", "background": True}, "s")),
        text("done"),
    ]
    coder = [step(edit("two", "TWO-agent")), text("Done.")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    snap = wait_run(client, cid, run_id, 60)
    assert coder_of(client, cid).status == "completed", coder_of(client, cid).error
    assert lines(project_dir)[1] == "TWO-agent"
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert "works in the project itself" in spawned["result"], spawned["result"]


def test_an_agent_that_changes_nothing_leaves_no_branch_and_no_card(
    make_client, wait_run, project_dir
):
    ready(project_dir)
    reader = [step(call("read_file", {"path": "lines.txt"}, "r")), text("nothing to change")]
    client, _pid, cid, run_id = start(make_client, project_dir, reader, lead=[WAITED, text("ok")])
    wait_run(client, cid, run_id, 60)
    with client.app.state.session_factory() as session:
        assert session.query(Merge).filter(Merge.run_id == run_id).count() == 0
    assert git(project_dir, "branch", "--list", "koloni/*") == ""
    assert "worktree" not in git(project_dir, "worktree", "list").split("\n", 1)[-1]


def test_a_branch_made_for_a_worktree_git_could_not_make_is_removed(
    project_dir, tmp_path, monkeypatch
):
    # (by form, every platform: git makes the branch, then fails the worktree - as at a long path
    # on Windows, measured: "'$GIT_DIR' too big")
    ready(project_dir)

    def fails(project, exe, no_hooks, *args):
        if "-b" in args:
            at = args[-1]
            git(project, "branch", args[args.index("-b") + 1], at)
        return 128, b"", b"fatal: '$GIT_DIR' too big"

    monkeypatch.setattr(core, "_worktree_add", fails)
    with pytest.raises(core.Refused, match=PATH_TOO_LONG):
        core.add_worktree(
            project_dir, tmp_path / "t" / "tree", "coder-abc123", tmp_path / "nh", (99, 2**30)
        )
    assert git(project_dir, "branch", "--list", "koloni/*") == ""

    # (one moved since - not KOLONİ's moment-old commit - is never removed unlooked)
    def moved(project, exe, no_hooks, *args):
        name = args[args.index("-b") + 1]
        git(project, "branch", name, "HEAD")
        (project / "x.txt").write_text("x")
        git(project, "add", "x.txt")
        git(project, "commit", "-qm", "x")
        git(project, "branch", "-f", name, "HEAD")
        return 128, b"", b"fatal: something else"

    monkeypatch.setattr(core, "_worktree_add", moved)
    with pytest.raises(core.Refused, match="git worktree add failed"):
        core.add_worktree(
            project_dir, tmp_path / "u" / "tree", "coder-def456", tmp_path / "nh", (99, 2**30)
        )
    assert "koloni/coder-def456" in git(project_dir, "branch", "--list", "koloni/*")


def test_at_a_long_project_path_an_agent_is_on_a_branch_or_in_the_project_never_an_orphan(
    make_client, wait_run, tmp_path
):
    # (by the path's form on every platform: where git can make the worktree it is a branch and
    # a card; where it cannot (Windows, ~160 characters), the project itself, said - and no
    # branch of KOLONİ's is left without its worktree)
    project_dir = tmp_path / ("p" * max(1, 170 - len(str(tmp_path))))
    project_dir.mkdir()
    ready(project_dir)
    (project_dir / "wip.txt").write_text("the user's uncommitted work\n")
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(edit("two", "TWO-agent")), text("Done.")],
        lead=[WAITED, text("ok")],
    )
    snap = wait_run(client, cid, run_id, 60)
    record = coder_of(client, cid).copy
    worktrees = git(project_dir, "worktree", "list", "--porcelain")
    # (`branch --list` marks a branch checked out in a worktree with "+": read the names alone)
    left = git(
        project_dir, "for-each-ref", "--format=%(refname:short)", "refs/heads/koloni/"
    ).split()
    assert all(f"refs/heads/{one}" in worktrees for one in left), (left, worktrees)
    if record.get("on_branch"):
        assert waiting_card(client, run_id).branch["name"] == record["on_branch"]
        assert lines(project_dir)[1] == "two"
    else:
        (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
        assert f"No git branch here ({PATH_TOO_LONG})" in spawned["result"], spawned["result"]
        assert lines(project_dir)[1] == "TWO-agent" and left == []


@pytest.mark.parametrize("repo", [False, True])
def test_two_agents_in_the_project_itself_take_turns_on_a_file(
    make_client, wait_run, project_dir, repo
):
    # (one place - the project itself, no repository or a detached HEAD: the second waits for the
    # first's file, held under the project's own key - Revert's guard sees it too - and its unread
    # whole write after the wait is refused, never over the first's change)
    from tests.conftest import Gate
    from tests.test_claim_scenarios import two, write
    from tests.test_parallel import statuses, until

    if repo:
        ready(project_dir)
        git(project_dir, "checkout", "-q", "--detach")
    held, second = Gate(), Gate()
    coder = [step(edit("two", "TWO-A")), held.step(text("A done"))]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=[two(), text("ok")])
    model_of(client).by_agent["Coder 2"] = [
        second.step(step(write("lines.txt", "B's whole file\n", "w2"))),
        text("B done"),
    ]
    try:
        held.wait_partial()
        second.release()  # (only now, the file held: else it may be first at it, and never wait)
        until(client, cid, lambda s: statuses(s).get("Coder 2") == "blocked", timeout=30)
        runner = client.app.state.runner
        holder = runner.claims.holder(str(project_dir), "lines.txt")
        assert holder == coder_of_name(client, "Coder"), holder
    finally:
        second.release()
        held.release()
        second.release()
    snap = wait_run(client, cid, run_id, 60)
    (wrote,) = [t for t in snap["tool_calls"] if t["name"] == "write_file"]
    assert wrote["status"] == "failed" and "read it again" in wrote["result"], wrote
    assert lines(project_dir)[1] == "TWO-A"


def coder_of_name(client, name):
    from app.db.models import Agent

    with client.app.state.session_factory() as session:
        return session.query(Agent).filter(Agent.name == name).one().id


SECRET_VALUE = "API_KEY=in-project-0000\n"
ASKED = {
    "command": (
        "full_auto",
        call("run_command", {"command": "python -c \"open('m.txt','w')\""}, "x"),
    ),
    "remove": ("full_auto", call("run_command", {"command": "Remove-Item lines.txt"}, "x")),
    "read_secret": ("full_auto", call("read_file", {"path": ".env"}, "x")),
}


def asked_of(make_client, project_dir, who, mode, request, before=()):
    """What KOLONİ does with `request` - the Orchestrator's own (`who` "lead") or an agent's in the
    project itself (no repository), after the steps `before`: whether it waits on a card, and
    whether it ran."""
    from tests.test_parallel import until

    (project_dir / ".env").write_text(SECRET_VALUE)
    lead = [step(request), text("ok")] if who == "lead" else [WAITED, text("ok")]
    coder = [*before, step(request), text("done")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=lead, permission_mode=mode
    )

    def settled(s):
        return (
            any(c["status"] == "proposed" for c in s["file_changes"])
            or any(c["status"] == "proposed" for c in s["commands"])
            or any(c["status"] == "pending" and c["name"] != "spawn_agent" for c in s["tool_calls"])
            or s["runs"][-1]["status"] in ("completed", "failed", "cancelled")
        )

    snap = until(client, cid, settled, timeout=40)
    (made,) = [c for c in snap["tool_calls"] if c["name"] == request.name]
    seen = (
        made["status"],
        sorted(c["status"] for c in snap["file_changes"]),
        sorted(c["status"] for c in snap["commands"]),
    )
    client.post(f"/api/runs/{run_id}/cancel")
    return seen


@pytest.mark.parametrize("kind", sorted(ASKED))
def test_an_agent_in_the_project_itself_is_asked_as_the_orchestrators_own_action(
    make_client, tmp_path, kind
):
    mode, request = ASKED[kind]
    seen = {}
    for who in ("lead", "coder"):
        project_dir = tmp_path / who
        project_dir.mkdir()
        (project_dir / "hello.py").write_bytes(b"print('hi')\n")
        seen[who] = asked_of(make_client, project_dir, who, mode, request)
    assert seen["coder"] == seen["lead"], seen


def test_an_agent_in_the_project_itself_writing_a_secrets_file_is_judged_not_carded(
    make_client, project_dir
):
    # (0.2.1's k-yol-kartsiz: no card - the write of a secret's file in the project goes to Full
    # auto's judge, told it is a secret; with no judge model it runs on the agent's own reading, and
    # its row says so - the owner's ends; never a copy's unasked one)
    request = call("write_file", {"path": ".env", "content": "K=v\n"}, "x")
    look = [step(call("read_file", {"path": ".env"}, "r"))]
    seen = asked_of(make_client, project_dir, "coder", "full_auto", request, look)
    assert seen == ("succeeded", ["applied"], []), seen
    assert (project_dir / ".env").read_text() == "K=v\n"


def switched(make_client, wait_run, project_dir, who):
    """The review's H: on a detached HEAD, beside another agent's work waiting on its branch's
    card, `git checkout main` - the Orchestrator's own, or an agent's of a later answer that works
    in the project itself: what came of it (its command's status) and where HEAD is."""
    from tests.test_parallel import until

    client, cid, _tree, _branch = first_branch(make_client, wait_run, project_dir)
    git(project_dir, "checkout", "-q", "--detach")
    checkout = step(call("run_command", {"command": "git checkout main"}, "c1"))
    model = model_of(client)
    if who == "lead":
        model.by_agent["Lead"] += [checkout, text("ok")]
    else:
        spawn = {"role": "Coder", "task": "more", "background": False}
        model.by_agent["Lead"] += [step(call("spawn_agent", spawn, "s2")), text("ok")]
        model.by_agent["Coder"] += [checkout, text("done 2")]
    run2 = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    snap = until(
        client,
        cid,
        lambda s: (
            any(c["status"] == "proposed" for c in s["commands"])
            or s["runs"][-1]["status"] in ("completed", "failed", "cancelled")
        ),
        timeout=60,
    )
    (ran,) = [c for c in snap["commands"] if c["command"] == "git checkout main"]
    head = git(project_dir, "rev-parse", "--abbrev-ref", "HEAD")
    client.post(f"/api/runs/{run2['run']['id']}/cancel")
    wait_run(client, cid, run2["run"]["id"], 60)
    return ran["status"], head


def test_an_agent_in_the_project_itself_switching_the_branch_is_asked_as_the_orchestrator_is(
    make_client, wait_run, tmp_path
):
    seen = {}
    for who in ("lead", "coder"):
        project_dir = tmp_path / who
        project_dir.mkdir()
        (project_dir / "hello.py").write_bytes(b"print('hi')\n")
        seen[who] = switched(make_client, wait_run, project_dir, who)
    assert seen["coder"] == seen["lead"], seen


@pytest.mark.parametrize("changes", [True, False])
def test_the_save_as_koloni_closes_asks_github_nothing(
    settings_env, project_dir, monkeypatch, tmp_path, changes
):
    # (the review: a living agent's save at shutdown ran `gh auth status` / `gh repo view` where
    # origin is on GitHub - no network on the save path; a click on its card asks again. Its
    # second round: one with nothing to merge too - a gh started at all writes its words down)
    import sys

    from app.config import load_settings
    from app.main import create_app
    from tests.conftest import Gate
    from tests.fakes import ScriptedModel
    from tests.keyed import TestClient
    from tests.test_background_spawn import bg
    from tests.test_spawn import begin

    ran, fake = tmp_path / "gh.log", tmp_path / "gh.py"
    fake.write_text(f"import sys\nopen({str(ran)!r}, 'a').write(repr(sys.argv[1:]))\nsys.exit(1)\n")
    monkeypatch.setattr(core, "gh", lambda: [sys.executable, str(fake)])
    gate = Gate()
    ready(project_dir)
    git(project_dir, "remote", "add", "origin", "https://github.com/someone/proj.git")
    model = ScriptedModel(
        {
            "Lead": [step(bg("Coder", "do it", "s")), text("Coder is at work")],
            "Coder": [
                step(edit("two", "TWO-agent")),
                *([] if changes else [step(edit("TWO-agent", "two", "e2"))]),
                gate.step(text("done")),
            ],
        }
    )
    app = create_app(load_settings(settings_env), model=model)
    client = TestClient(app, base_url="http://127.0.0.1:8790")
    client.__enter__()
    try:
        begin(client, project_dir, mode="full_auto")
        gate.wait_partial()
    finally:
        client.__exit__(None, None, None)  # (KOLONİ closes under the living Coder)
        gate.release()
    with app.state.session_factory() as session:
        merges = session.query(Merge).all()
    if changes:
        (merge,) = merges
        assert merge.branch["name"].startswith("koloni/coder-"), merge.branch
    assert not ran.exists(), ran.read_text()


def test_a_long_roles_branch_keeps_its_id():
    from app.agent.take_in_mixin import own_branch

    name = own_branch("A Very Long Role Name For Database Migrations Work", "3f2a91aa")
    assert name.endswith("-3f2a91") and len(name) <= 40, name
    assert own_branch("Çç", "3f2a91aa").endswith("3f2a91")


@pytest.mark.judge
@pytest.mark.parametrize("where", ["hooks", "config", "checkout"])
def test_a_branch_agent_reaching_out_of_its_worktree_is_asked_not_done(
    make_client, wait_run, project_dir, where, judge_first
):
    # (the review's unchecked list: the project's .git and its own checkout from a branch agent's
    # worktree, through KOLONİ's file tools - asked as before - and run_command - judged with what
    # it reaches, 0.2.1: here the judge's "risky" -, nothing done unasked)
    from app.shell.command_facts import GIT_CONFIG, IN_COPY
    from tests.judged_helpers import LineJudge
    from tests.test_parallel import until

    ready(project_dir)
    hook, config = project_dir / ".git" / "hooks" / "pre-commit", project_dir / ".git" / "config"
    before = config.read_bytes()
    requests = {
        "hooks": call("write_file", {"path": str(hook), "content": "#!/bin/sh\nexit 0\n"}, "x"),
        "config": call(
            "run_command", {"command": f'git -C "{project_dir}" config core.hooksPath x'}, "x"
        ),
        "checkout": call(
            "write_file", {"path": str(project_dir / "lines.txt"), "content": "x\n"}, "x"
        ),
    }
    coder = [step(edit("two", "TWO-agent")), step(requests[where]), text("done")]
    judge = judge_first(LineJudge(default="risky"))
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=[WAITED, text("ok")], permission_mode="full_auto"
    )

    def settled(s):
        return (
            any(c["status"] == "proposed" for c in s["file_changes"])
            or any(c["status"] == "proposed" for c in s["commands"])
            or any(c["status"] == "pending" and c["name"] != "spawn_agent" for c in s["tool_calls"])
            or s["runs"][-1]["status"] in ("completed", "failed", "cancelled")
        )

    snap = until(client, cid, settled, timeout=40)
    assert last_coder(client).copy.get("on_branch"), last_coder(client).copy
    (made,) = [c for c in snap["tool_calls"] if c["id"] != "" and c["name"] == requests[where].name]
    assert made["status"] != "succeeded", made
    assert not hook.exists() and config.read_bytes() == before
    assert lines(project_dir)[0] == "one"
    if where == "config":
        line = f'git -C "{project_dir}" config core.hooksPath x'
        told = judge.facts[line]
        assert judge.asked == [line] and GIT_CONFIG in told, judge.facts
        assert any(one.startswith(IN_COPY.format(said="")) for one in told), told
        assert any("git there is the user's own repository" in one for one in told), told
    client.post(f"/api/runs/{run_id}/cancel")
    wait_run(client, cid, run_id, 60)


def test_a_koloni_branch_with_its_worktree_cannot_be_checked_out_in_the_project(
    make_client, wait_run, project_dir
):
    # (the user's or a model's own `git checkout koloni/…` while its worktree is there: git refuses)
    _client, _cid, _tree, branch = first_branch(make_client, wait_run, project_dir)
    done = subprocess.run(
        ["git", "checkout", branch], cwd=project_dir, capture_output=True, text=True
    )
    assert done.returncode != 0 and "worktree" in done.stderr, done.stderr
