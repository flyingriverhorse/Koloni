"""Pushes KOLONİ does not read as one it knows (0.1.14, `app.shell.push_forms`): git's plumbing,
git told an alias on its line, `git subtree push`, `git lfs push`, `git svn dcommit`, `hub push`,
glab's `--push`. Each is asked at every level - Ask, Auto-edit and Full auto, never put to a judge,
neither Full auto's nor the check of your words - and refused in a ☾ Away job on its branch
(`away_branch.pushes`). Before, the first three had no harm at all and ran at Full auto on the
judge's "fine" alone; the review's probes, 11 Dec 2026."""

import pytest

from app.nights import away_branch
from app.shell.commands import harm_class, harms
from app.shell.push_forms import unread_push
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go, said
from tests.test_full_auto_judge_classes import measured  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import begin, judging, verdict_line  # noqa: F401  (a fixture)
from tests.test_push_judge import card, pushed  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git

UNREAD = [
    "git send-pack origin HEAD:refs/heads/main",
    "git-push origin main",
    "/usr/lib/git-core/git-push origin main",
    "git -c alias.x=push x origin main",
    "git -c alias.st=status st",  # (an alias hides any verb: not read, its card)
    "git -c Alias.X=push x",
    "git --config-env=alias.x=CMD x",
    "git subtree push --prefix=a origin main",
    "git lfs push origin main",
    "git svn dcommit",
    "hub push origin main",
    "glab mr create --push",
    "echo ok && git send-pack origin main",
    'bash -c "git-push origin main"',
]


@pytest.mark.parametrize("line", UNREAD)
def test_a_push_kolonis_gates_do_not_read_is_asked_at_every_level(line):
    assert harm_class(line, False) == "always" and "does not read" in harms(line, False), line
    assert away_branch.pushes(line), line  # (a job on its branch refuses it)


@pytest.mark.parametrize(
    "line",
    [
        "git push origin feature/x",
        "git stash push",
        "git commit -m 'set alias.x'",
        "git subtree split --prefix=a",
        "git lfs pull",
        "git svn fetch",
        "hub pr list",
        "glab mr list",
    ],
)
def test_what_is_no_such_push_is_as_before(line):
    assert "does not read" not in harms(line, False), line
    words = line.split()
    assert unread_push(words, words[0]) == "", line


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize("line", UNREAD[:4])
def test_at_full_auto_it_is_a_card_never_the_judges(measured, wait_run, pushed, line):  # noqa: F811
    client, _lead, judged, executor = measured([cmd(line), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert asked["command"] == line and "does not read" in asked["danger"], asked
    assert judged.calls == [] and executor.started == []


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize(
    ("line", "words"),
    [
        ("git subtree push --prefix=a origin main", "Run git subtree push --prefix=a origin main."),
        ("hub push origin main", "Run hub push origin main now."),
    ],
)
def test_the_older_check_of_your_words_does_not_run_one(judging, wait_run, pushed, line, words):  # noqa: F811
    client, _lead, judge_model, executor = judging(
        [cmd(line), text("left")], [verdict_line("run", words), said("fine")], [Script([])]
    )
    _, cid, run_id = begin(client, pushed, words)
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert asked["command"] == line and executor.started == [], asked
    assert judge_model.calls == []
