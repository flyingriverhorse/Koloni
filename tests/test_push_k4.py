"""k-push-4 (the second session's F706, live with Codex astra / luna, judge haiku): the push
question's facts made true and shown. G117: the branch the answer began on is in hand by its name,
a rewrite in it a fact of its own (`push_judge.rewritten`); G118: what a force push dropped is said
on its Decided for you row and in KOLONİ's line at the answer's end; G120: a push asked with `-u`
or the git tool's `publish` sets the branch's upstream (`push_judge.set_upstream`), and the
answer's next push is not held for it; G119: a finished sub-agent told to go on pushes from its
branch's worktree. Real git, a bare origin beside the project; the judge's stand-in is
`measured`'s."""

import pytest

from app.db.models import now
from app.judge import push_ask, push_judge
from app.judge.push_judge import at_start
from app.nights import decisions
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_full_auto_judge_classes import looked, measured  # noqa: F401  (a fixture)
from tests.test_push_judge import (  # noqa: F401  (a fixture)
    BRANCH,
    commit,
    git,
    pushed,
    sent_on_word,
)
from tests.test_push_leave import asked_of, day, row_of
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]


def test_a_force_push_that_did_not_end_well_says_what_it_drops_if_it_went():
    # (k-push-4 G118: the row of a force push says what it dropped of the remote's branch - of one
    # that did not end well, what it dropped if it went)
    drops = {"at": "a1", "count": 2, "commits": ["theirs", "older"]}
    push = {"branch": "main", "to": "main", "remote": "origin", "force": True, "drops": drops}
    push |= {"at_remote": "a1"}
    record = {"kind": "risk", "verdict": "fine", "quote": "Force push main.", "push": push}
    row = decisions._pushed_row("c1", record, decisions.utc(now()), ("c", "chat"), ("killed", None))
    assert row.what.startswith(
        "A push of main to origin (force): if it went, it dropped 2 commits origin's main held, "
        "newest first: 'theirs', 'older' - on KOLONİ's judge's reading"
    ), row.what


def upstream_of(project, branch=BRANCH):
    return [git(project, "config", f"branch.{branch}.{key}") for key in ("remote", "merge")]


