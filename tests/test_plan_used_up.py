"""A model on a plan that is used up (seen live, 28 Dec 2026: a chat on Claude's haiku, its plan given
to Codex, whose 5 hours were at 100% with no credits: "limit reached"): KOLONİ's own picks pass it
over, and where only the refusal says so, the next that can writes the plan. No CLI, no network."""

from datetime import timedelta

import pytest

from app.agent.tiers_mixin import MOVED_ON
from app.db.models import Conversation, Provider, Role
from app.llm.model_client import ModelUnavailable
from app.llm.providers import looked_down
from app.teams.roles import LEAD
from app.teams.team import would_run
from tests.fakes import ScriptedModel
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


def local_id(client):
    return next(p["id"] for p in client.get("/api/providers").json() if p["name"] == "Local")


def moved(client, role):
    return next(r["moved"] for r in client.get("/api/roles/models").json() if r["role"] == role)


# --- a plan turn -------------------------------------------------------------------------------


def test_a_plan_is_not_asked_of_a_model_whose_plan_is_used_up(planner, wait_run, project_dir):  # noqa: F811
    client, codex_id, asked = planner(())
    full(client, codex_id)
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", run["error"]
    assert (run["plan"]["text"], run["plan"]["strongest"]) == ("# The chat's own plan.", False)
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
    assert (run["plan"]["text"], asked) == ("# The plan of p-1.", ["p-1"])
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
    assert (run["plan"]["text"], run["plan"]["strongest"]) == ("# The chat's own plan.", False)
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
    assert (
        "Codex 2 is another account of the same CLI: the next strongest model" in lead["chosen_why"]
    )
    assert (run["plan"]["strongest"], lead["paid"]) == (
        True,
        "Paid is paid per token, Codex is not",
    )


@pytest.mark.parametrize(
    ("tier", "stands", "writer"),
    [
        ("strongest", "", "Fast"),
        ("balanced", "", "Local"),
        ("strongest", "limit", "Local"),
        ("strongest", "down", "Local"),
        # (the user's own pick for this chat: its work runs there anyway)
        ("strongest", "share", "Fast"),
        ("strongest", "closed", "Fast"),
        ("strongest", "closed, limit", "Local"),
    ],
)
def test_the_chats_own_model_writes_it_where_it_is_of_the_strongest(
    team,  # noqa: F811
    wait_run,
    project_dir,
    tier,
    stands,
    writer,
):
    """K321: a chat on the second strongest had its plan from the first, a weaker one."""
    client, _default, _fast = team([text("# PLAN of Local")], [text("# PLAN of Fast")])
    _local, fast = both_strongest(team, client)  # (Local big-model first, then Fast deep)
    deep = {"name": "deep", "tier": tier, "agents": "closed" not in stands}
    body = {"models": [deep, {"name": "quick"}], "step_down_at": 80}
    assert client.patch(f"/api/providers/{fast}", json=body).status_code == 200
    if "limit" in stands:
        full(client, fast)
    if stands == "down":
        with client.app.state.session_factory() as session:
            looked_down(session)[fast] = ("not answering", None)
    if stands == "share":
        reading(client, fast, 84)
    cid, run_id = begin(client, project_dir, provider_id=fast, model_id="deep", plan_first=True)
    snap = wait_run(client, cid, run_id)
    run, lead = snap["runs"][0], snap["agents"][0]
    assert (run["plan"]["text"], run["plan"]["strongest"]) == (f"# PLAN of {writer}", True)
    assert (lead["provider_name"], lead["chosen_why"]) == (writer, None)


