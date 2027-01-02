"""A model the provider says this account cannot use (seen live, 26 Dec 2026: 8 of 8 agents opened on
Codex fell on the same two): the next of the list is tried until one runs, and the next agent does
not begin with it. The real clients against the stand-in Codex: no CLI and no network."""

import json
import os
import time

import pytest

from app.agent.tiers_mixin import NONE_LEFT, USERS_WORD
from app.api import providers as api
from app.db.models import Provider
from app.llm import not_on_plan, own_models
from app.llm.model_native import CodexNativeClient
from app.teams import team
from tests.kept_helpers import CODEX, OWN, clis, spawn  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_model_cli import FAKE as STEP
from tests.test_spawn import begin, call, role_id, step

pytestmark = pytest.mark.no_po
OFF = ("gpt-6.1-sol", "gpt-6-sol")
NAMES = (*OFF, "gpt-6.1-terra", "gpt-6.3-astra")
WHY = "Not on your plan: Codex refused it; tried again after a day, or once you press Check"


@pytest.fixture
def codex(clis, tmp_path):  # noqa: F811
    """A Codex whose account has not the models `off`, each of NAMES in the balanced tier in that
    order; `asked` holds the models it was started on."""

    def make(lead, off=OFF, say=None):
        client, made = clis(lead)
        asked = []
        providers = client.app.state.providers
        build = providers.client
        script = say or [{"say": "looked"}]
        plan = clis.plan("Codex", script, not_on_plan=list(off))

        def client_for(provider, model, tries=False):
            built = build(provider, model, tries)  # (held to what the provider may run)
            if provider.kind != "codex_cli" or type(built).__name__ == "Refused":
                return built
            asked.append(model)
            return CodexNativeClient(
                None, model, timeout=30, launcher=CODEX, env={"FAKE_CLI_PLAN": plan}
            )

        providers.client = client_for
        models = [{"name": name, "tier": "balanced"} for name in NAMES]
        body = {"for_agents": True, "models": models}
        answer = client.patch(f"/api/providers/{made['Codex']['id']}", json=body)
        assert answer.status_code == 200, answer.text
        return client, made["Codex"]["id"], asked

    return make


def rows(client, provider_id):
    provider = next(p for p in client.get("/api/providers").json() if p["id"] == provider_id)
    return {m["name"]: (m["enabled"], m["off_why"]) for m in provider["models"]}


def agents(client, wait_run, project_dir, **more):
    cid, run_id = begin(client, project_dir, mode="full_auto", **more)
    snap = wait_run(client, cid, run_id, timeout=60)
    return snap["agents"][1:]


def test_the_next_of_the_list_is_tried_until_one_runs_and_the_next_agent_begins_there(
    codex, wait_run, project_dir
):
    client, codex_id, asked = codex(
        [step(spawn("Reviewer")), step(spawn("Reviewer", id="s2")), text("done")]
    )
    first, second = agents(client, wait_run, project_dir)
    assert (first["status"], first["report"], first["model_id"]) == (
        "completed",
        "looked",
        "gpt-6.1-terra",
    )
    assert first["chosen_why"] == (
        "Not on this account's plan: gpt-6.1-sol. Now Codex · gpt-6-sol, the next balanced model. "
        "Not on this account's plan: gpt-6-sol. Now Codex · gpt-6.1-terra, the next balanced model."
    )
    # the next agent does not run into the same two
    assert (second["model_id"], second["chosen_why"]) == ("gpt-6.1-terra", None)
    assert [name for name in asked if name in OFF] == list(OFF)
    shown = rows(client, codex_id)
    assert {name: shown[name] for name in OFF} == dict.fromkeys(OFF, (False, WHY))
    assert shown["gpt-6.1-terra"][0] is not False


def test_a_model_the_orchestrator_picked_itself_gives_way_too(codex, wait_run, project_dir):
    picked = {"model": OFF[1], "provider": "Codex", "why": "It reads best."}
    spawned = call("spawn_agent", {"role": "Reviewer", "task": "look", **picked}, "s1")
    client, _codex_id, _asked = codex([step(spawned), text("done")])
    (agent,) = agents(client, wait_run, project_dir)
    assert (agent["status"], agent["model_id"]) == ("completed", "gpt-6.1-terra")
    assert agent["chosen_why"] == (
        "It reads best. Not on this account's plan: gpt-6-sol. "
        "Now Codex · gpt-6.1-sol, the next balanced model. "
        "Not on this account's plan: gpt-6.1-sol. "
        "Now Codex · gpt-6.1-terra, the next balanced model."
    )


