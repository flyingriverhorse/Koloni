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
    LEFT_ON_BRANCH,
    SENT,
    WAITS,
)
from app.judge import masking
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


@pytest.mark.parametrize("mode", ["auto_edit", "full_auto"])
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
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("sent")]
    run_id = said_later(client, cid, "open a pull request for it")
    snap = wait_status(client, cid, "waiting_approval")
    asked = snap["commands"][-1]
    assert (asked["command"], asked["status"]) == ("git push origin koloni/fix", "proposed")
    assert git(bare, "branch", "--list") == "main" and gh_calls(log) == []  # (nothing went up)
    client.post(f"/api/commands/{asked['id']}/approve", json={})
    snap = wait_status(client, cid, "waiting_approval")
    asked = snap["commands"][-1]
    assert asked["command"] == "gh pr create --head koloni/fix --base main"
    assert git(bare, "branch", "--list") == "main" and gh_calls(log) == []
    client.post(f"/api/commands/{asked['id']}/approve", json={})
    snap = wait_run(client, cid, run_id, timeout=LONG)
    url = "https://github.com/owner/repo/pull/7"
    told = SENT.format(url=url, branch="koloni/fix", into="main")
    assert result_of(model_of(client), "t") == told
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
    from app.agent.words import ASKED_AT_EVERY_LEVEL, STEERS_NOTE
    from app.workspace import NOT_WRITTEN_UNATTENDED
    from tests.test_claim_scenarios import write

    coder = [step(write("AGENTS.md", "x\n", "w"), write(".claude/settings.json", "{}\n", "w2"))]
    client, _cid, snap = finished(
        make_client,
        wait_run,
        project_dir,
        [text("it waits")],
        coder=[*coder, text("done")],
        permission_mode="auto_edit",
    )
    notes = {one["path"]: one["note"] for one in card(snap)["files"]}
    what = NOT_WRITTEN_UNATTENDED["agents.md"]
    assert notes["AGENTS.md"] == STEERS_NOTE.format(name="agents.md", what=what), notes
    assert notes[".claude/settings.json"] == ASKED_AT_EVERY_LEVEL.format(name=".claude"), notes


def test_a_pull_request_the_cards_own_question_holds_waits_at_every_call(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """Origin lacks the user's own commit (no `pushed_main`): the card says so once and the
    user's next click goes; take_in's is told so at every call - after both its cards were Run,
    nothing went up (the push's asking comes first: `_pr_now` reaches origin)."""
    from tests.test_dal_takim import gh_calls

    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    for n in (1, 2):
        model_of(client).by_agent["Lead"] += [take("pull_request", id=f"p{n}"), text("waits")]
        run_id = said_later(client, cid, "open a pull request for it")
        for _line in (1, 2):
            asked = wait_status(client, cid, "waiting_approval")["commands"][-1]
            client.post(f"/api/commands/{asked['id']}/approve", json={})
        snap = wait_run(client, cid, run_id, timeout=LONG)
        assert result_of(model_of(client), f"p{n}").startswith("WAITS: "), n
    assert git(bare, "branch", "--list") == ""  # (gh was asked whether it can - never to open)
    assert not [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert card(snap)["status"] == "kept"
