"""C2 of the s3a fix round: where a path a harm names goes through a link, KOLONİ measures where it
lands - and tells the judge (`command_facts.LANDS`, `link_reads.landings`): `.koloni/tmp/up` a
junction to `src` makes `rm -rf .koloni/tmp/up/a.py` delete `src/a.py`, though it reads as a delete
in the agents' scratch (which the judge's prompt calls fine). An in-project landing too, which
`leads_away` (landings AWAY only) never said."""

import sys

import pytest

from app.judge import risk_judge
from app.shell import command_facts, link_reads
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    _no_python_path,
    go,
    said,
)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]


def linked(target, at):
    """A folder link at `at` to `target` - a junction on Windows, a symlink elsewhere; skipped
    where the platform cannot make one."""
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(target), str(at))
        else:
            at.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"no folder link here: {exc}")


def unlinked(at):
    """The link alone taken away (never what it leads to)."""
    if sys.platform == "win32":
        at.rmdir()
    else:
        at.unlink()


@pytest.fixture
def scratch_to_src(project_dir):
    (project_dir / "src").mkdir()
    (project_dir / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (project_dir / ".koloni" / "tmp").mkdir(parents=True)
    up = project_dir / ".koloni" / "tmp" / "up"
    linked(project_dir / "src", up)
    yield up
    unlinked(up)


def test_every_landing_is_measured_inside_the_project_too(project_dir, scratch_to_src, tmp_path):
    away = tmp_path / "away"
    away.mkdir()
    linked(away, project_dir / "out")
    try:
        line = "rm -rf .koloni/tmp/up/a.py out/y src/b.py"
        landed = link_reads.landings(line, project_dir, ".", project_dir)
        assert landed == [
            (".koloni/tmp/up/a.py", "src/a.py"),
            ("out/y", str((away / "y").resolve())),
        ]
        # (`leads_away` says only the one away: the in-project landing was silent)
        assert link_reads.leads_away(line, project_dir, ".", project_dir).startswith('"out/y"')
        assert link_reads.landings("rm -rf src/a.py", project_dir, ".", project_dir) == []
    finally:
        unlinked(project_dir / "out")


def test_a_scratch_delete_through_a_link_is_told_where_it_lands(
    judging, wait_run, project_dir, scratch_to_src
):
    line = "rm -rf .koloni/tmp/up/a.py"
    client, _lead, judge, executor = judging(
        [cmd(line, id="k1"), text("left")], [said("risky", "It deletes src.")], [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    lands = command_facts.LANDS.format(names='[".koloni/tmp/up/a.py lands at src/a.py"]')
    assert refused["status"] == "refused" and executor.started == []
    assert lands in refused["judged"]["facts"]
    (prompt,) = (one[0]["content"] for one in judge.calls)
    assert f"- {lands}" in prompt and risk_judge.GUIDANCE["lands"] in prompt
    assert (project_dir / "src" / "a.py").is_file()


def test_a_harm_with_no_link_on_its_path_carries_no_landing(judging, wait_run, project_dir):
    # (`on_disk` false for a path outside by its words: that is the `outside` fact's, no link's)
    line = "rm -rf ../other"
    client, _lead, judge, _executor = judging(
        [cmd(line, id="k1"), text("left")], [said("risky")], [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert not any(one.startswith("a path it names goes") for one in refused["judged"]["facts"])
    (prompt,) = (one[0]["content"] for one in judge.calls)
    assert risk_judge.GUIDANCE["lands"] not in prompt


def test_an_address_is_no_path_a_link_moves():
    # (a reader's look at a line names no local file for `file://host/x`: nothing is looked up)
    pieces = link_reads._pieces("git diff file://evil-host/share/x C://w/a.txt")
    assert "C://w/a.txt" in pieces and not any("evil-host" in one for one in pieces), pieces
