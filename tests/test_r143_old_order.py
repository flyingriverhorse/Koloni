"""K3a: tests of `test_r143` left on the old order (take_in off: `tests/conftest`'s switch), unchanged.

`test_a_recipes_work_at_auto_edit_runs_the_check_first_and_a_failing_one_is_a_card` is about Take in's
own check - KOLONİ ran the Coder's own failing test before its own way in and kept the work on a
pending card. A later slice deletes that check; left as it was until then."""

from tests.keyed import root_test
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import one_step
from tests.test_spawn import begin, spawn, step, under
from tests.test_take_in_scenarios import RUNS, own_test

LEAD = "Web app lead"


# --- B-355: the project's check runs before Take in at every level -------------------------


def test_a_recipes_work_at_auto_edit_runs_the_check_first_and_a_failing_one_is_a_card(
    make_client, wait_run, project_dir
):
    # PLAN-E2E-07: "Take in" on Ready for you at Auto-edit took a red suite in, check "not_run".
    # (T2: no Ready for you - the lead's work is its one card, checked before it goes in as any
    # agent's where KOLONİ takes work in itself - take_in is off in this module.)
    client, _model = make_client(
        {
            **under(LEAD, {"Lead": [spawn("Coder", "build a.py", "c"), text("all done")]}),
            # (0.1.7: Take in's check is the tests it wrote - here one that fails)
            "Coder": [step(write("a.py", "a\n")), own_test(body="assert False"), text("built")],
        }
    )
    teams = teams_of(client)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN).json()[
        "id"
    ]
    # (0.1.7: the root part's test command, which Take in's check narrows to the Coder's test - set
    # before the turn starts: set after it, as `manual`'s own was replaced, the lead's check could
    # run first, on `manual`'s `git version` - "not run", the work applied, no card. Seen on macOS
    # CI; on Windows under load about once in 50 runs, before T2's review round too.)
    root_test(client, pid, RUNS)
    cid, run_id = begin(
        client,
        project_dir,
        mode="auto_edit",
        spawn_approval="never",
        teams_mode="manual",
        teams=[
            {
                "team_id": teams["Web app"]["id"],
                "recipe_id": one_step(client, "Just build", "Coder")["id"],
            }
        ],
    )
    snap = until(
        client,
        cid,
        lambda s: (
            [m["status"] for m in s["merges"]] == ["pending"]
            and s["merges"][0]["check"]["state"] == "failed"
        ),
        timeout=20,
    )
    assert not (project_dir / "a.py").exists()
    merge = snap["merges"][0]
    assert client.post(f"/api/merges/{merge['id']}/reject", headers=OWN).status_code == 200
    wait_run(client, cid, run_id)
    assert not (project_dir / "a.py").exists()