def test_where_none_runs_each_was_asked_once_and_the_agent_fails(codex, wait_run, project_dir):
    client, codex_id, asked = codex([step(spawn("Reviewer")), text("done")], off=NAMES)
    (agent,) = agents(client, wait_run, project_dir)
    assert (agent["status"], agent["model_id"]) == ("failed", NAMES[-1])
    # (Its record says where it went last, however many moves came before.)
    assert agent["chosen_why"].endswith("Now Codex · gpt-6.3-astra, the next balanced model.")
    assert asked == list(NAMES)
    shown = rows(client, codex_id)
    assert {enabled for enabled, _why in shown.values()} == {False}
    assert shown[NAMES[-1]][1] == WHY + not_on_plan.REFUSED_LAST


def test_a_used_up_plan_or_another_failure_leaves_the_model_on(codex, wait_run, project_dir):
    said = [{"error": "You've hit your usage limit. Try again at 5:00 PM."}]
    client, codex_id, asked = codex([step(spawn("Reviewer")), text("done")], off=(), say=said)
    (agent,) = agents(client, wait_run, project_dir)
    assert agent["status"] == "failed" and len(asked) <= 2  # (one move, as before)
    assert {why for _enabled, why in rows(client, codex_id).values()} == {None}


@pytest.mark.parametrize(
    "said",
    [
        "The 'gpt-x' model does not exist or you do not have access to it.",
        "The 'gpt-other' model is not supported when using Codex with a ChatGPT account.",
        "stream disconnected before completion",
        "unexpected status 503 Service Unavailable",
    ],
)
def test_only_its_words_of_this_very_model_say_the_account_has_it_not(said):
    assert not not_on_plan.refused(Provider(kind="codex_cli"), "gpt-x", said)


def test_every_provider_of_the_account_knows_and_check_lets_it_be_tried_again(client, monkeypatch):
    for name, more in (("One", {}), ("Two", {}), ("Other", {"options": {"sign_in": "koloni"}})):
        body = {"name": name, "kind": "codex_cli", "models": [{"name": n} for n in NAMES], **more}
        made = client.post("/api/providers", json=body, headers=OWN)
        assert made.status_code == 201, made.text

    def seen():
        return {
            p["name"]: [m["name"] for m in p["models"] if m["enabled"] is False]
            for p in client.get("/api/providers").json()
            if p["kind"] == "codex_cli"
        }

    with client.app.state.session_factory() as session:
        one = session.query(Provider).filter_by(name="One").one()
        stamp, one_id = one.updated_at, one.id
        not_on_plan.switch_off(session, one, OFF[0])
        assert one.updated_at > stamp
    assert seen() == {"One": [OFF[0]], "Two": [OFF[0]], "Other": []}

    async def listed(*_args):
        return own_models.Kept((), [], "2026-12-26", 0.0, {})

    async def ready(_request, _provider, _told):
        return None

    monkeypatch.setattr(own_models, "read", listed)
    monkeypatch.setattr(api, "_cli_ready", ready)
    look = f"/api/providers/{one_id}/availability"
    client.get(look)
    assert seen()["One"] == [OFF[0]]  # (a look of the page's own clears nothing)
    assert client.get(look, params={"again": True}).status_code == 200
    assert seen() == {"One": [], "Two": [], "Other": []}


@pytest.mark.parametrize("off", [OFF, NAMES])
def test_an_agent_opened_beside_one_that_was_refused_goes_on_too_or_ends_at_once(
    codex, wait_run, project_dir, off
):
    # (Its model was picked as it was opened; the other's refusal switched it off before it began:
    # it failed as "switched off", with models of its tier left to try.)
    both = step(spawn("Reviewer"), spawn("Reviewer", id="s2"))
    client, codex_id, asked = codex([both, text("done")], off=off)
    listed = [{"name": name, "tier": "balanced"} for name in NAMES]
    listed.append({"name": "gpt-6-luna", "tier": "fast"})
    body = {"max_running": 1, "models": listed}
    one = client.patch(f"/api/providers/{codex_id}", json=body)
    assert one.status_code == 200, one.text
    began = time.monotonic()
    two = agents(client, wait_run, project_dir)
    # (All its starts of a CLI together take seconds; seen live: one stood still for 60.)
    assert time.monotonic() - began < (55 if os.environ.get("CI") else 30)
    if off == OFF:
        assert {(a["status"], a["model_id"]) for a in two} == {("completed", "gpt-6.1-terra")}
        return
    assert {a["status"] for a in two} == {"failed"}
    assert all("not supported" in a["error"] or WHY in a["error"] for a in two), two
    # (No model of another tier is taken: that is the Orchestrator's to decide, and it is told so.)
    assert set(asked) == set(NAMES)
    (one,) = client.get("/api/conversations").json()
    calls = client.get(f"/api/conversations/{one['id']}").json()["tool_calls"]
    told = [call["result"] for call in calls if call["name"] == "spawn_agent"]
    assert len(told) == 2 and all(
        result.count(NONE_LEFT.format(of="its tier")) == 1 for result in told
    ), told
    # (...and nothing beside it says that no other provider is to be had.)
    assert not any("known to have room" in result for result in told), told


