"""What is said of candidates after the pick, through the runner: a candidate not picked wrote
its files - none of them kept -, never "wrote 0"; a picked one's line, and an ordinary agent's,
read as before; one turned down on its card wrote nothing."""

import json

import pytest

from app.checked import ledger
from app.db.models import FileChange, ToolCall
from app.teams import candidates_chat
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_ledger_tests import factory  # noqa: F401 (a fixture)
from tests.test_no_change import results
from tests.test_parallel import until
from tests.test_recipe_evolve_scenarios import scripts
from tests.test_recipe_evolve_scenarios import started as plain_started
from tests.test_recipe_run_scenarios import answer, asked
from tests.test_spawn import begin, spawn, step


def picking(snap):
    return asked(snap) and "Which" in asked(snap)["question"]


def picked(make_client, wait_run, project_dir, first, second):
    """Two candidates - "Coder" writes `first` into a.py, "Coder 2" `second` - no measure, at
    Auto-edit: the pick card, the user picks the one that finished first - the other's result is
    said after the pick -, then Take in. The one picked, and the turn's end."""
    client, _model = make_client(scripts(first, second))
    cid, run_id = plain_started(client, project_dir, "auto_edit", measure=None)
    snap = until(client, cid, lambda s: picking(s) and any(results(s)), 30)
    (done,) = [one.split(" finished.")[0] for one in results(snap) if one]
    answer(client, asked(snap), done)
    snap = until(client, cid, lambda s: asked(s) and "Ready for you" in asked(s)["question"], 30)
    answer(client, asked(snap), "Take in")
    return done, wait_run(client, cid, run_id, timeout=30)


def test_a_candidate_not_picked_wrote_its_files_none_kept(make_client, wait_run, project_dir):
    won, snap = picked(make_client, wait_run, project_dir, "x\n", "ab\n")
    said = {one.split(" finished.")[0]: one for one in results(snap) if one}
    (lost,) = {"Coder", "Coder 2"} - {won}
    assert set(said) == {won, lost}, results(snap)
    assert 'wrote 1 ("a.py"), none kept, ran' in said[lost], said[lost]
    assert "wrote 0" not in said[lost] and ledger.NO_CHANGE not in said[lost], said[lost]
    assert 'wrote 1 ("a.py"), ran' in said[won], said[won]  # (picked: as before)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == (
        "x\n" if won == "Coder" else "ab\n"
    )


def test_an_ordinary_agents_line_is_as_before(make_client, wait_run, project_dir):
    client, _ = make_client(
        [spawn("Coder", "Write x.txt"), step(write("x.txt", "x")), text("Wrote x.txt."), text("ok")]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (coder,) = results(wait_run(client, cid, run_id))
    assert 'wrote 1 ("x.txt"), ran' in coder and "kept" not in coder, coder


@pytest.mark.parametrize(
    ("rows", "line"),
    [
        # (a change turned down on its card: never written)
        ([("a.py", "rejected", "denied")], "wrote 0"),
        ([("a.py", "discarded", None)], "wrote 0"),  # (asked, never made: the turn stopped)
        # (written in its copy, the copy turned down or let go after; undone after Take in)
        ([("a.py", "rejected", "succeeded")], 'wrote 1 ("a.py"), none kept'),
        ([("a.py", "discarded", "succeeded")], 'wrote 1 ("a.py"), none kept'),
        ([("a.py", "reverted", "succeeded")], 'wrote 1 ("a.py"), none kept'),
        (
            [("a.py", "applied", "succeeded"), ("b.py", "discarded", "succeeded")],
            'wrote 2 ("a.py", "b.py"), 1 kept',
        ),
        (
            [("a.py", "in_copy", "succeeded"), ("a.py", "discarded", "succeeded")],
            'wrote 1 ("a.py")',
        ),
        ([("a.py", "merged", "succeeded")], 'wrote 1 ("a.py")'),
    ],
)
def test_what_it_wrote_counts_what_was_written_and_says_what_is_kept(factory, rows, line):  # noqa: F811
    with factory() as s:
        for at, (path, status, call) in enumerate(rows):
            s.add(
                ToolCall(
                    id=f"w{at}",
                    run_id="r",
                    agent_id="t",
                    message_id="m",
                    seq=at,
                    provider_call_id=f"p{at}",
                    name="write_file",
                    arguments=json.dumps({"path": path}),
                    status=call or "interrupted",
                )
            )
            s.flush()
            s.add(
                FileChange(
                    run_id="r",
                    agent_id="t",
                    tool_call_id=f"w{at}",
                    path=path,
                    kind="create",
                    after_content="x",
                    after_sha="0" * 64,
                    status=status,
                )
            )
            s.commit()
        said = ledger.did(s, "t")
    assert f"{line}, ran" in said, said


def test_the_orchestrator_is_told_to_give_each_candidate_its_own_approach(
    make_client, wait_run, project_dir
):
    # (Seen live: one task given to every candidate of one model came out alike.)
    told = candidates_chat.APPROACHES
    assert told in candidates_chat.WISH_TOLD and told in candidates_chat.LEAD_WISH_TASK
    assert "a different approach to try" in told and "identical tasks give identical work" in told
    client, _model = make_client(scripts("x\n", "ab\n"))
    cid, run_id = plain_started(client, project_dir, "auto_edit", measure=None)
    snap = until(client, cid, lambda s: picking(s) and any(results(s)), 30)
    # (A recipe's step of candidates says it too: in the first one's result, the step at work.)
    assert told in " ".join(one for one in results(snap) if one), results(snap)
    answer(client, asked(snap), "Stop")
    wait_run(client, cid, run_id, timeout=30)
