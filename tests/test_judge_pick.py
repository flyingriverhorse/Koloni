"""Whom KOLONİ's judges ask (`team.judge_pick`): the user's Judge model where it may be asked now -
of any tier, answering with no tools -, else the Fast tier's first; and K-yargıç's request to a
CLI waits as long as Full auto's judge's does."""

import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from sqlalchemy import delete

from app.agent.tiers_mixin import TiersMixin
from app.db.models import Conversation, Project, Provider
from app.judge import risk_judge
from app.llm.providers import list_providers, seed_providers
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_choices, judge_pick, would_run
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_judge_scenarios import begin, judging, refused_one  # noqa: F401
from tests.test_team import ADDRESS, SECRET

# Full auto's judge's "risky": its card where the user said Ask me.
RISKY = text(json.dumps({"verdict": "risky", "why": "It is not the task."}))


def provider(client, name, models):
    made = client.post(
        "/api/providers",
        headers=OWN,
        json={
            "name": name,
            "kind": "openai_compat",
            "base_url": ADDRESS,
            "api_key": SECRET,
            "for_agents": True,
            "default_model": models[0]["name"],
            "models": models,
        },
    )
    assert made.status_code == 201, made.text
    return made.json()


@pytest.fixture
def two(client):
    """A Fast provider (quick, fast) and a Big one (deep, balanced; plain, no tier)."""
    provider(client, "Fast", [{"name": "quick", "tier": "fast"}])
    big = provider(client, "Big", [{"name": "deep", "tier": "balanced"}, {"name": "plain"}])
    return client, big


def pick(client, chosen, **changed):
    with client.app.state.session_factory() as session:
        would = replace(would_run(session, find_role(session, LEAD), None), **changed)
        found = judge_pick(session, would, client.app.state.providers, chosen)
        return found and (found[0].name, found[1])


def test_the_fast_tiers_first_unless_the_user_chose(two):
    client, big = two
    assert pick(client, None) == ("Fast", "quick")
    assert pick(client, (big["id"], "deep")) == ("Big", "deep")
    # (one of no tier, or of no provider, is no choice: the Fast tier's first)
    assert pick(client, (big["id"], "plain")) == ("Fast", "quick")
    assert pick(client, ("gone", "deep")) == ("Fast", "quick")
    with client.app.state.session_factory() as session:
        would = would_run(session, find_role(session, LEAD), None)
        assert [
            (one.name, name, tier)
            for one, name, tier in judge_choices(session, would, client.app.state.providers)
        ] == [("Fast", "quick", "fast"), ("Big", "deep", "balanced")]


def test_a_chosen_model_its_provider_down_closed_or_gone_is_the_fast_tiers_first(two):
    # Review Focus 5
    client, big = two
    chosen = (big["id"], "deep")
    assert pick(client, chosen, down={"Big": "not answering"}) == ("Fast", "quick")
    closed = client.patch(f"/api/providers/{big['id']}", json={"for_agents": False}, headers=OWN)
    assert closed.status_code == 200, closed.text
    assert pick(client, chosen) == ("Fast", "quick")
    assert client.delete(f"/api/providers/{big['id']}", headers=OWN).status_code == 204
    assert pick(client, chosen) == ("Fast", "quick")


def test_nobody_to_ask_with_no_tier(client):
    assert pick(client, None) is None