def test_a_refusal_is_over_after_a_day_and_one_try_settles_it(
    codex, wait_run, project_dir, monkeypatch
):
    lead = [step(spawn("Reviewer")), text("done"), step(spawn("Reviewer", id="s2")), text("done")]
    client, codex_id, asked = codex(lead)
    agents(client, wait_run, project_dir)
    kept = rows(client, codex_id)
    assert [kept[name] for name in OFF] == [(False, WHY)] * 2
    # (The page saves its rows whole: when it was refused stays.)
    models = client.get("/api/providers").json()
    models = next(p["models"] for p in models if p["id"] == codex_id)
    client.patch(f"/api/providers/{codex_id}", json={"models": models})
    assert rows(client, codex_id) == kept
    later = not_on_plan.now() + not_on_plan.HOLDS
    monkeypatch.setattr(not_on_plan, "now", lambda: later)
    asked.clear()
    (again,) = agents(client, wait_run, project_dir)
    assert (again["status"], asked) == ("completed", list(NAMES[:3]))
    assert rows(client, codex_id) == kept
    # One the user switched off is not on again by itself.
    models[2] |= {"enabled": False}
    client.patch(f"/api/providers/{codex_id}", json={"models": models})
    monkeypatch.setattr(not_on_plan, "now", lambda: later + 2 * not_on_plan.HOLDS)
    assert [on for on, _why in rows(client, codex_id).values()] == [None, None, False, None]


def paid_api(client, *names, first=False, tier="balanced"):
    """A provider paid per token that agents may use, with these models."""
    body = {
        "name": "Paid",
        "kind": "openai_compat",
        "base_url": "https://api.example.com/v1",
        "api_key": "k",
        "for_agents": True,
        "models": [{"name": name, "tier": tier} for name in names],
    }
    made = client.post("/api/providers", json=body)
    assert made.status_code == 201, made.text
    if first:
        with client.app.state.session_factory() as session:
            session.get_one(Provider, made.json()["id"]).position = -1
            session.commit()
    return made.json()["id"]


def of_reviewer(client, **rule):
    answer = client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json=rule)
    assert answer.status_code == 200, answer.text


def named(id="s1", **more):
    return call("spawn_agent", {"role": "Reviewer", "task": "look", "why": "w", **more}, id)


@pytest.mark.parametrize("own", [True, False])
def test_a_model_named_alone_is_not_taken_from_a_paid_api_a_plan_has_it(
    codex, wait_run, project_dir, own
):
    client, codex_id, _asked = codex([step(named(model="gpt-6.1-terra")), text("done")])
    paid_api(client, "gpt-6.1-terra", first=True)
    if own:
        of_reviewer(client, provider_id=codex_id, model_id="gpt-6.1-terra")
    (agent,) = agents(client, wait_run, project_dir)
    assert (agent["provider_name"], agent["paid"], agent["status"]) == ("Codex", None, "completed")


def test_a_model_named_alone_is_not_looked_for_at_one_past_its_limit(
    codex, wait_run, project_dir, monkeypatch
):
    client, codex_id, _asked = codex([step(named(model="gpt-6.1-terra")), text("done")])
    with client.app.state.session_factory() as session:
        session.get_one(Provider, codex_id).position = 9  # (a plan too, the first in the order)
        session.commit()
    paid_id = paid_api(client, "gpt-6.1-terra", first=True)
    client.patch(f"/api/providers/{paid_id}", json={"plan": True})
    real = team.over_limit
    monkeypatch.setattr(
        team, "over_limit", lambda s, p: "it is past its limit" if p.id == paid_id else real(s, p)
    )
    (agent,) = agents(client, wait_run, project_dir)
    assert (agent["provider_name"], agent["status"]) == ("Codex", "completed")


