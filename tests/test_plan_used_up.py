"""A model on a plan that is used up (seen live, 28 Dec 2026: a chat on Claude's haiku, its plan given
to Codex, whose 5 hours were at 100% with no credits: "limit reached"): KOLONİ's own picks pass it
over, and where only the refusal says so, the next that can writes the plan. No CLI, no network."""

from datetime import timedelta

import pytest

from app.agent.tiers_mixin import MOVED_ON
from app.db.models import Provider, Role
from app.llm.model_client import ModelUnavailable
from app.teams.team import would_run
from tests.kept_helpers import clis, patch_role, spawn  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_not_on_plan import (  # noqa: F401  (fixtures)
    NAMES,
    codex,
    paid_api,
    planned,
    planner,
    rows,
)
from tests.test_provider_limits_picks import copilot, reading
from tests.test_spawn import begin, call, role_id, step
from tests.test_team import team  # noqa: F401  (a fixture)
from tests.test_tier_order_scenarios import both_strongest, picked
from tests.test_tier_scenarios import role_tier, tiered

pytestmark = pytest.mark.no_po
FULL = [(None, 300, 100), (None, 10080, 31)]
NO_CREDITS = {"has_credits": False, "unlimited": False, "balance": "0"}
LIMIT = "You've hit your usage limit. Try again at 5:00 PM."


def full(client, provider_id, **more):
    reading(client, provider_id, 0, **{"windows": FULL, "credits": NO_CREDITS, **more})


def moved(client, role):
    return next(r["moved"] for r in client.get("/api/roles/models").json() if r["role"] == role)


# --- a plan turn -------------------------------------------------------------------------------


@pytest.mark.parametrize("has", [False, True])  # (a balance of 0 is none, whatever is said of it)
def test_a_plan_is_not_asked_of_a_model_whose_plan_is_used_up(
    planner,  # noqa: F811
    wait_run,
    project_dir,
    has,
):
    client, codex_id, asked = planner(())
    full(client, codex_id, credits={**NO_CREDITS, "has_credits": has})
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", run["error"]
    assert (run["plan"]["text"], run["plan"]["strongest"]) == ("The chat's own plan.", False)
    assert asked == [] and lead["provider_name"] != "Codex"
    assert lead["chosen_why"] == "Codex's 5-hour plan is used up: this chat's own model"


def test_the_next_strongest_writes_it_and_credits_carry_a_used_up_plan(
    planner,  # noqa: F811
    wait_run,
    project_dir,
):
    client, codex_id, asked = planner(())
    paid_api(client, "p-1", tier="strongest")
    full(client, codex_id)
    run, lead = planned(client, wait_run, project_dir)
    assert (run["plan"]["text"], asked) == ("The plan of p-1.", ["p-1"])
    assert lead["chosen_why"] == "Codex's 5-hour plan is used up: the next strongest model"
    full(client, codex_id, credits={**NO_CREDITS, "has_credits": True, "balance": "12"})
    run, lead = planned(client, wait_run, project_dir)
    assert (asked[1:], lead["chosen_why"]) == ([NAMES[0]], None)


def test_a_plan_refused_for_the_limit_is_written_by_the_next_that_can(
    planner,  # noqa: F811
    wait_run,
    project_dir,
):
    client, codex_id, asked = planner(NAMES, said=LIMIT)
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", run["error"]
    assert (run["plan"]["text"], run["plan"]["strongest"]) == ("The chat's own plan.", False)
    # (Its limit is every model's of that account: no other of them is asked, and none goes off.)
    assert asked == [NAMES[0]]
    assert {why for _on, why in rows(client, codex_id).values()} == {None}
    assert (lead["status"], lead["failure"]) == ("completed", None)
    assert lead["chosen_why"] == MOVED_ON.format(
        name="Orchestrator",
        old="Codex",
        new=lead["provider_name"],
        where="this chat's own model",
        why=f"Codex reported an error: {LIMIT.rstrip('.')}",
    )


def test_refused_for_the_limit_it_goes_to_another_kind_never_to_another_account(
    planner,  # noqa: F811
    wait_run,
    project_dir,
):
    client, _codex_id, asked = planner(NAMES, said=LIMIT)
    second_codex(client, "strongest")
    paid_api(client, "p-1", tier="strongest")
    run, lead = planned(client, wait_run, project_dir)
    assert (run["status"], asked) == ("completed", [NAMES[0], "p-1"])
    assert "Codex to Paid · p-1, the next strongest model: " in lead["chosen_why"]
    assert (run["plan"]["strongest"], lead["paid"]) == (
        True,
        "Paid is paid per token, Codex is not",
    )


