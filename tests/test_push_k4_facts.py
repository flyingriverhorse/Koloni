"""k-push-4's independent review (must-fix and should-fix): the push question's facts held TRUE in
every shape the reviewer measured. S2: of the commits the work in hand sends, those other branches
held as the answer began - by their commit ids then, whatever they are named or at now
(`push_judge.from_others`). Real git, a bare origin beside the project."""

import asyncio
from types import SimpleNamespace

import pytest

from app import git as kgit
from app.agent.judge_mixin import JudgeMixin
from app.judge import push_ask, push_judge
from app.judge.push_judge import at_start
from tests.test_push_judge import BRANCH, commit, git, pushed  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git]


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
    ctx = SimpleNamespace(run_id="r")
    return asyncio.run(JudgeMixin._push_described(None, ctx, seen, "r", start))  # ty: ignore[invalid-argument-type]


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
