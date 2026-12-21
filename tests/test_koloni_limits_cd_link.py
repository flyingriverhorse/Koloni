"""The two leftovers of the command limits' review (k-tmp-sil): with `r` a link (a junction on
Windows) to KOLONİ's runtime root in the project, (A) the folder a `cd r` moves to is where it really
lands, so a path read from there into KOLONİ's data is its limit (`own_data._places_of`; before,
`cd r; cat data/koloni.db` was joined to the unresolved `r` and got none) - and the rest of the root
stays free; (B) the root taken whole through the link carries the `own_data` fact as its plain path
does (`own_data.holders`). In the three layouts of `test_koloni_limits_seams`."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.shell import command_facts, own_data
from app.shell.commands import with_cwd
from tests.test_command_look_lands import linked, unlinked
from tests.test_koloni_limits_seams import layout  # noqa: F401  (a fixture)

LIMITED = [
    "cd r; cat data/koloni.db",
    "cd r; cd d*; cat k*",
    "cd r; ls data",
    "cd r; cat data/*",
    "cd r; ls cli-homes",
    "cd r; cat local-server.json",
    "cd r; echo x > local-server.json",
    "cd r; rm -rf data",
    "cd r; cat d*/*",
    "cd r && ls data",
]
FREE = ["cd r", "cd src; cat a.py", "cd sub; ls .."]
# (1 of the Full access fix round, the owner: the rest of the root is KOLONİ's own too - what is
# done in it after a `cd` there is `KOLONI_OWN`; the root itself by a link's name, taken whole, is
# a fact told the judge as before)
OWN = ["cd r; ls", "cd r; ls logs", "cd r; grep -ra sk- .", "cd r; tar cf ../x.tar ."]
TOLD = ["grep -ra sk- r", "cp -r r x", "tar cf x.tar r"]


@pytest.fixture
def at_r(layout):  # noqa: F811  (the fixture it stands on)
    """(the project, the runtime root) with `r` in the project a link to the root."""
    _kind, project, runtime = layout
    linked(runtime, project / "r")
    yield project, runtime
    unlinked(project / "r")


def _seen(line: str, project, runtime) -> tuple[str, list[str]]:
    """The code limit of a line run at the project's root, and the kinds of its facts."""
    why = command_facts.limit_at(line, ".", root=project, runtime=runtime)
    facts = command_facts.line_facts(with_cwd(line, "."), [project], runtime)
    return why, [kind for kind, _ in facts]


@pytest.mark.parametrize("line", LIMITED)
def test_a_path_read_after_a_cd_into_a_link_to_the_root_is_its_data(at_r, line):
    project, runtime = at_r
    assert _seen(line, project, runtime)[0] == command_facts.KOLONI_DATA, line


