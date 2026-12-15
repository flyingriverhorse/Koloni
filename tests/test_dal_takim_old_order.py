"""Tests of `test_dal_takim` left on the old order (conftest's switch: no take_in) as they were
(K3a piece 3b): they go with the plain take-in code - KOLONİ's own merge of a branch at the turn's
end (`_merge_branch`, its card's wait `_merge_decisions`), which no turn reaches with take_in on.
Each is pinned nowhere else in that order:

- Stop, or a restart, while a branch's card waits in its turn (a secret given in it, or none),
  and Stop in its check before that card. With take_in a secret given in the turn drops the branch
  at its finish, before any check (tests/test_take_in_branch.py
  ::test_a_secret_given_in_the_turn_drops_the_branch_at_finish,
  tests/test_dal_takim.py::test_a_secret_the_agent_committed_itself_is_never_merged_not_even_on_a_click),
  and a Stop with a kept card up ends the turn and keeps the card
  (test_take_in_branch::test_a_stop_with_its_card_up_ends_the_turn_at_once_and_the_card_still_merges).
- The card's Resolve (`/merges/{id}/resolve`: only a pending card's) and KOLONİ's own resolve at
  Full auto. With take_in a clash goes back to its agent through the Orchestrator
  (test_take_in_branch::test_a_conflict_goes_back_to_its_agent_which_brings_its_branch_up_to_date,
  ::test_a_branch_still_holding_git_marks_is_never_merged).
- A pull request's project at Full auto opening one unasked, and asking first where the user's
  commits are not on origin. With take_in a pull request is the user's click alone
  (test_take_in_branch::test_a_pull_request_projects_branch_waits_take_in_never_pushes_and_the_click_opens_it,
  ::test_a_pull_requests_ask_is_said_on_the_card_and_nothing_goes_up_before_a_click_may).
- A pull request whose `gh pr create` failed after its push, opened again by the next click with no
  second push. On a kept card the next click is refused ("origin already has a branch named
  koloni/fix: nothing was pushed"): findings3b F3b-2, parked for that.
- A go-on where its branch is gone is told so before its first step. With take_in the stopped
  agent's branch is checked out in its kept worktree (git refuses its `branch -D`); after the
  user's Discard of that card the go-on is told nothing of it (findings3b F3b-4), parked for that.
- An agent that stopped on its branch, its worktree removed and the branch kept (`_left_on`): a go-on
  turned down on its card, and a go-on where the branch is checked out elsewhere (a plain copy, its
  work taken in from it). With take_in a stopped agent's work waits on its kept card with its
  worktree - the branch cannot be checked out elsewhere, and a go-on goes on in that worktree
  (test_take_in_branch::test_go_on_in_a_later_turn_reopens_its_branch_from_the_freed_worktree,
  tests/test_dal_takim.py's go-on tests).
"""

import pytest

from app.db.models import Agent
from tests import test_dal_takim
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_claim_scenarios import calls, write
from tests.test_dal_takim import (
    GO_ON,
    RESOLVING,
    STOP_ON_BRANCH,
    clashing,
    gh_calls,
    keeping,
    on_branch,
    pr_run,
    pushed_main,
    run,
    told,
    worktrees,
)
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import LONG, card, edit, lines, needs_git, own_test, root_runs

pytestmark = needs_git
repo, github = test_dal_takim.repo, test_dal_takim.github


@pytest.mark.parametrize("how", ["stop", "restart"])
def test_stop_while_a_card_waits_on_a_secret_deletes_the_branch_and_says_so(
    make_client, wait_run, repo, monkeypatch, how
):
    """Fact-check (6 Nov): Stop, or a restart, with the card blocked by a secret left the branch
    - `git branch -d` keeps an unmerged one - though no branch holding such a secret is kept."""
    from app.agent import AgentRunner

    monkeypatch.setattr(AgentRunner, "given_spellings", lambda self, run_id=None: ["s3cr3t-value"])
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [
            step(write("token.txt", "s3cr3t-value\n")),
            step(
                call("run_command", {"command": "git add token.txt && git commit -q -m mine"}, "c")
            ),
            text("A done"),
        ],
    )
    assert "holds a secret KOLONİ knows" in card(client, cid)["branch"]["note"]
    if how == "stop":
        assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
        snap = wait_run(client, cid, run_id, timeout=LONG)
    else:
        client.__exit__(None, None, None)  # (the app closes: `shutdown`)
        client, _model = make_client({})
        snap = client.get(f"/api/conversations/{cid}").json()
    assert run(repo, "branch", "--list", "koloni/*") == "" and len(worktrees(repo)) == 1
    assert any(
        "its branch koloni/fix was deleted" in m["content"]
        for m in snap["messages"]
        if m["role"] == "koloni"
    )
    assert not (repo / "token.txt").exists()


