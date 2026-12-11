"""A search told to pass `.koloni` by (rg's `-g '!x'`, grep's `--exclude(-dir)`, find's `-not -path`)
names no place it opens - as in 0.1.12; no other exclusion is read (T1's door for listers came out:
the owner judges it). What the search exclusion took for a value it was not is the card again
(T1 review): a redirect in it, a word given as `-e`'s value, a part cut at a join the shell does not
see."""

import pytest

from app.shell.commands import harm_class, names_koloni, names_standing

PASSED_BY = [
    "rg -g '!.koloni' foo",
    "rg --glob=!.koloni -l foo",
    "grep -r --exclude-dir=.koloni foo .",
    "grep -rn --exclude-dir=.git --exclude-dir=.koloni TODO .",
    "find . -not -path './.koloni/*' -type f",
    "find . ! -path '*/.koloni/*' -name '*.py'",
    "git ls-files -- ':!.koloni'",
    "rg -g '!.koloni' 'a|b' src",  # (a pipe in quotes the readings follow)
]
STILL_THE_CARD = [
    # (0.1.12's verdict: a lister's or a filter's own exclusion is not read)
    "Get-ChildItem -Recurse -File | Where-Object { $_.FullName -notmatch "
    r"'[\\/](\.git|\.koloni)[\\/]' } | Select-Object -ExpandProperty FullName",
    "Get-ChildItem -Exclude .koloni",
    "tree -I .koloni",
    "ls --ignore=.koloni",
    "ls -R | grep -v .koloni",
    # (older than T1, found in its review)
    "grep -r foo . --exclude=x>.koloni/rules.md",
    "grep -r foo . --exclude=x<.koloni/rules.md",
    "grep -r foo . --exclude-dir=x>.koloni/rules.md",
    "rg foo -g !x>.koloni/rules.md",
    "find . -not -path x>.koloni/rules.md",
    "grep -v -e --exclude .koloni/rules.md",
    "grep -e --exclude .koloni/rules.md",
    "cat a\\;grep --exclude .koloni/rules.md",
    "cat a\\;grep -v .koloni/rules.md",
    "cp a\\;grep -v .koloni/rules.md",
    'cp x "a\\b | rg" --exclude .koloni/rules.md',
    "find . -not -ipath .koloni -exec cat {} \\;",
]
STANDING = [
    ("grep -r foo . --exclude=x>.git/hooks/pre-commit", ".git"),
    ("cp a\\;grep -v .git/hooks/pre-commit", ".git"),
    ("cp a\\;grep -v .claude/settings.json", ".claude"),
    ("cp a\\;grep -v .github/workflows/ci.yml", ".github"),
    ("cp 'a;grep' -v .github/x.yml; echo ${X}", ".github"),
]


@pytest.mark.parametrize("line", PASSED_BY)
def test_a_search_told_to_pass_koloni_by_does_not_name_it(line):
    assert not names_koloni(line), line


@pytest.mark.parametrize("line", STILL_THE_CARD)
def test_koloni_named_otherwise_is_the_card(line):
    assert names_koloni(line) and harm_class(line) == "always", line


@pytest.mark.parametrize(("line", "name"), STANDING)
def test_a_file_that_steers_named_past_a_join_the_shell_does_not_see_is_asked(line, name):
    assert names_standing(line) == name and harm_class(line) == "always", line


def test_a_read_past_a_plain_join_still_reads():
    """A Windows path's backslash is no escaped join: `type .\\AGENTS.md; dir` reads, as before."""
    assert names_standing("type .\\AGENTS.md; dir") == ""
