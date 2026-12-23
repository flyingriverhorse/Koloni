"""A first push to a remote that holds no branch yet (an empty one): it goes as any push the
user's words ask for - every commit of the branch is counted, listed and looked at for secrets."""

import pytest

from app.judge import push_again, push_ask, push_judge
from app.judge.push_judge import at_start, refused, special
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_push_judge import BRANCH, SECRET, bare, commit, git, pushed  # noqa: F401
from tests.test_push_leave import asked_of, day, measured, row_of  # noqa: F401
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]


def looked(project, remote, needles=(), line="git push {} " + BRANCH):
    """What the look says of `line` to `remote`, and what it saw: (why, seen)."""
    seen: dict = {}
    start, needles = at_start(project), list(needles)
    if remote == "origin":
        return refused(project, BRANCH, start, needles, seen), seen
    read = special(line.format(remote))
    return push_judge.refused_special(project, read, start, needles, seen), seen


def emptied(project):
    """The project's origin made anew: empty, no ref of it known here."""
    git(project, "remote", "remove", "origin")
    git(project, "remote", "add", "origin", str(bare(project.parent / "new.git")))


@pytest.mark.parametrize("remote", ["origin", "mirror"])
def test_a_first_push_to_an_empty_remote_lists_every_commit(pushed, remote):  # noqa: F811
    if remote == "origin":
        emptied(pushed)
    else:
        git(pushed, "remote", "add", remote, str(bare(pushed.parent / "mirror.git")))
    why, seen = looked(pushed, remote)
    assert why == ""
    assert seen["commits"] == git(pushed, "log", "--format=%s").splitlines()
    assert seen["at_remote"] == ""


@pytest.mark.parametrize("remote", ["origin", "mirror"])
def test_a_secret_of_the_branchs_very_first_commits_holds_a_first_push(pushed, remote):  # noqa: F811
    # (counted from main, as origin holds it, this one would not be read)
    git(pushed, "switch", "-q", "--orphan", "fresh")
    commit(pushed, "key.txt", f"{SECRET}\n", "root")
    (pushed / "key.txt").unlink()
    commit(pushed, "a.txt", "a\n", "the key is gone")
    git(pushed, "branch", "-q", "-M", BRANCH)
    if remote == "origin":
        emptied(pushed)
    else:
        git(pushed, "remote", "add", remote, str(bare(pushed.parent / "mirror.git")))
    why, _seen = looked(pushed, remote, [SECRET.encode()])
    assert why == "a commit it sends holds a secret"