def test_stop_while_a_branchs_check_runs_before_its_card_deletes_a_branch_holding_a_secret(
    make_client, wait_run, repo, monkeypatch
):
    """Review M1: Stop in any wait of a branch's way in - here its check, before the card (slice
    3b: no click runs it on the card any more) - drops a branch holding a secret given this turn,
    not only Stop at the card."""
    from app.agent import AgentRunner

    monkeypatch.setattr(AgentRunner, "given_spellings", lambda self, run_id=None: ["s3cr3t-value"])
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [
            step(write("token.txt", "s3cr3t-value\n")),
            step(
                call("run_command", {"command": "git add token.txt && git commit -q -m mine"}, "c")
            ),
            own_test(body="import time\ntime.sleep(60)"),
            text("A done"),
        ],
        project=root_runs(),
    )
    until(  # (its check - not the Coder's own commit, which runs first)
        client,
        cid,
        lambda s: any(c["status"] == "running" and "test_" in c["command"] for c in s["commands"]),
        timeout=LONG,
    )
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert run(repo, "branch", "--list", "koloni/*") == "" and len(worktrees(repo)) == 1
    said = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert any("its branch koloni/fix was deleted" in one for one in said), said


def test_stop_while_a_card_waits_with_no_secret_keeps_the_branch(make_client, wait_run, repo):
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), text("A done")],
        permission_mode="auto_edit",
    )
    card(client, cid)
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    wait_run(client, cid, run_id, timeout=LONG)
    assert run(repo, "branch", "--list", "koloni/*").strip() == "koloni/fix"
    assert run(repo, "show", "koloni/fix:lines.txt").split("\n")[1] == "TWO-agent"
    assert lines(repo)[1] == "two"


def test_asked_an_agent_resolves_the_conflicts_on_the_card_and_the_merge_takes_its_resolution(
    make_client, wait_run, repo
):
    client, cid, run_id = clashing(make_client, repo, RESOLVING, permission_mode="auto_edit")
    merge = card(client, cid)
    assert merge["branch"]["conflicts"] == ["lines.txt"] and merge["branch"]["resolve"]
    assert client.post(f"/api/merges/{merge['id']}/resolve").status_code == 200
    merge = until(
        client,
        cid,
        lambda s: (
            s["merges"][0]["branch"]["conflicts"] == [] and s["merges"][0]["status"] == "pending"
        ),
        timeout=LONG,
    )["merges"][0]
    assert merge["branch"]["note"] is None and "resolve" not in merge["branch"]
    assert [(f["path"], f["state"]) for f in merge["files"]] == [("lines.txt", "ready")]
    assert lines(repo)[1] == "TWO-user"  # (nothing merged before the user's yes)
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    assert lines(repo)[1] == "TWO-both" and run(repo, "branch", "--list", "koloni/*") == ""
    assert " " not in run(repo, "log", "-1", "--format=%P")  # (still one commit: a squash)


def test_a_resolution_that_leaves_the_marks_is_undone_and_the_card_stays(
    make_client, wait_run, repo
):
    client, cid, run_id = clashing(
        make_client, repo, [text("I could not")], permission_mode="auto_edit"
    )
    merge = card(client, cid)
    sha = run(repo, "rev-parse", "koloni/fix")
    assert client.post(f"/api/merges/{merge['id']}/resolve").status_code == 200
    merge = until(
        client,
        cid,
        lambda s: (s["merges"][0]["branch"]["note"] or "").startswith("Coder"),
        timeout=LONG,
    )["merges"][0]
    assert "could not put the conflicts together" in merge["branch"]["note"]
    assert merge["status"] == "pending" and merge["branch"]["conflicts"] == ["lines.txt"]
    assert run(repo, "rev-parse", "koloni/fix") == sha  # (back where it was)
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
    assert lines(repo)[1] == "TWO-user"


