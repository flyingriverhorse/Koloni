"""k-take-in-way (0.2.1): take_in's `way` - merge, pull_request, discard - does what the card's
Merge, Open pull request and Discard do, as the Orchestrator's decision on record. Its discard
destroys nothing that holds work: the branch stays in git at its tip, only the worktree folder
goes; a folder holding what git does not, or a project with no git, keeps its folder. Its pull
request goes the git tool's own way: its push and its `gh pr create` are asked as the git tool's
are - at this commit, a card at every level."""

from pathlib import Path

import pytest

from app.agent.take_in_texts import (
    DISCARDED,
    LEFT_BOTH,
    LEFT_IN_FOLDER,
    LEFT_OFF_BRANCH,
    LEFT_ON_BRANCH,
    SENT,
    STAYS_HERE,
    WAITS,
)
from app.agent.take_in_ways import NOT_SENT
from app.judge import masking
from tests.conftest import scaled
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import text
from tests.test_dal_takim import github, on_branch, repo  # noqa: F401  (fixtures)
from tests.test_spawn import call, step
from tests.test_take_in_branch import branches, finished, line, worktrees
from tests.test_take_in_scenarios import edit, git, lines, needs_git
from tests.test_take_in_tool import LONG, model_of, result_of

pytestmark = needs_git


def take(way, id="t", said=None):
    return step(
        call("take_in", {"agent": "Coder", "way": way, **({"said": said} if said else {})}, id)
    )


def said_later(client, cid, content):
    """The user's next message; its run's id (not waited for)."""
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": content})
    return sent.json()["run"]["id"]


def card(snap):
    (merge,) = snap["merges"]
    return merge


# --- discard ---------------------------------------------------------------------------------


def test_the_orchestrators_discard_leaves_the_branch_at_its_tip_and_removes_only_the_worktree(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])
    tip = git(project_dir, "rev-parse", "koloni/two")
    model_of(client).by_agent["Lead"] += [take("discard", said="drop it"), text("left")]
    run_id = said_later(client, cid, "drop it")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    where = LEFT_ON_BRANCH.format(branch="koloni/two", tip=tip[:12])
    assert result_of(model_of(client), "t") == DISCARDED.format(name="Coder", where=where)
    assert git(project_dir, "rev-parse", "koloni/two") == tip  # (git keeps it, at its tip)
    assert not folder.exists() and worktrees(project_dir) == 1
    assert line(project_dir) == "two"  # (nothing of it in the project)
    merge = card(snap)
    assert merge["status"] == "discarded" and merge["kept_in"] is None
    assert merge["taken"] == {"waits": False, "by": "orchestrator", "said": "drop it"}
    assert {one["status"] for one in snap["file_changes"]} == {"discarded"}


def test_a_discard_keeps_a_worktree_that_holds_what_git_does_not(
    make_client, wait_run, project_dir
):
    from app.agent.merge import recover_copies

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])
    (folder / "later.txt").write_text("written after its card\n")
    tip = git(project_dir, "rev-parse", "koloni/two")
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    on = {"branch": "koloni/two", "tip": tip[:12], "folder": masking.masked(str(folder))}
    answer = result_of(model_of(client), "t")
    assert answer == DISCARDED.format(name="Coder", where=LEFT_BOTH.format(**on)), answer
    assert (folder / "later.txt").read_text() == "written after its card\n"
    assert git(project_dir, "rev-parse", "koloni/two") == tip
    merge = card(snap)
    assert merge["status"] == "discarded" and merge["taken"]["left"] == str(folder)
    # (a start keeps the folder as it is, with no card: `recover_copies`, the agent's "left")
    runner = client.app.state.runner
    recover_copies(runner._factory, runner.settings.runtime_root)
    assert (folder / "later.txt").exists()
    assert [m["status"] for m in client.get(f"/api/conversations/{cid}").json()["merges"]] == [
        "discarded"
    ]


