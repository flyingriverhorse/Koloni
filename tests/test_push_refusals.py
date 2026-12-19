"""k-push-2's push refusals, each said as it is: origin ahead of the project (G105), a line KOLONİ
does not read told how to send it and never "do not push another way" beside it (G106), and the
answer's end line of what was not pushed (G104)."""

import subprocess

import pytest

from app.agent import risk_judge_mixin
from app.judge import push_ask, push_judge
from app.judge.push_judge import at_start, refused
from tests.test_push_judge import commit, git, pushed  # noqa: F401  (`pushed`: a fixture)

# --- G105: origin ahead -------------------------------------------------------------------------


def origin_ahead(pushed):
    """origin's main one commit ahead of the project, pushed from another clone - never fetched
    here (k-push-2 G105, live: "Push it to main." was refused saying origin holds no main)."""
    other = pushed.parent / "clone"
    git(pushed.parent, "clone", "-q", str(pushed.parent / "origin.git"), str(other))
    git(other, "config", "user.email", "o@x.y")
    git(other, "config", "user.name", "other")
    commit(other, "theirs.txt", "theirs\n", "theirs")
    git(other, "push", "-q", "origin", "main")


def test_an_origin_ahead_on_main_is_said_as_it_is_for_a_push_of_main(pushed):
    git(pushed, "switch", "-q", "main")
    commit(pushed, "mine.txt", "mine\n", "mine")
    start = at_start(pushed)
    origin_ahead(pushed)
    said = refused(pushed, "main", start, [], main=True)
    assert said == push_judge.ORIGIN_AHEAD.format(name="main"), said


def test_a_new_branch_where_origins_main_is_ahead_says_so(pushed):
    # (the branch is not on origin: nothing it holds is here to count from but main, ahead)
    start = at_start(pushed)
    origin_ahead(pushed)
    said = refused(pushed, "", start, [])
    assert said == push_judge.ORIGIN_AHEAD.format(name="main"), said


def test_an_origin_diverged_but_fetched_is_counted_and_git_refuses_the_push_itself(pushed):
    # (what it sends is counted from origin's main, here once fetched: KOLONİ holds nothing -
    # git's own non-fast-forward refusal sends nothing)
    git(pushed, "switch", "-q", "main")
    commit(pushed, "mine.txt", "mine\n", "mine")
    origin_ahead(pushed)
    git(pushed, "fetch", "-q", "origin")
    assert refused(pushed, "main", at_start(pushed), [], main=True) == ""
    done = subprocess.run(["git", "push", "origin", "main"], cwd=pushed, capture_output=True)
    assert done.returncode != 0, done.stderr


# --- k-push-2 G106: a line not read is told how to send it, never "do not push another way" ------


@pytest.mark.parametrize(
    ("line", "word", "remote"),
    [
        ("git push origin feat", "feat", "origin"),
        ("git push -u origin feat", "feat", "origin"),
        ("git push origin main", "main", "origin"),
        ("git push --force-with-lease origin feat", "feat", "origin"),
        ("git push -f origin feat", "feat", "origin"),
        ("git push --force-with-lease=feat origin feat", "feat", "origin"),
        ("git push --force-with-lease=feat:0123abcd origin feat", "feat", "origin"),
        ("git push --force-with-lease=refs/heads/feat:0123abcd origin feat", "feat", "origin"),
        ("git push -u mirror feat", "feat", "mirror"),
        ("git push --force-with-lease=feat:0123abcd mirror feat", "feat", "mirror"),
        ("git push mirror --delete feat", "feat", "mirror"),
        ("git push mirror tag v1", "", "mirror"),
    ],
)
def test_the_forms_the_unread_refusal_names_are_read(line, word, remote):
    # (NOT_READ_PUSH says these, exactly: a lease's value on the branch it pushes is read as the
    # plain lease - KOLONİ's own push leases on what origin holds as it looks, `pinned`)
    read = push_judge.read(line)
    assert read is not None and (read.word, read.remote) == (word, remote), (line, read)
    assert read.force == ("force" in line or " -f " in line), (line, read)


@pytest.mark.parametrize(
    "line",
    [
        # (the live line of G106: a force push of main is read in no form - the user pushes it)
        "git push --force-with-lease=refs/heads/main:0123abcd origin main:refs/heads/main",
        "git push --force origin main",
        "git push --force-with-lease=main:0123abcd origin main",
        "git push --force-with-lease=other:0123abcd origin feat",  # (a lease of another ref)
        "git push --force-with-lease=feat:0123abcd --force-with-lease=feat origin feat",
        "git push --force-with-lease=feat:0123abcd origin feat; rm -rf x",
        "git push --force-with-lease=feat:zz origin feat",  # (no sha)
    ],
)
def test_what_the_unread_refusal_says_is_not_read_is_not(line):
    assert push_judge.read(line) is None, line


def test_a_line_not_read_is_told_how_to_send_it_and_a_hold_not_to_push_another_way():
    refused = risk_judge_mixin.RiskJudgeMixin._push_refused
    for why in (
        risk_judge_mixin.NOT_READ_PUSH,
        risk_judge_mixin.CLI_PUSH,
        risk_judge_mixin.WORDS_MOVED_PUSH,
        push_judge.MOVED_PUSH,
        push_judge.OTHER_UPSTREAM,
        push_judge.CONFIG_MOVED,
        push_judge.ORIGIN_AHEAD.format(name="main"),
    ):
        told = refused(why)[1]["told"]
        assert told == push_judge.PUSH_AGAIN.format(why=why.rstrip(". ")), told
        assert "another way" not in told, told
    for why in ("a commit it sends holds a secret", risk_judge_mixin.COPY_NO_GIT):
        assert refused(why)[1]["told"] == push_judge.PUSH_HELD.format(why=why), why
    # (the judge's no stays the judge's: never "send it as said")
    no = refused(push_ask.NO_SENTENCE, "m", no=True)[1]["told"]
    assert no.startswith(push_judge.PUSH_NO.split("{why}")[0]), no
    assert refused(risk_judge_mixin.WORDS_MOVED_PUSH, pr=True)[1]["told"].startswith(
        push_judge.PR_AGAIN.split("{why}")[0]
    )
