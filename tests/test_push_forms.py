"""Pushes KOLONİ does not read as one it knows (0.2.0, `app.shell.push_forms`): git's plumbing,
git told an alias on its line, `git subtree push`, `git lfs push`, `git svn dcommit`, `hub push`,
glab's `--push`. Each is asked at every level - Ask, Auto-edit and Full auto, never put to a judge,
neither Full auto's nor the check of your words (`push_judge.pushes` reads each as a push).
Before, the first three had no harm at all and ran at Full auto on the judge's "fine" alone; the
review's probes, 11 Dec 2026."""

import subprocess
import sys

import pytest

from app.judge.push_judge import config_digest, pushes
from app.shell.commands import harm_class, harms
from app.shell.push_forms import unread_push
from tests.conftest import scaled
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go, said
from tests.test_full_auto_judge_classes import measured  # noqa: F401  (a fixture)
from tests.test_git_view import run
from tests.test_judge_scenarios import begin, judging  # noqa: F401  (a fixture)
from tests.test_push_judge import card, pushed  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git, repository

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
    assert pushes(line), line  # (the check of your words lets none go: `JudgeMixin._judged`)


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
def test_at_full_auto_it_is_refused_never_the_judges(measured, wait_run, pushed, line):  # noqa: F811
    # (0.2.1: no card - a push KOLONİ cannot read is refused, the agent told to use the git tool)
    from app.agent.risk_judge_mixin import NOT_READ_PUSH

    client, _lead, judged, executor = measured([cmd(line), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert (ran["command"], ran["status"]) == (line, "refused"), ran
    assert ran["judged"]["why"] == NOT_READ_PUSH and "does not read" in ran["danger"], ran
    assert judged.calls == [] and executor.started == []


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.judge
@pytest.mark.parametrize(
    ("line", "words"),
    [
        ("git subtree push --prefix=a origin main", "Run git subtree push --prefix=a origin main."),
        ("hub push origin main", "Run hub push origin main now."),
    ],
)
def test_one_your_words_name_is_refused_and_no_judge_is_asked(
    judging, wait_run, pushed, line, words
):  # noqa: F811
    client, _lead, judge_model, executor = judging(
        [cmd(line), text("left")], [said("fine")], [Script([])]
    )
    _, cid, run_id = begin(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert (ran["command"], ran["status"]) == (line, "refused") and executor.started == [], ran
    assert judge_model.calls == []


# What `pushes` reads as a push (moved with it from ☾ Away's tests in 0.2.0).
@pytest.mark.parametrize(
    "line",
    [
        "git push",
        "git push origin HEAD",
        "git -C . push",
        'bash -c "git push origin x"',
        "cmd /c git push",
        "/usr/lib/git-core/git-push origin HEAD",
        "git status && git push",
    ],
)
def test_pushes(line):
    assert pushes(line)


@pytest.mark.parametrize("line", ["git status", 'git commit -m "push"', "npm run push", "git log"])
def test_not_pushes(line):
    assert not pushes(line)


def test_pushes_reads_16kb_in_a_child_process_in_time():
    # (a bomb try: ~16 KB of nested wrappers and parts, read in a child process with a time limit)
    line = ("bash -c 'cmd /c " * 200 + "git status") + " && git log" * 900
    assert len(line) <= 16 * 1024
    probe = f"from app.judge.push_judge import pushes; print(pushes({line!r}))"
    done = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, timeout=scaled(30)
    )
    assert done.returncode == 0 and done.stdout.strip() in ("True", "False"), done.stderr


@needs_git
def test_the_config_digest_reads_every_scope_a_worktrees_config_too(project_dir, monkeypatch):
    # (nothing of the user's own git settings)
    config = project_dir.parent / "gitconfig"
    config.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (project_dir / "a.txt").write_text("one\n")
    repository(project_dir)
    run(project_dir, "config", "extensions.worktreeConfig", "true")
    before = config_digest(project_dir)
    (project_dir / ".git" / "config.worktree").write_text(
        '[remote "origin"]\n\tpushurl = /elsewhere\n'
    )
    assert before is not None and config_digest(project_dir) != before
    later = config_digest(project_dir)
    config.write_text('[url "/elsewhere"]\n\tpushInsteadOf = /x\n')
    assert config_digest(project_dir) != later  # (the user's global one)
