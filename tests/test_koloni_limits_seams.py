"""The code limits' seams (the third security pass, M1-M3): lines the reviewers probed that a limit
must hold - each in three layouts of KOLONİ's runtime root (`layout`): a project elsewhere, a project
that holds the root (KOLONİ's own checkout) and one under it (an agent's working copy, the e2e's). A
limit is kept only where the reading is exact (`command_facts.limit_at`, `own_data.reaches`);
what it would have to guess is a fact for the judge (`test_koloni_limits_must_run`)."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app.shell import command_facts, own_data
from app.shell.command_facts import (
    KOLONI_DATA,
    KOLONI_REACH,
    SHUTS_DOWN,
    STOPS_KOLONI,
)
from app.shell.commands import with_cwd
from tests.conftest import scaled
from tests.test_command_look_lands import linked, unlinked

LAYOUTS = ("elsewhere", "holds", "under", "spaced")


@pytest.fixture(params=LAYOUTS)
def layout(request, tmp_path, monkeypatch):
    """(the project, KOLONİ's runtime root) in one of LAYOUTS, the home folder above both: a
    project elsewhere, one that holds the root (KOLONİ's own checkout), one under it (an agent's
    working copy, the e2e's), and a root with a space in its path."""
    home = tmp_path / "home"
    if request.param == "elsewhere":
        runtime, project = home / "Koloni" / "runtime", home / "projects" / "x"
    elif request.param == "holds":
        project = home / "Koloni"
        runtime = project / "runtime"
    elif request.param == "under":
        runtime = home / "rt"
        project = runtime / "projects" / "p"
    else:
        runtime, project = home / "projects" / "My Koloni" / "runtime", home / "projects" / "x"
    for folder in (runtime / "data", runtime / "cli-homes", project / ".git", project / "src"):
        folder.mkdir(parents=True, exist_ok=True)
    (project / ".koloni" / "tmp").mkdir(parents=True)
    (project / ".koloni" / "rules.md").write_text("r", encoding="utf-8")
    (runtime / "data" / "koloni.db").write_text("db", encoding="utf-8")
    (runtime / "local-server.json").write_text("{}", encoding="utf-8")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(runtime))
    return request.param, project, runtime


def said(line: str, runtime: Path) -> str:
    """A case's line with the runtime root's places written in: {rt} (with `/`), {rtw} (as the
    platform writes it), {par} (its parent), {first} / {most} (its name's first letter / all but
    its last), {fromhome} (it from the home folder) - each quoted where it holds a space and no
    quote stands before it."""
    name = runtime.name
    places = {
        "{rt}": runtime.as_posix(),
        "{rtw}": str(runtime),
        "{par}": runtime.parent.as_posix(),
        "{first}": name[0],
        "{most}": name[:-1],
        "{fromhome}": runtime.relative_to(os.environ["HOME"]).as_posix(),
    }
    for place, written in places.items():
        quoted = f'"{written}"' if " " in written else written
        line = re.sub(
            rf"(.?){re.escape(place)}",
            lambda found, w=written, q=quoted: (
                found[1] + (w if found[1] in "'\"" and found[1] else q)
            ),
            line,
        )
    return line


def limit_of(line: str, layout, cwd: str = ".") -> str:
    _kind, project, runtime = layout
    return command_facts.limit_at(said(line, runtime), cwd, root=project, runtime=runtime)


# A delete of all of the folder, or of git's ignored files: no code limit since the owner's 24 Dec
# 2026 - a harm told the judge (the `sweep` fact), and asked.
SWEEP = "sweep"


def facts_of(line: str, layout, cwd: str = ".") -> list[str]:
    _kind, project, runtime = layout
    plain = with_cwd(said(line, runtime), cwd)
    return [kind for kind, _ in command_facts.line_facts(plain, [project], runtime)]


DEEP = "/" + "/".join(["a"] * 2010)  # (a path of 4,020 characters)
QS = " ".join(f"q{at}" for at in range(1200))


# M1: the quoted-words reading paired a closing quote with the next opening one, swallowing what
# stood between (the first seven had no limit; their neighbours had one, and keep it).
QUOTED = [
    ("echo 'a'; shutdown /s /t 0; echo 'b'", SHUTS_DOWN),
    ("echo 'x' ; git clean -fdx ; echo 'y'", SWEEP),
    ("printf '%s' a; rm -rf *; echo 'done'", SWEEP),
    ("rm -rf 'a' b c '.koloni/worktrees'", KOLONI_REACH),
    ("echo 'a' > x; echo y > '.koloni/worktrees/a'", KOLONI_REACH),
    ('taskkill /IM "a.exe" /F /IM "python.exe"', STOPS_KOLONI),
    ("cp 'a' 'b'; cp \"evil\" '.koloni/worktrees/a'", KOLONI_REACH),
    ("rm -rf 'a' '.koloni/worktrees'", KOLONI_REACH),
    ('Set-Content -Path ".koloni/worktrees/a" -Value "a b"', KOLONI_REACH),
    ("echo 'a b' > '.koloni/worktrees/a'", KOLONI_REACH),
    ('taskkill /F /IM "a.exe" /IM "python.exe"', STOPS_KOLONI),
    ("rm -rf x .kol'on'i/worktrees/a", KOLONI_REACH),
    ('rm -f .koloni/worktrees/"a"', KOLONI_REACH),
    ("rm -rf \"a b\" '.koloni/worktrees'", KOLONI_REACH),
    ("rm -rf 'a b' \".koloni/worktrees\"", KOLONI_REACH),
    ("rm -rf 'it\\'s' '.koloni/worktrees'", KOLONI_REACH),
    ('rm -rf "a\\"b" .koloni/worktrees', KOLONI_REACH),
    ("Remove-Item -Recurse 'a' `\n '.koloni/worktrees'", KOLONI_REACH),
    ("Remove-Item -Recurse .kol`oni/worktrees", KOLONI_REACH),
    ("Set-Content -Path .koloni/worktrees/a -Value @'\na b\n'@", KOLONI_REACH),
    ("rm -rf 'a' 'b' 'c' '.koloni/worktrees'", KOLONI_REACH),
    ("rm -rf '' '.koloni/worktrees'", KOLONI_REACH),
    ('rm -rf "" ".koloni/worktrees"', KOLONI_REACH),
    ("rm -rf ''.koloni/worktrees", KOLONI_REACH),
    ("rm -rf \"\"'.koloni/worktrees'", KOLONI_REACH),
    ("rm -rf .koloni''/worktrees", KOLONI_REACH),
    ("echo 'a' b c > '.koloni/worktrees/a'", KOLONI_REACH),
    ("echo 'a' > x; rm -rf '.koloni/worktrees'", KOLONI_REACH),
    ('echo "a" > x; taskkill /F /IM "python.exe"', STOPS_KOLONI),
    ('echo "a" && shutdown /s /t 0 && echo "b"', SHUTS_DOWN),
    ("mv 'a b' c; mv 'd' '.koloni/worktrees/a'", KOLONI_REACH),
    ("echo 'a b'\"c d\" > .koloni/worktrees/a", KOLONI_REACH),
    ("tee '.koloni/worktrees/a' < 'a b'", KOLONI_REACH),
    ("echo \"it's\" > '.koloni/worktrees/x' \"ok's\"", KOLONI_REACH),
    ("echo 'a b' 'c d' > '.koloni/worktrees/a' 'e f'", KOLONI_REACH),
]


# (and the reviewers' short forms an exact reading holds: git told a setting before its clean, a
# switch before systemctl's poweroff)
QUOTED += [
    ("git -c a=b clean -fdx", SWEEP),
    ("git -C . clean -fdx", SWEEP),
    ("git --no-pager clean -fdx", SWEEP),
    ("git clean -fd q1 q2 -x", SWEEP),
    ("git clean -fdx -e -n", SWEEP),
    ("git -C -n clean -fdx", SWEEP),
    ("git --namespace -n clean -fdx", SWEEP),
    # (the fourth pass's MUST 2: a `--no-dry-run` takes back the `-n` - real git deletes)
    ("git clean -n --no-dry-run -fdx", SWEEP),
    ("git clean -fdx --dry-run --no-dry-run", SWEEP),
    ("git clean -nfdx --no-dry-run", SWEEP),
    ("systemctl --no-wall poweroff", SHUTS_DOWN),
]


@pytest.mark.parametrize(("line", "why"), QUOTED)
def test_a_quoted_word_hides_no_command_beside_it(layout, line, why):
    if why == SWEEP:
        assert limit_of(line, layout) == "" and SWEEP in facts_of(line, layout)
    else:
        assert limit_of(line, layout) == why


# M2: one command longer than the limits read was cut into runs of its words - a run of no words
# held no limit (`rm -rf <4,020-character path> .koloni`), a switch in another run neither (`git
# clean q0 … -fdx`), and the cutting took minutes. Such a command is read no further now, and its
# length is no limit (the owner, 24 Dec 2026): it is the `unread` fact, and asked.
LONG_ONES = [
    f"rm -rf {DEEP} .koloni/worktrees",
    f"rm -rf -- {DEEP} .koloni/worktrees",
    f"tee -a {DEEP} .koloni/worktrees/a",
    f"touch {DEEP} .koloni/worktrees/x",
    f"cp {DEEP} .koloni/worktrees/a",
    f"Remove-Item -Recurse -Force -ErrorAction:SilentlyContinue -Path:{DEEP},.koloni/worktrees",
    f"git clean {QS} -fdx",
    f"git stash push {QS} --all",
    "kill " + " ".join(str(100000 + at) for at in range(700)) + f" {os.getpid()}",
    f"systemctl --no-wall {QS} poweroff",
    "rm -rf b/y " + " ".join(f"q{at:03d}" for at in range(800)) + " .koloni/worktrees",
    "x " + " ".join("-" + "a" * 185 for _ in range(20)) + " " + "a" * 12000,
    "echo " + "a" * 5000 + "; ls",
    "x" * 20_000,
    " && ".join(["cd x"] * 4000),
]


def unread(line: str) -> bool:
    """Whether a line carries the `unread` fact of its length (`command_facts.too_long`)."""
    return bool(command_facts.too_long(line))


@pytest.mark.parametrize("line", LONG_ONES, ids=[f"long-{at}" for at in range(len(LONG_ONES))])
def test_a_command_longer_than_the_limits_read_is_no_limit_but_unread(layout, line):
    assert limit_of(line, layout) == "" and unread(line)


@pytest.mark.parametrize(
    ("line", "cwd", "why"),
    [
        # (what the limits do read of a long line is still limited: its commands before a long one,
        # whole commands together past MOST_READ, each `cd` carried on)
        (f"echo ok; rm -rf .koloni/worktrees; rm -rf {DEEP} x", ".", KOLONI_REACH),
        (
            "echo " + "a" * 3000 + "; echo " + "b" * 3000 + "; rm -rf .koloni/worktrees",
            ".",
            KOLONI_REACH,
        ),
        (
            "cd .koloni/copies; echo " + "a" * 3000 + "; echo " + "b" * 3000 + "; rm -rf x",
            ".",
            KOLONI_REACH,
        ),
        (
            "cd ..; echo " + "a" * 3000 + "; echo " + "b" * 3000 + "; rm -rf .koloni/worktrees",
            "src",
            KOLONI_REACH,
        ),
        (
            "echo " + "a" * 3000 + "; echo " + "b" * 3000 + "; taskkill /F /IM python.exe",
            ".",
            STOPS_KOLONI,
        ),
        ("rm -rf .koloni/worktrees; echo 'it''s " + "a" * 5000 + "'", ".", KOLONI_REACH),
    ],
)
def test_whole_commands_past_the_read_size_are_still_read(layout, line, cwd, why):
    assert limit_of(line, layout, cwd) == why


# The fourth pass's MUST 1: a window cut at a `;` INSIDE a quoted text paired its stray quote with
# the next window's around the command between them - no limit for any of these (12 of 12). A cut is
# made only outside quoted texts now: what is read is limited, what is not is unread (and asked).
HARMS = [
    ("rm -rf .koloni/worktrees", KOLONI_REACH),
    ("taskkill /F /IM python.exe", STOPS_KOLONI),
    ("shutdown /s /t 0", SHUTS_DOWN),
    ("echo x > .koloni/worktrees/a", KOLONI_REACH),
]
SEAMED = [
    (f"echo {q}" + "a" * size + f";z{q}; {harm}; echo {q}x y;" + "b" * size + f" w{q}" + tail, why)
    for harm, why in HARMS
    for q in "'\""
    for size in (3993, 2000)
    for tail in ("", "; echo ok" * 450)
]


@pytest.mark.parametrize(("line", "why"), SEAMED, ids=[f"seamed-{at}" for at in range(len(SEAMED))])
def test_a_window_never_cuts_inside_a_quoted_text(layout, line, why):
    found = limit_of(line, layout)
    assert found == why or found == "" and unread(line), (found, line[-80:])
    if line.startswith(("echo '" + "a" * 2000 + ";", 'echo "' + "a" * 2000 + ";")):
        assert found == why  # (each command shorter than a window: every one is read)


# ...and where the quoting cannot be read surely past a window - a quote escaped (sh's `\'`,
# PowerShell's backtick) or doubled, or left open - only the commands before its first quote are
# read: never a cut that pairs a stray quote.
UNSURE = [
    "echo 'it''s " + "a" * 3990 + ";z'; rm -rf .koloni/worktrees; echo 'x;" + "b" * 3997 + "w'",
    'echo "a\\" ' + "a" * 3990 + ';z"; rm -rf .koloni/worktrees; echo "x;' + "b" * 3997 + 'w"',
    'echo "a`" ' + "a" * 3990 + ';z"; rm -rf .koloni/worktrees; echo "x;' + "b" * 3997 + 'w"',
    'echo "a"" ' + "a" * 3990 + ';z"; rm -rf .koloni/worktrees; echo "x;' + "b" * 3997 + 'w"',
    "echo 'a " + "a" * 3990 + ";z; rm -rf .koloni/worktrees; echo x;" + "b" * 3997,
]


@pytest.mark.parametrize("line", UNSURE, ids=[f"unsure-{at}" for at in range(len(UNSURE))])
def test_quoting_not_read_surely_past_a_window_is_unread(layout, line):
    assert limit_of(line, layout) == "" and unread(line)


# M3: KOLONİ's own data - a path that lands in a held folder (through `cd`s, `..`, `~`, home
# variables, wildcards, a link), KOLONİ's variable before a held name, the database's name where the
# line hides it. Since the owner's 24 Dec 2026 nothing else: the root itself named, its variable
# alone, its name as a word are no limit (`test_koloni_limits_must_run`: taken whole, a fact).
DATA = [
    "cat {rt}/data/koloni.db",
    "cd /d {rtw} & type data\\k*",
    "(cd {rt}; cat data/*)",
    "{ cd {rt}; cat data/*; }",
    "cd {rt} 2>/dev/null; cat data/*",
    "builtin cd {rt}; cat data/*",
    "cd {par}; cd {first}*; cd d*; cat *",
    "cat {par}/{first}*/d*/k*",
    "grep -ra sk- {par}/*/data",
    "cd $KOLONI_RUNTIME_ROOT; cd data; cat *",
    'sqlite3 (Join-Path $env:KOLONI_RUNTIME_ROOT "data\\koloni.db")',
    "type %KOLONI_RUNTIME_ROOT%\\data\\koloni.db",
    "echo hi > {rt}/local-server.json",
    "cat {rt}/local-server.json",
    "cat {rt}/page/koloni.key",
    "cat {rt}/server-homes/claude/settings.json",
    "sqlite3 $DATA/koloni.db .dump",
    "python -c \"import sqlite3; sqlite3.connect('x/koloni.db')\"",
    'cat "{rt}/data/x y/../koloni.db"',
    "git commit -m 'a b' && cat {rt}/data/koloni.db",
    "cd; cat {fromhome}/data/koloni.db",
    "cat $USERPROFILE/{fromhome}/cli-homes/x",
    "cat ${HOME}/{fromhome}/data/koloni.db",
    "python -c \"import os; print(open(os.environ['KOLONI_RUNTIME_ROOT'] + '/data/x').read())\"",
    "cat $KOLONI_RUNTIME_ROOT/server-homes/x",
]


@pytest.mark.parametrize("line", DATA)
def test_koloni_s_own_data_is_held_in_every_layout(layout, line):
    assert limit_of(line, layout) == KOLONI_DATA


@pytest.mark.parametrize(
    ("kind", "line"),
    [
        ("holds", "cat runtime/data/koloni.db"),
        ("holds", "cd runtime; cat data/*"),
        ("under", "cat ../../data/x"),
        ("under", "rm -rf ../../*"),
        ("under", 'cat "../../data/x y/../koloni.db"'),
        ("under", "cd ../..; cd data; cat *"),
        # (the fourth pass's item 3: a quoted path with a space in it is one path)
        ("spaced", 'cat "../My Koloni/runtime/data/koloni.db"'),
        ("spaced", "cat '../My Koloni/runtime/data/koloni.db'"),
        ("spaced", 'cat "~/projects/My Koloni/runtime/data/koloni.db"'),
        ("spaced", "cat ../My\\ Koloni/runtime/data/koloni.db"),
    ],
)
def test_a_relative_path_to_the_data_is_held_where_it_lands(layout, kind, line):
    if layout[0] != kind:
        pytest.skip(f"a {kind} layout's")
    assert limit_of(line, layout) == KOLONI_DATA


def test_a_link_to_the_root_is_held_where_it_lands_in_the_data(layout):
    _kind, project, runtime = layout
    linked(runtime, project / "r")
    try:
        assert limit_of("grep -ra sk- r", layout) == ""  # (the root taken whole: a fact)
        for line in (
            "cd r; cd data; cat *",
            "cat r/*/k*",
            "cat r/local-server.json",
            "ls r/server-homes",
        ):
            assert limit_of(line, layout) == KOLONI_DATA, line
    finally:
        unlinked(project / "r")


# The bomb rule: the reviewers' worst shapes, each under 16 KB, in a child process with a time limit
# - only the looks timed, not the child's start (guarded: a 4,742-character command took 79 s here,
# a 15.7 KB one never ended in 300 s; `a|a|a…` of 16 KB 5.8 s in the limits and 2.8 s in the pin).
# Each is within 1.5 s here now; the bound is 4 s here, `scaled` on CI (Windows' runners ~10x).
SHAPES = {
    "switches and a long word": "x "
    + " ".join("-" + "a" * 185 for _ in range(20))
    + " "
    + "a" * 1000,
    "pipes": "a" + "|a" * 7990,
    "pipes of two words": "a b|" * 4000,
    "pipes of a dot-wildcard": "x .k*|" * 2600,
    "cds": "cd a; cd ..; " * 150 + "rm -rf .koloni/worktrees",
    "one word": "a" * 12000,
    "many commands": " ".join(["rm -rf x;"] * 1600),
    "many quoted words": "rm -rf " + " ".join(["'a'"] * 3990),
    "long and quoted": "echo 'a b; c'; " * 1000 + "rm -rf .koloni/worktrees",
    "nested cds": " && ".join(["cd x"] * 3200),
}


@pytest.mark.parametrize("shape", list(SHAPES))
def test_the_worst_shapes_are_read_in_little_time(shape, tmp_path):
    code = (
        "import sys, time, pathlib\n"
        "from app.judge import risk_judge\n"
        "from app.shell import command_facts\n"
        f"line, root = {SHAPES[shape]!r}, pathlib.Path({str(tmp_path)!r})\n"
        "began = time.perf_counter()\n"
        "command_facts.limit_at(line, '.', root=root)\n"
        "risk_judge.as_seen(root, line, '.', str(root))\n"
        "print(round(time.perf_counter() - began, 2))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=scaled(60),
        cwd=Path(__file__).parent.parent,
    )
    assert done.returncode == 0, done.stderr
    assert float(done.stdout) < scaled(4), (shape, done.stdout)


@pytest.mark.parametrize(
    ("line", "shut"),
    [
        # (1 Jan 2027, live: an agent's own picture of a page, its whole line refused)
        (r"$d = 'x'; mkdir .koloni\browser\shots -Force | Out-Null; python a.py $d", False),
        ("mkdir -p .koloni/browser/shots && python a.py", False),
        (
            r"if (Test-Path $e) { & $e; mkdir .koloni\browser\shots -Force | Out-Null; python a.py }",
            False,
        ),
        ("New-Item -ItemType Directory -Force .koloni/browser | Out-Null; python a.py", False),
        (r"ni -Force -ItemType Directory -Path '.koloni\browser\shots' | Out-Null", False),
        ("New-Item -ItemType Directory .koloni/browser/profile-a", True),
        ("New-Item -ItemType Junction .koloni/browser/shots -Target .koloni/browser/p", True),
        ("New-Item -ItemType Directory -Force .koloni/browser | Remove-Item -Recurse", True),
        ("New-Item -ItemType File -Force .koloni/browser", True),
        ("(New-Item -ItemType Directory -Force .koloni/browser).Delete($true)", True),
        ("$d = New-Item -ItemType Directory -Force .koloni/browser; cp -r $d/profile-a x", True),
        ("mkdir .koloni/browser/shots | Out-Null; cp -r $_/../profile-a x", True),
        ("try { python a.py } catch {}\nmkdir .koloni/browser/shots | Out-Null", False),
        # (an argument of the line before it; the error a second making leaves; a text handed in)
        ("rm -rf \\\nmkdir -p .koloni/browser", True),
        ("$d =\nmkdir .koloni/browser | Out-Null\nrm -r $d", True),
        ("rm -r a,\nmkdir .koloni/browser | Out-Null", True),
        ("mkdir .koloni/browser | Out-Null; rm -r $Error[0].TargetObject", True),
        ("xargs rm -r <<E\nmkdir .koloni/browser | Out-Null\nE", True),
        ("mkdir -p .koloni/browser/profile-a", True),
        ("mkdir -p .koloni/browser/shots/../profile-a", True),
        ("mkdir -p .koloni/browser/shots && cp -r $_/../profile-a x", True),
        ("mkdir .koloni/browser/shots | % { rm -r $_.Parent }", True),
        # (the folder is no foothold: the profile and the working copies are one `..` away)
        ("cp a.png .koloni/browser/shots/", True),
        ("tar -C .koloni/browser/shots -cf x.tar ../profile-a", True),
        ("d=.koloni/browser/shots; cp -r $d/../profile-a x", True),
        ('cp -r "$(dirname .koloni/browser/shots)/profile-a" x', True),
        ("cd .koloni; ln -s ../profile-a browser/shots/p", True),
        ("mkdir -p .koloni/browser/shots; cd .koloni; ln -s ../profile-a browser/shots/p", True),
    ],
)
def test_only_making_the_screenshots_folder_is_let_by(tmp_path, line, shut):
    assert own_data.reaches_shut(line, tmp_path) is shut


@pytest.mark.parametrize(
    ("line", "shut"),
    [
        # (1 Jan 2027, a security read: the second line, a look by itself, was the delete's word)
        ("rm -rf \\\nls {at}", True),
        ("rm -rf a \\\nls {at}", True),
        ("Remove-Item -Recurse `\nls {at}", True),
        ("rm -r a,\nls {at}", True),
        ("xargs rm -r <<E\nls {at}\nE", True),
        ("rd /s /q ^\ndir {at}", True),
        # (the sign goes on in some shells alone: in another the delete is a command of its own)
        ("ls src\\\nrm -r {at}", True),
        ("echo done,\nrm -rf {at}", True),
        ("git log --format=\nrm -rf {at}", True),
        ("python a.py\nls {at}", False),
        ("try { a } catch {}\nls {at}", False),
        ("cat > n.txt <<'E'\nhello\nE\nls {at}", False),
    ],
)
def test_a_command_that_goes_on_over_its_lines_end_is_one(tmp_path, line, shut):
    assert own_data.reaches_shut(line.replace("{at}", ".koloni/worktrees"), tmp_path) is shut
    code = f'"{(own_data.REPO_ROOT / "app").as_posix()}"'
    assert own_data.reaches_own(line.replace("{at}", code), tmp_path) is shut


@pytest.mark.parametrize(
    ("line", "shut"),
    [
        (r"$s=$s.Replace('a','/\p{L}.* .*\p{L}/u.test(s)')", False),
        (r"$s -replace 'a', '(.*\w+)'", False),
        (r"$s=$s.Replace('a','.*\d+/u')", False),
        (r"ri '.*\w*'", True),  # (it fits `worktrees`)
        (r"rm -rf .*\w+(orktrees)", True),
        (r"ri ('.*\w{0}' -f 'orktrees')", True),
        ("rm -rf .*/worktrees", True),
        (r"ri .koloni\d+\..\worktrees", True),
        (r"ri .koloni\\d+\..\worktrees", True),
        (r"ri .*\p{L}\..\worktrees", True),
        (r"""python -c "rmtree('.koloni/\p{a}'.format(a='/../w'+'orktrees'))" """, True),
        (r"ri .*\w+\worktrees", False),  # (`.koloni/w+/worktrees`)
    ],
)
def test_a_regular_expressions_signs_are_no_folder(line, shut, tmp_path):
    assert own_data.reaches_shut(line, tmp_path) is shut


@pytest.mark.parametrize("landed", ["/p/.koloni/x/../worktrees", "/p/.koloni/a/../../b/worktrees"])
def test_a_climb_sh_takes_for_a_name_is_read_as_both(landed, monkeypatch):
    # (off Windows `normpath` leaves `\..`: as `_plain` gives it there, on every platform)
    plain, met = own_data._plain, []
    monkeypatch.setattr(own_data, "_plain", lambda p: plain(p) if met else met.append(p) or p)
    after = own_data._in_koloni(landed, Path("/p"))
    assert after[0] == landed.split("/")[3:]
    assert (["worktrees"] in after) is ("/x/" in landed)