@pytest.mark.parametrize("mode", ["native", "session"])
def test_providers_found_by_themselves_have_no_tier_and_the_judge_asks_the_first_ones_fast_model(
    client, mode
):
    """A new install's Claude Code, Codex and Copilot: no list of models, so nothing of a tier,
    however they run. The judge alone asks the catalogue's fast model; agents are given none."""
    settings = replace(client.app.state.settings, detect_cli=True)
    with client.app.state.session_factory() as session:
        session.execute(delete(Provider))
        seed_providers(session, settings, lambda name: name)
        rows = {one.name: one for one in list_providers(session)}
        assert {one.models for one in rows.values()} == {None}
        for one in rows.values():
            one.mode = one.mode and mode
        session.commit()
        ids = {name: one.id for name, one in rows.items()}
        would = would_run(session, find_role(session, LEAD), None)
        assert [one.tiers for one in would.pick_from] == [()] * 4
        assert judge_choices(session, would, client.app.state.providers) == []
    assert pick(client, None) == ("Claude Code", "haiku")
    fast = pick(client, None, down={"Claude Code": "signed out"})
    assert fast and fast[0] == "Codex" and "luna" in fast[1]
    # (its own list, once the user gives one, is the user's word: nothing of no tier is asked)
    told = {"models": [{"name": "haiku"}]}
    for name in ("Claude Code", "Codex"):
        done = client.patch(f"/api/providers/{ids[name]}", json=told, headers=OWN)
        assert done.status_code == 200, done.text
    assert pick(client, None) is None  # (Copilot is left: a premium request for each look)


def test_settings_offer_the_judge_full_auto_asks(client, project_dir, monkeypatch):
    """Codex P2-2: the one Fast model a Native Copilot - a CLI with tools of its own, which an
    agent may be picked on only at Full auto. Its judge answers with every tool off, so Settings
    (no chat: Ask) lists it, may choose it, and says it is asked - as a Full auto turn asks it."""
    talker = SimpleNamespace(native=False)  # (no CLI starts: nothing here asks a model)
    native = SimpleNamespace(native=True, talker=lambda: talker)
    monkeypatch.setattr(
        client.app.state.providers, "client", lambda provider, model=None, tries=False: native
    )
    with client.app.state.session_factory() as session:
        copilot = Provider(
            name="Copilot",
            kind="copilot_cli",
            mode="native",
            for_agents=True,
            default_model="quick",
            models=[{"name": "quick", "tier": "fast", "agents": True}],
        )
        project = Project(name="p", root_path=str(project_dir))
        session.add_all([copilot, project])
        session.flush()
        chat = Conversation(project_id=project.id, permission_mode="full_auto")
        session.add(chat)
        session.commit()
        ids = copilot.id, chat.id
    shown = {
        "provider_id": ids[0],
        "provider_name": "Copilot",
        "model_id": "quick",
        "cli": True,
    }
    said = client.get("/api/judge").json()
    assert (said["now"], said["choices"]) == (shown, [{**shown, "tier": "fast"}]), said
    chosen = {"provider_id": ids[0], "model_id": "quick"}
    assert client.put("/api/judge", json=chosen, headers=OWN).json()["now"] == shown
    with client.app.state.session_factory() as session:
        lead, chat = find_role(session, LEAD), session.get_one(Conversation, ids[1])
        for at in (None, chat):  # (Settings', and a Full auto turn's)
            would = would_run(session, lead, at)
            found = judge_pick(session, would, client.app.state.providers, (ids[0], "quick"))
            assert found and (found[0].provider_id, found[1]) == (ids[0], "quick"), at


@pytest.mark.no_po
@pytest.mark.judge
@pytest.mark.parametrize("cli", [False, True])
def test_full_auto_s_judge_waits_longer_for_a_cli(judging, wait_run, project_dir, monkeypatch, cli):
    seen, timeout = [], asyncio.timeout

    def spy(seconds):
        seen.append(seconds)
        return timeout(seconds)

    on = TiersMixin._on

    def as_cli(self, session, ctx, entry, model):
        asking, mode = on(self, session, ctx, entry, model)
        return asking, ("native" if cli and entry.name == "Fast" else mode)

    monkeypatch.setattr(TiersMixin, "_on", as_cli)
    monkeypatch.setattr(asyncio, "timeout", spy)
    client, *_ = judging([cmd("python gen.py"), text("left it")], [RISKY], [])
    _, cid, run_id = begin(client, project_dir, "tidy up")
    refused_one(client, cid, run_id, wait_run)
    assert (risk_judge.CLI_SECONDS if cli else risk_judge.API_SECONDS) in seen
