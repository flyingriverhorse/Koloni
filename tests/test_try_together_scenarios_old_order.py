"""K3a: a test of `test_try_together_scenarios` left on the old order (take_in off:
`tests/conftest`'s switch), unchanged.

`test_an_agent_whose_branch_waits_on_its_merge_card_is_refused`: ON_A_BRANCH is said only of a branch's
LIVE "Merge into" card (0.1.13's way in, a turn that takes nothing in itself). Under take_in a named
branch's finished work waits on its kept card like any other and is brought file by file; the live
branch card goes with the plain take-in code (C22/C26 of the inventory)."""

from app.agent.together_mixin import ON_A_BRANCH
from tests.conftest import Gate
from tests.fakes import ScriptedExecutor
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git
from tests.test_try_together_scenarios import answers, kept_two, tried


@needs_git
def test_an_agent_whose_branch_waits_on_its_merge_card_is_refused(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    """A branch goes in by its merge, not file by file: an agent whose Merge into card waits is
    refused with why, by name."""
    lead = Gate()
    on_branch = {"role": "Coder", "task": "do A", "background": True, "on_branch": "fix"}
    client, _model, cid, run_id = kept_two(
        make_client,
        repo,
        [step(write("a.py", "A = 1\n")), text("A done")],
        [step(write(".github/b.py", "B = 2\n")), text("B done")],
        [
            lead.step(step(call("list_dir", {}, "l"))),
            step(tried()),
            text("refused"),
            text("one read"),
            text("two read"),
        ],
        mode="auto_edit",
        lead_first=step(call("spawn_agent", on_branch, "s1"), bg("Coder", "do B", "s2")),
        executor=ScriptedExecutor([]),
    )
    until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["pending"] * 2, timeout=20)
    lead.release()
    snap = until(client, cid, lambda s: any(result for _s, result in answers(s)), timeout=20)
    ((status, said),) = answers(snap)
    assert status == "failed"
    assert ON_A_BRANCH.format(name="Coder", branch="koloni/fix") in said, said
    for merge in snap["merges"]:
        assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    wait_run(client, cid, run_id)
