"""A6 of the s3a fix round: K3 - a harm runs only where what it names is as the judge saw it - pinned
only the FIRST path that leads away (`link_reads.leads_away` stops there): `rm -rf a/y b/y`, `a` a
link told to the judge and `b` swapped for a junction while it read, kept the same pin and ran. Now
every landing is digested (`risk_judge.leads_at`, `link_reads.landings`), past MOST_NAMED the gate
closes, and an "Allow and go on" on a harm holds to what the judge saw, as its "fine" would."""

import shutil

import pytest

from app.db.models import Command
from app.judge import risk_judge
from app.shell import link_reads
from app.shell.command_runner import _gate_open
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_command_look_lands import linked, unlinked
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    _no_python_path,
    go,
    said,
)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_not_done import going_on, row_of, say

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


def test_an_allow_on_a_harm_holds_to_what_the_judge_saw(judging, wait_run, project_dir, tmp_path):
    (project_dir / "work" / "x").mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "x").mkdir(parents=True)
    line = "rm -rf work/x"
    client, _lead, _judge, executor = judging(
        [cmd(line, id="k1"), text("left"), cmd(line, id="k2"), text("done")],
        [said("risky", "Not asked for.")],
        [Script([])],
    )
    pid, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    with client.app.state.session_factory() as session:  # (the API gives no pin: the record's)
        kept = session.get(Command, refused["id"]).judged
    assert kept["on_disk"] is True  # (what the judge saw, kept with its refusal)
    # (between the user's Allow and the run, `work` is made a link to another folder)
    shutil.rmtree(project_dir / "work")
    linked(elsewhere, project_dir / "work")
    try:
        row = row_of(client, pid)
        (line_of,) = row["lines"]
        snap = going_on(client, cid, wait_run, say(client, row, allow=[line_of["id"]]))
        last = snap["commands"][-1]
        assert last["status"] == "refused" and last["judged"]["why"] == risk_judge.CHANGED_AFTER
        assert executor.started == [] and (elsewhere / "x").is_dir()
    finally:
        unlinked(project_dir / "work")
