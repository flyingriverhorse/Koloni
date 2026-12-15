"""K-model-puan's two tests of one tier up after the last failed check at Full auto, out of
`test_model_puan` and left on the old order (conftest's switch: no take_in) as they were: what they
pin - `CHECK_TO_LEAD`, `TOP_TIER` after a check (`_checked_first`) - is reached today only through
KOLONİ's own merge of a plain copy (`_merge`) and nothing else pins it (K3a). They go when that path
does."""

from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_spawn import step
from tests.test_take_in_scenarios import CHECK, GO_ON, LINES, LONG, own_test, root_runs
from tests.test_team import team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import WHY, spawn, tiered

# --- one tier up after the last failed check at Full auto ------------------------------------


NEVER = own_test("NEVER-THERE")


def _checked(team, project_dir, local, fast=(), spawn_approval="auto"):  # noqa: F811
    """A Full auto turn in a project whose check never passes (each Coder's own test, `NEVER`);
    Local · big-model is the strongest tier, Fast · deep balanced (a Coder's own, given no tier),
    Fast · quick fast."""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    (project_dir / "check.py").write_bytes(CHECK.encode())
    client, _default, _fast = team(local, fast)
    tiered(team, client)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert client.patch(f"/api/projects/{pid}", json=root_runs()).status_code == 200
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            json={"permission_mode": "full_auto", "spawn_approval": spawn_approval},
        ).status_code
        == 200
    )
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
    return client, cid, posted["run"]["id"]


def _told(snap, name):
    return [t["result"] or "" for t in snap["tool_calls"] if t["name"] == name]


def test_after_the_last_failed_check_the_lead_is_told_the_tier_above_and_a_job_there_has_no_card(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    client, cid, run_id = _checked(
        team,
        project_dir,
        local={
            "Lead": [
                step(spawn("Coder", task="do it", id="s")),
                GO_ON,
                step(spawn("Coder", "strongest", WHY, task="do it again", id="s2")),
                text("done"),
            ],
            "Coder 2": [step(write("a.txt", "A")), NEVER, text("done up there")],
        },
        fast={"Coder": [step(write("a.txt", "A")), NEVER, text("A done"), text("tried")]},
    )
    # the third failed check of the turn is the user's: its card is where the turn waits
    snap = until(
        client, cid, lambda s: "pending" in [m["status"] for m in s["merges"]], timeout=LONG
    )
    first, _waiting = _told(snap, "spawn_agent")  # (the second: its card is open)
    (second,) = _told(snap, "message_agent")
    assert "did not pass" in first and "One tier up" not in first
    assert "did not pass" in second and second.endswith(
        'One tier up: "Local" · "big-model" (strongest) - or open a new Coder for it with '
        'spawn_agent, tier="strongest" and why: it starts in a copy of its own, so give it the '
        "whole task and what the check said."
    )
    # a tier is the user's own ladder: the job there ran at once, on its first model, no card
    up = next(a for a in snap["agents"] if a["name"] == "Coder 2")
    assert (up["provider_name"], up["model_id"], up["chosen"]) == ("Local", "big-model", False)
    merge = next(m for m in snap["merges"] if m["status"] == "pending")
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)


def test_at_the_top_tier_the_lead_is_told_there_is_no_tier_above(team, wait_run, project_dir):  # noqa: F811
    client, cid, run_id = _checked(
        team,
        project_dir,
        local={
            "Lead": [
                step(spawn("Coder", "strongest", WHY, task="do it", id="s")),
                GO_ON,
                text("done"),
            ],
            "Coder": [step(write("a.txt", "A")), NEVER, text("A done"), text("tried")],
        },
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (first,) = _told(snap, "spawn_agent")
    (second,) = _told(snap, "message_agent")
    assert "did not pass" in first and "tier above" not in first
    assert second.endswith("It ran on the strongest tier: there is no tier above it.")