def test_at_full_auto_an_agent_resolves_the_conflicts_by_itself_and_the_user_sees_it_first(
    make_client, wait_run, repo
):
    client, cid, run_id = clashing(
        make_client, repo, RESOLVING, tests=[own_test("TWO")], project=root_runs()
    )
    # (A resolution may drop lines of the user's own commit: a card, even where the check passed.)
    merge = until(
        client,
        cid,
        lambda s: (
            [m["status"] for m in s["merges"]] == ["pending"]
            and s["merges"][0]["branch"]["conflicts"] == []
        ),
        timeout=LONG,
    )["merges"][0]
    assert merge["check"]["state"] == "passed" and lines(repo)[1] == "TWO-user"
    assert client.post(f"/api/merges/{merge['id']}/approve", json={"shown": {}}).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["check"]["state"] == "passed"
    assert lines(repo)[1] == "TWO-both" and run(repo, "branch", "--list", "koloni/*") == ""


def test_a_clash_with_no_marked_lines_is_not_an_agents_and_the_users_deletion_stands(
    make_client, wait_run, repo
):
    held = Gate()
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), held.step(text("A done")), *RESOLVING],
        permission_mode="auto_edit",
    )
    held.wait_partial()
    run(repo, "rm", "-q", "lines.txt")
    run(repo, "commit", "-qm", "user deletes it")
    held.release()
    merge = card(client, cid)
    assert merge["branch"]["conflicts"] == ["lines.txt"] and merge["branch"]["resolve"]
    sha = run(repo, "rev-parse", "koloni/fix")
    assert client.post(f"/api/merges/{merge['id']}/resolve").status_code == 200
    merge = until(
        client,
        cid,
        lambda s: "no text lines" in (s["merges"][0]["branch"]["note"] or ""),
        timeout=LONG,
    )["merges"][0]
    assert merge["status"] == "pending" and run(repo, "rev-parse", "koloni/fix") == sha
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
    assert not (repo / "lines.txt").exists()


def test_resolve_is_refused_where_nothing_clashes(make_client, wait_run, repo):
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), text("A done")],
        permission_mode="auto_edit",
    )
    merge = card(client, cid)
    assert "resolve" not in merge["branch"]
    assert client.post(f"/api/merges/{merge['id']}/resolve").status_code == 409
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)


