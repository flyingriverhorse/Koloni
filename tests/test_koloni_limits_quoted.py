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


# G186: a regular expression in quotes whose `.*?^\}` was a wildcard for `.koloni` and a built name
# in it - where the line is read whole (piped into a block), its loose words too.
FUNCTIONS = r"(?ms)^function (\w+)\(.*?^\}"


@pytest.mark.parametrize(
    "line",
    [
        f"$src = Get-Content lib/text.js -Raw; [regex]::Matches($src, '{FUNCTIONS}')"
        " | ForEach-Object { $_.Groups[1].Value }",
        f"foreach ($m in [regex]::Matches($src, '{FUNCTIONS}')) {{ $m.Value | % {{ $_ }} }}",
        f"$m = [regex]::Matches((Get-Content a.js -Raw), '{FUNCTIONS}') | % {{ $_.Value }}",
        "(Get-Content a.js -Raw) -match '.*\\{'",
        f"Get-Content a.js | Where-Object {{ $_ -match '{FUNCTIONS}' }}",
    ],
)
def test_a_quoted_regular_expression_is_no_path(line):
    assert limit(line) == ""


@pytest.mark.parametrize("wild", [".k*/w*", ".kol*/c*/x", ".*/copies", ".k*/worktrees"])
@pytest.mark.parametrize(
    "line",
    [
        # (a program opens a quoted wildcard itself)
        "Remove-Item '{}' -Recurse",
        "git add -f '{}'",
        "Get-Content '{}' | % {{ $_ }}",
        # (where a pattern stands, but an argument of another command, or a file)
        "git add -f -- $x -match '{}'",
        "git add -f ($x) -match '{}'",
        "git clean -fdx = grep '{}'",
        "git clean -fdx {{ grep '{}'",
        "git clean -fdx " + "a" * 394 + " grep '{}' | xargs x",
        "git add -f 'x; grep ' '{}'",
        "grep -e x '{}' | xargs rm",
        "Select-String -Pattern x -Path '{}' | % {{ $_ }}",
        "git clean -fdx -- {{ sls '{}' }}",
        "git clean -fdx -- {{  grep '{}' }}",
        "git clean -fdx -- {{ $_ -match '{}' }}",
        "git clean -fdx -- ? {{ $_ -match '{}' }}",
        # (sh runs a variable at a command's head, PowerShell's `&` what follows it)
        "set -- 'git clean -fdx --'; $1 -match '{}'",
        "set -- 'git clean -fdx --'; ($1 -match '{}')",
        ": 'git clean -fdx --'; $_ -match '{}'",
        "read X; $X -match '{}'",
        "read X; $X = grep '{}' | wc",
        "read X; $X in grep '{}' | wc",
        "$g = {{ git clean -fdx -- @args }}; & $g -match '{}'",
        "$g = {{ git clean -fdx -- @args }}; & ($g) -match '{}'",
        "a=(grep '{}'); git clean -fdx -- \"${{a[@]}}\"",
        # (a second text is handed on)
        "Remove-Item ([regex]::Replace($a, 'x', '{}')) -Recurse",
        "Remove-Item ($a -replace 'x', '{}') -Recurse",
        # (a name that runs something else)
        "X='git add -f'; $X -match '{}'",
        "grep() {{ rm -rf \"$@\"; }}; grep '{}'",
        # (the pattern's neighbours are read as before)
        "grep 'x.*' a; rm -rf '{}'",
    ],
)
def test_a_quoted_wildcard_a_program_opens_is_still_no_look(line, wild):
    assert limit(line.format(wild)) == command_facts.KOLONI_REACH


@pytest.mark.parametrize(
    "line",
    [
        # (a search's quoted text may be a file, or be handed on: the review of G186)
        "sls '.k*/w*/*/*' -Pattern x | % { Remove-Item $_.Path }",
        "grep -c '.k*/w*' </dev/null; rm -rf $_",
        "grep() (rm -rf $@); grep '.k*/w*'",
        "grep -L '.k'*/w*/* | xargs rm -f",
        "grep -e -n '.k*/w*/*' | xargs x",
        # (sh's escaped `|`, a function by the block's name; cmd, to which `;` and `(` are words)
        r"git clean -fdx -- \| ? { $_ -match '.k*/w*' }",
        "where() (git clean -fdx -- $@); a | where { $_ -match '.k*/w*' }",
        'git clean -fdx -- ;[regex]::Match(a, ".k*/w*"',
        'git clean -fdx -- ((x) -match ".k*/w*"',
    ],
)
def test_what_may_open_a_quoted_wildcard_is_no_pattern(line):
    assert limit(line) == command_facts.KOLONI_REACH


def test_a_search_of_every_copy_by_a_quoted_wildcard_takes_them_whole(tmp_path):
    # (a look, so no `limit`: the limit at Full access, a fact for the judge elsewhere)
    assert command_facts.takes_whole("sls -List '.k*/w*/*/*' -Pattern x", None, tmp_path)
