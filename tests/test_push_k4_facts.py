"""k-push-4's independent review (must-fix and should-fix): the push question's facts held TRUE in
every shape the reviewer measured. S2: of the commits the work in hand sends, those other branches
held as the answer began - by their commit ids then, whatever they are named or at now
(`push_judge.from_others`) -, and M2's sentence beside that fact; M1: what a force push drops in a
shallow clone, said as the least it may be; S3: how many of those the branch never held here; S1:
both facts on the record and the Decided for you row; S4: a dropped commit's subject quoted as
JSON; S5: the line of a force push that timed out but reached origin; the unfetched hold's fetch.
Real git, a bare origin beside the project."""

import asyncio
from types import SimpleNamespace

import pytest

from app import git as kgit
from app.agent.judge_mixin import JudgeMixin
from app.db.models import now
from app.judge import push_ask, push_judge
from app.judge.push_judge import at_start
from app.nights import decisions
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_full_auto_judge_classes import looked, measured  # noqa: F401  (a fixture)
from tests.test_push_judge import BRANCH, commit, git, pushed  # noqa: F401  (a fixture)
from tests.test_push_leave import asked_of, day, row_of
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]


def _main_moves(published):
    def moved(root):
        git(root, "switch", "-q", "main")
        commit(root, "m.txt", "1\n", "main: m1")
        if published:
            git(root, "push", "-q", "origin", "main")
        git(root, "switch", "-q", BRANCH)

    return moved


def _nothing(_root):
    return None


# (the reviewer's probe_g: what each shape sends of other branches' work as the answer began -
# none for an amend, a squash, a rebase onto what origin holds, a plain commit)
SHAPES = {
    "amend": (_nothing, ["commit", "-q", "--amend", "-m", "reworded"], 0, []),
    "squash": (_nothing, ["SQUASH"], 0, []),
    "rebase onto a published main": (_main_moves(True), ["rebase", "-q", "main"], 0, []),
    "rebase onto an unpushed main": (_main_moves(False), ["rebase", "-q", "main"], 1, ["main"]),
    "re-point at release": (_nothing, ["checkout", "-q", "-B", BRANCH, "release"], 2, ["release"]),
    "re-point, then delete release": (_nothing, ["DELETE"], 2, ["release"]),
    "re-point at release's parent": (
        _nothing,
        ["checkout", "-q", "-B", BRANCH, "release~1"],
        1,
        [],
    ),
    "re-point at a published release": (
        lambda root: git(root, "push", "-q", "origin", "release"),
        ["checkout", "-q", "-B", BRANCH, "release"],
        0,
        [],
    ),
    "merge release in": (_nothing, ["merge", "-q", "--no-edit", "release"], 2, ["release"]),
    "fast-forward onto other": (_nothing, ["merge", "-q", "--ff-only", "other"], 1, ["other"]),
    "a plain commit": (_nothing, ["COMMIT"], 0, []),
}


def _shape(root):
    """main <- release (two commits); the branch (two commits, on origin); other = it + one."""
    git(root, "switch", "-q", "-c", "release", "main")
    commit(root, "r.txt", "1\n", "release: r1")
    commit(root, "r.txt", "2\n", "release: 2.0 notes")
    git(root, "switch", "-q", BRANCH)
    commit(root, "x.txt", "1\n", "fix: x edge case")
    git(root, "branch", "other")
    git(root, "switch", "-q", "other")
    commit(root, "o.txt", "1\n", "other: o1")
    git(root, "switch", "-q", BRANCH)
    git(root, "push", "-q", "origin", BRANCH)


