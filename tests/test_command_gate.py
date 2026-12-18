"""K-koordinasyon's command gate (review round 3): what a command is asked may only go up.

Round 2 cured over-asks by narrowing what recognised a harm, and each narrow recogniser failed
open where it missed: commands 650e22a asked about ran with no card. `command_gate.json` holds
each line's verdict as 650e22a gave it - the reviewers' probe lines, the briefs' lines and the
command tests' strings - and HEAD must give at least that: `harm_class` (none < soft < always),
a card from `copy_reason` in a copy with links, `installs()`, `web_off_reason` with
http_request off (review round 4). A line meant to go down (an
over-ask cured) is in its `allow`, with why; a known regression still open, in its `xfail`; a
line meant to go up (a hole 650e22a had too: a continued line) in its `up` - harm at least. A line
a branch's worktree must ask (k-okuyucu-3: a write to a place built at run time) is in `shared`,
one a rule never covers (a shell a runner is handed) in `unruled`, with that rule, and one its
rule must still cover, as no harm and no other program run (a runner's program's own words), in
`ruled`."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app.shell import commands, link_reads
from app.workspace import copies
from tests.conftest import scaled
from tests.test_full_auto_judge_list import link, unlink

GATE = json.loads(Path(__file__).with_name("command_gate.json").read_text(encoding="utf-8"))
RANK = {"": 0, "soft": 1, "always": 2}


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


def verdict(line: str, tmp_path: Path) -> tuple[int, bool, bool, bool]:
    project, runtime = tmp_path / "proj", tmp_path / "runtime"
    own = copies.folders(runtime)[0] / "a" / "tree"
    card = commands.copy_reason(
        line, True, str(project), runtime, own, ".", [str(project), str(tmp_path / "wt" / "x")]
    )
    return (
        RANK[commands.harm_class(line)],
        bool(card),
        bool(commands.installs(line)),
        bool(commands.web_off_reason(line, ["http_request"])),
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
        harm = max(harm, 1) if template in GATE["up"] else harm  # (meant to go up: harm at least)
        now = verdict(line, tmp_path)
        if now[0] < harm or card and not now[1] or install and not now[2] or web and not now[3]:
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


def test_the_gate_holds_its_lines_once_and_every_allowed_line_has_a_reason():
    names = [row[0] for row in GATE["lines"]]
    assert len(names) == len(set(names))
    assert set(GATE["allow"]) <= set(names) and set(GATE["xfail"]) <= set(names)
    assert set(GATE["up"]) <= set(names) and not set(GATE["up"]) & set(GATE["allow"])
    assert set(GATE["shared"]) <= set(names) and not set(GATE["shared"]) & set(GATE["allow"])
    assert set(GATE["unruled"]) <= set(names) and not set(GATE["unruled"]) & set(GATE["allow"])
    assert set(GATE["ruled"]) <= set(names) and not set(GATE["ruled"]) & set(GATE["unruled"])
    assert all(reason.strip() for reason in GATE["allow"].values())


def test_in_a_branchs_worktree_every_shared_line_is_asked():
    # (k-okuyucu-3: `verdict` reads a copy's card; a branch's worktree asks `reaches_shared_git`
    # too - a write to a place built at run time may be the user's own repository)
    missing = [line for line in GATE["shared"] if not commands.reaches_shared_git(line, "koloni/x")]
    assert not missing, "\n".join(missing)


def test_no_rule_covers_an_unruled_line():
    # (k-okuyucu-3 round 3: a shell or a program a runner is handed - `poetry run cmd /c ...` - is
    # never covered by the runner's rule, its program spelt by a path too)
    covered = [line for line, rule in GATE["unruled"].items() if commands.matches(line, rule)]
    assert not covered, "\n".join(covered)


def test_a_ruled_line_is_still_covered_and_runs_no_other_program():
    # (k-okuyucu-3 round 4: a runner's program's own words are no program - `uv run ruff format .`
    # is ruff's, covered by `uv run ruff` and no harm; nor does it run another program)
    asked = [
        line
        for line, rule in GATE["ruled"].items()
        if not commands.matches(line, rule)
        or commands.harm_class(line)
        or commands.runs_another(line)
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


# k-link-oku: a read plain by its words whose path a link or junction leads out of the project, or
# onto a secret-named path in it, is judged (`link_reads.leads_away`, `RiskJudgeMixin._risk_judging`);
# links through `tests.test_full_auto_judge_list.link` - a junction on Windows, a symlink elsewhere.


def _outside(tmp_path: Path) -> tuple[Path, Path]:
    project, outside = tmp_path / "proj", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (outside / "data.txt").write_text("s", encoding="utf-8")
    return project, outside


def test_a_read_through_a_link_out_of_the_project_is_no_plain_read(tmp_path):
    # (`read_file` refuses `out/data.txt` - "outside the project folder"; a planted link, or a
    # repository's symlink)
    project, outside = _outside(tmp_path)
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    (project / "notes").mkdir()
    link(project / "out", outside)
    asked = ["cat out/data.txt", "head -n 5 out/data.txt", "ls out", "cat out"]
    asked += [r"type out\data.txt", r"gc -Path:out\data.txt", "Get-Content out/data.txt"]
    for line in asked:
        if "\\" in line and sys.platform != "win32":
            continue  # (`\` is a separator to pwsh and cmd alone)
        assert commands.only_reads(line), line  # (by its words alone, a plain read)
        assert "leads out of the project, to " in link_reads.leads_away(line, project), line
    # (a glob is no plain read by its words - judged anyway; its matches are followed too)
    assert "leads out of the project" in link_reads.leads_away("cat out/*.txt", project)
    # (from a folder that is the link: whatever it names is read out there)
    assert "leads out of the project" in link_reads.leads_away("cat data.txt", project, "out")
    for line in ["cat a.py", "ls .", "ls notes", "cat missing.txt", "head -n 5 a.py", "ls *.py"]:
        assert link_reads.leads_away(line, project) == "", line


def test_a_link_to_a_secret_in_the_project_is_no_plain_read(tmp_path):
    project = tmp_path / "proj"
    (project / ".ssh").mkdir(parents=True)
    (project / ".ssh" / "a.txt").write_text("k", encoding="utf-8")
    link(project / "neutral", project / ".ssh")
    assert commands.only_reads("cat neutral/a.txt")
    assert link_reads.leads_away("cat neutral/a.txt", project) == (
        "neutral/a.txt leads to .ssh/a.txt, a secret's path"
    )


def test_every_quiet_read_of_the_gate_stays_quiet_in_a_plain_project(tmp_path, monkeypatch):
    # (following paths must not judge more: each gate line that only reads still runs unjudged in
    # a project with no link and no secret)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user-data"))
    values = tokens(tmp_path)
    project = tmp_path / "proj"
    project.mkdir(exist_ok=True)
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    louder = []
    for template, *_rest in GATE["lines"]:
        line = re.sub(r"<[a-z_]+(?:\|[a-z]+)?>", lambda m: values.get(m[0], m[0]), template)
        if commands.only_reads(line) and link_reads.leads_away(line, project):
            louder.append(line)
    assert not louder, "judged now, read unjudged before:\n" + "\n".join(louder)


def test_an_escaped_name_through_a_link_out_of_the_project_is_no_plain_read(tmp_path):
    project, outside = _outside(tmp_path)
    link(project / "out", outside)
    for line in [r"cat ou\t/data.txt", "Get-Content -Path:'out/data.txt'", "grep -fout/data.txt x"]:
        assert link_reads.leads_away(line, project), line
    assert commands.only_reads(r"cat ou\t/data.txt")  # (by its words, a plain read)


def test_a_file_link_out_of_the_project_is_followed(tmp_path):
    project, outside = _outside(tmp_path)
    try:
        os.symlink(outside / "data.txt", project / "f.txt")
    except OSError:  # (Windows without developer mode: a file's link needs a right)
        pytest.skip("no file symlink can be made here")
    assert "leads out of the project" in link_reads.leads_away("cat f.txt", project)


def test_a_dangling_link_out_is_followed_and_a_loop_of_links_ends(tmp_path):
    project, _outside_ = _outside(tmp_path)
    gone, here = tmp_path / "gone", project / "b"
    gone.mkdir()
    here.mkdir()
    link(project / "dangling", gone)
    link(project / "a", here)
    gone.rmdir()  # (a junction can only be made to a folder that is there)
    here.rmdir()
    link(project / "b", project / "a")  # (a -> b -> a)
    try:
        assert "leads out of the project" in link_reads.leads_away("cat dangling", project)
        # (what is below a dangling link, or in a loop, is no file: it reads nothing)
        assert link_reads.leads_away("cat dangling/x", project) == ""
        assert isinstance(link_reads.leads_away("cat a/x", project), str)  # (and ends)
    finally:
        for made in ("dangling", "a", "b"):
            unlink(project / made)


def test_a_copys_linked_folders_into_its_project_stay_plain(tmp_path):
    # (a working copy's `.venv` and `node_modules` are links into the project it is made from)
    project = tmp_path / "proj"
    (project / ".venv").mkdir(parents=True)
    (project / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    copy = project / ".koloni" / "worktrees" / "c"
    copy.mkdir(parents=True)
    link(copy / ".venv", project / ".venv")
    assert link_reads.leads_away("cat .venv/pyvenv.cfg", copy, ".", project) == ""
    # (and so the project is passed: alone, the copy's link leads out of it)
    assert link_reads.leads_away("cat .venv/pyvenv.cfg", copy)


CHILD = """
import json, sys
from pathlib import Path
from app.shell import link_reads
root = Path(sys.argv[1])
print(json.dumps([link_reads.leads_away(line, root) for line in json.loads(sys.argv[2])]))
"""


def test_a_line_naming_more_than_is_followed_is_judged_and_stays_cheap(tmp_path):
    # (each named path is a look at the disk: past MOST_NAMED, or a glob past MOST_MATCHED, the line
    # is judged unfollowed - in a child process with a time limit, its input under 16 KB)
    project = tmp_path / "proj"
    project.mkdir()
    for at in range(link_reads.MOST_MATCHED + 1):
        (project / f"{at}.txt").write_text("", encoding="utf-8")
    many = "cat " + " ".join(f"{at}.txt" for at in range(link_reads.MOST_NAMED + 1))
    # (and one word of thousands of `=` pieces, and a path of thousands of `./`: cheap)
    lines = [many, "cat *.txt", "cat 1.txt 2.txt", "cat " + "a=" * 3000 + "x", "cat " + "./" * 3000]
    assert len(json.dumps(lines)) < 16 * 1024
    done = subprocess.run(
        [sys.executable, "-c", CHILD, str(project), json.dumps(lines)],
        cwd=Path(__file__).resolve().parent.parent,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=scaled(30),
    )
    assert done.returncode == 0, done.stderr[-2000:]
    named, matched, few, pieces, dots = json.loads(done.stdout)
    assert f"more than {link_reads.MOST_NAMED} candidate paths" in named
    # (one word's thousand pieces are three names - itself, `a`, `x` -, none there; a path of
    # `./`s is the folder itself, too long a path to follow on Windows)
    assert pieces == "" and dots in (
        "",
        f"{'./' * 3000} is too long a path to follow through links",
    )
    assert f"more than {link_reads.MOST_MATCHED} paths" in matched and few == ""


# The security review of k-link-oku: a link's own name (a repository chooses it) must not hide it -
# each spelling's whole word is followed, an option's word too, an escaped space joins, PowerShell's
# `''`, a short option's bundle; and a `..` after a link as sh takes it. `win`: `\` is a separator
# to pwsh and cmd alone.
NAMED = [
    ("a,b", "cat a,b/data.txt", False),
    ("x=y", "cat x=y/data.txt", False),
    ("x=y", r"gc x=y\data.txt", True),
    ("-out", "cat -- -out/data.txt", False),
    ("my link", r"cat my\ link/data.txt", False),
    ("it's", "gc 'it''s/data.txt'", False),
    ("it's", r"gc 'it''s\data.txt'", True),
    ("out", "grep -ifout/pat a.txt", False),
]


@pytest.mark.parametrize(("name", "line", "win"), NAMED, ids=[line for _n, line, _w in NAMED])
def test_a_links_own_name_does_not_hide_where_it_leads(tmp_path, name, line, win):
    if win and sys.platform != "win32":
        pytest.skip("`\\` is a separator to pwsh and cmd alone")
    project, outside = _outside(tmp_path)
    (outside / "pat").write_text("s", encoding="utf-8")
    link(project / name, outside)
    assert commands.only_reads(line), line
    assert "leads out of the project, to " in link_reads.leads_away(line, project), line


def test_a_dot_dot_after_a_link_is_taken_as_sh_takes_it(tmp_path):
    # (`sub/out` leads to outside/deep: Git Bash reads outside/data.txt, where Windows' own look at
    # the words is sub/data.txt)
    project, outside = _outside(tmp_path)
    (outside / "deep").mkdir()
    (project / "sub").mkdir()
    link(project / "sub" / "out", outside / "deep")
    assert commands.only_reads("cat sub/out/../data.txt")
    assert "leads out of the project" in link_reads.leads_away("cat sub/out/../data.txt", project)
    (project / "sub" / "data.txt").write_text("ours", encoding="utf-8")
    assert link_reads.leads_away("cat sub/../sub/data.txt", project) == ""


def test_a_link_into_koloni_is_asked_of_as_naming_it_is(tmp_path):
    project = tmp_path / "proj"
    (project / ".koloni").mkdir(parents=True)
    (project / ".koloni" / "x").write_text("k", encoding="utf-8")
    link(project / "k", project / ".koloni")
    assert not commands.only_reads("cat .koloni/x")  # (by its name: asked at every level)
    assert commands.only_reads("cat k/x")
    assert link_reads.leads_away("cat k/x", project) == (
        "k/x leads to .koloni/x, a path asked about by its name"
    )


@pytest.mark.skipif(sys.platform != "win32", reason="MAX_PATH is Windows'")
def test_a_path_past_windows_short_length_is_judged_unfollowed(tmp_path):
    # (where long paths are off Python's own look fails past 260 while the shells read it)
    project, outside = _outside(tmp_path)
    seg = "L" * 90
    deep = project / seg / seg
    os.makedirs("\\\\?\\" + str(deep))
    import _winapi

    _winapi.CreateJunction(str(outside), "\\\\?\\" + str(deep / "out2"))
    try:
        line = f"cat {seg}/{seg}/out2/data.txt"
        assert link_reads.leads_away(line, project).endswith(
            "too long a path to follow through links"
        )
    finally:
        os.rmdir("\\\\?\\" + str(deep / "out2"))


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


@pytest.mark.parametrize(
    "line", ["ls --recursive .", "ls --rec --dereference .", "gci -s", "gci -s ."]
)
def test_a_listers_long_or_aliased_recursion_is_no_plain_read(line):
    assert not commands.only_reads(line), line
