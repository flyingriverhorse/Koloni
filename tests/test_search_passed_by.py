"""A search told to pass `.koloni` by (rg's `-g '!x'`, grep's `--exclude(-dir)`, find's `-not -path`)
names no place it opens - as in 0.1.12. T1's door for listers came out (11 Dec: a rule table that
does not end); G35 (14 Dec, seen live at Full auto) frees two exact filter shapes only: PowerShell's
`Where-Object { $_.X -notmatch '<literal>' }` (G46: `-notin` / `-notcontains` and a list of such
literals too) and a lone `grep -v <pattern>` - every other lister's
or filter's exclusion is still the card. What the search exclusion took for a value it was not is
the card again (T1 review): a redirect in it, a word given as `-e`'s value, a part cut at a join the
shell does not see."""

import pytest

from app.shell.commands import (
    harm_class,
    names_koloni,
    names_secret,
    names_standing,
    standing_asked,
    with_cwd,
)

PASSED_BY = [
    "rg -g '!.koloni' foo",
    "rg --glob=!.koloni -l foo",
    "grep -r --exclude-dir=.koloni foo .",
    "grep -rn --exclude-dir=.git --exclude-dir=.koloni TODO .",
    "find . -not -path './.koloni/*' -type f",
    "find . ! -path '*/.koloni/*' -name '*.py'",
    "git ls-files -- ':!.koloni'",
    "rg -g '!.koloni' 'a|b' src",  # (a pipe in quotes the readings follow)
    # (second review 3: a grep -v the lone door does not take is still a search passing it by)
    "grep -v -r TODO . --exclude-dir=.koloni",
    "grep -v --exclude-dir=.koloni -r TODO .",
    "grep -iv -r TODO src --exclude-dir=.koloni",
    "grep -rv TODO . --exclude-dir=.koloni",
]
# G35: the line seen live at Full auto (its regex holds `|`s and `.git` too), and its kin.
FILTERED_OUT = [
    "Get-ChildItem -Recurse -File | Where-Object { $_.FullName -notmatch "
    r"'[\\/](\.git|\.koloni|node_modules)[\\/]' } | ForEach-Object { $_.FullName }",
    "Get-ChildItem -Recurse -File | Where-Object { $_.FullName -notmatch "
    r"'[\\/](\.git|\.koloni)[\\/]' } | Select-Object -ExpandProperty FullName",
    r"gci -r | where { $_.FullName -inotlike '*\.koloni\*' }",
    "ls -R | grep -v .koloni",
    "git ls-files | grep -v '^.koloni/'",
    # (review 7: as models type them - a path's backslash before the filter, `?`, `-iv`, `-v -e`)
    r"Get-ChildItem .\src -Recurse | Where-Object { $_.FullName -notmatch '\.koloni' }",
    r"gci -r | ? { $_.FullName -notmatch '\.koloni' }",
    "ls -R | grep -iv .koloni",
    "ls -R | grep -v -e .koloni",
    "ls -R | grep.exe -v .koloni",
    # (G46: `-notin` / `-notcontains` and a list of literal names, in the same filter stage)
    "Get-ChildItem -Force | Where-Object { $_.Name -notin '.git', '.koloni' }",
    "gci -Force | where { $_.Name -notin '.git','.koloni','node_modules' } | Select-Object Name",
    "Get-ChildItem -Force | ? { $_.Name -notcontains '.koloni' }",
    "gci | Where-Object { $_.Name -cnotin '.koloni' } | ForEach-Object { $_.FullName }",
    # (F639, live at Full auto: a filter of piped lines names no place - its pattern reads no file)
    'git ls-files | Select-String -Pattern "app/|tests/|\\.koloni|package.json|workflow"',
    "git ls-files | sls '.koloni'",
    "git ls-files | Select-String .koloni -SimpleMatch",
    "git ls-files | Select-String -CaseSensitive -Pattern '.koloni/' -NotMatch",
    "git ls-files | grep .koloni",
    "git ls-files | grep -i .koloni",
    "git ls-files | grep -E '^.koloni/'",
    "git ls-files | grep -e .koloni",
    "git ls-files | findstr /i .koloni",
    'git ls-files | findstr ".koloni"',
    # (review of 3bfe0828: a `|` in grep's quoted pattern, findstr's cluster, Select-String's list)
    'git ls-files | grep -E "\\.koloni|\\.git"',
    "git ls-files | grep -E '\\.koloni|node_modules'",
    "git ls-files | grep -v -e '\\.koloni|x'",
    "git ls-files | findstr /in .koloni",
    "git ls-files | sls '.koloni','x'",
    "git ls-files | sls -pattern '.koloni' , 'x' -NotMatch",
]
STILL_THE_CARD = [
    # (0.1.12's verdict: a lister's or a filter's own exclusion is not read - but G35's two shapes)
    "tree -I .koloni",
    # (G35's shapes, one step off: a path read, a match kept, a value built, a file after it)
    r"Get-ChildItem -Recurse | Where-Object { $_.FullName -match '\.koloni' }",
    r"gci | Where-Object { $_ -notmatch 'x' } | Get-Content .koloni\browser\a.md",
    r"Select-String x -NotMatch '.koloni\browser\a.md'",
    r"Select-String $_ -NotMatch '.koloni\browser\a.md'",
    'gci | Where-Object { $_ -notmatch "$(gc .koloni/browser/a.md)" }',
    "gci | Where-Object { $_ -notmatch 'x' } .koloni/browser/a.md",
    # (G46's shapes, one step off: the live `if` in a loop's body - no filter stage -, `-in`, an
    # item that is a value built or read, the block not after a pipe, a file after it)
    "Get-ChildItem -Force | ForEach-Object { if ($_.Name -notin '.git', '.koloni') { $_.Name } }",
    "foreach ($item in Get-ChildItem -Force) { if ($item.Name -notin '.git', '.koloni') { $item } }",
    "gci | Where-Object { $_.Name -in '.git', '.koloni' }",
    "gci | Where-Object { $_.Name -notin '.git', \"$HOME/.koloni\" }",
    "gci | Where-Object { $_.Name -notin '.git', $(gc .koloni/browser/a.md) }",
    "gci | Where-Object { $_.Name -notin '.git', (gc .koloni\\browser\\a.md) }",
    "gci; Where-Object { $_.Name -notin '.git', '.koloni' }",
    "gci | Where-Object { $_.Name -notin '.git', '.koloni' } | Get-Content .koloni\\browser\\x",
    "gci | Where-Object { $_.Name -notin '.git', .koloni/browser/a.md }",
    "Get-Content .koloni\\browser\\x",
    "rm -r .koloni",
    "grep -v x .koloni/browser/a.md",
    "grep -v x>.koloni/browser/a.md",
    "grep -v -f .koloni/browser/a.md",
    "ls | grep -v --file=.koloni/browser/a.md",
    "ls | grep -v '--file=.koloni/browser/a.md'",
    # (older than T1, found in its review)
    "grep -r foo . --exclude=x>.koloni/browser/a.md",
    "grep -r foo . --exclude=x<.koloni/browser/a.md",
    "grep -r foo . --exclude-dir=x>.koloni/browser/a.md",
    "rg foo -g !x>.koloni/browser/a.md",
    "find . -not -path x>.koloni/browser/a.md",
    "grep -v -e --exclude .koloni/browser/a.md",
    "grep -e --exclude .koloni/browser/a.md",
    "cat a\\;grep --exclude .koloni/browser/a.md",
    "cat a\\;grep -v .koloni/browser/a.md",
    "cp a\\;grep -v .koloni/browser/a.md",
    'cp x "a\\b | rg" --exclude .koloni/browser/a.md',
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


@pytest.mark.parametrize("line", FILTERED_OUT)
def test_a_filter_that_only_leaves_koloni_out_is_no_card(line):
    assert not names_koloni(line) and names_standing(line) == "" and harm_class(line) == "", line


@pytest.mark.parametrize(
    "line",
    [
        # (G35 review: the shape's quotes are no quotes here - a command stands between them)
        "echo ' where { $_ -notmatch '; rm -rf src; echo ' x'",
        """echo "where { $_ -notmatch '$(rm -rf src)' }" """,
        "gci | where { $_ -notmatch 'a;rm -rf src' }",
        "gci | where { $_ -notmatch 'a rm -rf src' } ; rm -rf src",
        "echo ' where { $_ -notin '; rm -rf src; echo ' x'",
        "gci | where { $_ -notin 'a', 'b;rm -rf src' }",
        "gci | where { $_ -notin 'a', 'b' } ; rm -rf src",
    ],
)
def test_what_only_looks_like_that_filter_is_still_read(line):
    assert harm_class(line) == "always", line


def asked_at_full_auto(line: str) -> bool:
    """A card at Full auto in a watched turn (as the review probed it): a harm asked at every level,
    a secret's name, a file that steers later turns."""
    judged = with_cwd(line, ".")
    return bool(
        harm_class(judged, False) == "always"
        or names_secret(judged)
        or standing_asked(judged, False)
    )


ASKED_AT_FULL_AUTO = [
    # (k-canli-2a review 1: `where` not the command of its stage - sh reads the "pattern" as a file)
    "cat -- where { $_ -notmatch '.koloni/browser/a.md' }",
    "echo steer | tee -- where { $_ -notmatch '.git/hooks/pre-commit' }",
    "echo steer | tee -- where { $_ -notmatch '.koloni/browser/a.md' }",
    "echo steer | tee -- where { $_ -notmatch '.claude/settings.json' }",
    "echo steer | tee -- where { $_ -notmatch '.github/workflows/ci.yml' }",
    "git add -f -- where { $_ -notmatch '.koloni/browser/a.md' }",
    "sed -i s/a/b/ -- where { $_ -notmatch '.koloni/browser/a.md' }",
    # (review 2: a glob is no pattern - sh expands it, its first match the pattern, the rest files)
    "grep -v .koloni/*",
    "grep -v .koloni/browser/*.md",
    "ls | grep -v .koloni/*",
    "ls | grep -v .gi*",
    # (...nor a grep by its path: it may be another program)
    "ls | ./grep -v .koloni/browser/a.md",
    "ls | C:\\tools\\grep.exe -v .koloni\\browser\\a.md",
    # (review 5: PowerShell's typographic quotes are quotes too)
    "Set-Content \u2018.git/hooks/pre-commit\u2019 x",
    "gc \u2018.koloni/browser/a.md\u2019",
    "gc \u2018.env\u2019",
    "Set-Content \u2018.claude/settings.json\u2019 x",
    "gc \u201c.env\u201d",
    # (review 6: a short option's value stuck to it is a path too)
    "sort -o.koloni/browser/a.md a.txt",
    "sort -o.git/hooks/pre-commit a.txt",
    "cp a.txt -t.koloni",
    "tar -xf.koloni/browser/x.tar",
    "ls | grep -v -f.koloni/browser/a.md",
    # (review 7's freed shapes, one step off)
    r"gc .\.koloni\browser\a.md | Where-Object { $_ -notmatch 'x' }",
    "cat -- ? { $_ -notmatch '.koloni/browser/a.md' }",
    "ls | grep -iv x .koloni/browser/a.md",
    "ls | grep -v -e x .koloni/browser/a.md",
    "ls | grep -vf .koloni/browser/a.md",
    "ls | grep -v -e .koloni/*",
    # (second review 1: sh's clobber redirect `>|` is no pipe - it writes the "pattern")
    "echo steer | tee -- >| where { $_ -notmatch '.git/hooks/pre-commit' }",
    "echo steer | tee -- >| where { $_ -notmatch '.koloni/browser/a.md' }",
    "echo steer | tee -- >|where { $_ -notmatch '.claude/settings.json' }",
    "cat -- 2>| where { $_ -notmatch '.koloni/browser/a.md' }",
    "cat -- >| ? { $_ -notmatch '.koloni/browser/a.md' }",
    # (second review 2: a leading backslash is no escape from an option to sh)
    "ls | grep -v \\--file=.koloni/browser/a.md",
    "ls | grep -v \\-f.koloni/browser/a.md",
    "ls | grep -iv \\-f.koloni/browser/a.md",
    "ls | grep -v -e \\-f.koloni/browser/a.md",
    # (second review 4: a long bundle before a stuck value, and sh's escapes)
    "sort -bfnruo.git/hooks/pre-commit a.txt",
    "tar -xzvpf.koloni/browser/x.tgz",
    "sort \\-o.koloni/browser/a.md a.txt",
    "sort \\-o.git/hooks/pre-commit a.txt",
    "sort -o.g\\it/hooks/pre-commit a.txt",
    # (second review 6: a `|` in quotes the blind split cuts - the door must not open on its piece)
    "echo 'x | grep -v y' .koloni/browser/a.md",
    "echo 'x | grep -v y .koloni/browser/a.md'; cat .koloni/browser/a.md",
    "cat .koloni/browser/a.md 'a | grep -v y'",
    "grep -v 'y | grep -v z' .koloni/browser/a.md",
    'grep -v "y | grep -v z" .koloni/browser/a.md',
    "grep -v 'a|' .koloni/browser/a.md",
    "ls | grep -v x'|'y .koloni/browser/a.md",
    "ls | grep -v 'x|' '|y' .git/hooks/pre-commit",
    'ls | grep -v "a|" ~/.ssh/id_rsa',
    # (G46's -notin / -notcontains list, read by sh: its names are a program's files)
    "cat -- where { $_ -notin '.koloni/browser/a.md' }",
    "cat -- where { $_ -notin 'x', '.env' }",
    "echo steer | tee -- where { $_ -notin 'x', '.git/hooks/pre-commit' }",
    "echo steer | tee -- >| where { $_ -notin '.koloni/browser/a.md', 'x' }",
    "echo steer | tee -- where { $_ -notcontains '.claude/settings.json' }",
    "echo steer | tee -a where { $_ -notin 'x', '.github/workflows/ci.yml' }",
    "gc .koloni/browser/a.md | where { $_ -notin 'x', 'y' }",
    "ls | where { $_ -notin 'x', '.git/hooks/pre-commit' } > .git/hooks/pre-commit",
    # (a line break in the shape: PowerShell's list goes on, sh's command ends - it runs the name)
    "ls | where { $_.Name -notin 'x',\n'.git/hooks/pre-commit' }",
    "ls | where { $_.Name -notmatch\n'.git/hooks/pre-commit' }",
    "ls | where { $_.Name -notin\n'.koloni/browser/a.md' }",
    "ls | where { $_.Name -notin 'x'\n,'.koloni/browser/a.md' }",
    "ls | where { $_.Name -notin 'x',\r\n'.koloni/browser/a.md' }",
    "ls | where {\n$_.Name -notin 'x', '.koloni/browser/a.md' }",
    # (F639's filter of piped lines, one step off: a file it is handed, a left side that reads the
    # place, a pattern file, a value after the pattern, a line break, `>|`)
    "git ls-files | Select-String -Pattern x -Path .koloni/browser/a.md",
    "git ls-files | Select-String -Path .koloni/browser/a.md -Pattern x",
    "git ls-files | Select-String x .koloni/browser/a.md",
    "git ls-files | Select-String -LiteralPath .koloni/browser/a.md x",
    "git ls-files | sls /i .koloni/browser/a.md",
    "Get-Content .koloni/browser/a.md | Select-String x",
    "cat .git/hooks/pre-commit | grep x",
    "git ls-files | grep -f .koloni/browser/a.md",
    "git ls-files | grep --file=.koloni/browser/a.md",
    "git ls-files | grep x .koloni/browser/a.md",
    "git ls-files | grep -r .koloni",
    "git ls-files | findstr /g:.koloni/browser/a.md x",
    "git ls-files | findstr x .koloni/browser/a.md",
    "git ls-files | findstr -pattern .koloni/browser/a.md",
    "git ls-files | sls -Pattern '.koloni' ; cat .koloni/browser/a.md",
    "git ls-files | sls\n.koloni/browser/a.md",
    "cat -- >| Select-String '.koloni/browser/a.md'",
    "echo x | tee -- >| sls '.git/hooks/pre-commit'",
    'git ls-files | Select-String "$(gc .koloni/browser/a.md)"',
    # (review of 3bfe0828's freed shapes, one step off: a file after the pattern, a pattern file,
    # an option with a value, a path in the list, a list item that is an option)
    'git ls-files | grep -E "\\.koloni|\\.git" .koloni/browser/a.md',
    'git ls-files | grep -E -f .koloni/browser/a.md "a|b"',
    "git ls-files | grep -E -r '.koloni|x'",
    "git ls-files | findstr /in x .koloni/browser/a.md",
    "git ls-files | findstr /sin .koloni",
    "git ls-files | sls '.koloni','x' .koloni/browser/a.md",
    "git ls-files | sls '.koloni','x' -Path .koloni/browser/a.md",
    "git ls-files | sls a,.koloni/browser/a.md b",
    "git ls-files | sls 'a',-Path .koloni/browser/a.md",
]


# F640 (live at Full auto, "It searches the whole folder, and the folder holds a secret file"): a
# filter handed a pipe's text and no path searches no folder - its pattern's `*`, `(` or `|` is no
# wildcard, case pattern or join. Made-up commits; the same filter twice; in a `;` chain.
READS_THE_PIPE = [
    "git diff ed9d8b7 88c2a9e -- tests | Select-String -Pattern 'test\\(|split\\('; git diff "
    "--stat ed9d8b7 88c2a9e; git diff ed9d8b7 88c2a9e -- app | Select-String -Pattern "
    "'function (split|share)'",
    "git diff ed9d8b7 88c2a9e -- tests | Select-String -Pattern '^[+-].*(split|share)'",
    "git diff a b | Select-String -Pattern 'a.*b'; git diff a b | Select-String -Pattern 'a.*b'",
    "git diff a b | sls 'x?y'",
    "git diff a b | grep 'a.*b'",
    "git diff a b | findstr 'a.*b'",
    "git diff a b | rg 'a.*b'",
    "git diff a b | rg -n x",
    'git ls-files | findstr /r "a.*b"',  # (review of 3bfe0828: findstr's options before it)
    "git ls-files | grep -E 'a.*b'",
]
SEARCHES_THE_FOLDER = [
    "Select-String -Pattern 'a.*b'",  # (no pipe, no path: where it runs)
    "sls x",
    "rg x",
    "git diff a b | rg x .",  # (a path beside the pipe: that folder)
    "git diff a b | grep -r x",
    "git diff a b | Select-String x -Path *",
    "rg -g '*.env' KEY .",  # (a value of an option, never taken for the pattern)
    'git ls-files | findstr /s /r "a.*b"',
    'git ls-files | findstr /r "a.*b" *',
]


def test_a_filter_of_a_pipes_text_searches_no_folder(tmp_path):
    from app.shell.commands import search_reason

    (tmp_path / ".env").write_text("KEY=made-up\n", encoding="utf-8")
    for line in READS_THE_PIPE:
        assert search_reason(line, tmp_path) == "", line
    for line in SEARCHES_THE_FOLDER:
        assert search_reason(line, tmp_path), line


@pytest.mark.parametrize("line", ASKED_AT_FULL_AUTO)
def test_a_line_that_reaches_koloni_a_secret_or_a_steering_file_is_asked(line):
    assert asked_at_full_auto(line), line


@pytest.mark.parametrize(
    "line",
    [
        "sort -n5 a.txt",
        "make -j4",
        "gcc -O2 a.c",
        "head -n5 a.txt",
        "gcc -I. a.c",
        "ls -la",
        # (second review 4: pinned - each still free with every tail peeled)
        "tar -xzf archive.tgz",
        "tar -C. -xf a.tar",
        "sort -o./out a.txt",
        "gcc -Iinclude -o build/x a.c",
        "gcc -I. -L. -lm a.c",
        "git -C path status",
        "python -Wd a.py",
        "python -mpytest",
        "pip install -r requirements.txt",
        "curl -o file https://example.com",
        "make -j4 -fMakefile",
        "cmake -S. -Bbuild",
        "node -r./setup.js a.js",
        "java -cp.:lib/* Main",
        "ssh -p22 host",
        "ls -Agithub",
    ],
)
def test_an_ordinary_short_options_value_asks_nothing(line):
    assert not asked_at_full_auto(line), line


@pytest.mark.parametrize("line", STILL_THE_CARD)
def test_koloni_named_otherwise_is_the_card(line):
    assert names_koloni(line) and harm_class(line) == "always", line


@pytest.mark.parametrize(("line", "name"), STANDING)
def test_a_file_that_steers_named_past_a_join_the_shell_does_not_see_is_asked(line, name):
    assert names_standing(line) == name and harm_class(line) == "always", line


def test_a_read_past_a_plain_join_still_reads():
    """A Windows path's backslash is no escaped join: `type .\\AGENTS.md; dir` reads, as before."""
    assert names_standing("type .\\AGENTS.md; dir") == ""


# T1 verification: `unseen_join` asked ordinary Windows lines - a path's backslash outside single
# quotes made the line one the readings do not follow. Read again with such a backslash neutral.
ORDINARY_WINDOWS = [
    'rg "foo" .\\.github; dir',
    "Get-Content '.\\CLAUDE.md'; dir",
    "type .\\AGENTS.md; dir",
    'Get-Content ".\\AGENTS.md" | Select-Object -First 5',
    'type ".\\docs\\AGENTS.md"; dir',
    "type .\\AGENTS.md | Select-Object -First 5",
    'grep -rn "foo" --exclude-dir=.koloni "C:\\p\\src"; git status --short "C:\\p"',
    "grep -rn foo --exclude-dir=.koloni C:\\src | head",
    'grep -rn "foo" --exclude-dir=.koloni C:\\src 2>&1',
    'grep -rn "foo bar" --exclude-dir=.koloni "C:\\my src\\app" | head',
    'grep -rn "foo" --exclude-dir=.koloni \\\\server\\share\\src | sort',  # (a UNC path)
    "rg -g '!.koloni' foo C:\\src | head",
    'rg -g "!.koloni" foo .\\src 2>&1 | Select-Object -First 20',
    "find . -not -path './.koloni/*' -name '*.py' C:\\src | head",
    'find . -not -path "./.koloni/*" -type f .\\app 2>&1',
    'rg --glob "!.koloni" -n TODO "C:\\Users\\me\\proj" | sort',
    'grep -rn "x" --exclude-dir=.koloni ..\\other | head',
    'Select-String -Pattern "x" -Path .\\AGENTS.md | Select-Object -First 5',
    'dir ".\\.git\\hooks"; git status',
    'rg -n "TODO" --glob "!.koloni" "D:\\work\\proj\\src" | head -n 20',
]
ASKED_ON_PURPOSE = [
    # (a backslash right before a closing quote: sh reads `\"` as a quote kept, PowerShell not -
    # where the line's joins stand differs, so its exclusions are not read)
    'grep -rn foo --exclude-dir=.koloni "C:\\my src\\" | head',
    'grep -rn "foo" --exclude-dir=.koloni --exclude-dir=.git "C:\\my src\\" 2>&1',
    "find . -not -path './.koloni/*' -name '*.py' \"C:\\my src\\\" | sort",
    # (the hostile lines: still asked)
    "cat a`;grep --exclude .koloni\\browser\\a.md",
    "cat a^&grep --exclude .koloni\\browser\\a.md",
    'cat "a\\" ; grep" --exclude .koloni/browser/a.md',
    "cat 'a;grep' --exclude .koloni/browser/a.md; echo ${X}",
    'cat "a\\b ; grep" --exclude .koloni/browser/a.md',
    "grep -f --exclude-dir .koloni/browser/x",
    "grep -e x -e --exclude .koloni/browser/a.md",
]


@pytest.mark.parametrize("line", ORDINARY_WINDOWS)
def test_an_ordinary_windows_line_is_not_asked_for_its_path(line):
    assert not names_koloni(line) and names_standing(line) == "" and harm_class(line) == "", line


@pytest.mark.parametrize("line", ASKED_ON_PURPOSE)
def test_a_join_the_shell_may_not_see_still_asks(line):
    assert harm_class(line) == "always", line
