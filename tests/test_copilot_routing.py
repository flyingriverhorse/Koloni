"""Copilot's `fusion` row takes a routing (1.0.114's package: Fusion Standard / High / Max, and
Auto's Fast): set on the model's row, only on the user's GitHub account, sent as `--fusion-tier`
(Fast as `--model auto --auto-tier fast`) to a session and as session.create's `capi` natively -
never both. Since 0.1.13 an `auto` typed by hand is saved with no routing (the page shows none for
it); a stored one, from before, is still sent as it was."""

import pytest

from app.config import load_settings
from app.db.models import Provider
from app.llm import catalog
from app.llm.model_native import CopilotNativeClient
from app.llm.model_session import CopilotSessionClient
from app.llm.providers import Providers
from tests.keyed import NO_ORIGIN
from tests.test_agy_agent import read_record
from tests.test_copilot_agent import HEADLESS
from tests.test_copilot_signin import plan, run_once

ORIGIN = {"Origin": "http://127.0.0.1:8790"}
AUTO = {"name": "auto", "tier": "fast", "routing": "intelligence"}
FUSION = {"name": "fusion", "routing": "high"}


def made(client, **more):
    return client.post(
        "/api/providers",
        headers=ORIGIN,
        json={"name": "Copilot", "kind": "copilot_cli", "default_model": "auto", **more},
    )


def test_a_routing_is_only_for_copilots_fusion_on_a_github_account(client):
    typed = {"name": "auto", "tier": "fast"}
    body = made(client, models=[typed, FUSION]).json()
    assert [m.get("routing") for m in body["models"]] == [None, "high"]
    for name, models in (
        ("Copilot 2", [{"name": "gpt-x", "routing": "balance"}]),  # not fusion
        ("Copilot 3", [AUTO]),  # auto typed by hand: the page shows no routing for it
        ("Copilot 7", [{**AUTO, "routing": "fast"}]),
        ("Copilot 4", [{**FUSION, "routing": "balance"}]),  # auto's, on fusion
    ):
        refused = made(client, name=name, models=models)
        assert refused.status_code == 422, name
        assert "only for Copilot's fusion" in refused.text, name
    # An account's own `fast` (on, though not in its picker: models.list, 24 Nov 2026) is fusion's
    # Fast (M1: sent as auto's, `test_fusions_fast_...`).
    fast = made(client, name="Copilot 5", models=[{**FUSION, "routing": "fast"}])
    assert fast.status_code == 201 and fast.json()["models"][0]["routing"] == "fast"
    own_server = made(
        client, name="Copilot 6", base_url="http://localhost:8080/v1", models=[FUSION]
    )
    assert own_server.status_code == 422 and "GitHub account" in own_server.text
    claude = client.post(
        "/api/providers",
        headers=ORIGIN,
        json={"name": "Claude", "kind": "claude_cli", "models": [FUSION]},
    )
    assert claude.status_code == 422


def test_the_routing_survives_other_saves_and_goes_with_a_server_of_ones_own(client):
    tiered = {**FUSION, "tier": "fast"}
    body = made(client, models=[tiered]).json()
    url = f"/api/providers/{body['id']}"
    changed = client.patch(
        url,
        headers=ORIGIN,
        json={"models": [{"name": "fusion", "tier": "balanced", "agents": True}]},
    ).json()
    assert changed["models"][0]["routing"] == "high"
    saved = client.post(
        "/api/providers/fill-all/save",
        headers=ORIGIN,
        json={
            "providers": [
                {"id": body["id"], "for_agents": True, "models": [{**tiered, "tier": "strongest"}]}
            ]
        },
    )
    assert saved.status_code == 200, saved.text
    assert next(p for p in saved.json() if p["id"] == body["id"])["models"][0]["routing"] == "high"
    assert catalog.fill("copilot_cli", [AUTO], [])[0][0]["routing"] == "intelligence"
    back = client.patch(url, headers=ORIGIN, json={"models": [{**tiered, "routing": None}]}).json()
    assert back["models"][0]["routing"] is None
    client.patch(url, headers=ORIGIN, json={"models": [tiered]})
    moved = client.patch(url, headers=ORIGIN, json={"base_url": "http://localhost:8080/v1"})
    assert moved.status_code == 200 and moved.json()["models"][0]["routing"] is None
    assert (
        client.patch(
            url, headers=ORIGIN, json={"models": [{"name": "fusion", "tier": "fast"}]}
        ).status_code
        == 200
    )


def test_a_routing_is_set_only_from_the_apps_page(client):
    body = made(client, models=[{"name": "fusion"}]).json()
    url = f"/api/providers/{body['id']}"
    assert client.patch(url, json={"models": [FUSION]}, headers=NO_ORIGIN).status_code == 403
    assert client.patch(url, headers=ORIGIN, json={"models": [FUSION]}).status_code == 200


