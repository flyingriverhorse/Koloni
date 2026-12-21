"""A6 of the s3a fix round: K3 - a harm runs only where what it names is as the judge saw it - pinned
only the FIRST path that leads away (`link_reads.leads_away` stops there): `rm -rf a/y b/y`, `a` a
link told to the judge and `b` swapped for a junction while it read, kept the same pin and ran. Now
every landing is digested (`risk_judge.leads_at`, `link_reads.landings`) and past MOST_NAMED the
gate closes."""

import pytest

from app.judge import risk_judge
from app.shell import link_reads
from app.shell.command_runner import _gate_open
from tests.test_command_look_lands import linked, unlinked

pytestmark = [pytest.mark.judge, pytest.mark.no_po]


def test_a_second_path_swapped_for_a_link_closes_the_gate(tmp_path):
    root, out1, out2 = tmp_path / "proj", tmp_path / "out1", tmp_path / "out2"
    for one in (root / "b" / "y", out1 / "y", out2 / "y"):
        one.mkdir(parents=True)
    linked(out1, root / "a")  # (there before: told to the judge)
    line, project = "rm -rf a/y b/y", str(root)
    seen = {"verdict": "fine", **risk_judge.as_seen(root, line, ".", project)}
    assert _gate_open(seen, root, line, ".", project) == ""
    (root / "b" / "y").rmdir()
    (root / "b").rmdir()
    linked(out2, root / "b")  # (made while the judge read)
    try:
        assert _gate_open(seen, root, line, ".", project) == risk_judge.CHANGED_AFTER
    finally:
        unlinked(root / "a")
        unlinked(root / "b")
    assert (out2 / "y").is_dir()


def test_a_line_naming_more_than_are_pinned_is_never_run_on_a_fine(tmp_path):
    (tmp_path / "a").mkdir()
    linked(tmp_path / "a", tmp_path / "l")
    try:
        many = "rm -rf l/x " + " ".join(f"f{n}" for n in range(link_reads.MOST_NAMED + 1))
        seen = {"verdict": "fine", **risk_judge.as_seen(tmp_path, many, ".", str(tmp_path))}
        assert seen["leads_at"] == risk_judge.TOO_MANY
        assert _gate_open(seen, tmp_path, many, ".", str(tmp_path)) == risk_judge.TOO_MANY_TO_PIN
    finally:
        unlinked(tmp_path / "l")