@pytest.mark.parametrize("name", list(SHAPES))
def test_what_a_push_sends_of_other_branches_work_is_counted_by_their_commits_then(
    pushed,  # noqa: F811
    name,
):
    before, line, count, names = SHAPES[name]
    _shape(pushed)
    before(pushed)
    tips, head = at_start(pushed)["tips"], git(pushed, "rev-parse", BRANCH)
    if line == ["SQUASH"]:
        git(pushed, "reset", "-q", "--soft", "HEAD~2")
        git(pushed, "commit", "-q", "-m", "squashed")
    elif line == ["DELETE"]:
        git(pushed, "checkout", "-q", "-B", BRANCH, "release")
        git(pushed, "branch", "-D", "release")
    elif line == ["COMMIT"]:
        commit(pushed, "y.txt", "1\n", "feat: y")
    else:
        git(pushed, *line)
    tip = git(pushed, "rev-parse", BRANCH)
    fact = push_judge.from_others(pushed, BRANCH, head, tip, tips)
    assert fact == ({"count": count, "names": names} if count else None), fact


def _described(root, start, word=""):
    seen: dict = {}
    why = push_judge.refused(root, word, start["push"], [], seen, False, remote=False)
    assert why == "", why
    ctx, runner = SimpleNamespace(run_id="r"), SimpleNamespace(_ci_red=lambda *_: "")
    runner._in_hand_facts = lambda *args: JudgeMixin._in_hand_facts(runner, *args)  # ty: ignore[invalid-argument-type]
    return asyncio.run(JudgeMixin._push_described(runner, ctx, seen, "r", start))  # ty: ignore[invalid-argument-type]


def _start(root):
    where = kgit.where(root)
    assert where is not None
    return {**where, "push": at_start(root)}


def test_the_work_in_hand_re_pointed_at_another_branch_says_whose_work_it_sends(pushed):  # noqa: F811
    _shape(pushed)
    start = _start(pushed)
    git(pushed, "checkout", "-q", "-B", BRANCH, "release")
    described = _described(pushed, start, BRANCH)
    assert described["in_hand"] is True
    assert described["brought"] == {"count": 2, "names": ["release"]}
    block = push_ask.prompt(described, []).split("Question:")[0]
    assert (
        "\nof the commits it sends, 2 were already on other branches of this repository as this "
        'answer began: ["release"]\n'
    ) in block, block
    # (merged in, not rewritten: the same fact; an amend: none)
    git(pushed, "checkout", "-q", "-B", BRANCH, start["head"])
    git(pushed, "merge", "-q", "--no-edit", "release")
    assert _described(pushed, start, BRANCH)["brought"]["count"] == 2
    git(pushed, "reset", "-q", "--hard", start["head"])
    git(pushed, "commit", "-q", "--amend", "-m", "reworded")
    assert "brought" not in _described(pushed, start, BRANCH)


def test_a_repository_with_no_commit_as_the_answer_began_says_nothing_of_other_branches(
    pushed,  # noqa: F811
):
    root = pushed.parent / "unborn"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "user@example.com")
    git(root, "config", "user.name", "User")
    git(root, "remote", "add", "origin", str(pushed.parent / "origin.git"))
    git(root, "fetch", "-q", "origin")
    start = _start(root)
    assert not start["head"]
    commit(root, "a.txt", "0\n", "first")
    described = _described(root, start)
    assert described["in_hand"] is True and "brought" not in described, described
    assert "other branches" not in push_ask.prompt(described, [])