@pytest.mark.parametrize("own", [True, False])
def test_an_agent_told_which_provider_to_use_goes_to_no_other(codex, wait_run, project_dir, own):
    # (`own`: the provider named is the role's anyway - the opener's word all the same.)
    picked = named(provider="Codex", user_named="provider", **({} if own else {"model": OFF[1]}))
    client, _codex_id, asked = codex([step(picked), text("done")], off=NAMES)
    paid_api(client, "z")
    other = {"name": "Codex 2", "kind": "codex_cli", "mode": "native", "for_agents": True}
    other |= {"options": {"sign_in": "koloni"}, "models": [{"name": "gpt-7", "tier": "balanced"}]}
    assert client.post("/api/providers", json=other).status_code == 201
    (agent,) = agents(client, wait_run, project_dir, content="Use Codex for this review.")
    assert (agent["status"], agent["provider_name"], agent["paid"]) == ("failed", "Codex", None)
    assert "not supported" in agent["error"] and set(asked) == set(NAMES)
    assert NONE_LEFT.format(of="Codex") in heard(client)


def heard(client):
    """What the Orchestrator of the one chat was told of the agent it opened."""
    (one,) = client.get("/api/conversations").json()
    calls = client.get(f"/api/conversations/{one['id']}").json()["tool_calls"]
    return next(call["result"] for call in calls if call["name"] == "spawn_agent")


def test_the_orchestrators_own_pick_goes_on_to_another_provider(codex, wait_run, project_dir):
    lead = [step(named(provider="Codex")), text("looked by local"), text("done")]
    client, _codex_id, asked = codex(lead, off=NAMES)
    local = client.get("/api/providers").json()[0]
    body = {"for_agents": True, "models": [{"name": "big", "tier": "balanced"}]}
    assert client.patch(f"/api/providers/{local['id']}", json=body).status_code == 200
    (agent,) = agents(client, wait_run, project_dir)
    assert asked == [OFF[0]]  # (then the first of its tier in the user's order)
    assert (agent["provider_name"], agent["report"]) == (local["name"], "looked by local")


def test_a_model_the_user_named_is_never_moved_off(codex, wait_run, project_dir):
    client, _codex_id, asked = codex([step(named(model=OFF[0], user_named="model")), text("done")])
    (agent,) = agents(client, wait_run, project_dir, content="Let 6.1 sol'a review this.")
    assert (agent["status"], asked) == ("failed", [OFF[0]])
    assert USERS_WORD.format(what="model") in heard(client)


