"""K-koordinasyon's command gate (review round 3): what a command is asked may only go up.

Round 2 cured over-asks by narrowing what recognised a harm, and each narrow recogniser failed
open where it missed: commands 650e22a asked about ran with no card. `command_gate.json` holds
each line's verdict as 650e22a gave it - the reviewers' probe lines, the briefs' lines and the
command tests' strings - and HEAD must give at least that: a harm where it had one (`harms`),
a card from `copy_reason` in a copy with links, `installs()`, `web_off_reason` with
http_request off (review round 4). A line meant to go down (an
over-ask cured) is in its `allow`, with why; a known regression still open, in its `xfail`; a
line meant to go up (a hole 650e22a had too: a continued line) in its `up` - harm at least. A line
a branch's worktree must ask (k-okuyucu-3: a write to a place built at run time) is in `shared`,
one never ordinary (a shell a runner is handed: Full auto's judge looks at it) in `judged`, and one
that is no harm and runs no other program (a runner's program's own words) in `own_words`."""

import json
import re
import sys
from pathlib import Path

import pytest

from app.judge import risk_judge
from app.shell import commands, web_reach
from app.workspace import copies

GATE = json.loads(Path(__file__).with_name("command_gate.json").read_text(encoding="utf-8"))


def spellings(path: str) -> dict[str, str]:
    """A path as the probes spelt it: as it is, its `\\` doubled, with `/`, in upper and lower
    case, and Git Bash's `/c/...`."""
    forms = {
        "": path,
        "|dbl": path.replace("\\", "\\\\"),
        "|fwd": path.replace("\\", "/"),
        "|up": path.upper(),
        "|low": path.lower(),
    }
    if re.match(r"[A-Za-z]:", path):
        forms["|bash"] = f"/{path[0].lower()}{path[2:]}".replace("\\", "/")
    return forms


def tokens(tmp_path: Path) -> dict[str, str]:
    """The gate's `<x>` paths, made in this test's folder as the probes laid them out."""
    runtime = tmp_path / "runtime"
    held, users = copies.folders(runtime)[0], copies._both(runtime)[1]
    bases = {
        "uown": users / "a" / "tree",
        "users": users,
        "own": held / "a" / "tree",
        "held": held,
        "worktree": tmp_path / "wt" / "x",
        "project": tmp_path / "proj",
        "runtime": runtime,
        "tmp": tmp_path,
    }
    found = {
        f"<{name}{suffix}>": form
        for name, path in bases.items()
        for suffix, form in spellings(str(path)).items()
    }
    # (the user's data folder as KOLONİ finds it - %LOCALAPPDATA% on Windows, XDG's elsewhere -:
    # no LOCALAPPDATA off Windows)
    local = str(copies._user_data())
    rel = str(users)[len(local) :]
    return {**found, "<la_rel>": rel, "<la_rel|fwd>": rel.replace("\\", "/"), "<la>": local}


def verdict(line: str, tmp_path: Path) -> tuple[bool, bool, bool, bool]:
    project, runtime = tmp_path / "proj", tmp_path / "runtime"
    own = copies.folders(runtime)[0] / "a" / "tree"
    card = commands.copy_reason(
        line, True, str(project), runtime, own, ".", [str(project), str(tmp_path / "wt" / "x")]
    )
    return (
        bool(commands.harms(line)),
        bool(card),
        bool(commands.installs(line)),
        bool(web_reach.web_off_reason(line, ["http_request"])),
    )


def test_no_command_is_asked_less_than_650e22a_asked_it(tmp_path, monkeypatch):
    # (conftest puts the user's data folder at <tmp>/user-data: `%LOCALAPPDATA%` names it)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user-data"))
    values = tokens(tmp_path)
    below = []
    for template, harm, card, install, win32, web in GATE["lines"]:
        if win32 and sys.platform != "win32" or template in GATE["allow"]:
            continue
        line = re.sub(r"<[a-z_]+(?:\|[a-z]+)?>", lambda m: values.get(m[0], m[0]), template)
        harm = harm or template in GATE["up"]  # (meant to go up)
        now = verdict(line, tmp_path)
        if (
            harm
            and not now[0]
            or card
            and not now[1]
            or install
            and not now[2]
            or web
            and not now[3]
        ):
            below.append(template)
    xfail = set(GATE["xfail"])
    regressed = [line for line in below if line not in xfail]
    fixed = [
        line
        for line in GATE["xfail"]
        if line not in below
        and (sys.platform == "win32" or not next(row[4] for row in GATE["lines"] if row[0] == line))
    ]
    assert not regressed, "asked less than at 650e22a:\n" + "\n".join(regressed)
    assert not fixed, "asked again - take them out of command_gate.json's xfail:\n" + "\n".join(
        fixed
    )


def test_a_line_let_into_koloni_is_as_it_would_be_in_any_folder(tmp_path):
    """0.2.2: `.koloni` but KOLONİ's own three is a folder of the project like another: a line
    allowed for it has the verdict of the same line with `docs` there."""
    let = [line for line, why in GATE["allow"].items() if why.startswith("0.2.2: `.koloni` but")]
    assert len(let) == 146
    values = tokens(tmp_path)
    for line in let:
        named = re.sub(r"<[a-z_]+(?:\|[a-z]+)?>", lambda m: values.get(m[0], m[0]), line)
        docs = re.sub(r"""(?i)\.k\^?o(?:""|`)?loni""", "docs", named)
        assert docs != named and verdict(named, tmp_path) == verdict(docs, tmp_path), line