def test_with_pull_requests_set_full_auto_opens_one_unasked_and_never_merges(
    make_client, wait_run, repo, github
):
    bare, log = github
    client, cid, run_id = pr_run(
        make_client, repo, lambda: pushed_main(repo), tests=[own_test("TWO-agent")]
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["commit"]["state"] == "pull_request" and merge["check"]["state"] == "passed"
    assert lines(repo)[1] == "two" and run(bare, "rev-parse", "refs/heads/koloni/fix")
    assert [m["content"] for m in snap["messages"] if m["role"] == "landed"] == [
        "Sent as a pull request: https://github.com/owner/repo/pull/7."
    ]  # (B-205)


def test_the_users_own_commits_not_on_origin_never_go_up_with_a_pull_request(
    make_client, wait_run, repo, github
):
    bare, log = github
    client, cid, run_id = pr_run(make_client, repo, lambda: None)  # (main not pushed)
    # (At Full auto too, asked first: the user's commits not on origin - its push address here.)
    merge = until(
        client,
        cid,
        lambda s: (
            "not on origin yet" in ((s["merges"] or [{}])[0].get("branch") or {}).get("note", "")
            or ""
        ),
        timeout=LONG,
    )["merges"][0]
    assert client.post(f"/api/merges/{merge['id']}/approve", json={"shown": {}}).status_code == 200
    merge = until(
        client,
        cid,
        lambda s: (
            "push main first" in ((s["merges"] or [{}])[0].get("branch") or {}).get("note", "")
            or ""
        ),
        timeout=LONG,
    )["merges"][0]
    assert run(bare, "for-each-ref") == ""
    pushed_main(repo)
    assert client.post(f"/api/merges/{merge['id']}/approve", json={"shown": {}}).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["merges"][0]["commit"]["state"] == "pull_request"


def test_a_pull_request_that_failed_after_its_push_is_opened_again_without_a_second_push(
    make_client, wait_run, repo, github, tmp_path, monkeypatch
):
    bare, log = github
    once = tmp_path / "fail-once"
    once.write_text("x")
    monkeypatch.setenv("FAKE_GH_FAIL_ONCE", str(once))
    client, cid, run_id = pr_run(make_client, repo, lambda: pushed_main(repo))
    merge = card(client, cid)
    assert "was pushed to origin, but gh pr create failed" in merge["branch"]["note"]
    sha = run(bare, "rev-parse", "refs/heads/koloni/fix")
    assert client.post(f"/api/merges/{merge['id']}/approve", json={"shown": {}}).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["commit"]["state"] == "pull_request" and merge["commit"]["sha"] == sha
    assert len([one for one in gh_calls(log) if one[:2] == ["pr", "create"]]) == 2


def test_a_go_on_turned_down_on_its_card_leaves_no_branch_waiting_for_it(
    make_client, wait_run, repo
):
    client, cid, first = on_branch(
        make_client, repo, [*STOP_ON_BRANCH], then=[text("stopped"), GO_ON]
    )
    wait_run(client, cid, first, timeout=LONG)
    assert (
        client.patch(f"/api/conversations/{cid}", json={"spawn_approval": "always"}).status_code
        == 200
    )
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()[
        "run"
    ]["id"]
    snap = until(
        client, cid, lambda s: any(a["status"] == "proposed" for a in s["agents"]), timeout=LONG
    )
    (child,) = [a for a in snap["agents"] if a["status"] == "proposed"]
    runner = client.app.state.runner
    assert runner._on_branch[child["id"]] == "koloni/fix"
    assert client.post(f"/api/agents/{child['id']}/reject").status_code == 200
    wait_run(client, cid, second, timeout=LONG)
    assert child["id"] not in runner._on_branch and child["id"] not in runner._left_on


def test_told_to_go_on_where_its_branch_is_checked_out_elsewhere_an_agent_gets_a_copy(
    make_client, wait_run, repo, tmp_path
):
    held = Gate()
    models: list = []
    client, cid, run_id = on_branch(
        keeping(make_client, models),
        repo,
        [
            *STOP_ON_BRANCH,
            step(edit("two", "TWO-fresh", "e2")),
            text("done"),
            step(edit("TWO-fresh", "TWO-third", "e3")),
            text("third"),
        ],
        then=[held.step(GO_ON), text("first"), GO_ON],
    )
    held.wait_partial()
    run(repo, "worktree", "add", str(tmp_path / "elsewhere"), "koloni/fix")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    ((_status, said),) = calls(snap, "Lead", "message_agent")
    assert "its branch koloni/fix could not be opened again" in said
    assert lines(repo)[1] == "TWO-fresh"
    # (The branch keeps its work: KOLONİ never deletes a branch it could not open.)
    assert run(repo, "show", "koloni/fix:lines.txt").splitlines()[1] == "TWO-agent"
    assert "its branch koloni/fix could not be opened again" in told(models[0])[-2][0]
    # (On record apart from `on_branch`, which the git map reads as the team on it.)
    coder = next(a for a in snap["agents"] if a["role_name"] == "Coder")
    assert "on_branch" not in coder["copy"]
    with client.app.state.session_factory() as session:
        record = session.get_one(Agent, coder["id"]).copy
    assert record["left_on"] == "koloni/fix" and record["start"][0] == "main" and record["tip"]
    # Its work went in from that copy: a later go-on, the branch free again, does not open the old
    # half-done branch over it - the agent is told, and goes on from the project.
    run(repo, "worktree", "remove", "--force", str(tmp_path / "elsewhere"))
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()[
        "run"
    ]["id"]
    snap = wait_run(client, cid, second, timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["applied", "applied"]
    assert lines(repo)[1] == "TWO-third"
    assert told(models[0])[-1][-1] == (
        "You are not going on on your branch: its work went in from a copy since, not from its "
        "branch koloni/fix. You work from the project as it is now: read each file "
        "again before you change it."
    )


def test_gone_on_with_where_its_branch_is_gone_the_agent_is_told_before_its_first_step(
    make_client, wait_run, repo
):
    models: list = []
    client, cid, first = on_branch(
        keeping(make_client, models),
        repo,
        [*STOP_ON_BRANCH, step(edit("two", "TWO-fresh", "e2")), text("done")],
        then=[text("stopped"), GO_ON],
    )
    wait_run(client, cid, first, timeout=LONG)
    run(repo, "branch", "-D", "koloni/fix")
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()[
        "run"
    ]["id"]
    snap = wait_run(client, cid, second, timeout=LONG)
    assert snap["merges"][-1]["status"] == "applied" and lines(repo)[1] == "TWO-fresh"
    words = (
        "You are not going on on your branch: there is no branch koloni/fix any more: merged "
        "or deleted. You work from the project as it is now: read each file "
        "again before you change it."
    )
    assert told(models[0])[-2:] == [[words]] * 2
    # (Where it stopped, before the go-on - not moved to the end at each step.)
    said = [str(m.get("content")) for m in models[0].calls_of["Coder"][-1]]
    assert said[said.index(words) + 1].endswith("go on")