@pytest.mark.parametrize("mode", ["session", "native"])
def test_only_the_row_that_asks_for_it_runs_with_its_routing(settings_env, tmp_path, mode):
    providers = Providers(load_settings(settings_env))

    def built(model, **more):
        return providers._build(
            Provider(
                id="p",
                name="Copilot",
                kind="copilot_cli",
                mode=mode,
                models=[AUTO, FUSION, {"name": "gpt-y", "routing": None}],
                **more,
            ),
            model,
        )

    def argv(client):
        if isinstance(client, CopilotNativeClient):
            return client._native_arguments(tmp_path, tmp_path / "bridge.json")
        return client._account_arguments()

    if mode == "session":
        auto, fusion = argv(built("auto")), argv(built("fusion"))
        assert auto[auto.index("--auto-tier") + 1] == "intelligence"
        assert "--fusion-tier" not in auto
        assert fusion[fusion.index("--fusion-tier") + 1] == "high"
        assert "--auto-tier" not in fusion
    else:  # (natively it goes in session.create, not its argv)
        assert not {"--auto-tier", "--fusion-tier"} & set(argv(built("auto")))
    for client in (
        built("gpt-y"),
        built("auto", base_url="http://localhost:8080/v1", default_model="auto"),
    ):
        assert not {"--auto-tier", "--fusion-tier"} & set(argv(client))


@pytest.mark.parametrize("mode", ["session", "native"])
def test_fusions_fast_is_sent_as_autos_fast_tier_as_it_always_was(settings_env, tmp_path, mode):
    # M1: Fast, a routing of fusion's row, is Auto's hidden tier: `--model auto --auto-tier fast`,
    # the one line with it that was run (a native run that went well), never `--fusion-tier fast`.
    providers = Providers(load_settings(settings_env))
    row = {"name": "fusion", "routing": "fast"}
    client = providers._build(
        Provider(id="p", name="Copilot", kind="copilot_cli", mode=mode, models=[row]), "fusion"
    )
    if mode == "session":
        line = client._account_arguments()
        assert line[line.index("--model") + 1] == "auto"
        assert line[line.index("--auto-tier") + 1] == "fast" and "--fusion-tier" not in line
    else:
        assert client._session.sent == "auto"
        assert client._session.capi() == {"capi": {"autoTier": "fast"}}
    # Only the wire says auto: an agent on it is said to be on fusion, and goes on asking for it
    # (`AgentRunner._ran_on` reads the client's own name).
    assert client._model == "fusion"
    assert client.efforts == () and client.level_named  # (fusion takes no level either)


def test_fusion_takes_no_thinking_level_as_auto_does():
    for client in (CopilotSessionClient(None, "fusion"), CopilotNativeClient(None, "fusion")):
        assert client.efforts == () and client.level_named
    told, said = catalog.facts("copilot_cli", None, "fusion")
    assert told["efforts"] == [] and said["efforts"] == "Copilot picks it (auto)"


def test_the_catalogue_offers_fusion_at_the_tier_auto_had_and_no_auto():
    # (M1: Fusion Standard is Auto's balance - one row, fusion, where auto was)
    rows = {row["name"]: row for row in catalog.models_for("copilot_cli")}
    assert rows["fusion"]["tier"] == "fast" and "High and Max" in rows["fusion"]["note"]
    assert "auto" not in rows


@pytest.mark.parametrize(
    ("model", "routing", "protocol", "sent"),
    [
        ("auto", "intelligence", 3, {"capi": {"autoTier": "intelligence"}}),
        ("auto", "fast", 4, {"github": {"capi": {"autoTier": "fast"}}}),  # (not dropped)
        ("fusion", "high", 4, {"github": {"capi": {"fusionTier": "high"}}}),
        ("fusion", "fast", 4, {"github": {"capi": {"autoTier": "fast"}}}),  # (M1: sent as auto)
        ("gpt-x", "high", 4, {}),
    ],
)
def test_natively_its_routing_goes_in_its_session(
    settings_env, tmp_path, wait_run, project_dir, monkeypatch, model, routing, protocol, sent
):
    record = plan(
        tmp_path,
        monkeypatch,
        script=[{"say": "hello"}],
        protocol=protocol,
        version="1.0.105" if protocol == 3 else "1.0.114",
    )
    cli = CopilotNativeClient(
        None, model, timeout=30, launcher=HEADLESS, options={}, routing=routing
    )
    run = run_once(settings_env, cli, project_dir, wait_run)
    assert run["status"] == "completed", run["error"]
    seen = read_record(record)
    made = seen["create"]
    assert {key: made[key] for key in ("capi", "github") if key in made} == sent
    capi = made.get("capi") or made.get("github", {}).get("capi") or {}
    assert not {"autoTier", "fusionTier"} <= set(capi)  # never both
    assert "autoTier" not in made  # (not a session.create field of its own)
    assert not {"--auto-tier", "--fusion-tier"} & set(seen["argv"])
    assert made.get("model") == ("auto" if routing == "fast" else model)


def test_a_routing_the_plan_lacks_is_named_as_the_cause(
    settings_env, tmp_path, wait_run, project_dir, monkeypatch
):
    """Live (1.0.114, 21 Nov 2026): Fusion High on a plan without it is refused at session.create.
    The turn says the routing is the cause - not "run it as a session", which would be refused
    too - and not in the words that switch a model's row off (`_refused`)."""
    plan(tmp_path, monkeypatch, script=[], protocol=4, version="1.0.114", handshake="tier")
    cli = CopilotNativeClient(
        None, "fusion", timeout=30, launcher=HEADLESS, options={}, routing="high"
    )
    run = run_once(settings_env, cli, project_dir, wait_run)
    assert run["status"] == "failed"
    assert run["error"] == (
        "Copilot refused fusion at High (This tier is not available for the user's Copilot "
        "plan): pick another routing for it on the Models page or in the chat's model panel"
    )
    assert "on your account" not in run["error"]
