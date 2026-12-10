"""T1 (live three times; AGENT_CHAT:2189): a listing that names `.koloni` only to leave it out was a
card at every level - "Names .koloni …". The value of a read-only program's exclusion names no
place it opens (`passed_by.blanked`); `.koloni` named anywhere else is still the card."""

import pytest

from app.shell.commands import harm_class, names_koloni, names_standing

# The live line's form (its head was cut in the record: "Get-ChildItem … | Where-Object …").
LIVE = (
    "Get-ChildItem -Recurse -File | Where-Object { $_.FullName -notmatch "
    r"'[\\/](\.git|\.koloni)[\\/]' } | Select-Object -ExpandProperty FullName"
)
EXCLUDED = [
    LIVE,
    # PowerShell
    "Get-ChildItem -Recurse -Exclude .koloni",
    "gci -Recurse -Exclude .git,.koloni",
    "Get-ChildItem -Recurse -Exclude '.git', '.koloni' | Select-Object FullName",
    r"Get-ChildItem -Recurse | Where-Object { $_.FullName -notlike '*\.koloni\*' }",
    r"gci -r | ? FullName -NotMatch '\.koloni'",
    r'Get-ChildItem -Recurse | Where-Object FullName -cnotmatch "\.koloni"',
    r"Get-ChildItem -Recurse -Name | Select-String -NotMatch '\.koloni'",
    'dir /s /b | findstr /V /I ".koloni"',
    # sh
    "grep -r --exclude-dir=.koloni foo .",
    "grep -rn --exclude-dir=.git --exclude-dir=.koloni TODO .",
    "rg -g '!.koloni' foo",
    "rg --glob=!.koloni -l foo",
    "find . -not -path './.koloni/*' -type f",
    "find . ! -path '*/.koloni/*' -name '*.py'",
    "tree -I '.git|.koloni'",
    "tree -a -I .koloni",
    "ls -R --ignore=.koloni",
    "ls -a --hide=.koloni",
    "ls -R | grep -v .koloni",
    r"git ls-files | grep -v '^\.koloni/'",
    # git's own excluding pathspecs, of a git that only reads
    "git ls-files -- ':!.koloni'",
    "git status -- ':^.koloni'",
    "git diff --stat -- ':(exclude).koloni' ':!.git'",
    "git log --oneline -- . ':(exclude,glob).koloni/**'",
]
STILL_NAMED = [
    "Get-ChildItem .koloni",
    "Get-ChildItem -Recurse -Include .koloni",
    "Get-ChildItem -Ex .koloni",  # (the parameter whole: never cut short)
    "Get-ChildItem -Exclude $x .koloni",
    'Get-ChildItem -Exclude "$(cat .koloni/x)"',
    r"Get-ChildItem -Exclude 'a | type .koloni\settings.json'",
    "Get-ChildItem -Recurse -Exclude .git | Get-Content .koloni/settings.json",
    "Get-ChildItem -Exclude .koloni > .koloni/out.txt",
    "Get-ChildItem -Exclude .koloni; Remove-Item .koloni/x",
    r"gci -r | Where-Object { $_.FullName -match '\.koloni' }",
    "gci -r | Where-Object { Get-Content .koloni/rules.md; $_ -notmatch '.koloni' }",
    "mytool -Exclude .koloni",  # (a program not known as a reader)
    "Select-String -NotMatch x .koloni/settings.json",
    r"findstr /V /G:.koloni\p x",
    r"findstr /V .koloni .koloni\x.txt",
    "cat .koloni/settings.json | grep -v x",
    "grep -v .koloni .koloni/settings.json",
    "grep -v -f .koloni/patterns x",
    "grep -rv .koloni",
    "ls -I .koloni",  # (BSD ls: `-I` takes no value, `.koloni` is listed)
    "ls --ignore=x .koloni",
    "tree .koloni",
    "tree -I x -o .koloni/out.txt",
    "rg -g '!x' foo .koloni",
    "cp -- --exclude .koloni/x",
    "echo x > .koloni/rules.md",
    "git add -- ':!.koloni' && cat .koloni/x",
    "git checkout -- ':^.koloni'",  # (a git that writes: its words are read as before)
]


@pytest.mark.parametrize("line", EXCLUDED)
def test_koloni_named_only_to_be_left_out_is_no_card(line):
    assert not names_koloni(line), line
    assert names_standing(line) == "", line  # (`.git` beside it in the same value too)
    assert harm_class(line) == "", line


@pytest.mark.parametrize("line", STILL_NAMED)
def test_koloni_named_anywhere_else_is_still_the_card(line):
    assert names_koloni(line), line
    assert harm_class(line) == "always", line


def test_a_long_adversarial_exclusion_is_read_in_time():
    """Bomb probes, each 16 KB at most, in a child process with a time limit."""
    import subprocess
    import sys

    probe = (
        "import time\n"
        "from app.shell.commands import _unexcluded, names_koloni\n"
        "lines = ['gci -Exclude ' + 'a,' * 7000 + '$', 'gci | ? x -notmatch ' + \"'\" * 15000,"
        " 'ls | grep -' + 'i' * 15000 + 'v .koloni', \"git status -- ':!\" + 'a' * 15000,"
        " 'tree -I ' + ' ' * 15000 + '.koloni', 'gci -Exclude ' + ' , ' * 5000]\n"
        "began = time.perf_counter()\n"
        "for line in lines:\n"
        "    names_koloni(line), _unexcluded(line)\n"
        "print(time.perf_counter() - began)\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, timeout=120, check=True
    )
    assert float(done.stdout) < 10, done.stdout  # (0.3 s here)
