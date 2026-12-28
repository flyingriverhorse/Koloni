"""What Git can tell the push judge without contacting origin."""

import pytest

from app.agent.judge_mixin import Asked, unshown_of
from app.judge import push_ask, push_judge
from tests.test_push_judge import BRANCH, git, pushed  # noqa: F401


@pytest.fixture
def main(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "empty"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    git(tmp_path, "init", "-q", "-b", "main")
    git(
        tmp_path,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "--allow-empty",
        "-qm",
        "Start",
    )
    return dict(
        root=str(tmp_path),
        remote="origin",
        branch="main",
        to="main",
        main=True,
        in_hand=True,
        began="main",
    )


def test_only_the_branch_the_work_began_on(main, tmp_path):
    for ref in (
        "heads/koloni/writer",
        "remotes/origin/koloni/check",
        "remotes/other/topic",
        "tags/v1",
        "remotes/origin/main",
    ):
        git(tmp_path, "update-ref", "refs/" + ref, "HEAD")
    git(tmp_path, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    assert push_judge.alone(main)
    for change in (
        dict(force=True),
        dict(delete=True),
        dict(tag="v1"),
        dict(pr="other"),
        dict(remote="other"),
        dict(to="master"),
        dict(began="other"),
        dict(in_hand=False),
    ):
        assert not push_judge.alone(main | change)


@pytest.mark.parametrize("ref", ["heads/topic", "remotes/origin/topic", "heads/koloni-other"])
def test_a_second_branch_counts_even_at_the_same_commit(main, tmp_path, ref):
    git(tmp_path, "update-ref", "refs/" + ref, "HEAD")
    assert not push_judge.alone(main)


def test_master_or_no_answer(main, tmp_path, monkeypatch):
    git(tmp_path, "branch", "-m", "master")
    assert not push_judge.alone(main)
    push = main | dict(branch="master", to="master", began="master")
    assert push_judge.alone(push)
    for answer in [
        (0, b"", b""),
        (1, b"refs/heads/master", b""),
        (0, b"refs/heads/master", b"warning"),
    ]:
        monkeypatch.setattr(push_judge.git, "_in", lambda *args, result=answer, **kwargs: result)
        assert not push_judge.alone(push)


def test_rules_and_secret_names_still_apply(main):
    push = main | {"alone": True}
    rules = ["Only through pull requests.", "Never push directly."]
    question = push_ask.prompt(push, [], rules)
    assert "kind: an ordinary push" in question
    assert "The work was made on main" in question
    assert push_ask.RULE_NO in question
    assert push_ask.STANDING.split("{lines}")[0] in question
    assert all(rule in question for rule in rules)
    assert not push_ask.refused_push(push)["needs"]
    secret = push | {"secrets": [".env"]}
    assert push_ask._asked_kinds(secret) == ["secrets"]
    assert push_ask.refused_push(secret)["say"] == "push it, .env included"


def test_recheck_the_local_branches_and_origin_before_sending(pushed):  # noqa: F811
    git(pushed, "switch", "-q", "main")
    git(pushed, "branch", "-D", BRANCH)
    start = push_judge.at_start(pushed)
    push = {}
    assert not push_judge.refused(pushed, "main", start, [], push, remote=False)
    push.update(in_hand=True, began="main")
    push["alone"] = push_judge.alone(push)
    assert push["alone"]
    asked = Asked(facts={"alone": True})
    record = {"push": push}
    assert not push_judge.moved(record, "git push origin main")
    assert not unshown_of(push, asked)
    origin = pushed.parent / "origin.git"
    git(origin, "branch", "topic", "main")
    again = {}
    assert not push_judge.refused(pushed, "main", start, [], again)
    assert unshown_of(again, asked) == {"alone": False}
    git(pushed, "branch", "another")
    assert unshown_of(push, asked) == {"alone": False}
    assert push_judge.moved(record, "git push origin main")
