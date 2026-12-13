"""☾ Away, park and continue (§10): `morning`, a night whose job parked something, over - for the
park tests. (The morning's Run of a parked row and its going-on turn went in 0.1.14.)"""

from tests.test_away_branch_scenarios import (
    repo,  # noqa: F401  (a fixture)
)
from tests.test_away_scenarios import ended, evening, go_away
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

ONE = {"jobs": [{"title": "one"}], "kept_out": []}


def morning(make_client, wait_run, project_dir, steps, plan=ONE, mode="ask"):
    """An evening whose job parks what `steps` asks, the night over (I'm back): (client, pid, the
    night, the job's chat)."""
    client, _m, pid, cid, run_id = evening(make_client, project_dir, steps, mode=mode, plan=plan)
    wait_run(client, cid, run_id)
    go_away(client, cid)
    done = ended(client, pid)
    return client, pid, done, done["jobs"][0]["conversation_id"]