def test_a_refused_model_named_again_is_said_to_be_off_and_why(codex, wait_run, project_dir):
    lead = [
        step(spawn("Reviewer")),
        step(named("a", provider="Codex", model=OFF[0])),
        step(named("b", model=OFF[0])),
        text("done"),
    ]
    client, _codex_id, _asked = codex(lead)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    said = [t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"][1:]
    why = f'Codex "gpt-6.1-sol" is off (Models page: "{WHY}"): choose another model.'
    assert len(said) == 2 and all(why in one for one in said), said


def test_a_roles_own_refused_model_is_not_said_to_be_the_users_doing(codex, wait_run, project_dir):
    client, codex_id, asked = codex(
        [step(spawn("Reviewer")), step(spawn("Reviewer", id="s2")), text("done")]
    )
    of_reviewer(client, provider_id=codex_id, model_id=OFF[0])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    second = [t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"][1]
    assert WHY in second and "by the user" not in second
    assert asked == [OFF[0]]


def test_the_chats_own_model_is_asked_each_time(codex, wait_run, project_dir):
    client, codex_id, _asked = codex([text("first")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    pick = {"provider_id": codex_id, "model_id": OFF[0]}
    assert client.patch(f"/api/conversations/{cid}", json=pick).status_code == 200
    for _ in range(2):  # (the second was not asked for a day: "switched off")
        sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"})
        ended = wait_run(client, cid, sent.json()["run"]["id"], timeout=60)["runs"][-1]
        assert ended["status"] == "failed" and "not supported when using" in ended["error"]
    # One the user switched off is not.
    models = [{"name": name, "enabled": name != OFF[0]} for name in NAMES]
    client.patch(f"/api/providers/{codex_id}", json={"models": models})
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"})
    ended = wait_run(client, cid, sent.json()["run"]["id"])["runs"][-1]
    assert "gpt-6.1-sol is switched off. Turn it on" in ended["error"]


@pytest.fixture
def planner(codex, tmp_path):
    """Codex's models as the strongest, `off` of them refused as `codex exec` says it (or as `said`),
    which is what writes a plan; `asked` holds the ones asked for it."""

    def make(off, said="The '{}' model is not supported when using Codex with a ChatGPT account."):
        client, codex_id, _ = codex([text("# The chat's own plan.")])
        asked, providers = [], client.app.state.providers
        build = providers.client

        def client_for(provider, model, tries=False):
            built = build(provider, model, tries)
            if provider.name not in ("Codex", "Paid") or type(built).__name__ == "Refused":
                return built
            asked.append(model)
            why = said.format(model)
            told = (
                {"mode": "reported_error", "message": why, "warns": "agents.enabled is old.\n"}
                if model in off
                else {"answer": {"text": f"# The plan of {model}.", "tool_calls": []}}
            )
            plan = tmp_path / f"{model}.json"
            plan.write_text(json.dumps({"record": str(tmp_path / "r.json"), **told}), "utf-8")
            return CodexNativeClient(
                None, model, timeout=30, launcher=STEP, env={"FAKE_CLI_PLAN": str(plan)}
            )

        providers.client = client_for
        models = [{"name": name, "tier": "strongest"} for name in NAMES]
        assert client.patch(f"/api/providers/{codex_id}", json={"models": models}).is_success
        return client, codex_id, asked

    return make


def planned(client, wait_run, project_dir):
    cid, run_id = begin(client, project_dir, plan_first=True)
    snap = wait_run(client, cid, run_id, timeout=60)
    return snap["runs"][0], snap["agents"][0]


def test_a_plan_is_written_by_the_next_strongest_model_the_account_has(
    planner, wait_run, project_dir
):
    client, codex_id, asked = planner(OFF)
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", run["error"]
    assert (run["plan"]["text"], run["plan"]["strongest"]) == ("# The plan of gpt-6.1-terra.", True)
    assert asked == [*OFF, "gpt-6.1-terra"]
    assert (lead["provider_name"], lead["model_id"]) == ("Codex", "gpt-6.1-terra")
    assert "Not on this account's plan: gpt-6.1-sol." in lead["chosen_why"]
    shown = rows(client, codex_id)
    assert {name: shown[name] for name in OFF} == dict.fromkeys(OFF, (False, WHY))


def test_a_plan_that_goes_to_a_model_paid_per_token_says_so(planner, wait_run, project_dir):
    client, _codex_id, asked = planner(NAMES)
    paid_api(client, "p-1", tier="strongest")
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", run["error"]
    assert (asked[-1], run["plan"]["strongest"]) == ("p-1", True)
    assert (lead["provider_name"], lead["paid"]) == (
        "Paid",
        "Paid is paid per token, Codex is not",
    )


def test_with_no_strongest_model_left_the_chats_own_writes_the_plan(planner, wait_run, project_dir):
    client, _codex_id, asked = planner(NAMES)
    run, lead = planned(client, wait_run, project_dir)
    assert run["status"] == "completed", run["error"]
    assert (run["plan"]["text"], run["plan"]["strongest"]) == ("# The chat's own plan.", False)
    assert asked == list(NAMES) and lead["provider_name"] != "Codex"
    assert lead["paid"] is None  # (the user's own pick)


def test_check_keeps_what_the_user_changed_while_the_list_was_read(client, monkeypatch):
    body = {"name": "One", "kind": "codex_cli", "models": [{"name": n} for n in NAMES]}
    one_id = client.post("/api/providers", json=body, headers=OWN).json()["id"]
    with client.app.state.session_factory() as session:
        not_on_plan.switch_off(session, session.get_one(Provider, one_id), OFF[0])

    async def listed(*_args):
        with client.app.state.session_factory() as session:
            one = session.get_one(Provider, one_id)
            one.models = [{**m, "enabled": m["name"] not in (OFF[0], NAMES[3])} for m in one.models]
            session.commit()
        return own_models.Kept((), [], "2026-12-26", 0.0, {})

    async def ready(_request, _provider, _told):
        return None

    monkeypatch.setattr(own_models, "read", listed)
    monkeypatch.setattr(api, "_cli_ready", ready)
    look = client.get(f"/api/providers/{one_id}/availability", params={"again": True})
    assert look.status_code == 200
    assert {n for n, (on, _why) in rows(client, one_id).items() if on is False} == {NAMES[3]}


def test_one_copilot_refused_says_nothing_of_another_token(client):
    ids = []
    for name in ("Work", "Home"):
        body = {"name": name, "kind": "copilot_cli", "api_key": name}
        body["models"] = [{"name": "gpt-x"}, {"name": "b"}]
        made = client.post("/api/providers", json=body, headers=OWN)
        assert made.status_code == 201, made.text
        ids.append(made.json()["id"])
    with client.app.state.session_factory() as session:
        not_on_plan.switch_off(session, session.get_one(Provider, ids[0]), "gpt-x")
    assert [rows(client, one)["gpt-x"][0] for one in ids] == [False, None]