def test_a_secrets_name_the_old_origin_held_is_shown_before_a_new_empty_one_gets_it(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    # (origin re-pointed at an empty remote: this repository's refs are still the old one's, and by
    # them the push brings no `.env` - the new one says it holds nothing, so it does)
    (pushed / ".env").write_text("TOKEN=made-up\n")
    git(pushed, "add", "-f", ".env")
    git(pushed, "commit", "-q", "-m", "the env")
    git(pushed, "push", "-q", "origin", BRANCH)
    commit(pushed, "more.py", "x = 1\n", "more")
    new = bare(pushed.parent / "new.git")
    git(pushed, "remote", "set-url", "origin", str(new))
    client, _lead, judged, _executor = measured(
        [cmd("git push"), text("x")], [day("yes", "Push it."), day("no")], []
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    asked = asked_of(judged)[1]
    assert ran["status"] == "refused" and git(new, "branch", "--list") == "", ran
    assert [".env" in one for one in asked] == [False, True], (ran["judged"], len(asked))


def test_a_push_asked_again_after_its_refusal_is_shown_what_was_refused(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    # (G156, live: "Push main there." refused for the .env, "... with the .env." for main - by this
    # repository's refs, the old origin's, the push brought no .env -, and the advice, "push it to
    # main", for the .env again)
    git(pushed, "switch", "-q", "main")
    (pushed / ".env").write_text("TOKEN=made-up\n")
    git(pushed, "add", "-f", ".env")
    git(pushed, "commit", "-q", "-m", "the env")
    git(pushed, "push", "-q", "origin", "main")
    commit(pushed, "more.py", "x = 1\n", "more")
    new = bare(pushed.parent / "new.git")
    git(pushed, "remote", "set-url", "origin", str(new))
    words = ["Push main there.", "Push it with the .env.", "Go on, push it, .env too.", "Push it."]
    both = ["main", "secrets"]
    client, lead, judged, _executor = measured(
        [one for _ in words for one in (cmd("git push origin main"), text("x"))],
        [
            *(day("yes", words[0], named=["main"]), day("no", named=["main"])),
            day("no", named=["secrets"]),
            *[day("yes", words[2], named=both)] * 2,
            day("no"),
        ],
        [],
    )
    _, cid, run_id = go(client, pushed, words[0])
    wait_run(client, cid, run_id, 30)
    for one in words[1:]:
        sent = client.post(
            f"/api/conversations/{cid}/messages", json={"content": one, "pasted": []}, headers=OWN
        )
        assert sent.status_code < 300, sent.text
        wait_run(client, cid, sent.json()["run"]["id"], 30)
    asked = asked_of(judged)[1]
    files = [push_ask.SECRET_FILES + '[".env"]' in one for one in asked]
    # (the second message's first look is shown the file; the first's was not, by the old refs)
    assert files[:4] == [False, True, True, True], (files, len(asked))
    mark = f"[may ask]{push_again.MARK} "
    marked = [[one for one in words if f"{mark}{one}\n" in ask] for ask in asked]
    assert marked[:4] == [[], [], words[:1], words[:2]], marked
    assert [push_again.AGAIN in one for one in asked[:4]] == [False, False, True, True]
    # (the second's no missed main alone: the sentence to say holds the file all the same)
    told = [one for call in lead.calls for one in call if one["role"] == "tool"]
    second = next(
        one["content"] for one in told if "naming main as where it goes" in one["content"]
    )
    assert 'the user can say "push it to main, .env included"' in second, second
    assert git(new, "rev-parse", "main") == git(pushed, "rev-parse", "main")
    # (once it went, nothing of the refused ones holds)
    assert push_again.MARK not in asked[-1] and words[1] in asked[-1], asked[-1]


@pytest.mark.parametrize("force", [False, True])
def test_all_a_new_empty_origin_gets_is_shown_before_it_goes(measured, wait_run, pushed, force):  # noqa: F811
    # (by the old origin's refs the push is one commit; the new one holds nothing: it gets them all)
    (pushed / ".github" / "workflows").mkdir(parents=True)
    commit(pushed, ".github/workflows/ci.yml", "on: push\n", "the workflow")
    git(pushed, "push", "-q", "origin", BRANCH)
    if force:  # (the old origin's branch holds a commit this push does not)
        git(pushed, "commit", "-q", "--amend", "-m", "the workflow, reworded")
    commit(pushed, "more.py", "x = 1\n", "more")
    new = bare(pushed.parent / "new.git")
    git(pushed, "remote", "set-url", "origin", str(new))
    line, words, named = "git push", "Push it.", []
    if force:
        line, words, named = f"git push -f origin {BRANCH}", "Force push it.", ["force"]
    client, _lead, judged, _executor = measured(
        [cmd(line), text("x")], [day("yes", words, named=named)] * 2, []
    )
    pid, cid, run_id = go(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited", ran
    assert git(new, "rev-parse", BRANCH) == git(pushed, "rev-parse", "HEAD")
    first, second = asked_of(judged)[1]
    assert ".github/workflows/ci.yml" in second
    assert (".github/workflows" in first, "it drops 1 commit" in first) == (force, force), first
    row = row_of(client, pid, ran["id"]).what
    assert "it drops" not in second and "dropped" not in row, (second, row)
    for subject in git(pushed, "log", "--format=%s").splitlines():
        assert subject in second, second


def test_a_remote_never_fetched_that_holds_commits_is_read_by_its_own_word(pushed):  # noqa: F811
    # (not empty, and no ref of it here: what it holds itself says - its main is known here)
    upstream = bare(pushed.parent / "upstream.git")
    git(pushed, "push", "-q", str(upstream), "main")
    git(pushed, "remote", "add", "upstream", str(upstream))
    why, seen = looked(pushed, "upstream")
    assert why == "" and seen["commits"] == ["login"]
    # (nor where all it holds is another's work)
    other = bare(pushed.parent / "other.git")
    git(pushed, "switch", "-q", "--orphan", "theirs")
    commit(pushed, "t.txt", "theirs\n", "theirs")
    git(pushed, "push", "-q", str(other), "theirs:work", "theirs:main")
    git(pushed, "switch", "-q", BRANCH)
    git(pushed, "branch", "-q", "-D", "theirs")
    git(pushed, "reflog", "expire", "--expire=now", "--all")
    git(pushed, "gc", "-q", "--prune=now")
    git(pushed, "remote", "add", "other", str(other))
    why, _seen = looked(pushed, "other")
    assert "other's main has commits this project does not have" in why, why


@pytest.mark.parametrize("kind", ["forced", "tag"])
def test_a_tag_and_a_forced_first_push_go_too(pushed, kind):  # noqa: F811
    git(pushed, "remote", "add", "mirror", str(bare(pushed.parent / "mirror.git")))
    git(pushed, "tag", "v1")
    line = "git push {} tag v1" if kind == "tag" else "git push --force {} " + BRANCH
    why, seen = looked(pushed, "mirror", line=line)
    assert why == ""
    code, said = push_judge.run_pinned(
        pushed, push_judge.pinned({"verdict": "fine", "push": seen}) or ()
    )
    assert code == 0, said


def test_a_first_push_your_sentence_names_goes(measured, wait_run, pushed):  # noqa: F811
    mirror = bare(pushed.parent / "mirror.git")
    git(pushed, "remote", "add", "mirror", str(mirror))
    words = f"Push {BRANCH} to mirror."
    client, _lead, judged, _executor = measured(
        [cmd(f"git push mirror {BRANCH}"), text("x")], [day("yes", words, named=["remote"])], []
    )
    _, cid, run_id = go(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited", ran
    assert git(mirror, "rev-parse", BRANCH) == git(pushed, "rev-parse", "HEAD")
    (asked,) = asked_of(judged)[1]  # (the whole history, not the last commit; so asked once)
    for subject in git(pushed, "log", "--format=%s").splitlines():
        assert subject in asked, asked
