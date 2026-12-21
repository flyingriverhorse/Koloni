"""The two leftovers of the command limits' review (k-tmp-sil): with `r` a link (a junction on
Windows) to KOLONİ's runtime root in the project, (A) the folder a `cd r` moves to is where it really
lands, so a path read from there into KOLONİ's data is its limit (`own_data._places_of`; before,
`cd r; cat data/koloni.db` was joined to the unresolved `r` and got none) - and the rest of the root
stays free; (B) the root taken whole through the link carries the `own_data` fact as its plain path
does (`own_data.holders`). In the three layouts of `test_koloni_limits_seams`."""

import os

import pytest

from app.shell import command_facts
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
FREE = ["cd r; ls", "cd r", "cd src; cat a.py", "cd sub; ls ..", "cd r; ls logs"]
TOLD = [
    "grep -ra sk- r",
    "cp -r r x",
    "tar cf x.tar r",
    "cd r; grep -ra sk- .",
    "cd r; tar cf ../x.tar .",
]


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
