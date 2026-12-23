"""M2 of the security re-check: past 4,000 characters the code limits read nothing - `echo <4,100
a's>; rm -rf .koloni/worktrees` had no limit, and a path past the judge's cut swapped to a junction after the
look left the gate open. The limits read the whole line in windows of its whole commands
(`command_facts._windows`), as far as their cost goes; what they do not read is no limit (the owner,
24 Dec 2026) but the `unread` fact, and asked. The pin holds the whole line (`risk_judge.as_seen`)."""

import pytest

from app.judge import risk_judge
from app.shell import command_facts
from tests.test_command_look_lands import linked, unlinked

PAD = "echo " + "a" * 3000 + "; echo " + "b" * 1100  # (past 4,000, in two commands)


@pytest.mark.parametrize(
    ("line", "why"),
    [
        (f"{PAD}; rm -rf .koloni/worktrees", command_facts.KOLONI_REACH),
        (f"{PAD}; echo x > .koloni/worktrees/a", command_facts.KOLONI_REACH),
        (f"{PAD}; taskkill /F /IM python.exe", command_facts.STOPS_KOLONI),
        (f"{PAD}; shutdown /s /t 0", command_facts.SHUTS_DOWN),
        (f"rm -rf .koloni/worktrees; echo {'a' * 5000}", command_facts.KOLONI_REACH),
    ],
)
def test_what_comes_after_4000_characters_is_still_limited(line, why):
    found = command_facts.limit_at(line, ".")
    assert found == why, found


@pytest.mark.parametrize(
    "line",
    [
        f"{PAD}; echo ok",
        "; ".join(["git status"] * 700),
        'git commit -m "' + "word " * 1000 + '"',
        # (read no further: no limit of its length - the `unread` fact, asked)
        "rm -rf b/y " + " ".join(f"q{at}" for at in range(900)) + " .koloni/worktrees",
        "echo " + "a" * 4100 + "; rm -rf .koloni/worktrees",
        "x" * 20_000,
        "echo " + "a" * 9000 + "/.koloni/worktrees/a && x",
        " && ".join(["cd x"] * 2000),
    ],
)
def test_a_long_line_with_no_limit_in_it_is_none(line):
    assert command_facts.limit_at(line, ".") == ""
    assert len(line) <= command_facts.MOST_READ or command_facts.too_long(line)


def test_the_pin_holds_a_path_past_the_judges_cut(project_dir, tmp_path):
    (project_dir / "d").mkdir()
    away = tmp_path / "away"
    away.mkdir()
    line = "rm -rf " + " ".join(f"q{at}" for at in range(900)) + " d/x"
    assert len(line) > risk_judge.MOST_COMMAND_CHARS
    seen = risk_judge.as_seen(project_dir, line, ".", str(project_dir))
    (project_dir / "d").rmdir()
    linked(away, project_dir / "d")
    try:
        assert risk_judge.as_seen(project_dir, line, ".", str(project_dir)) != seen
    finally:
        unlinked(project_dir / "d")
    too_long = "rm -rf " + "q " * command_facts.MOST_LIMITED
    assert risk_judge.as_seen(project_dir, too_long, ".", None)["leads_at"] == risk_judge.TOO_MANY
