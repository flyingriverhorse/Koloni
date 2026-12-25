"""A model the provider says this account cannot use (seen live, 26 Dec 2026: 8 of 8 agents opened on
Codex fell on the same two): the next of the list is tried until one runs, and the next agent does
not begin with it. The real clients against the stand-in Codex: no CLI and no network."""

import pytest

from app.api import providers as api
from app.db.models import Provider
from app.llm import not_on_plan, own_models
from app.llm.model_native import CodexNativeClient
from tests.kept_helpers import CODEX, OWN, clis, spawn  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_spawn import begin, call, step

pytestmark = pytest.mark.no_po
OFF = ("gpt-6.1-sol", "gpt-6-sol")
NAMES = (*OFF, "gpt-6.1-terra", "gpt-6.3-astra")
WHY = "Not on your plan: Codex refused it; Check lets it be tried again"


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

        def client_for(provider, model):
            built = build(provider, model)  # (held to what the provider may run)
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


def agents(client, wait_run, project_dir):
    cid, run_id = begin(client, project_dir, mode="full_auto")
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