def test_a_plan_cut_short_by_the_limit_is_written_by_the_next(team, wait_run, project_dir):  # noqa: F811
    look = step(call("list_files", {}, "l"))
    refused = ModelUnavailable(f"model server returned 429: {LIMIT}")
    client, default, fast = team([text("PLAN of Local")], [look, refused])
    local, _fast_id = both_strongest(team, client)
    assert client.patch(f"/api/providers/{local}", json={"models": []}).status_code == 200
    run, lead = planned(client, wait_run, project_dir)
    assert (run["status"], run["plan"]["text"]) == ("completed", "PLAN of Local"), run["error"]
    assert (len(fast.calls), lead["provider_name"]) == (2, "Local")
    assert any(m["role"] == "tool" for m in default.calls[0])  # (what was read is not lost)


def test_so_is_one_a_native_cli_was_cut_short_in(claude_app, wait_run, project_dir):  # noqa: F811
    (project_dir / "notes.md").write_text("Say hello.", encoding="utf-8")
    read = {"tool": "Read", "input": {"file_path": "PROJECT/notes.md"}, "result": "Say hello."}
    client, claude, default = claude_app(
        [read, {"fail": LIMIT, "error": "rate_limit"}], [text("PLAN of the chat")]
    )
    opus = {"models": [{"name": "opus", "tier": "strongest"}]}
    assert client.patch(f"/api/providers/{claude['id']}", json=opus).status_code == 200
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", (run["error"], lead)
    assert run["plan"]["text"] == "PLAN of the chat"
    assert lead["provider_name"] != "Claude" and "moved from Claude to " in lead["chosen_why"]
    assert "Say hello." in str(default.calls[0])  # (what it read)


def test_the_chats_own_model_is_asked_though_its_plan_is_used_up(team, wait_run, project_dir):  # noqa: F811
    refused = ModelUnavailable(f"model server returned 429: {LIMIT}")
    client, default, _fast = team([refused])
    local, fast = both_strongest(team, client)
    full(client, local)
    full(client, fast)
    run, lead = planned(client, wait_run, project_dir)
    assert (run["status"], lead["provider_name"], len(default.calls)) == ("failed", "Local", 1)
    assert lead["failure"] == "rate_limited"


# --- the agents KOLONİ picks a model for --------------------------------------------------------


def test_an_agent_is_opened_on_the_next_model_of_its_tier(team, wait_run, project_dir):  # noqa: F811
    client, _default, fast = team([step(spawn("Reviewer")), text("done")], [text("looked")])
    local, fast_id = both_strongest(team, client)  # strongest: Local big-model, then Fast deep
    role_tier(client, "Reviewer", "strongest")
    full(client, local)
    cid, run_id = begin(client, project_dir)
    reviewer = wait_run(client, cid, run_id)["agents"][1]
    assert (reviewer["provider_name"], reviewer["report"]) == ("Fast", "looked")
    assert reviewer["chosen_why"] == "Local's 5-hour plan is used up: the next strongest model"
    # None of the tier left: where it runs without one, and why.
    full(client, fast_id)
    assert picked(client, "Reviewer")[::2] == ("Local", "default")
    assert moved(client, "Reviewer") == (
        "Local's 5-hour plan is used up; Fast's 5-hour plan is used up: the default provider"
    )
    # Its own list goes by the same rule; its one model is the user's and stays.
    reading(client, fast_id, 5)
    first, second = (
        {"provider_id": p, "model_id": m} for p, m in ((local, "big-model"), (fast_id, "deep"))
    )
    assert patch_role(client, "Reviewer", models=[first, second]).status_code == 200
    assert picked(client, "Reviewer") == ("Fast", "deep", "role")
    assert patch_role(client, "Reviewer", models=[], **first).status_code == 200
    assert picked(client, "Reviewer") == ("Local", "big-model", "role")