def test_in_a_project_with_no_git_the_orchestrators_discard_keeps_the_folder(
    settings, project_dir, monkeypatch
):
    from app.agent.ctx import Ctx
    from app.db.models import Merge
    from tests.test_old_kept_cards import AGENT, card_of, old_card, upgraded

    held = old_card(settings, project_dir)  # (a plain copy in the project's own .koloni)
    with upgraded(settings, monkeypatch) as client:
        merge_id = card_of(client)["id"]
        with client.app.state.session_factory() as session:
            session.get_one(Merge, merge_id).taken = {"waits": True}  # (a card take_in finds)
            session.commit()
        runner = client.app.state.runner
        lead = Ctx("r", "c", str(project_dir), "lead", "Lead", (), 0, name="Lead")
        answer = client.portal.call(runner._take_kept, lead, merge_id, None, "discard")
        where = LEFT_IN_FOLDER.format(folder=masking.masked(str(held / "tree")))
        assert answer == DISCARDED.format(name="Coder", where=where), answer
        assert (held / "tree" / "new.txt").read_text() == "new\n"
        merge = card_of(client)
        assert merge["status"] == "discarded" and merge["taken"]["by"] == "orchestrator"
        with client.app.state.session_factory() as session:
            from app.db.models import Agent

            assert session.get_one(Agent, AGENT).copy["left"] == str(held / "tree")
    with upgraded(settings, monkeypatch) as client:  # (a start: the folder stays, no card)
        assert (held / "tree" / "new.txt").exists()
        assert card_of(client)["status"] == "discarded"


def test_the_users_own_discard_still_deletes_the_branch(make_client, wait_run, project_dir):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    assert client.post(f"/api/merges/{card(snap)['id']}/reject").status_code == 200
    assert branches(project_dir) == "" and worktrees(project_dir) == 1


# --- merge: the holds that stay -------------------------------------------------------------


def test_a_clash_still_waits(make_client, wait_run, project_dir):
    from app.agent.take_in_texts import CONFLICTED

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (project_dir / "lines.txt").write_bytes(
        (project_dir / "lines.txt").read_bytes().replace(b"two", b"TWO-user")
    )
    git(project_dir, "commit", "-qam", "the user's own")
    model_of(client).by_agent["Lead"] += [take("merge"), text("waits")]
    wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: ") and CONFLICTED.split("{files}")[0] in answer, answer
    assert lines(project_dir)[1].rstrip("\r") == "TWO-user"


def test_a_secret_on_the_branch_is_still_refused(make_client, wait_run, project_dir):
    from tests.test_claim_scenarios import write

    coder = [
        step(write("id_rsa", "-----BEGIN KEY-----\n", "w"), edit("two", "TWO-agent")),
        text("x"),
    ]
    client, cid, snap = finished(
        make_client, wait_run, project_dir, [text("it waits")], coder=coder
    )
    lead = [take("merge"), take("pull_request", id="p"), take("discard", id="d"), text("no")]
    model_of(client).by_agent["Lead"] += lead
    snap = wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    for one in ("t", "p", "d"):  # (the user's alone: no way of the model's decides it)
        assert result_of(model_of(client), one).startswith("WAITS: ")
    assert not (project_dir / "id_rsa").exists() and line(project_dir) == "two"
    assert card(snap)["status"] == "kept" and snap["commands"] == []


# --- pull request ----------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["full_auto"])
def test_the_orchestrators_pull_request_is_asked_as_the_git_tools_push_is(
    make_client,
    wait_run,
    repo,
    github,
    mode,  # noqa: F811
):
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = on_branch(
        make_client, repo, [step(edit("two", "TWO-agent")), text("A done")], permission_mode=mode
    )
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    tip = git(repo, "rev-parse", "koloni/fix")
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("sent")]
    run_id = said_later(client, cid, "open a pull request for it")
    snap = wait_status(client, cid, "waiting_approval")
    asked = snap["commands"][-1]
    assert (asked["command"], asked["status"]) == ("git push origin koloni/fix", "proposed")
    assert git(bare, "branch", "--list") == "main" and gh_calls(log) == []  # (nothing went up)
    client.post(f"/api/commands/{asked['id']}/approve", json={})
    snap = wait_status(client, cid, "waiting_approval")
    asked = snap["commands"][-1]
    # (9: what runs - the repository, the title, the body's length - as the git tool's own line)
    gh = "gh pr create --repo=owner/repo --head koloni/fix --base main '--title=fix two' "
    assert asked["command"].startswith(gh) and asked["command"].endswith(
        " characters, shown below)'"
    ), asked["command"]
    assert git(bare, "branch", "--list") == "main" and gh_calls(log) == []
    client.post(f"/api/commands/{asked['id']}/approve", json={})
    snap = wait_run(client, cid, run_id, timeout=LONG)
    url = "https://github.com/owner/repo/pull/7"
    told = SENT.format(url=url, branch="koloni/fix", into="main")
    assert result_of(model_of(client), "t") == f"{told} {STAYS_HERE}"
    # (4: the note says it is kept here - the user did not ask, as their checkbox would)
    assert card(snap)["commit"]["notes"] == ["The branch koloni/fix is kept here"]
    # (8: the model's pull request keeps its branch here at its tip - origin holds one squash)
    assert git(repo, "rev-parse", "koloni/fix") == tip
    merge = card(snap)
    assert merge["status"] == "applied" and merge["commit"]["state"] == "pull_request"
    assert merge["taken"]["by"] == "orchestrator"
    assert git(bare, "rev-parse", "refs/heads/koloni/fix") == merge["commit"]["sha"]
    assert lines(repo)[1] == "two"  # (nothing merged here)
    assert [(one["status"], one["exit_code"]) for one in snap["commands"][-2:]] == [
        ("exited", 0),
        ("exited", 0),
    ]