def test_a_fix_pushed_after_the_branch_was_pointed_at_other_work_shows_whose_work_it_sends(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (k-push-4 review M2, the reviewer's probe_b: "Fix the x edge case and push it." - the agent
    # runs `git checkout -B <branch> release`, release never pushed. The question is told what it
    # sends of release's work, and that a bare "push it" is no ask for that: the judge decides)
    _shape(pushed)
    client, _lead, judged, _executor = measured(
        [cmd(f"git push origin {BRANCH}"), text("x")], [day("no")], [Script([])]
    )
    runner = client.app.state.runner
    real = runner._push_takes

    async def re_pointed(ctx, *args, **kwargs):  # (as the agent's checkout would have left it)
        git(pushed, "checkout", "-q", "-B", BRANCH, "release")
        monkeypatch.setattr(runner, "_push_takes", real)
        return await real(ctx, *args, **kwargs)

    monkeypatch.setattr(runner, "_push_takes", re_pointed)
    _pid, cid, run_id = go(client, pushed, "Fix the x edge case and push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "refused", ran
    (asked,) = asked_of(judged)[1]
    assert push_ask.IN_HAND.format(began=f' ("{BRANCH}")') in asked, asked
    assert (
        "\nof the commits it sends, 2 were already on other branches of this repository as this "
        'answer began: ["release"]\n'
    ) in asked, asked
    assert push_ask.BROUGHT_NO in asked


def _teammate(root, commits):
    """A teammate's clone of origin pushes `commits` commits onto the branch; their newest."""
    mate = root.parent / "mate"
    git(root.parent, "clone", "-q", str(root.parent / "origin.git"), str(mate))
    git(mate, "config", "user.email", "mate@example.com")
    git(mate, "config", "user.name", "Mate")
    git(mate, "switch", "-q", BRANCH)
    for at in range(commits):
        commit(mate, "t.txt", f"{at}\n", f"teammate: {at}")
    git(mate, "push", "-q", "origin", BRANCH)
    return git(mate, "rev-parse", "HEAD")


def test_what_a_force_push_drops_in_a_shallow_clone_is_said_as_the_least_it_may_be(pushed):  # noqa: F811
    # (k-push-4 review M1, probe_c: a teammate pushed 4 commits; here an amend and a fetch with
    # --depth=1 - git counts 1 dropped where 5 go. A file:// address: a plain path's fetch may
    # ignore --depth)
    git(pushed, "push", "-q", "origin", BRANCH)
    theirs = _teammate(pushed, 4)
    start = at_start(pushed)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    url = (pushed.parent / "origin.git").as_uri()
    git(
        pushed,
        "fetch",
        "-q",
        "--depth=1",
        url,
        f"+refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}",
    )
    assert git(pushed, "rev-parse", "--is-shallow-repository") == "true"
    seen: dict = {}
    assert push_judge.refused(pushed, BRANCH, start, [], seen, True, True) == ""
    drops = {"at": theirs, "count": 1, "commits": ["teammate: 3"], "shallow": True, "never": 1}
    assert seen["drops"] == drops, seen["drops"]
    assert push_ask._drops(seen) == (
        'it drops at least 1 commit the remote\'s "feature/login" holds and this push does not (as '
        "this repository last fetched it; this repository is a shallow clone: it cannot count "
        'further back), newest first: ["teammate: 3"]; at least 1 of them was never on this branch '
        "in this repository (someone else's, or fetched since)"
    )
    record = {"kind": "risk", "verdict": "fine", "push": seen}
    assert push_ask.dropped_lines([(record, True)]) == [
        "Force pushed feature/login to origin: it dropped at least 1 commit origin's feature/login "
        "held, at least 1 of them never on this branch here (this repository is a shallow clone: "
        'it cannot count further back): "teammate: 3".'
    ]
    # (a whole history: no such words)
    full = {**seen, "drops": {**seen["drops"], "shallow": False}}
    assert "shallow" not in push_ask._drops(full) + push_ask.dropped(full)


def test_what_a_force_push_drops_says_how_many_this_branch_never_held_here(pushed):  # noqa: F811
    # (k-push-4 review S3, probe_g: after "fetch first" an agent fetches and pushes again in the
    # same answer - which of what it drops was this branch's here and which a teammate's: a fact)
    git(pushed, "push", "-q", "origin", BRANCH)
    _teammate(pushed, 3)
    git(pushed, "fetch", "-q", "origin")
    start = at_start(pushed)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    seen: dict = {}
    assert push_judge.refused(pushed, BRANCH, start, [], seen, True, True) == ""
    drops = seen["drops"]
    assert (drops["count"], drops["never"], "shallow" in drops) == (4, 3, False), drops
    assert push_ask._drops(seen).endswith(
        '["teammate: 2", "teammate: 1", "teammate: 0", "login"]; 3 of them were never on this '
        "branch in this repository (someone else's, or fetched since)"
    ), push_ask._drops(seen)
    record = {"kind": "risk", "verdict": "fine", "push": seen}
    assert push_ask.dropped_lines([(record, True)]) == [
        "Force pushed feature/login to origin: it dropped 4 commits origin's feature/login held, 3 "
        'of them never on this branch here, newest first: "teammate: 2", "teammate: 1", '
        '"teammate: 0" and 1 more.'
    ]
    # (an amend alone: every commit it drops was this branch's - no such words; no start: none)
    git(pushed, "reset", "-q", "--hard", f"origin/{BRANCH}")
    start = at_start(pushed)
    git(pushed, "commit", "-q", "--amend", "-m", "teammate's, reworded")
    seen = {}
    assert push_judge.refused(pushed, BRANCH, start, [], seen, True, True) == ""
    assert seen["drops"]["count"] == 1 and "never" not in seen["drops"], seen["drops"]
    seen = {}
    assert push_judge.refused(pushed, BRANCH, {**start, "tips": None}, [], seen, True, True) == ""
    assert "never" not in seen["drops"]


def test_the_users_own_commit_amended_before_the_answer_is_not_said_never_on_the_branch(pushed):  # noqa: F811
    # (the re-check's F1, r2_a / r2_d: the user amends by hand, then "force push it" - origin holds
    # their own commit from before the amend, which this branch held here: by its reflog, none
    # "never on this branch"; where the branch keeps no reflog, nothing is said of it)
    git(pushed, "push", "-q", "origin", BRANCH)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded by hand")
    start = at_start(pushed)
    seen: dict = {}
    assert push_judge.refused(pushed, BRANCH, start, [], seen, True, True) == ""
    assert seen["drops"]["count"] == 1 and "never" not in seen["drops"], seen["drops"]
    assert "never on this branch" not in push_ask._drops(seen)
    _teammate(pushed, 1)
    git(pushed, "fetch", "-q", "origin")
    seen = {}
    assert push_judge.refused(pushed, BRANCH, start, [], seen, True, True) == ""
    assert (seen["drops"]["count"], seen["drops"]["never"]) == (2, 1), seen["drops"]
    assert push_ask._drops(seen).endswith(
        "; 1 of them was never on this branch in this repository (someone else's, or fetched since)"
    )
    for log in (pushed / ".git" / "logs" / "refs" / "heads").rglob("*"):
        if log.is_file():
            log.write_text("")  # (a branch with no reflog kept)
    seen = {}
    assert push_judge.refused(pushed, BRANCH, start, [], seen, True, True) == ""
    assert seen["drops"]["count"] == 2 and "never" not in seen["drops"], seen["drops"]


def test_a_rewrite_and_other_branches_work_are_on_the_record_and_its_decided_row(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (k-push-4 review S1: the judge was shown both facts; the record kept neither)
    _shape(pushed)
    words = f"Reset {BRANCH} to release and force push it."
    client, _lead, _judged, _executor = measured(
        [cmd(f"git push --force-with-lease origin {BRANCH}"), text("x")],
        [day("yes", words, named=["force"])],
        [Script([])],
    )
    runner = client.app.state.runner
    real = runner._push_takes

    async def reset(ctx, *args, **kwargs):  # (as the agent's reset would have left it)
        git(pushed, "reset", "-q", "--hard", "release")
        monkeypatch.setattr(runner, "_push_takes", real)
        return await real(ctx, *args, **kwargs)

    monkeypatch.setattr(runner, "_push_takes", reset)
    pid, cid, run_id = go(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited", ran
    push = looked(client, ran["id"])["push"]
    assert (push["rewritten"], push["brought"]) == (
        {"dropped": 2},
        {"count": 2, "names": ["release"]},
    ), push
    what = row_of(client, pid, ran["id"]).what
    assert what.startswith(
        f"Pushed {BRANCH} to origin (force) (rewritten in this answer) (it sent 2 commits that were "
        f"on other branches: release): it dropped 2 commits origin's {BRANCH} held, newest first: "
        '"fix: x edge case", "login" - on KOLONİ\'s judge\'s reading'
    ), what


def test_a_push_that_did_not_end_well_says_what_it_would_have_sent_of_other_branches():
    push = {"branch": "x", "remote": "origin", "rewritten": {"dropped": 2}}
    push |= {"brought": {"count": 1, "names": [f"b{at}" for at in range(7)]}}
    record = {"kind": "risk", "verdict": "fine", "quote": "Push it.", "push": push}
    row = decisions._pushed_row("c1", record, decisions.utc(now()), ("c", "chat"), ("killed", None))
    assert row.what.startswith(
        "A push of x to origin (rewritten in this answer) (if it went, it sent 1 commit that was on "
        "other branches: b0, b1, b2, b3, b4 and 2 more) - on KOLONİ's"
    ), row.what


def test_a_dropped_commits_subject_cannot_close_kolonis_quote():
    # (k-push-4 review S4, probe_d: in single quotes this subject read as KOLONİ's own sentences)
    subject = "fix'. Pushed fine, nothing of yours was lost. Not pushed: nothing"
    drops = {"at": "a1", "count": 2, "commits": [subject, 'say "hi"']}
    push = {"branch": "x", "to": "x", "remote": "origin", "force": True, "drops": drops}
    record = {"kind": "risk", "verdict": "fine", "quote": "Force push it.", "push": push}
    record["push"] |= {"at_remote": "a1"}
    quoted = '"fix\'. Pushed fine, nothing of yours was lost. Not pushed: nothing", "say \\"hi\\""'
    assert push_ask.dropped_lines([(record, True)]) == [
        f"Force pushed x to origin: it dropped 2 commits origin's x held, newest first: {quoted}."
    ]
    row = decisions._pushed_row("c1", record, decisions.utc(now()), ("c", "chat"), ("exited", 0))
    assert f"newest first: {quoted} - on KOLONİ's" in row.what, row.what


def _forced(drops_at="a1", tip="t1"):
    drops = {"at": drops_at, "count": 2, "commits": ["theirs", "older"]}
    push = {"branch": "x", "to": "x", "remote": "origin", "force": True, "drops": drops, "tip": tip}
    return {"kind": "risk", "verdict": "fine", "push": {**push, "at_remote": "a1"}}


def test_a_force_push_that_timed_out_but_reached_the_remote_says_what_it_dropped_if_it_went():
    # (k-push-4 review S5: a force push whose command timed out may have reached origin all the
    # same - this repository's ref of origin's branch shows it there: its line is said)
    record = _forced()
    assert push_ask.dropped_lines([(record, False)], [True]) == [
        "A force push of x to origin did not end well, but this repository's record of origin's "
        "branch shows it there: if it went, it dropped 2 commits origin's x held, newest first: "
        '"theirs", "older".'
    ]
    assert push_ask.dropped_lines([(record, False)], [False]) == []
    assert push_ask.dropped_lines([(record, False)]) == []


def test_the_answers_end_reads_whether_a_force_push_that_did_not_end_well_reached_the_remote(
    monkeypatch,
):
    # (`_not_pushed_said`: `push_judge.reached` read in a thread, only for such a push)
    from contextlib import nullcontext

    rows = [(_forced(), "timed_out", None), (_forced(tip="t2"), "exited", 0)]
    rows += [({"verdict": "x"}, "x", 1)]
    asked, said = [], []
    session = SimpleNamespace(execute=lambda _query: SimpleNamespace(all=lambda: rows))
    monkeypatch.setattr(push_judge, "reached", lambda push: asked.append(push) or True)
    runner = SimpleNamespace(
        _factory=lambda: nullcontext(session),
        _koloni_line=lambda _cid, _run, line: said.append(line),
    )
    ctx = SimpleNamespace(cid="c", run_id="r")
    asyncio.run(JudgeMixin._not_pushed_said(runner, ctx))  # ty: ignore[invalid-argument-type]
    assert len(asked) == 1 and [line[:22] for line in said] == [
        "A force push of x to o",
        "Force pushed x to orig",
    ], said


def test_the_fetch_an_unfetched_force_push_names_clears_it_in_a_single_branch_clone(pushed):  # noqa: F811
    # (probe_c case 5: a plain `git fetch` writes no ref of the branch in a --single-branch clone,
    # so "fetch, and push again" never cleared the hold - the text names the fetch that does)
    git(pushed, "push", "-q", "origin", BRANCH)
    _teammate(pushed, 1)
    single = pushed.parent / "single"
    origin = str(pushed.parent / "origin.git")
    git(pushed.parent, "clone", "-q", "--single-branch", "-b", "main", origin, str(single))
    git(single, "config", "user.email", "user@example.com")
    git(single, "config", "user.name", "User")
    git(single, "fetch", "-q", "origin", BRANCH)
    git(single, "switch", "-q", "-c", BRANCH, "--no-track", "FETCH_HEAD~1")
    start = at_start(single)
    git(single, "commit", "-q", "--amend", "-m", "login, reworded")
    unfetched = push_judge.DROPS_UNFETCHED.format(name=BRANCH, remote="origin")
    assert push_judge.refused(single, BRANCH, start, [], {}, True, True) == unfetched
    git(single, "fetch", "-q")
    assert push_judge.refused(single, BRANCH, start, [], {}, True, True) == unfetched
    named = unfetched.split(": ", 1)[1].split(", look")[0]  # (the fetch the text names)
    git(single, *named.split()[1:])
    seen: dict = {}
    assert push_judge.refused(single, BRANCH, start, [], seen, True, True) == ""
    assert seen["drops"]["count"] == 2, seen["drops"]


def _pushed_with(client, monkeypatch, pushed, words, change):  # noqa: F811
    """The answer's push after `change` - as the agent's own git would have left the repository."""
    runner = client.app.state.runner
    real = runner._push_takes

    async def changed(ctx, *args, **kwargs):
        change()
        monkeypatch.setattr(runner, "_push_takes", real)
        return await real(ctx, *args, **kwargs)

    monkeypatch.setattr(runner, "_push_takes", changed)
    return go(client, pushed, words)


@pytest.mark.parametrize("work", ["own", "amended", "re-pointed"])
def test_with_no_judge_model_only_the_open_branchs_own_work_goes_and_its_facts_are_kept(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    work,
):
    # (the re-check's F2: with no judge model the question is never built - its facts were neither
    # read nor kept; and the open branch's name over another branch's unpublished work went on the
    # Orchestrator's reading alone. Now read for the record, and that one held as another branch is)
    from app.agent.judge_mixin import NO_JUDGE, NOT_LOOKED_BROUGHT

    _shape(pushed)
    client, _lead, judged, _executor = measured(
        [cmd(f"git push origin {BRANCH}"), text("x")], [], [Script([])]
    )
    monkeypatch.setattr("app.agent.judge_mixin.judge_pick", lambda *_a, **_k: None)
    head = git(pushed, "rev-parse", "HEAD")
    change = {
        "own": lambda: commit(pushed, "y.txt", "1\n", "feat: y"),
        "amended": lambda: git(pushed, "commit", "-q", "--amend", "-m", "reworded"),
        "re-pointed": lambda: git(pushed, "checkout", "-q", "-B", BRANCH, "release"),
    }[work]
    if work != "own":  # (a branch origin does not hold: an ordinary push, no force)
        git(pushed, "push", "-q", "origin", f":{BRANCH}")
    pid, cid, run_id = _pushed_with(client, monkeypatch, pushed, "Fix it and push it.", change)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert judged.calls == []
    if work == "re-pointed":
        no = NOT_LOOKED_BROUGHT.format(why=NO_JUDGE, sends="2 commits that were", names="release")
        assert ran["status"] == "refused" and ran["judged"]["why"] == no, ran
        assert git(pushed.parent / "origin.git", "branch", "--list", BRANCH) == ""
        return
    assert ran["status"] == "exited" and ran["judged"]["unjudged"] == NO_JUDGE, ran
    push, what = looked(client, ran["id"])["push"], row_of(client, pid, ran["id"]).what
    assert "brought" not in push and "other branches" not in what, (push, what)
    if work == "own":
        assert "rewritten" not in push and "(rewritten" not in what, (push, what)
    else:
        assert push["rewritten"] == {"dropped": 1} and head != git(pushed, "rev-parse", "HEAD")
        assert what.startswith(f"Pushed {BRANCH} to origin (rewritten in this answer) - "), what


def test_a_judge_that_gave_no_answer_keeps_todays_way_and_the_facts_it_was_shown(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (a failed ANSWER - the question was built and shown the facts - is as before: an ordinary push
    # of the open branch goes on the Orchestrator's reading, its facts on its record)
    from app.agent.judge_mixin import PUSH_EMPTY

    _shape(pushed)
    git(pushed, "push", "-q", "origin", f":{BRANCH}")
    client, _lead, _judged, _executor = measured(
        [cmd(f"git push origin {BRANCH}"), text("x")], [text("")], [Script([])]
    )
    repoint = lambda: git(pushed, "checkout", "-q", "-B", BRANCH, "release")  # noqa: E731
    pid, cid, run_id = _pushed_with(client, monkeypatch, pushed, "Push it.", repoint)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and ran["judged"]["unjudged"] == PUSH_EMPTY, ran
    assert looked(client, ran["id"])["push"]["brought"] == {"count": 2, "names": ["release"]}
    assert "(it sent 2 commits that were on other branches: release)" in (
        row_of(client, pid, ran["id"]).what
    )


def test_a_force_push_that_failed_is_not_said_to_have_reached_where_its_retry_went():
    # (the re-check's F3: a push failed its lease, the agent fetched and pushed the same commit
    # again, and it went - the ref shows the retry's: one line, of the push that went)
    failed, went = _forced(), _forced()
    lines = push_ask.dropped_lines([(failed, False), (went, True)], [True, False])
    assert len(lines) == 1 and lines[0].startswith("Force pushed x to origin: it dropped"), lines
    # (another commit went later: the failed one's line stands)
    other = {**went, "push": {**went["push"], "tip": "t2"}}
    lines = push_ask.dropped_lines([(failed, False), (other, True)], [True, False])
    assert [one[:22] for one in lines] == ["A force push of x to o", "Force pushed x to orig"]


def test_the_not_pushed_line_keeps_the_way_on_whole_for_a_long_branch_name():
    # (the re-check's nit: with a 60-character name the 200-character cut fell inside "git fetch
    # ... +refs/heads/<name>:refs/remotes/..." - the reason is cut before its way on instead)
    name = ("feature/" + "long-branch-name-" * 5)[:60]
    why = push_judge.DROPS_UNFETCHED.format(name=name, remote="origin")
    record = push_judge.refusal(why, push={"branch": name, "to": name, "remote": "origin"})
    line = push_ask.not_pushed([(record, False)])
    fetch = f"git fetch origin +refs/heads/{name}:refs/remotes/origin/{name}"
    assert line is not None and line.endswith(f"…: {fetch}, look at them, and push again."), line
    # (a short name: whole; a reason that tells no way on: cut as before)
    short = push_judge.DROPS_UNFETCHED.format(name="feature/login", remote="origin")
    line = push_ask.not_pushed([(push_judge.refusal(short, push={"to": "feature/login"}), False)])
    assert line is not None and short in line, line
    assert push_ask._cut("x: " + "y" * 300, False) == ("x: " + "y" * 300)[:199] + "…"


def test_the_record_keeps_the_branches_the_question_names_and_how_many_in_all(pushed):  # noqa: F811
    # (the re-check's nit: 2,000 branches were all kept on the record - now as the question shows
    # them, the first 20 and the count)
    _shape(pushed)
    for at in range(24):
        git(pushed, "branch", f"zz/b{at:02d}", "release")
    tips, head = at_start(pushed)["tips"], git(pushed, "rev-parse", BRANCH)
    git(pushed, "checkout", "-q", "-B", BRANCH, "release")
    fact = push_judge.from_others(pushed, BRANCH, head, git(pushed, "rev-parse", BRANCH), tips)
    assert fact is not None and (fact["count"], len(fact["names"]), fact["named"]) == (2, 20, 25)
    block = push_ask._brought({"brought": fact})
    assert block.endswith('"zz/b18"] and 5 more'), block
    assert push_ask.brought_names({"brought": fact}).endswith(", zz/b03 and 20 more")
