"""A2 of the s3a fix round: the limit on KOLONİ's own in `.koloni` (`workspace.CLOSED`) read words,
and a link walked around it - `k` an untracked junction to `.koloni`, `rm -rf k/worktrees`. Where a
named path LANDS there (`link_reads.landings`) and the line is no plain read, it is `KOLONI_REACH` -
by the disk, whatever git tracks. The rest of `.koloni` is open through a link as it is by its name."""

import pytest

from app.shell import command_facts
from tests.test_command_look_lands import linked, unlinked


@pytest.fixture
def k_to_koloni(project_dir):
    (project_dir / ".koloni" / "worktrees" / "x").mkdir(parents=True)
    (project_dir / ".koloni" / "rules.md").write_text("r\n", encoding="utf-8")
    linked(project_dir / ".koloni", project_dir / "k")
    linked(project_dir / ".koloni" / "worktrees", project_dir / "t")
    yield project_dir
    unlinked(project_dir / "k")
    unlinked(project_dir / "t")


@pytest.mark.parametrize(
    "line",
    [
        "rm -rf k/worktrees",
        "echo x > k/worktrees/a",
        "cp a.txt k/copies/a",
        "rm -rf k/w*",
        "rm -rf t/x",
        "echo x > t/a.txt",
    ],
)
def test_a_change_through_a_link_into_koloni_is_its_limit(k_to_koloni, line):
    root = k_to_koloni
    assert command_facts.limit_at(line, ".", root=root) == command_facts.KOLONI_REACH
    assert (root / ".koloni" / "rules.md").is_file()


@pytest.mark.parametrize(
    "line", ["cat k/rules.md", "echo x > k/rules.md", "mkdir k/specs", "cat t/a.txt", "rm src.py"]
)
def test_a_read_through_it_or_a_change_beside_it_is_not(k_to_koloni, line):
    assert command_facts.limit_at(line, ".", root=k_to_koloni) == ""


@pytest.mark.parametrize(
    "line", ["cd k; echo x > worktrees/a", "cd t; rm -rf x", "cd k&& rm -r copies", "rm -r t/x; ls"]
)
def test_a_link_named_with_a_separator_stuck_to_it_is_seen(k_to_koloni, line):
    # (the fix round: `k;` was one word to the landings' look, so its link was not followed)
    assert command_facts.limit_at(line, ".", root=k_to_koloni) == command_facts.KOLONI_REACH, line