def test_why_it_is_not_the_first_of_the_roles_list_is_said(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team([text("# PLAN of Local")], [text("# PLAN of Fast")])
    local, fast = both_strongest(team, client)
    full(client, local)
    both = [(local, "big-model"), (fast, "deep")]
    listed = [{"provider_id": one, "model_id": model} for one, model in both]
    lead = f"/api/roles/{role_id(client, LEAD)}"
    assert client.patch(lead, json={"models": listed}).status_code == 200
    run, lead = planned(client, wait_run, project_dir)
    assert run["plan"]["text"] == "# PLAN of Fast"
    assert lead["chosen_why"] == "Local's 5-hour plan is used up: the role's 2nd choice"


@pytest.mark.parametrize("agents", [True, False], ids=["for agents too", "closed to agents"])
def test_the_chats_own_strongest_refused_the_next_writes_it(
    team,  # noqa: F811
    wait_run,
    project_dir,
    agents,
):
    refused = ModelUnavailable(f"model server returned 429: {LIMIT}")
    client, _default, _fast = team([text("# PLAN of Local")], [refused])
    _local, fast = both_strongest(team, client)
    body = {"models": [{"name": "deep", "tier": "strongest", "agents": agents}, {"name": "quick"}]}
    assert client.patch(f"/api/providers/{fast}", json=body).status_code == 200
    cid, run_id = begin(client, project_dir, provider_id=fast, model_id="deep", plan_first=True)
    snap = wait_run(client, cid, run_id)
    run, lead = snap["runs"][0], snap["agents"][0]
    assert (run["plan"]["text"], lead["provider_name"]) == ("# PLAN of Local", "Local")
    assert "the next strongest model" in lead["chosen_why"]


def test_a_plan_cut_short_by_the_limit_is_written_by_the_next(team, wait_run, project_dir):  # noqa: F811
    look = step(call("list_files", {}, "l"))
    refused = ModelUnavailable(f"model server returned 429: {LIMIT}")
    client, default, fast = team([text("# PLAN of Local")], [look, refused])
    local, _fast_id = both_strongest(team, client)
    assert client.patch(f"/api/providers/{local}", json={"models": []}).status_code == 200
    run, lead = planned(client, wait_run, project_dir)
    assert (run["status"], run["plan"]["text"]) == ("completed", "# PLAN of Local"), run["error"]
    assert (len(fast.calls), lead["provider_name"]) == (2, "Local")
    assert any(m["role"] == "tool" for m in default.calls[0])  # (what was read is not lost)


def test_so_is_one_a_native_cli_was_cut_short_in(claude_app, wait_run, project_dir):  # noqa: F811
    (project_dir / "notes.md").write_text("Say hello.", encoding="utf-8")
    read = {"tool": "Read", "input": {"file_path": "PROJECT/notes.md"}, "result": "Say hello."}
    client, claude, default = claude_app(
        [read, {"fail": LIMIT, "error": "rate_limit"}], [text("# PLAN of the chat")]
    )
    opus = {"models": [{"name": "opus", "tier": "strongest"}]}
    assert client.patch(f"/api/providers/{claude['id']}", json=opus).status_code == 200
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", (run["error"], lead)
    assert run["plan"]["text"] == "# PLAN of the chat"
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
    client, _default, _fast = team([], [text("hello"), text("# PLAN")])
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


def test_a_limit_met_on_that_list_goes_on_to_its_next_model(team, wait_run, project_dir):  # noqa: F811
    refused = ModelUnavailable(f"model server returned 429: {LIMIT}")
    client, _default, _fast = team([refused], [text("# PLAN by Fast")])
    ids = [local_id(client), team.providers["Fast"]["id"]]  # (none is the strongest)
    own = [
        {"provider_id": i, "model_id": m} for i, m in zip(ids, ("big-model", "quick"), strict=True)
    ]
    for one in own:
        body = {"models": [{"name": one["model_id"], "tier": "balanced"}]}
        assert client.patch(f"/api/providers/{one['provider_id']}", json=body).status_code == 200
    assert patch_role(client, "Lead", models=own).status_code == 200
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", run["error"]
    assert (run["plan"]["text"], lead["provider_name"]) == ("# PLAN by Fast", "Fast")
    assert "moved from Local to Fast · quick, the role's 2nd choice: " in lead["chosen_why"]


def test_another_failure_after_the_limit_is_said_as_it_is(team, wait_run, project_dir):  # noqa: F811
    async def slips(_on_delta):
        reading(client, fast_id, 5)  # (the other strongest has room again meanwhile)
        raise RuntimeError("a slip")

    refused = ModelUnavailable(f"model server returned 429: {LIMIT}")
    client, _default, fast = team([refused, slips])
    local, fast_id = both_strongest(team, client)
    full(client, fast_id)
    body = {"models": [{"name": "big-model", "tier": "strongest"}, {"name": "other"}]}
    assert client.patch(f"/api/providers/{local}", json=body).status_code == 200
    cid, run_id = begin(client, project_dir, provider_id=local, model_id="other", plan_first=True)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert (run["status"], run["error"]) == ("failed", "internal error: RuntimeError('a slip')")
    assert fast.calls == []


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
    # Said to be reached: of a window no longer known, that says nothing of the other.
    week = {"resets_in": None, "read": timedelta(hours=6), "reached": True}
    full(client, local, windows=[(None, 300, 100), (None, 10080, 31)], **week)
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


def strongest_coder(client, on=None):
    """Where a Coder given the strongest tier would run, and why not on its first; `on`: in a chat
    on this provider."""
    with client.app.state.session_factory() as session:
        coder = session.get_one(Role, role_id(client, "Coder"))
        chat = Conversation(provider_id=on) if on else None
        would = would_run(session, coder, chat, tier="strongest")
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


ASTRA = {"provider": "Codex 2", "model": "gpt-7", "user_named": "model"}


@pytest.mark.parametrize(
    ("tier", "args", "why"),
    [
        ("strongest", {}, "Codex's 5-hour plan is used up: the next strongest model"),
        ("balanced", {}, "Codex's 5-hour plan is used up: the conversation's model"),
        ("balanced", ASTRA, None),
    ],
    ids=["of its tier", "none of its tier", "named by the user"],
)
def test_the_account_the_chat_is_on_is_the_users_pick(
    team,  # noqa: F811
    wait_run,
    project_dir,
    tier,
    args,
    why,
):
    ask = call("spawn_agent", {"role": "Coder", "task": "do it", **args}, "s1")
    client, first, second = two_accounts(team, tier=tier)
    role_tier(client, "Coder", "strongest")
    chats = ScriptedModel([step(ask), text("looked"), text("done")], model_id="gpt-7")
    client.app.state.providers.named["Codex 2"] = chats
    full(client, first)
    cid, run_id = begin(client, project_dir, provider_id=second, model_id="gpt-7")
    snap = wait_run(client, cid, run_id)
    (coder,) = [a for a in snap["agents"] if a["parent_agent_id"]]
    assert (coder["provider_name"], coder["report"]) == ("Codex 2", "looked")
    assert why is None or coder["chosen_why"] == why


def three_accounts(team):  # noqa: F811
    """`two_accounts`, and Codex 3 · gpt-7, the strongest after theirs."""
    client, first, _second = two_accounts(team)
    return client, first, second_codex(client, "strongest", name="Codex 3")


def test_a_third_account_is_still_passed_over(team):  # noqa: F811
    client, first, third = three_accounts(team)
    full(client, first)
    assert strongest_coder(client, on=third) == (
        "Codex 3",
        "tier",
        "Codex's 5-hour plan is used up; Codex 2 is another account of the same CLI: "
        "the next strongest model",
    )


@pytest.mark.parametrize("on", ["Codex 3", "Local"])
def test_a_refused_agent_is_moved_to_no_other_account(team, wait_run, project_dir, on):  # noqa: F811
    """Nor to the one the chat is on: new work may open there, work under way is not taken there."""
    client, _first, third = three_accounts(team)
    role_tier(client, "Reviewer", "strongest")
    named = client.app.state.providers.named
    named["Codex"] = ScriptedModel([ModelUnavailable(f"model server returned 429: {LIMIT}")])
    named["Codex 2"] = ScriptedModel([])
    named[on] = ScriptedModel([step(spawn("Reviewer")), text("looked"), text("done")])
    ids = {"Codex 3": third, "Local": local_id(client)}
    cid, run_id = begin(client, project_dir, provider_id=ids[on])
    reviewer = wait_run(client, cid, run_id)["agents"][1]
    assert (reviewer["provider_name"], reviewer["status"]) == ("Codex", "failed")
    assert named["Codex 2"].calls == []


@pytest.mark.parametrize("known", [True, False], ids=["known", "once asked"])
def test_a_plan_is_written_by_the_strongest_on_the_chats_own_account(
    team,  # noqa: F811
    wait_run,
    project_dir,
    known,
):
    client, first, second = two_accounts(team)
    both = [{"name": "gpt-7", "tier": "strongest"}, {"name": "weak", "tier": "fast"}]
    assert client.patch(f"/api/providers/{second}", json={"models": both}).status_code == 200
    named = client.app.state.providers.named
    named["Codex"] = ScriptedModel([ModelUnavailable(f"model server returned 429: {LIMIT}")])
    named["Codex 2"] = ScriptedModel([text("# PLAN")])
    if known:
        full(client, first)
    cid, run_id = begin(client, project_dir, provider_id=second, model_id="weak", plan_first=True)
    snap = wait_run(client, cid, run_id)
    run, lead = snap["runs"][0], snap["agents"][0]
    assert run["status"] == "completed", run["error"]
    assert (lead["provider_name"], run["plan"]["strongest"]) == ("Codex 2", True)
    assert "another account" not in lead["chosen_why"]
    assert len(named["Codex"].calls) == (0 if known else 1)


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