@pytest.mark.parametrize("line", FREE)
def test_the_rest_of_the_root_and_ordinary_cds_stay_free(at_r, line):
    project, runtime = at_r
    (project / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    why, kinds = _seen(line, project, runtime)
    assert why == "" and "own_data" not in kinds, (line, why, kinds)


@pytest.mark.parametrize("line", OWN)
def test_what_is_done_in_the_root_after_a_cd_through_the_link_is_its_own(at_r, line):
    project, runtime = at_r
    assert _seen(line, project, runtime)[0] == command_facts.KOLONI_OWN, line


@pytest.mark.parametrize("line", TOLD)
def test_the_root_taken_whole_through_the_link_is_told_the_judge(at_r, line):
    project, runtime = at_r
    why, kinds = _seen(line, project, runtime)
    assert why == "" and "own_data" in kinds, (line, why, kinds)


def test_a_folder_that_is_not_there_is_joined_as_written(layout):  # noqa: F811
    _kind, project, runtime = layout
    # (no link, no such folder: nothing is looked up - as before)
    assert _seen("cd nowhere; cat data/koloni.db", project, runtime)[0] == ""


# The fix round's MUST 1: a `cd` through a link at ANOTHER depth than where it leads. A shell may
# resolve a later `..` by the folder as written (Windows', and bash's `cd ..`) or as it really is:
# both readings are held - the written one went with the first fix (85abb1613), the real one before.


def _q(path: str) -> str:
    """A path as a line writes it: `/` between parts, quoted where it holds a space."""
    path = path.replace("\\", "/")
    return f"'{path}'" if " " in path else path


@pytest.fixture
def deeper(layout):  # noqa: F811  (the fixture it stands on)
    """(the project, the runtime root, the runtime root from above the project) with `l1` in the
    project an agent's link to `deep/er`, two folders down."""
    _kind, project, runtime = layout
    (project / "deep" / "er").mkdir(parents=True)
    (project / "docs").mkdir()
    (project / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    linked(project / "deep" / "er", project / "l1")
    yield project, runtime, os.path.relpath(runtime, project.parent)
    unlinked(project / "l1")


def test_a_path_climbed_to_by_the_written_folder_after_a_cd_through_a_link_is_its_data(deeper):
    project, runtime, rel = deeper
    for line in (
        f"cd l1; cat {_q(f'../../{rel}/data/koloni.db')}",
        f"cd l1; cd ..; cd ..; cd {_q(rel)}; cd data; ls",
        f"cd l1; cd {_q(f'../../{rel}/data')}; ls",
    ):
        assert _seen(line, project, runtime)[0] == command_facts.KOLONI_DATA, line
    for line in (
        f"cd l1; grep -r sk- {_q(f'../../{rel}')}",
        f"cd l1; cp -r {_q(f'../../{rel}')} out",
    ):
        why, kinds = _seen(line, project, runtime)
        assert why == "" and "own_data" in kinds, (line, why, kinds)
    for line in ("cd l1; ls", "cd src; cat a.py", "cd docs; cat ../src/a.py", "cd nothere; cat x"):
        why, kinds = _seen(line, project, runtime)
        assert why == "" and "own_data" not in kinds, (line, why, kinds)


def test_a_working_copys_own_venv_junction_does_not_hide_the_data_climbed_to(layout):  # noqa: F811
    # (the reviewer's: a copy's tree in the project's `.koloni/worktrees/`, its `.venv` a link to the
    # project's - no link of an agent's needed)
    _kind, project, runtime = layout
    tree = project / ".koloni" / "worktrees" / "aaaaaaaaaaaa" / "n" / "tree"
    tree.mkdir(parents=True)
    (project / ".venv").mkdir()
    linked(project / ".venv", tree / ".venv")
    try:
        up = _q(f"../{os.path.relpath(runtime, tree)}/data/koloni.db")
        for line in (f"cd .venv; cat {up}", f"Set-Location .venv; Get-Content {up}"):
            why = command_facts.limit_at(line, ".", root=tree, runtime=runtime)
            assert why == command_facts.KOLONI_DATA, line
    finally:
        unlinked(tree / ".venv")


def test_past_the_most_readings_the_judge_is_told_the_look_was_cut(at_r, monkeypatch):
    # (the second fix round's A: past MOST_HERES the rest is not followed - never silently)
    project, runtime = at_r
    pad = "cd src; cd ..; " * 7
    assert _seen(pad + "cd r; cat data/koloni.db", project, runtime)[0] == command_facts.KOLONI_DATA
    monkeypatch.setattr(own_data, "MOST_HERES", 1)
    facts = command_facts.line_facts(with_cwd("cd r; ls", "."), [project], runtime)
    assert command_facts.look_cut("held") in facts, facts


def test_links_at_another_depth_climbed_back_out_of_keep_the_limit(deeper):
    project, runtime, _rel = deeper
    linked(runtime, project / "r")
    try:
        line = "cd l1; cd ..; " * 3 + "cd r; ls data"
        assert _seen(line, project, runtime)[0] == command_facts.KOLONI_DATA
    finally:
        unlinked(project / "r")


def test_a_long_line_of_cds_through_links_is_read_in_little_time(at_r):
    # (the second fix round's B, 15.9 KB of `cd r; cd ..; cd rp; cd ..; `: limit_at took 5.7 s here
    # before the readings were normalised and `_really`'s answers kept for the line, 0.3 s after;
    # the bound is 3 s here, 12 s on CI - the bomb rule: a child process with a time limit)
    project, runtime = at_r
    linked(runtime.parent, project / "rp")
    try:
        unit = "cd r; cd ..; cd rp; cd ..; "
        line = (unit * (16000 // len(unit) + 1))[:15900].rsplit(";", 1)[0] + "; ls"
        code = (
            "import sys, time, pathlib\n"
            "from app.shell import command_facts\n"
            f"line, root, rt = {line!r}, pathlib.Path({str(project)!r}), pathlib.Path({str(runtime)!r})\n"
            "began = time.perf_counter()\n"
            "command_facts.limit_at(line, '.', root=root, runtime=rt)\n"
            "print(round(time.perf_counter() - began, 2))\n"
        )
        done = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=Path(__file__).parent.parent,
        )
        assert done.returncode == 0, done.stderr
        most = 12 if os.environ.get("CI") else 3
        assert float(done.stdout) < most, done.stdout
    finally:
        unlinked(project / "rp")


@pytest.mark.skipif(
    sys.platform == "win32", reason="POSIX's `cd -P`: Windows reads `r/..` by its words"
)
def test_a_link_and_a_climb_in_one_cd_are_read_where_the_link_leads_too(at_r):
    # (the last check: the readings were normalised before `_really`, so `r/..` was only the
    # written parent - the shell lands in the link target's parent)
    project, runtime = at_r
    line = f"cd -P r/..; cat {_q(f'{runtime.name}/data/koloni.db')}"
    assert _seen(line, project, runtime)[0] == command_facts.KOLONI_DATA, line


def test_a_link_and_a_climb_in_one_cd_are_followed_to_the_real_folder(at_r, monkeypatch):
    # (the same, on every platform: the un-normalised join is what `_really` is asked of)
    project, runtime = at_r
    asked = []
    real = own_data._really

    def really(path, known=None):
        asked.append(path)
        return real(path, known)

    monkeypatch.setattr(own_data, "_really", really)
    own_data.reaches(with_cwd("cd r/..; ls", "."), project, runtime)
    assert os.path.join(str(project), "r/..") in asked, asked
