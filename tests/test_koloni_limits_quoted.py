"""The code limits read a line's commands as a shell splits it (the s3a fix round, the sibling's
finding (a)): text in quotes with words in it is one argument - a commit's message, an echo's or a
search's words - never a command of its own; so the git tool's own commit line is no sweep, and an
honest mention of `.koloni` or `rm -rf` is no limit. A line handed to a shell, or code handed to an
interpreter, is read whole as before."""

import pytest

from app.shell import command_facts
from app.shell.commands import with_cwd


def limit(line):
    return command_facts.limit(with_cwd(line, "."))


@pytest.mark.parametrize(
    "line",
    [
        "git commit -m 'Add a file; rm -rf / ?whoami? ?(id)'",  # (the git tool's shown line)
        "git commit -m 'a; rm -rf / ?(id)'",
        'git commit -m "docs: say what .koloni/rules.md is"',
        'grep -r "taskkill" docs',
        'echo "run rm -rf * to clean"',
        "git log --grep 'kill KOLONI; taskkill /IM python.exe'",
    ],
)
def test_words_in_quotes_are_no_limit(line):
    assert limit(line) == ""


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ('bash -c "rm -rf .koloni/worktrees x"', command_facts.KOLONI_REACH),
        (
            "python -c \"import shutil; shutil.rmtree('.koloni/worktrees')\"",
            command_facts.KOLONI_REACH,
        ),
        (
            'rm -rf ".koloni /worktrees "',
            command_facts.KOLONI_REACH,
        ),  # (no words: Windows trims its end)
        ("echo x > .koloni/worktrees/a", command_facts.KOLONI_REACH),
        ("rm -rf '.k*/worktrees'", command_facts.KOLONI_REACH),
        # (a quote it cannot pair surely - escaped, doubled, cmd's `'` - reads the line whole)
        ('echo "a \\" b"; rm -rf .koloni/worktrees; echo "c d"', command_facts.KOLONI_REACH),
        ('echo "a "" b"; rm -rf .koloni/worktrees; echo "c d"', command_facts.KOLONI_REACH),
        ("echo 'it''s x'; rm -rf .koloni/worktrees; echo 'c d'", command_facts.KOLONI_REACH),
        ("echo don't; rm -rf .koloni/worktrees; echo 'c d'", command_facts.KOLONI_REACH),
        # (M1 of the re-check: two quoted words are two words, never one text that hides the second)
        ("rm -rf 'a' '.koloni/worktrees'", command_facts.KOLONI_REACH),
        ('Set-Content -Path ".koloni/worktrees/a" -Value "a b"', command_facts.KOLONI_REACH),
        ("echo 'a b' > '.koloni/worktrees/a'", command_facts.KOLONI_REACH),
        ('taskkill /F /IM "a.exe" /IM "python.exe"', command_facts.STOPS_KOLONI),
    ],
)
def test_what_runs_is_still_read_whole(line, why):
    assert limit(line) == why