@pytest.mark.parametrize("by", ["git tool", "typed"])
def test_a_push_asked_with_u_sets_the_upstream_and_the_next_push_still_goes(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    by,
):
    # (k-push-4 G120, live: KOLONİ's own push sends a commit, so git set no upstream - 4 of 4 runs,
    # and a model told the user "set it to track the remote branch". Now KOLONİ sets it, says so,
    # and the answer's next push is not held for git's settings having changed)
    first = (
        step(call("git", {"action": "push", "publish": True}, "g1"))
        if by == "git tool"
        else cmd(f"git push -u origin {BRANCH}")
    )
    again = step(call("git", {"action": "push"}, "g2")) if by == "git tool" else cmd("git push")
    client, lead, _judged, executor = measured(
        [first, again, text("done")], [day("yes", "Push it.", standing=True)] * 2, [Script([])]
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    one, two = wait_run(client, cid, run_id, 30)["commands"]
    assert (one["status"], two["status"]) == ("exited", "exited"), (one, two)
    assert executor.started == [] and sent_on_word(pushed)
    assert upstream_of(pushed) == ["origin", f"refs/heads/{BRANCH}"]
    told = push_judge.UPSTREAM_SET.format(branch=BRANCH, remote="origin")
    assert lead.calls[1][-1]["content"].endswith("\n" + told), lead.calls[1][-1]["content"]
    assert told not in lead.calls[2][-1]["content"]  # (the second line asked none)
    assert git(pushed, "status", "-sb").startswith(f"## {BRANCH}...origin/{BRANCH}")


def test_an_upstream_is_set_only_on_origin_and_is_no_part_of_gits_settings_looked_at(pushed):  # noqa: F811
    # (one on another remote would hold the branch's later pushes to origin: said, not set)
    before = push_judge.config_digest(pushed)
    seen = {"root": str(pushed), "branch": BRANCH, "to": BRANCH, "remote": "origin"}
    assert push_judge.set_upstream(seen) == push_judge.UPSTREAM_SET.format(
        branch=BRANCH, remote="origin"
    )
    assert push_judge.config_digest(pushed) == before  # (`at_start`'s look: nothing held by it)
    git(pushed, "config", "core.hooksPath", "elsewhere")
    assert push_judge.config_digest(pushed) != before
    mirror = {**seen, "remote": "mirror", "branch": "x", "to": "x"}
    assert push_judge.set_upstream(mirror) == push_judge.NO_UPSTREAM.format(
        why=push_judge.UPSTREAM_ELSEWHERE.format(remote="mirror")
    )
    other = push_judge.set_upstream({**seen, "to": "main"})
    assert other == "No upstream was set for the branch: it sent no branch under its own name."
    assert push_judge.asks_upstream(f"git push --set-upstream origin {BRANCH}")
    assert not push_judge.asks_upstream(f"git push origin {BRANCH}")
    assert not push_judge.asks_upstream("git push -u origin HEAD")  # (a line KOLONİ does not read)


REWORD = "Reword that commit's message to 'feat: add lastWord' and force push the branch."


def test_the_branch_reworded_in_the_answer_is_in_hand_and_its_force_push_goes(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (k-push-4 G117, live: the agent amends, then force pushes the branch the answer began on -
    # it was said "in hand: no ... it holds other work", and 3 judges in 4 said no. By its name it
    # is in hand; that it was rewritten, and what that drops from origin, are facts of their own)
    git(pushed, "push", "-q", "origin", BRANCH)
    client, _lead, judged, executor = measured(
        [cmd(f"git push --force-with-lease origin {BRANCH}"), text("x")],
        [day("yes", REWORD, named=["force"])],
        [Script([])],
    )
    runner = client.app.state.runner
    real = runner._push_takes

    async def reworded(ctx, *args, **kwargs):  # (as the agent's amend would have left it)
        git(pushed, "commit", "-q", "--amend", "-m", "feat: add lastWord")
        monkeypatch.setattr(runner, "_push_takes", real)
        return await real(ctx, *args, **kwargs)

    monkeypatch.setattr(runner, "_push_takes", reworded)
    pid, cid, run_id = go(client, pushed, REWORD)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and executor.started == [] and sent_on_word(pushed), ran
    (asked,) = asked_of(judged)[1]
    assert push_ask.IN_HAND.format(began=f' ("{BRANCH}")') in asked, asked
    assert "\n" + push_ask.REWRITTEN.format(dropped="1 commit", verb="is") + "\n" in asked, asked
    assert push_ask.NOT_IN_HAND.split(" - ")[0] not in asked
    # (G118: what it drops is shown to the judge, and once it went, said on its row and in the chat)
    assert (
        '\nit drops 1 commit the remote\'s "feature/login" holds and this push does not (as this '
        'repository last fetched it), newest first: ["login"]\n'
    ) in asked, asked
    dropped = "it dropped 1 commit origin's feature/login held: 'login'"
    what = row_of(client, pid, ran["id"]).what
    assert what.startswith(f"Pushed {BRANCH} to origin (force): {dropped} - on KOLONİ's"), what
    snap = client.get(f"/api/conversations/{cid}").json()
    lines = [one["content"] for one in snap["messages"] if one["role"] == "koloni"]
    assert lines == [f"Force pushed {BRANCH} to origin: {dropped}."], lines


def test_a_force_push_where_origin_deleted_the_branch_says_nothing_dropped(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    # (this repository's ref of origin's branch is stale - origin deleted it after a merge, say:
    # what that ref held was never dropped, and no line says so)
    git(pushed, "push", "-q", "origin", BRANCH)
    git(pushed.parent / "origin.git", "branch", "-D", BRANCH)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    client, _lead, _judged, _executor = measured(
        [cmd(f"git push --force-with-lease origin {BRANCH}"), text("x")],
        [day("yes", "Force push it.", named=["force"])],
        [Script([])],
    )
    pid, cid, run_id = go(client, pushed, "Force push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and sent_on_word(pushed), ran
    record = looked(client, ran["id"])
    assert record["push"]["drops"]["count"] == 1, record  # (the stale ref's count)
    assert "dropped" not in row_of(client, pid, ran["id"]).what
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [one for one in snap["messages"] if one["role"] == "koloni"] == []


def test_rewritten_says_what_a_branch_lost_and_whose_work_it_holds_now(pushed):
    # (k-push-4 G117: an amend - one commit no longer on it, nothing of another branch's; a
    # re-point onto other work - that branch named; a tip that holds the start - no fact)
    git(pushed, "branch", "release", "main")
    git(pushed, "switch", "-q", "release")
    commit(pushed, "notes.md", "2.0\n", "release: 2.0 notes")
    git(pushed, "switch", "-q", BRANCH)
    start, tips = git(pushed, "rev-parse", "HEAD"), at_start(pushed)["tips"]
    commit(pushed, "more.py", "x = 1\n", "more")
    assert (
        push_judge.rewritten(pushed, BRANCH, start, git(pushed, "rev-parse", "HEAD"), tips) is None
    )
    git(pushed, "reset", "-q", "--hard", start)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    amended = git(pushed, "rev-parse", "HEAD")
    assert push_judge.rewritten(pushed, BRANCH, start, amended, tips) == {
        "dropped": 1,
        "brought": [],
    }
    git(pushed, "switch", "-q", "-C", BRANCH, "release")  # (the same name, other work)
    again = git(pushed, "rev-parse", "HEAD")
    assert push_judge.rewritten(pushed, BRANCH, start, again, tips) == {
        "dropped": 1,
        "brought": ["release"],
    }


def test_a_finished_agent_told_to_go_on_pushes_from_its_branchs_worktree(
    make_client, wait_run, project_dir, monkeypatch
):
    # (k-push-4 G119, live: a sub-agent that had finished, continued with message_agent, goes on
    # in its waiting branch's worktree - `_waiting_back` - and its plain push was refused "a copy of
    # the files, not a git worktree": that copy kept no record of what a push goes by. It is its
    # branch's worktree: its push is asked as any worktree's is)
    from app.agent.ctx import Ctx
    from tests.test_spawn import call, step
    from tests.test_take_in_branch import finished
    from tests.test_take_in_scenarios import edit
    from tests.test_take_in_tool import again, model_of

    coder = [
        step(edit("two", "TWO-agent")),
        text("done"),
        step(edit("three", "THREE-agent", id="e2")),
        text("done again"),
    ]
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("waits")], coder=coder)
    runner, given = client.app.state.runner, {}
    real = runner._waiting_back

    def back(target, earlier):
        went = real(target, earlier)
        given["copy"], given["owner"] = runner._copies.get(target.agent_id), target.agent_id
        return went

    monkeypatch.setattr(runner, "_waiting_back", back)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model_of(client).by_agent["Lead"] += [go_on, text("ok")]
    again(client, cid, "line three too", wait_run)
    copy = given["copy"]
    assert copy is not None and copy.branch and copy.push_at is not None, copy
    owner = given["owner"]
    monkeypatch.setattr(runner, "_works_in", lambda _ctx: owner)
    monkeypatch.setitem(runner._copies, owner, copy)
    ctx = Ctx(
        run_id="r", cid=cid, root=str(project_dir), agent_id=owner, role="Coder", tools=(), depth=1
    )
    assert runner._push_held(ctx, False) == ""
    # (and a push from it is read there, as any worktree's: never "a copy of the files")
    from functools import partial

    from app.agent.risk_judge_mixin import COPY_NO_GIT
    from app.shell.commands import harms

    judged = partial(runner._risk_judged, exempt=False, cli=False)
    found = (harms("git push", False), None)
    _why, record = client.portal.call(judged, ctx, "git push", ".", copy.root, found)
    assert record.get("why") != COPY_NO_GIT, record