def test_the_orchestrators_own_list_goes_on_too_and_says_so(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team([], [text("hello"), text("PLAN")])
    local, fast_id = both_strongest(team, client)
    pairs = ((local, "big-model"), (fast_id, "deep"))
    own = [{"provider_id": one, "model_id": model} for one, model in pairs]
    assert patch_role(client, "Lead", models=own).status_code == 200
    full(client, local)
    why = "Local's 5-hour plan is used up: the role's 2nd choice"
    cid, run_id = begin(client, project_dir)
    lead = wait_run(client, cid, run_id)["agents"][0]
    assert (lead["provider_name"], lead["chosen_why"]) == ("Fast", why)
    # A plan with no strongest model to be had: by the same one, for the same reason.
    rows_ = [{"name": "quick", "tier": "fast"}, {"name": "deep", "tier": "balanced"}]
    assert client.patch(f"/api/providers/{fast_id}", json={"models": rows_}).status_code == 200
    run, lead = planned(client, wait_run, project_dir)
    assert (run["status"], lead["provider_name"], lead["chosen_why"]) == ("completed", "Fast", why)


def test_a_model_that_fails_is_not_moved_onto_a_plan_that_is_used_up(team, wait_run, project_dir):  # noqa: F811
    busy = ModelUnavailable("model server returned 503: busy")
    client, _default, fast = team([step(spawn("Reviewer")), busy, text("done")], [text("no")])
    _local, fast_id = both_strongest(team, client)
    role_tier(client, "Reviewer", "strongest")
    full(client, fast_id)
    cid, run_id = begin(client, project_dir)
    reviewer = wait_run(client, cid, run_id)["agents"][1]
    assert (reviewer["status"], reviewer["provider_name"], fast.calls) == ("failed", "Local", [])


def test_only_what_is_known_now_and_of_the_whole_account_holds_a_pick_back(team):  # noqa: F811
    client, _default, _fast = team([], [])
    local, _fast_id = both_strongest(team, client)
    role_tier(client, "Reviewer", "strongest")
    first, following = ("Local", "big-model", "tier"), ("Fast", "deep", "tier")
    full(client, local, resets_in=timedelta(minutes=-1))  # (reset since it was read)
    assert picked(client, "Reviewer") == first
    # Read with no reset time: no longer than the window lasts.
    full(client, local, resets_in=None, read=timedelta(hours=4))
    assert picked(client, "Reviewer") == following
    full(client, local, resets_in=None, read=timedelta(hours=6), windows=[(None, 300, 100)])
    assert picked(client, "Reviewer") == first
    # Another model's own week: this one has room.
    full(client, local, windows=[("seven_day", 10080, 40), ("seven_day_opus", None, 100)])
    assert picked(client, "Reviewer") == first


def test_copilots_auto_has_room_while_its_chat_requests_do(team):  # noqa: F811
    client, _default, _fast = team([], [])
    tiered(team, client)
    names = [{"name": "sol", "tier": "fast"}, {"name": "auto", "tier": "fast"}]
    copilot_id = copilot(client, names)
    fast = team.providers["Fast"]["id"]
    assert client.patch(f"/api/providers/{fast}", json={"for_agents": False}).status_code == 200
    role_tier(client, "Reviewer", "fast")
    premium = [("chat requests", None, 20), ("premium requests", None, 100)]
    full(client, copilot_id, windows=premium, credits=None)
    assert picked(client, "Reviewer") == ("Copilot", "auto", "tier")
    assert moved(client, "Reviewer") == "Copilot's plan is used up: the next fast model"


def test_past_its_share_and_used_up_a_pick_still_goes_one_tier_lower(team):  # noqa: F811
    client, _default, _fast = team([], [])
    local, _fast_id = tiered(team, client)  # strongest: Local big-model; balanced: Fast deep
    assert client.patch(f"/api/providers/{local['id']}", json={"step_down_at": 80}).is_success
    full(client, local["id"])
    with client.app.state.session_factory() as session:
        coder = session.get_one(Role, role_id(client, "Coder"))
        would = would_run(session, coder, None, tier="strongest")
    assert (would.provider.name, would.model_id, would.source) == ("Fast", "deep", "tier")
    assert would.moved == "Local's 5-hour plan 100% used: balanced instead of strongest"


# --- never another account of the same CLI, to get past the limit of one -------------------------


def second_codex(client, tier, sign_in="koloni", **more):
    """Another account of Codex, that agents may use, with one model of `tier`; `sign_in` "own": the
    same account."""
    body = {"name": "Codex 2", "kind": "codex_cli", "mode": "native", "for_agents": True}
    body |= {"options": {"sign_in": sign_in}, "models": [{"name": "gpt-7", "tier": tier}], **more}
    made = client.post("/api/providers", json=body)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def two_accounts(team, tier="strongest", **more):  # noqa: F811
    """Codex · astra is the strongest, Codex 2 · gpt-7 of `tier`; Local and Fast have no tier."""
    client, _default, _fast = team([], [])
    first = team.providers["Codex"]["id"]
    body = {"models": [{"name": "astra", "tier": "strongest"}]}
    assert client.patch(f"/api/providers/{first}", json=body).status_code == 200
    return client, first, second_codex(client, tier, **more)


def strongest_coder(client):
    """Where a Coder given the strongest tier would run, and why not on its first."""
    with client.app.state.session_factory() as session:
        coder = session.get_one(Role, role_id(client, "Coder"))
        would = would_run(session, coder, None, tier="strongest")
        return would.provider.name, would.source, str(would.refused or would.moved)


def test_a_used_up_plan_gives_no_work_to_another_account_of_its_cli(team):  # noqa: F811
    client, first, second = two_accounts(team)
    full(client, first)
    assert strongest_coder(client) == (
        "Local",
        "default",
        "Codex's 5-hour plan is used up; Codex 2 is another account of the same CLI: "
        "the default provider",
    )
    # The other account first in the user's order: nothing is moved, it is used.
    with client.app.state.session_factory() as session:
        session.get_one(Provider, second).position = 0
        session.get_one(Provider, first).position = 9
        session.commit()
    assert strongest_coder(client)[0] == "Codex 2"


def test_nor_where_the_agent_would_run_without_a_tier(team):  # noqa: F811
    client, first, second = two_accounts(team, tier="balanced")
    full(client, first)
    with client.app.state.session_factory() as session:
        session.get_one(Provider, second).position = -1  # (the default provider)
        session.commit()
    assert strongest_coder(client) == (
        "Codex 2",
        "default",
        "Coder can't open: Codex's 5-hour plan is used up, and Codex 2 is another account of the "
        "same CLI. Wait until it resets.",
    )


def test_such_an_agent_is_not_opened_and_the_orchestrator_is_told_why(team, wait_run, project_dir):  # noqa: F811
    client, default, _fast = team([step(spawn("Coder", "strongest", "w")), text("done")])
    first = team.providers["Codex"]["id"]
    body = {"models": [{"name": "astra", "tier": "strongest"}]}
    assert client.patch(f"/api/providers/{first}", json=body).status_code == 200
    second = second_codex(client, "balanced")
    client.app.state.providers.named["Codex 2"] = default  # (the chat's own, scripted)
    full(client, first)
    cid, run_id = begin(client, project_dir, provider_id=second)
    snap = wait_run(client, cid, run_id)
    assert (snap["runs"][0]["status"], len(snap["agents"])) == ("completed", 1)
    (told,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert "Codex's 5-hour plan is used up, and Codex 2 is another account of the same CLI" in told
    line = snap["messages"][-1]  # (and the user, once the answer is over)
    assert (
        line["role"] == "koloni" and "Codex 2 is another account of the same CLI" in line["content"]
    )


def test_a_plan_past_its_share_steps_down_to_no_other_account(team):  # noqa: F811
    client, first, _second = two_accounts(team, tier="balanced")
    assert client.patch(f"/api/providers/{first}", json={"step_down_at": 80}).status_code == 200
    reading(client, first, 84)
    assert strongest_coder(client) == ("Codex", "tier", "None")


def test_the_same_cli_on_the_users_own_model_server_is_no_other_account(team):  # noqa: F811
    server = {"sign_in": "own", "base_url": "http://127.0.0.1:9/v1"}
    client, first, _second = two_accounts(team, **server)
    full(client, first)
    why = "Codex's 5-hour plan is used up: the next strongest model"
    assert strongest_coder(client) == ("Codex 2", "tier", why)


def test_another_provider_of_the_same_account_is_no_other_account(team):  # noqa: F811
    client, first, _second = two_accounts(team, tier="balanced", sign_in="own")
    assert client.patch(f"/api/providers/{first}", json={"step_down_at": 80}).status_code == 200
    reading(client, first, 84)
    assert strongest_coder(client) == (
        "Codex 2",
        "tier",
        "Codex's weekly plan 84% used: balanced instead of strongest",
    )
