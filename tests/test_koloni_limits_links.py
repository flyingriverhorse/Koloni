"""A2 of the s3a fix round: K1 (`.koloni` is no agent's to change) read words, and a link walked
around it - `k` an untracked junction to `.koloni` made `rm k/rules.md` and `echo x > k/rules.md` no
limit. Where a named path LANDS anywhere in `.koloni` (`link_reads.landings`; its old scratch too,
since k-tmp-sil) and the line is no plain read, it is `KOLONI_REACH` - by the disk, whatever git
tracks."""

import pytest

from app.shell import command_facts
from tests.test_command_look_lands import linked, unlinked


@pytest.fixture
def k_to_koloni(project_dir):
    (project_dir / ".koloni" / "tmp").mkdir(parents=True)
    (project_dir / ".koloni" / "rules.md").write_text("r\n", encoding="utf-8")
    linked(project_dir / ".koloni", project_dir / "k")
    linked(project_dir / ".koloni" / "tmp", project_dir / "t")
    yield project_dir
    unlinked(project_dir / "k")
    unlinked(project_dir / "t")


@pytest.mark.parametrize(
    "line",
    [
        "rm k/rules.md",
        "echo x > k/rules.md",
        "cp a.txt k/rules.md",
        "rm -rf t/x",
        "echo x > t/a.txt",
    ],
)
def test_a_change_through_a_link_into_koloni_is_its_limit(k_to_koloni, line):
    root = k_to_koloni
    assert command_facts.limit_at(line, ".", root=root) == command_facts.KOLONI_REACH
    assert (root / ".koloni" / "rules.md").is_file()


@pytest.mark.parametrize("line", ["cat k/rules.md", "cat t/a.txt", "rm src.py"])
def test_a_read_through_it_or_a_plain_delete_is_not(k_to_koloni, line):
    # (a read goes to the judge, told where it lands: `KOLONI_READ`, `leads`)
    assert command_facts.limit_at(line, ".", root=k_to_koloni) == ""


@pytest.mark.parametrize(
    "line", ["cd k; echo x > rules.md", "rm -rf k; echo done", "cd k&& rm rules.md", "cd k|| true"]
)
def test_a_link_named_with_a_separator_stuck_to_it_is_seen(k_to_koloni, line):
    # (the fix round: `k;` was one word to the landings' look, so its link was not followed)
    assert command_facts.limit_at(line, ".", root=k_to_koloni) == command_facts.KOLONI_REACH, line
