"""What leaves on the user's word is what was looked at (k-push-son, the re-check of 12 Dec): KOLONİ
runs the push itself as git's argv - no shell, no string -, every name in it first a plain one git
itself accepts; the address it goes to read again at the last moment; a tag's object read once and
carried through. Against bare temporary repositories."""

import sys

import pytest

from app.judge import push_judge
from app.judge.push_judge import at_start, read, refused, refused_special
from tests.test_push_judge import BRANCH, bare, commit, git, pushed  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git

# A branch whose name a shell would run: a command no judge saw (the re-check's probe).
INJECTED = "fix;ni('INJECTED')" if sys.platform == "win32" else "fix;touch${IFS}INJECTED"


def fine(seen):
    return {"kind": "risk", "verdict": "fine", "push": seen}


@pytest.mark.parametrize("line", ["git push", "git push origin HEAD"])
def test_a_branch_whose_name_a_shell_would_run_is_its_card_and_runs_nothing(pushed, line):
    git(pushed, "switch", "-q", "main")
    start = at_start(pushed)
    git(pushed, "switch", "-q", "-c", INJECTED)
    commit(pushed, "c.txt", "c\n", "fix")
    seen: dict = {}
    why = refused(pushed, read(line).word, start, [], seen, False, False, True)
    assert why == push_judge.NOT_PLAIN_NAME.format(name=f"refs/heads/{INJECTED}"), why
    # (and were it ever run: an argv, no shell - git is given the name as a word, nothing runs)
    sha = git(pushed, "rev-parse", "HEAD")
    push_judge.run_pinned(pushed, ("origin", f"{sha}:refs/heads/{INJECTED}"))
    assert not (pushed / "INJECTED").exists()


def test_a_pinned_push_runs_as_an_argv_of_the_commit_looked_at(pushed):
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == ""
    looked = git(pushed, "rev-parse", "HEAD")
    args = push_judge.pinned(fine(seen))
    assert args == ("origin", f"{looked}:refs/heads/{BRANCH}")
    commit(pushed, "after.py", "x = 1\n", "added after the look")
    code, said = push_judge.run_pinned(pushed, args)
    assert code == 0, said
    assert git(pushed.parent / "origin.git", "rev-parse", BRANCH) == looked
    assert push_judge.pinned({"verdict": "risky", "push": seen}) is None


def test_an_address_rewritten_after_the_look_lapses_the_push(pushed, tmp_path):
    # (the re-check: `url.<x>.pushInsteadOf` set after the last look - the push landed elsewhere)
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == ""
    assert not push_judge.moved(fine(seen), f"git push origin {BRANCH}")
    elsewhere = bare(tmp_path / "elsewhere.git")
    git(pushed, "config", f"url.{elsewhere}.pushInsteadOf", str(pushed.parent / "origin.git"))
    assert push_judge.moved(fine(seen), f"git push origin {BRANCH}")


def test_a_hooks_path_set_after_the_look_lapses_the_push(pushed, tmp_path):
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == ""
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    (hooks / "pre-push").write_text("#!/bin/sh\nexit 0\n")
    git(pushed, "config", "core.hooksPath", str(hooks))
    assert push_judge.moved(fine(seen), f"git push origin {BRANCH}")


def test_a_tag_s_object_is_read_once_and_carried_through(pushed, monkeypatch):
    # (the re-check: the object was read after the remote was asked - re-pointed meanwhile and
    # put back, the commits listed were of one object and another was pinned)
    git(pushed, "tag", "-a", "v1", "-m", "release one")
    good = git(pushed, "rev-parse", "refs/tags/v1")
    git(pushed, "switch", "-q", "main")
    commit(pushed, "m.txt", "m\n", "other work, never listed")
    git(pushed, "tag", "-a", "tmp", "-m", "not looked at")
    other = git(pushed, "rev-parse", "refs/tags/tmp")
    git(pushed, "tag", "-d", "tmp")
    git(pushed, "switch", "-q", BRANCH)
    start, real = at_start(pushed), push_judge._sends

    def flipping(*args, **kwargs):
        said = real(*args, **kwargs)
        git(pushed, "update-ref", "refs/tags/v1", other)  # (while the remote is asked)
        return said

    monkeypatch.setattr(push_judge, "_sends", flipping)
    seen: dict = {}
    assert refused_special(pushed, read("git push origin tag v1"), start, [], seen) == ""
    assert seen["object"] == good and seen["commits"] == ["login"]
    assert push_judge.moved(fine(seen), "git push origin tag v1")  # (moved since: its card)
    git(pushed, "update-ref", "refs/tags/v1", good)
    assert not push_judge.moved(fine(seen), "git push origin tag v1")
    assert push_judge.pinned(fine(seen)) == ("origin", f"{good}:refs/tags/v1")


@pytest.mark.parametrize(
    "fails",
    [push_judge.git.Refused("git did not answer in 120 s"), RuntimeError("a disk gone")],
    ids=["timed out", "raised"],
)
def test_a_pinned_push_that_times_out_or_raises_says_it_may_have_gone(pushed, monkeypatch, fails):
    # (its row: exit 1, and that it is not known whether it reached the remote - never a silent
    # failure, never "not sent"; the decision's row then reads the repository's own ref of it)
    def broken(*_args, **_kwargs):
        raise fails

    monkeypatch.setattr(push_judge.git, "_in", broken)
    code, said = push_judge.run_pinned(pushed, ("origin", f"x:refs/heads/{BRANCH}"))
    assert code == 1 and said.startswith("sent - not known whether it reached the remote: "), said
    assert str(fails) in said


def test_a_pinned_push_says_as_it_starts_that_a_stop_does_not_end_it(pushed, monkeypatch):
    import asyncio

    monkeypatch.setattr(push_judge, "run_pinned", lambda _root, _args: (0, "pushed"))

    async def ran():
        running = push_judge.PinnedPush(pushed, ("origin", "x:refs/heads/y"))
        said = [one async for one in running]
        return said, await running.wait()

    said, code = asyncio.run(ran())
    assert code == 0 and said[0].startswith("KOLONİ's own git runs this push (a Stop does not end")
    assert said[1] == "pushed"