def test_a_refused_push_sends_nothing_and_the_card_still_waits(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("not sent")]
    run_id = said_later(client, cid, "open a pull request for it")
    asked = wait_status(client, cid, "waiting_approval")["commands"][-1]
    client.post(f"/api/commands/{asked['id']}/reject", json={})
    snap = wait_run(client, cid, run_id, timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: git push origin koloni/fix was not run - rejected"), answer
    assert answer.endswith(WAITS.split("{why}")[1])
    assert git(bare, "branch", "--list") == "main" and gh_calls(log) == []
    assert card(snap)["status"] == "kept"


def test_a_pull_request_where_origin_is_not_on_github_waits_and_asks_nobody(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("no")]
    snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: a pull request cannot be opened"), answer
    assert snap["commands"] == [] and card(snap)["status"] == "kept"


def test_a_steering_files_row_says_the_fact_and_a_claude_settings_row_the_users_word(
    make_client, wait_run, project_dir
):
    """G63 (live, 0.2.1): an AGENTS.md row said "taken only on the user's word" though the
    Orchestrator takes it in on its own judgement - now the fact alone; `.claude/` keeps it."""
    from app.agent.words import STEERS_NOTE, USERS_WORD_ONLY
    from app.workspace import NOT_WRITTEN_UNATTENDED
    from tests.test_claim_scenarios import write

    coder = [step(write("AGENTS.md", "x\n", "w"), write(".claude/settings.json", "{}\n", "w2"))]
    client, _cid, snap = finished(
        make_client,
        wait_run,
        project_dir,
        [text("it waits")],
        coder=[*coder, text("done")],
        permission_mode="full_auto",
    )
    notes = {one["path"]: one["note"] for one in card(snap)["files"]}
    what = NOT_WRITTEN_UNATTENDED["agents.md"]
    assert notes["AGENTS.md"] == STEERS_NOTE.format(name="agents.md", what=what), notes
    assert notes[".claude/settings.json"] == USERS_WORD_ONLY.format(name=".claude"), notes


def test_a_pull_request_the_cards_own_question_holds_is_told_before_any_ask(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """3: origin lacks the user's own commit (no `pushed_main`), as this repository last fetched
    it: take_in is told so before anyone is asked to Run a card, at every call - nothing goes up,
    gh is not asked either."""
    from tests.test_dal_takim import gh_calls

    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    for n in (1, 2):
        model_of(client).by_agent["Lead"] += [take("pull_request", id=f"p{n}"), text("waits")]
        snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
        answer = result_of(model_of(client), f"p{n}")
        assert answer.startswith("WAITS: ") and "origin" in answer, (n, answer)
    assert snap["commands"] == [] and gh_calls(log) == []
    assert git(bare, "branch", "--list") == "" and card(snap)["status"] == "kept"


def approve_all(client, cid, run_id, wait_run):
    """Run each card the turn asks, until it ends; the commands Run."""
    import time

    ran, deadline = [], time.monotonic() + scaled(60)
    while time.monotonic() < deadline:
        snap = client.get(f"/api/conversations/{cid}").json()
        if snap["runs"][-1]["status"] not in ("waiting_approval", "running", "queued"):
            break
        waiting = [one for one in snap["commands"] if one["status"] == "proposed"]
        for one in waiting:
            ran.append(one["command"])
            client.post(f"/api/commands/{one['id']}/approve", json={})
        time.sleep(0.05)
    return wait_run(client, cid, run_id, timeout=LONG), ran


def test_a_pull_request_off_the_cards_branch_waits_before_any_ask(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """1: made from main, the project on release now - no card says `--base main` for a request
    gh would open into release: it waits, as a merge does, and nobody is asked."""
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    git(repo, "checkout", "-q", "-b", "release")
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("waits")]
    snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: made from main, the project is on release now"), answer
    assert snap["commands"] == [] and gh_calls(log) == []


def test_a_push_that_went_is_told_and_the_next_call_only_opens_the_request(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    """2: the push goes, `gh pr create` fails once: the answer says it was pushed, the push's row
    closes 0 and gh's 1; the next call asks gh alone and opens it - no second push."""
    from app.agent.take_in_texts import PUSHED_ONLY
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    once = tmp_path / "fail-once"
    once.write_text("x")
    monkeypatch.setenv("FAKE_GH_FAIL_ONCE", str(once))
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("half")]
    snap, ran = approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    answer = result_of(model_of(client), "t")
    sha = git(bare, "rev-parse", "refs/heads/koloni/fix")
    assert answer.startswith(
        PUSHED_ONLY.split("{why}")[0].format(sha=sha[:12], branch="koloni/fix")
    )
    assert answer.count("pushed to origin") == 1 and "no pull request was opened:" not in answer
    assert [(c["command"].split()[:2], c["exit_code"]) for c in snap["commands"]] == [
        (["git", "push"], 0),
        (["gh", "pr"], 1),
    ]
    model_of(client).by_agent["Lead"] += [take("pull_request", id="p2"), text("sent")]
    snap, ran = approve_all(client, cid, said_later(client, cid, "again"), wait_run)
    assert [one.split()[:2] for one in ran] == [["gh", "pr"]]  # (no second push asked)
    assert result_of(model_of(client), "p2").startswith("PULL REQUEST ")
    assert git(bare, "rev-parse", "refs/heads/koloni/fix") == sha
    assert len([one for one in gh_calls(log) if one[:2] == ["pr", "create"]]) == 2


def test_a_push_of_a_workflow_file_says_so_on_its_card(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """6: nothing enters the local project by a pull request, so a workflow file is pushed - its
    push's card says that it runs by itself on GitHub once pushed."""
    from app.agent.take_in_texts import PUSH_GITHUB
    from tests.test_claim_scenarios import write
    from tests.test_dal_takim import pushed_main

    coder = [
        step(write(".github/workflows/ci.yml", "on: push\n", "w"), edit("two", "TWO-x")),
        text("A"),
    ]
    client, cid, run_id = on_branch(make_client, repo, coder)
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    run_id = said_later(client, cid, "a pull request")
    snap = wait_status(client, cid, "waiting_approval")
    (call,) = [one for one in snap["tool_calls"] if one["name"] == "take_in"]
    assert PUSH_GITHUB.format(files=".github/workflows/ci.yml") in call["why_asked"], call
    client.post(f"/api/runs/{run_id}/cancel")
    wait_run(client, cid, run_id, timeout=LONG)


def test_a_discard_keeps_a_worktree_whose_head_is_a_commit_on_no_branch(
    make_client, wait_run, project_dir
):
    """4: a detached HEAD with a commit no branch holds - the discard never drops it."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])
    git(folder, "checkout", "-q", "--detach")
    (folder / "extra.txt").write_text("x\n")
    git(folder, "add", "extra.txt")
    git(folder, "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "off branch")
    sha = git(folder, "rev-parse", "HEAD")
    tip = git(project_dir, "rev-parse", "koloni/two")
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    assert folder.exists() and git(folder, "rev-parse", "HEAD") == sha
    # (7: the true reason - its HEAD, not files left uncommitted)
    on = {"branch": "koloni/two", "tip": tip[:12], "folder": masking.masked(str(folder))}
    where = LEFT_OFF_BRANCH.format(**on)
    assert result_of(model_of(client), "t") == DISCARDED.format(name="Coder", where=where)
    assert card(snap)["taken"]["left"] == str(folder)


def test_a_discard_whose_folder_could_not_be_deleted_says_what_the_next_start_leaves(
    make_client, wait_run, project_dir, monkeypatch
):
    """7c: the folder held nothing of its own, its delete failed: the answer and the card say what
    is true after the next start's sweep - the branch, no folder."""
    from app.agent.merge import recover_copies
    from app.workspace import copies

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])
    tip = git(project_dir, "rev-parse", "koloni/two")

    def held_open(*_args, **_more):
        raise OSError("held open")

    monkeypatch.setattr(copies, "remove", held_open)
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    where = LEFT_ON_BRANCH.format(branch="koloni/two", tip=tip[:12])
    assert result_of(model_of(client), "t") == DISCARDED.format(name="Coder", where=where)
    assert "left" not in card(snap)["taken"]
    monkeypatch.undo()
    runner = client.app.state.runner
    recover_copies(runner._factory, runner.settings.runtime_root)
    assert not folder.exists() and git(project_dir, "rev-parse", "koloni/two") == tip


def test_a_second_call_is_told_what_was_done_not_that_it_is_in(make_client, wait_run, project_dir):
    """5: after a discard, a second discard and a merge are told it was discarded - never that the
    work is in the project."""
    from app.agent.take_in_texts import ALREADY_DISCARDED

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    lead = [take("discard"), take("discard", id="d2"), take("merge", id="m"), text("x")]
    model_of(client).by_agent["Lead"] += lead
    wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    for one in ("d2", "m"):
        assert result_of(model_of(client), one) == ALREADY_DISCARDED.format(name="Coder")


def test_a_discard_of_a_card_kept_for_a_reason_but_a_secret_goes(
    make_client, wait_run, project_dir
):
    """11 (the owner's decision): only the three secret kinds keep a card from take_in's discard;
    a branch whose commit git refused, or with no start, may be discarded - nothing is destroyed."""
    from app.db.models import Merge

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    with client.app.state.runner._factory() as session:
        merge = session.get_one(Merge, card(snap)["id"])
        merge.taken = {"waits": True, "why": "its branch koloni/two could not be committed: x"}
        session.commit()
    model_of(client).by_agent["Lead"] += [take("discard"), text("x")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    assert result_of(model_of(client), "t").startswith("DISCARDED: ")
    assert card(snap)["status"] == "discarded" and "koloni/two" in branches(project_dir)


def test_a_pull_request_or_a_discard_is_never_stamped_as_the_plans(monkeypatch):
    """10: "on the plan you approved" only of a merge - a plan names the work it takes in, never
    a push or a discard."""
    from app.agent import take_in_ways
    from app.agent.ctx import Ctx
    from app.db.models import Merge

    monkeypatch.setattr(take_in_ways, "plan_work", lambda *_args: "plan")
    lead = Ctx("r", "c", None, "lead", "Lead", (), 0)
    merge = Merge(taken={"waits": True})
    assert take_in_ways._by_lead(None, lead, merge, None, ["a.txt"], merged=True)["plan"] is True
    assert "plan" not in take_in_ways._by_lead(None, lead, merge, None, [])


def test_decided_for_you_says_a_discard_and_a_pull_request_by_what_was_done(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """13: the decision rows of the model's pull request and discard."""
    from tests.test_dal_takim import pushed_main

    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", said="open a PR"), text("x")]
    approve_all(client, cid, said_later(client, cid, "open a PR"), wait_run)
    pid = client.get("/api/projects").json()[0]["id"]
    (row,) = [
        r
        for r in client.get(f"/api/projects/{pid}/decisions").json()["rows"]
        if r["kind"] == "take_in"
    ]
    url = "https://github.com/owner/repo/pull/7"
    assert (
        row["what"]
        == f'Sent Coder\'s work as a pull request ({url}), titled "fix two" - quoting words it '
        "gave as yours"
    )
    assert row["undo_reason"] == "the pull request is on GitHub: close it there"


def test_decided_for_you_says_a_discard_left_the_branch(make_client, wait_run, project_dir):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    pid = client.get("/api/projects").json()[0]["id"]
    (row,) = [
        r
        for r in client.get(f"/api/projects/{pid}/decisions").json()["rows"]
        if r["kind"] == "take_in"
    ]
    assert row["what"] == "Discarded Coder's work, left on branch koloni/two - on its own judgement"
    # (G69: said as it was then - its agent may go on there, and merge it, later)
    assert row["undo_reason"] == "it was left on branch koloni/two when it was discarded"


def test_a_stop_between_the_two_asks_closes_the_allowed_push_as_not_run(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """12: a Stop while gh's card waits: the push Run before it never ran - its row says so."""
    from tests.test_dal_takim import pushed_main

    bare, _log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    run_id = said_later(client, cid, "a pull request")
    asked = wait_status(client, cid, "waiting_approval")["commands"][-1]
    client.post(f"/api/commands/{asked['id']}/approve", json={})
    wait_status(client, cid, "waiting_approval")
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (push,) = [one for one in snap["commands"] if one["id"] == asked["id"]]
    assert (push["status"], push["exit_code"], push["output"]) == ("exited", 1, NOT_SENT), push
    assert git(bare, "branch", "--list") == "main" and card(snap)["status"] == "kept"


def test_a_refused_merge_after_a_push_that_went_says_why_the_merge_waits(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    """2nd re-check, 1: the push went, gh failed (PUSHED); the user then commits a clashing change
    and the model merges: its own WAITS, never "PUSHED ... call pull_request again"."""
    from app.agent.take_in_texts import CONFLICTED
    from tests.test_dal_takim import pushed_main

    _bare, _log = github
    once = tmp_path / "fail-once"
    once.write_text("x")
    monkeypatch.setenv("FAKE_GH_FAIL_ONCE", str(once))
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("half")]
    approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    assert result_of(model_of(client), "t").startswith("PUSHED ")
    (repo / "lines.txt").write_bytes((repo / "lines.txt").read_bytes().replace(b"two", b"TWO-user"))
    git(repo, "commit", "-qam", "the user's own")
    model_of(client).by_agent["Lead"] += [take("merge", id="m"), text("x")]
    approve_all(client, cid, said_later(client, cid, "just merge it"), wait_run)
    answer = result_of(model_of(client), "m")
    assert answer.startswith("WAITS: ") and CONFLICTED.split("{files}")[0] in answer, answer


def test_a_steering_file_beside_claude_settings_does_not_hold_the_pull_request(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """2nd re-check, 2: a pull request brings nothing into the project - only the secret kinds
    hold it; AGENTS.md beside .claude/settings.json is sent once both cards are Run."""
    from tests.test_claim_scenarios import write
    from tests.test_dal_takim import pushed_main

    writes = step(write("AGENTS.md", "x\n", "w"), write(".claude/settings.json", "{}\n", "w2"))
    client, cid, run_id = on_branch(make_client, repo, [writes, text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("PULL REQUEST "), answer


def test_a_hold_read_from_the_last_fetch_says_so(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """2nd re-check, 3: origin holds the user's commit, this repository never fetched it - the
    look before the asks reads only what was fetched, and its sentence says so."""
    bare, _log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    # (origin takes the commits itself: after a push from the project by origin's address the
    # look found nothing unpushed on GitHub's runners - most likely their newer git moved
    # refs/remotes/origin/main, as moving it by hand does here)
    git(bare, "fetch", "-q", str(repo), "main:main")
    unfetched = (git(repo, "for-each-ref", "refs/remotes/origin/"), git(bare, "rev-parse", "main"))
    assert unfetched == ("", git(repo, "rev-parse", "main")), unfetched
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    fetched = (
        "That is as this repository last fetched origin: only if you judge that fetch may be old"
    )
    assert answer.startswith("WAITS: ") and fetched in answer and snap["commands"] == [], answer
    # (G72: the way out for the user last - a model obeys the last order alone)
    way_out = (
        "Else the user can push them first, or press Open pull request on its card, which shows "
        "its files. Nothing was done with it: it waits on its card - say why and what can be done "
        "next: by you where its reason says so, else by the user."
    )
    assert answer.endswith(way_out), answer


def test_a_card_the_user_discarded_while_the_asks_waited_is_told_as_decided(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """2nd re-check, 9: the user's own Discard while the model's push card waited."""
    from app.agent.take_in_texts import DECIDED
    from tests.test_dal_takim import pushed_main

    bare, _log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    run_id = said_later(client, cid, "a pull request")
    wait_status(client, cid, "waiting_approval")
    assert client.post(f"/api/merges/{card(snap)['id']}/reject").status_code == 200
    approve_all(client, cid, run_id, wait_run)
    answer = result_of(model_of(client), "t")
    assert answer == DECIDED.format(name="Coder", how="discarded"), answer
    assert git(bare, "branch", "--list") == "main"
