"""The two leftovers of the command limits' review (k-tmp-sil): with `r` a link (a junction on
Windows) to KOLONİ's runtime root in the project, (A) the folder a `cd r` moves to is where it really
lands, so a path read from there into KOLONİ's data is its limit (`own_data._places_of`; before,
`cd r; cat data/koloni.db` was joined to the unresolved `r` and got none) - and the rest of the root
stays free; (B) the root taken whole through the link carries the `own_data` fact as its plain path
does (`own_data.holders`). In the three layouts of `test_koloni_limits_seams`."""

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