def test_the_gate_holds_its_lines_once_and_every_allowed_line_has_a_reason():
    names = [row[0] for row in GATE["lines"]]
    assert len(names) == len(set(names))
    assert set(GATE["allow"]) <= set(names) and set(GATE["xfail"]) <= set(names)
    assert set(GATE["up"]) <= set(names) and not set(GATE["up"]) & set(GATE["allow"])
    assert set(GATE["shared"]) <= set(names) and not set(GATE["shared"]) & set(GATE["allow"])
    assert set(GATE["judged"]) <= set(names) and not set(GATE["judged"]) & set(GATE["allow"])
    assert set(GATE["own_words"]) <= set(names) and not set(GATE["own_words"]) & set(GATE["judged"])
    assert all(reason.strip() for reason in GATE["allow"].values())


def test_in_a_branchs_worktree_every_shared_line_is_asked():
    # (k-okuyucu-3: `verdict` reads a copy's card; a branch's worktree asks `reaches_shared_git`
    # too - a write to a place built at run time may be the user's own repository)
    missing = [line for line in GATE["shared"] if not commands.reaches_shared_git(line, "koloni/x")]
    assert not missing, "\n".join(missing)


def test_a_judged_line_is_never_ordinary():
    # (k-okuyucu-3 round 3: a shell or a program a runner is handed - `poetry run cmd /c ...` - was
    # never covered by the runner's "Always run" rule, its program spelt by a path too; the rules
    # gone (0.2.1), it is never let by as ordinary either: the judge looks at it)
    let_by = [line for line in GATE["judged"] if risk_judge.ordinary(line, npm_run=True)]
    assert not let_by, "\n".join(let_by)


def test_a_runners_programs_own_words_are_no_harm_and_run_no_other_program():
    # (k-okuyucu-3 round 4: `uv run ruff format .` is ruff's - no harm, nor another program run)
    asked = [
        line for line in GATE["own_words"] if commands.harms(line) or commands.runs_another(line)
    ]
    assert not asked, "\n".join(asked)


def test_every_line_is_read_as_written_too():
    # (k-okuyucu-2: a stripped, joined or normalised reading may only add - never stand in for
    # the line as written: a data heredoc's body once cut the commands after it)
    missing = [row[0] for row in GATE["lines"] if row[0] not in commands._readings(row[0])]
    assert not missing, "\n".join(missing[:20])


def test_a_file_named_secret_is_no_plain_read():
    # (k-duzelt-away's review: secret.txt and secrets.txt are secrets' names - asked at every level)
    for line in [
        "cat secret.txt",
        "cat secrets.txt",
        "head -n 5 out/secret.txt",
        "git show HEAD:.env",
    ]:
        assert commands.names_secret(line) and not commands.only_reads(line), line


def test_a_secrets_name_in_quoted_pieces_or_escaped_is_a_secrets_name():
    # (Review of k-okuma-yol: pwsh and sh join quoted pieces of one word - `.e'nv'` is `.env` -
    # and in sh `.e\nv` is `.env` too: the project's own .env so named is asked at every level)
    for line in ["cat .e'nv'", 'cat ".e"nv', r"type .\.e'nv'", r"cat .e\nv"]:
        assert commands.names_secret(line), line
    # (and the plain forms are plain reads, an option's value and a quoted name too)
    for line in [
        r"type src\a.py",
        "cat src/a.py",
        "cat 'README.md'",
        "Get-Content -Path:'README.md'",
        "grep --file=README.md README.md",
    ]:
        assert not commands.names_secret(line), line
        assert commands.only_reads(line), line


RECURSES = [
    "grep --rec KEY .",
    "grep --der KEY .",
    "grep -d rec KEY .",
    "grep --dir recurse KEY .",
    "grep --directories=rec KEY .",
    "grep -drecurse KEY .",
]


@pytest.mark.parametrize("line", RECURSES)
def test_greps_shortened_ways_into_every_folder_are_a_folder_search(tmp_path, line):
    # (grep takes any unambiguous prefix of a long option, and `-d` with any value: `--der` read
    # through junctions out of the project, `--rec` printed a .env's line beside it unasked)
    (tmp_path / ".env").write_text("API_KEY=made-up\n", encoding="utf-8")
    assert not commands.only_reads(line) and commands.searches_folder(line), line
    assert commands.search_reason(line, tmp_path), line


LISTS_ALL = ["ls --recursive .", "ls --rec --dereference .", "gci -s", "gci -s ."]
# (PowerShell takes `-Recurse:$true` as `-r:1`, and `-Depth` by any prefix: k-link-oku's review)
LISTS_ALL += ["gci -r:1 sub", "gci -s:1", "gci -rec:1", "ls -r:1", "gci -d 3", "gci -de 3"]
LISTS_ALL += ["gci -de:3", "gci -d:2 src"]


@pytest.mark.parametrize("line", LISTS_ALL)
def test_a_listers_long_or_aliased_recursion_is_no_plain_read(line):
    assert not commands.only_reads(line), line


@pytest.mark.parametrize("line", ["ls -d src", "ls -d", "gci src", "ls -la src"])
def test_a_lister_of_one_folder_stays_a_plain_read(line):
    # (`ls -d src` lists the folder itself: `-d` is `-Depth` only with a number)
    assert commands.only_reads(line), line
