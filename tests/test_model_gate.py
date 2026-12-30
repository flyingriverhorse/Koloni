"""The user's list of models for agents holds for every agent KOLONİ starts (`app.agent.model_gate`).

Seen live (0.1.12): the list for agents of a CLI held one model. An agent opened on it with a tier
ran on that model; the next turn went on with it (`message_agent`) and KOLONİ started the CLI with
no model at all, so it ran on the CLI's own default - a model off the list, picked by nobody."""

import pytest

from app.agent.model_gate import for_agent, listed_as, on_list, reported_off
from app.config import load_settings
from app.db.models import Agent, Flag, Provider, Role
from app.llm.model_client import ModelUnavailable, StepResult
from app.llm.providers import FRESH
from app.main import create_app
from app.teams.team import Entry, Would, guide
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_spawn import call, step
from tests.test_topic_scenarios import (
    FIRST,
    MORE,
    OLD_TASK,
    OLD_WORDS,
    ORIGIN,
    SECOND,
    agents_of,
    calls_of,
    turn,
)

# A CLI whose list lets agents use one model; its other model is closed to them. The CLI reports
# the model it ran on in a longer form than the listed name, as Claude Code does.
LISTED = [
    {"name": "tiny", "tier": "fast"},
    {"name": "huge", "tier": "strongest", "agents": False},
]
REPORTED = "brook-tiny-5-5"
# ...and one with a model of the balanced tier, the one a Coder runs at given no tier.
WITH_BALANCED = [*LISTED, {"name": "mid", "tier": "balanced"}]
GO_ON = step(call("message_agent", {"to": "Coder", "message": MORE}, "m1"))


def spawn_with(args, id="s1"):
    return step(call("spawn_agent", {"role": "Coder", "task": OLD_TASK, **args}, id))


TIERED = spawn_with({"tier": "fast", "why": "A small change."})


@pytest.fixture
def brook(settings_env, project_dir, monkeypatch):
    """An app whose conversation runs on Local (the stand-in default) with a CLI, Brook, open to
    agents with `LISTED`. Returns make(lead steps, Brook's steps, **Brook's settings) ->
    (client, cid, started): `started` holds (provider, model) of every client made - KOLONİ's own
    requests' too; `make.opened`, what each agent was opened on (handed with its client);
    `make.cli`, Brook's stand-in, whose `calls_of` are the steps that ran on it."""
    opened = []

    def make(lead, on_brook, models=LISTED, kind="claude_cli", **more):
        default = ScriptedModel({"Lead": lead, "Coder": [text("ON-LOCAL")] * 3})
        cli = ScriptedModel({"Coder": on_brook}, model_id=REPORTED)
        app = create_app(load_settings(settings_env), model=default, clients={"Brook": cli})
        client = TestClient(app, base_url=ORIGIN)
        client.__enter__()
        opened.append(client)
        client.headers["Origin"] = ORIGIN
        body = {"name": "Brook", "kind": kind, "for_agents": True, "models": models, **more}
        made = client.post("/api/providers", json=body)
        assert made.status_code == 201, made.text
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        settings = {"permission_mode": "full_auto"}
        assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
        providers, started = app.state.providers, []
        real = providers.client

        def spy(provider, model_id, tries=False):
            started.append((provider.name, model_id))
            return real(provider, model_id, tries)

        monkeypatch.setattr(providers, "client", spy)
        runner, propose = app.state.runner, app.state.runner._propose

        def proposed(ctx, call_id, role, task, provider, model_name, *rest, **more):
            make.opened.append((provider.name, model_name))
            return propose(ctx, call_id, role, task, provider, model_name, *rest, **more)

        monkeypatch.setattr(runner, "_propose", proposed)
        make.cli, make.opened = cli, []
        return client, cid, started

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def on_brook(started):
    """The models any client of Brook was made for."""
    return {model for name, model in started if name == "Brook"}


def test_going_on_with_an_agent_opened_on_a_tier_runs_it_on_that_tiers_listed_model(
    brook, wait_run
):
    """The finding: turn 1 opens the Coder on the fast tier (Brook's "tiny"); turn 2 goes on with
    it. It must be started on "tiny" again - never with no model (the CLI's own default)."""
    client, cid, started = brook(
        [TIERED, text("made"), GO_ON, text("done")], [text(OLD_WORDS), text("ON-BROOK went on")]
    )
    snap, first = turn(client, wait_run, cid, FIRST)
    (old,) = [a for a in agents_of(snap, first["id"]) if a["name"] == "Coder"]
    # what ran is on record as the CLI reported it, not as listed
    assert (old["provider_name"], old["model_id"], old["tier"]) == ("Brook", REPORTED, "fast")
    assert on_brook(started) == {"tiny"}
    started.clear()
    snap, second = turn(client, wait_run, cid, SECOND)
    (coder,) = [a for a in agents_of(snap, second["id"]) if a["name"] == "Coder"]
    assert (coder["continues_id"], coder["provider_name"]) == (old["id"], "Brook")
    assert on_brook(started) == {"tiny"}, started  # no client of it for anything else either
    ((status, said),) = calls_of(snap, second["id"], "message_agent")
    assert status == "succeeded" and "ON-BROOK went on" in said


def test_going_on_with_an_agent_whose_model_was_picked_asks_for_the_listed_name_again(
    brook, wait_run
):
    """A pick, gone on with from a turn whose agent would run elsewhere today: the row holds the
    name the CLI reported ("brook-tiny-5-5"); the listed name it stands for ("tiny") is asked for
    again (`listed_as`) - before, no name of the list was found and the CLI got none."""
    picked = spawn_with({"provider": "Brook", "model": "tiny", "why": "It is the quick one."})
    client, cid, started = brook(
        [picked, text("made"), GO_ON, text("done")], [text(OLD_WORDS), text("ON-BROOK went on")]
    )
    snap, first = turn(client, wait_run, cid, FIRST)
    (old,) = [a for a in agents_of(snap, first["id"]) if a["name"] == "Coder"]
    assert (old["chosen"], old["model_id"]) == (True, REPORTED)
    started.clear()
    snap, second = turn(client, wait_run, cid, SECOND)
    (coder,) = [a for a in agents_of(snap, second["id"]) if a["name"] == "Coder"]
    assert (coder["provider_name"], coder["chosen"]) == ("Brook", True)
    assert on_brook(started) == {"tiny"}, started


@pytest.mark.parametrize("gone", [False, True])
def test_a_renamed_provider_is_found_by_its_record_and_one_gone_is_not(brook, wait_run, gone):
    """`_ran_on_before`'s known limit, pinned: the earlier agent is known by its provider's name.
    A rename on the Models page takes the record along, so the pick goes on there; a record that
    names no provider now is not found - the agent goes on as its role runs today (here Local, the
    conversation's), never on a CLI with no model."""
    picked = spawn_with({"provider": "Brook", "model": "tiny", "why": "It is the quick one."})
    client, cid, started = brook(
        [picked, text("made"), GO_ON, text("done")], [text(OLD_WORDS), text("ON-BROOK went on")]
    )
    snap, first = turn(client, wait_run, cid, FIRST)
    brook_id = next(p["id"] for p in client.get("/api/providers").json() if p["name"] == "Brook")
    assert client.patch(f"/api/providers/{brook_id}", json={"name": "Creek"}).status_code == 200
    if gone:  # (a record from before records followed a rename)
        (old,) = [a for a in agents_of(snap, first["id"]) if a["name"] == "Coder"]
        with client.app.state.session_factory() as session:
            session.get_one(Agent, old["id"]).provider_name = "Brook"
            session.commit()
    brook.opened.clear()
    snap, second = turn(client, wait_run, cid, SECOND)
    (coder,) = [a for a in agents_of(snap, second["id"]) if a["name"] == "Coder"]
    expected = ("Local", None) if gone else ("Creek", "tiny")
    assert brook.opened == [expected] and coder["provider_name"] == expected[0], brook.opened


# --- one gate for every agent started --------------------------------------------------------


def opened(snap, run):
    """The Coder of a turn, and what the Lead's spawn_agent call came back with."""
    coders = [a for a in agents_of(snap, run["id"]) if a["name"] == "Coder"]
    ((status, said),) = calls_of(snap, run["id"], "spawn_agent")
    return coders, status, said


@pytest.mark.parametrize(
    "args,models,expected",
    [
        # a tier: the list's model of that tier
        ({"tier": "fast", "why": "A small change."}, LISTED, "tiny"),
        # the provider named, no model: the list's model of the role's tier (as before this
        # gate: the Coder's tier gives Brook's "mid" anyway, so naming Brook is no choice) ...
        ({"provider": "Brook", "why": "The quick one."}, WITH_BALANCED, "mid"),
        # ... and where the list has none of that tier (nor a Default), its first allowed one
        ({"provider": "Brook", "why": "The quick one."}, LISTED, "tiny"),
        # a model of the list closed to agents, and one the list does not hold: refused
        ({"provider": "Brook", "model": "huge", "why": "The big one."}, LISTED, None),
        ({"provider": "Brook", "model": "vast", "why": "The big one."}, LISTED, None),
        # no list at all: as before - the CLI's own default
        ({"provider": "Brook", "why": "The quick one."}, [], "default"),
    ],
)
def test_a_spawned_agent_starts_only_on_a_listed_model(brook, wait_run, args, models, expected):
    client, cid, started = brook([spawn_with(args), text("done")], [text("ON-BROOK")], models)
    snap, run = turn(client, wait_run, cid, FIRST)
    coders, status, said = opened(snap, run)
    if expected is None:
        assert not coders and status == "failed" and "Brook" in said, said
        assert not brook.cli.calls_of.get("Coder")  # nothing ran on it
        return
    assert status == "succeeded" and coders[0]["provider_name"] == "Brook", said
    assert brook.opened == [("Brook", None if expected == "default" else expected)]


def test_where_the_list_has_no_model_of_the_tier_its_first_allowed_one_is_taken(brook, wait_run):
    """No model named, none of the role's tier on the list and no Default: KOLONİ does not fall
    back on the CLI's own default - it takes the list's first model agents may use, and the
    agent's record says so."""
    untiered = [{"name": "tiny"}]  # on the list, given no tier
    client, cid, started = brook(
        [spawn_with({"provider": "Brook", "why": "The quick one."}), text("done")],
        [text("ON-BROOK")],
        untiered,
    )
    snap, run = turn(client, wait_run, cid, FIRST)
    coders, status, said = opened(snap, run)
    assert status == "succeeded" and brook.opened == [("Brook", "tiny")], said
    took = (
        "The first model allowed for agents on Brook: no model is named for it, and none of"
        " Brook's models for agents has the balanced tier"
    )
    assert took in (coders[0]["chosen_why"] or ""), coders[0]


@pytest.mark.parametrize(
    "tier,default,why",
    [
        ("strongest", None, "first model allowed for agents on Brook"),
        ("balanced", "tiny", "no balanced model to pick: tiny, open to agents"),
    ],
)
def test_an_agent_with_no_model_named_leaves_the_chats_closed_one_for_an_open_one(
    brook, wait_run, tier, default, why
):
    """Seen live: the chat ran on a model closed to agents, the user opened another of the same
    provider in the middle of the answer, and the Orchestrator, whose tool had no field to pick it
    with, was refused every agent until a new chat."""
    huge = {**LISTED[1], "tier": tier}
    closed = [{**LISTED[0], "agents": False}, huge]
    client, cid, _started = brook([text("ok")], [text("ON-BROOK")], closed, default_model=default)
    pid = next(p["id"] for p in client.get("/api/providers").json() if p["name"] == "Brook")
    chat = {"provider_id": pid, "model_id": "huge"}
    assert client.patch(f"/api/conversations/{cid}", json=chat).status_code == 200
    brook.cli.by_agent["Lead"] = [spawn_with({}), text("none opens"), spawn_with({}), text("done")]
    snap, run = turn(client, wait_run, cid, FIRST)
    coders, status, said = opened(snap, run)
    assert not coders and status == "failed" and 'Tick "Agents may use"' in said, said
    ticked = [{**LISTED[0], "agents": True}, huge]
    assert client.patch(f"/api/providers/{pid}", json={"models": ticked}).status_code == 200
    snap, run = turn(client, wait_run, cid, SECOND)
    coders, status, said = opened(snap, run)
    assert status == "succeeded" and brook.opened[-1] == ("Brook", "tiny"), (brook.opened, said)
    assert why in (coders[0]["chosen_why"] or ""), coders[0]
    assert "chat's model" not in said and "chat's model" not in coders[0]["chosen_why"], said


@pytest.mark.parametrize(
    "kind,more",
    [
        ("claude_cli", {}),
        ("openai_compat", {"base_url": "http://127.0.0.1:9/v1", "default_model": "tiny"}),
    ],
)
@pytest.mark.parametrize("own,expected", [("huge", None), ("vast", None), ("tiny", "tiny")])
def test_a_roles_own_model_starts_only_where_the_list_holds_it(
    brook, wait_run, kind, more, own, expected
):
    """The role's own model (Agents page) is held to the list too, on a CLI and on an API: one
    closed to agents ("huge") or not on it ("vast") is refused, and said, where before it opened."""
    client, cid, started = brook(
        [step(call("spawn_agent", {"role": "Coder", "task": OLD_TASK}, "s1")), text("done")],
        [text("ON-BROOK")],
        kind=kind,
        **more,
    )
    coder = next(r for r in client.get("/api/roles").json() if r["name"] == "Coder")
    brook_id = next(p["id"] for p in client.get("/api/providers").json() if p["name"] == "Brook")
    patched = client.patch(
        f"/api/roles/{coder['id']}", json={"provider_id": brook_id, "model_id": own}
    )
    assert patched.status_code == 200, patched.text
    snap, run = turn(client, wait_run, cid, FIRST)
    coders, status, said = opened(snap, run)
    if expected is None:
        assert not coders and status == "failed" and own in said, said
        assert not brook.cli.calls_of.get("Coder")
    else:
        assert status == "succeeded" and brook.opened == [("Brook", expected)], said


@pytest.mark.parametrize("own,opens", [("huge", False), ("tiny", True)])
def test_a_discussions_new_member_starts_only_on_a_listed_model(brook, wait_run, own, opens):
    """A role named in `discuss` opens a new agent: held to the list as a sub-agent is."""
    talk = step(call("discuss", {"topic": "Is it fine?", "with": ["Coder"], "rounds": 1}, "d1"))
    client, cid, started = brook([talk, text("Fine."), text("done")], [text("Looks fine.")])
    coder = next(r for r in client.get("/api/roles").json() if r["name"] == "Coder")
    brook_id = next(p["id"] for p in client.get("/api/providers").json() if p["name"] == "Brook")
    patched = client.patch(
        f"/api/roles/{coder['id']}", json={"provider_id": brook_id, "model_id": own}
    )
    assert patched.status_code == 200, patched.text
    snap, run = turn(client, wait_run, cid, FIRST)
    ((status, said),) = calls_of(snap, run["id"], "discuss")
    if opens:
        assert status == "succeeded" and brook.cli.calls_of.get("Coder"), said
    else:
        assert status == "failed" and '"huge"' in said, said
        assert not brook.cli.calls_of.get("Coder")


def test_an_agent_in_the_orchestrators_role_runs_as_agents_do(brook, wait_run):
    """On a new install the Orchestrator runs on its provider's strongest model; an agent opened in
    its role does not move there, nor is it refused where that one is closed to agents."""
    client, cid, started = brook([], [], WITH_BALANCED)
    opens = step(call("spawn_agent", {"role": "Lead", "task": OLD_TASK}, "s1"))
    brook.cli.by_agent.update({"Lead": [opens, text("done")], "Lead 2": [text("Fine.")]})
    with client.app.state.session_factory() as session:
        session.merge(Flag(name=FRESH, value=""))
        session.commit()
    brook_id = next(p["id"] for p in client.get("/api/providers").json() if p["name"] == "Brook")
    lead = next(r for r in client.get("/api/roles").json() if r["name"] == "Lead")
    patched = client.patch(f"/api/roles/{lead['id']}", json={"provider_id": brook_id})
    assert patched.status_code == 200, patched.text
    snap, run = turn(client, wait_run, cid, FIRST)
    _coders, status, said = opened(snap, run)
    assert status == "succeeded" and brook.opened == [("Brook", "mid")], (said, brook.opened)
    assert "huge" in on_brook(started)  # (the Orchestrator itself)


def test_a_move_after_a_failure_is_never_onto_a_model_off_the_list(brook, wait_run):
    """The next model after a provider failed before its first word (`_moved_on`): the role's list
    holds Brook's "tiny", its own model is Brook's "vast" - not on the list. "tiny" fails; the
    agent is not moved onto "vast" (before, it was: its own model was the ladder's last step)."""
    client, cid, started = brook(
        [step(call("spawn_agent", {"role": "Coder", "task": OLD_TASK}, "s1")), text("done")],
        [ModelUnavailable("the server is down")],
    )
    coder = next(r for r in client.get("/api/roles").json() if r["name"] == "Coder")
    brook_id = next(p["id"] for p in client.get("/api/providers").json() if p["name"] == "Brook")
    body = {
        "provider_id": brook_id,
        "model_id": "vast",
        "models": [{"provider_id": brook_id, "model_id": "tiny"}],
    }
    assert client.patch(f"/api/roles/{coder['id']}", json=body).status_code == 200
    snap, run = turn(client, wait_run, cid, FIRST)
    assert brook.opened == [("Brook", "tiny")], brook.opened
    assert ("Brook", "vast") not in started, started


@pytest.mark.parametrize(
    "reported,note",
    [
        ("brook-huge-5-5", "Asked for tiny; Brook reported running on brook-huge-5-5."),
        (REPORTED, None),  # a longer form of the listed name: no swap to tell
    ],
)
def test_a_model_the_cli_swapped_to_is_said_on_the_agents_row(brook, wait_run, reported, note):
    """A CLI asked for a listed model that reports running on one its list does not let agents use
    (its own fallback, which no gate sees before the run): the row keeps what ran and says what
    was asked."""
    said = StepResult("ON-BROOK", [], 5, 3, model=reported)
    client, cid, started = brook([TIERED, text("done")], [said])
    snap, run = turn(client, wait_run, cid, FIRST)
    (coder,) = [a for a in agents_of(snap, run["id"]) if a["name"] == "Coder"]
    told = coder["effort_note"] or ""
    assert coder["model_id"] == reported
    assert told.endswith(note) if note else "Asked for" not in told, told


# --- the gate's own rules --------------------------------------------------------------------


def brook_row(models, kind="claude_cli", default_model=None):
    return Provider(
        id="b",
        name="Brook",
        kind=kind,
        base_url="",
        models=models,
        for_agents=True,
        default_model=default_model,
    )


def test_on_list():
    listed = brook_row(LISTED)
    assert on_list(listed, "tiny")
    assert not on_list(listed, "huge")  # closed to agents
    assert not on_list(listed, "vast")  # not on it
    assert not on_list(listed, None)  # the CLI's own default
    assert not on_list(brook_row([{"name": "tiny", "enabled": False}]), "tiny")  # switched off
    assert on_list(brook_row([]), None) and on_list(brook_row(None), "anything")  # no list
    # the provider's Default model: on the list only as a row of it agents may use
    assert not on_list(brook_row(LISTED, default_model="base"), "base")
    assert not on_list(brook_row(LISTED, default_model="huge"), "huge")
    assert on_list(brook_row(LISTED, default_model="tiny"), "tiny")
    assert not on_list(brook_row(LISTED, kind="openai_compat"), None)  # a server's own first


@pytest.mark.parametrize(
    "model,model_from,listed,expected",
    [
        ("tiny", None, ("tiny",), "tiny"),  # as listed
        (REPORTED, None, ("tiny",), "tiny"),  # the CLI's longer form of it
        ("tiny-5-20261001", None, ("tiny-5", "tiny-6"), "tiny-5"),  # a dated form
        ("brook-tiny-huge", None, ("tiny", "huge"), None),  # holds two: not guessed
        ("tinyer-5", None, ("tiny",), None),  # a part, not a whole one
        ("brook-vast-5-5", None, ("tiny",), None),  # none of the list
        ("gpt-6-luna", "auto", ("auto",), "auto"),  # Copilot's auto: auto again
        ("gpt-6-luna", "fusion", ("fusion",), "fusion"),
        ("gpt-6-luna", "auto", ("fusion",), "fusion"),  # auto's row is fusion's since 0215
        ("gpt-6-luna", "auto", ("tiny",), None),
        ("tiny", "settings", ("tiny",), None),  # read from the CLI's settings: none asked
        ("claude default", None, ("tiny",), None),  # the words for its own default
        (None, None, ("tiny",), None),
    ],
)
def test_the_listed_name_an_earlier_agent_asks_for_again(model, model_from, listed, expected):
    entry = Entry("b", "Brook", "Claude Code", "x", None, tuple((n, None) for n in listed), None)
    assert listed_as(entry, model, model_from) == expected


# --- fail closed: no Default, no part match, no carried tier that has nothing -------------------

PLAIN = step(call("spawn_agent", {"role": "Coder", "task": OLD_TASK}, "s1"))
NAMED = spawn_with({"provider": "Brook", "why": "The quick one."})
FULL = [*WITH_BALANCED[:1], WITH_BALANCED[2], {"name": "huge", "tier": "strongest"}]


def ids(client):
    coder = next(r for r in client.get("/api/roles").json() if r["name"] == "Coder")
    pid = next(p["id"] for p in client.get("/api/providers").json() if p["name"] == "Brook")
    return coder, pid


def on_provider(client, **more):
    """The Coder role set to Brook (`more`: its model, its list)."""
    coder, pid = ids(client)
    patched = client.patch(f"/api/roles/{coder['id']}", json={"provider_id": pid, **more})
    assert patched.status_code == 200, patched.text


@pytest.mark.parametrize(
    "how,expected",
    [
        ("named_provider", ("Brook", "mid")),  # the tier's listed model, not the Default
        ("named_default", None),  # "has no model named vast"
        ("role_on_provider", ("Brook", "mid")),  # the tier's listed model, not the Default
    ],
)
def test_a_default_model_with_no_row_is_not_on_the_list(brook, wait_run, how, expected):
    """The provider's Default model "vast" is no row of its list: it is not one for agents (before,
    each of these opened on "vast")."""
    lead = {
        "named_provider": NAMED,
        "named_default": spawn_with({"provider": "Brook", "model": "vast", "why": "x."}),
        "role_on_provider": PLAIN,
    }[how]
    client, cid, started = brook(
        [lead, text("done")], [text("ON-BROOK")], WITH_BALANCED, default_model="vast"
    )
    if how == "role_on_provider":
        on_provider(client)
    snap, run = turn(client, wait_run, cid, FIRST)
    coders, status, said = opened(snap, run)
    if expected is None:
        assert not coders and status == "failed" and "Brook" in said, said
        assert not brook.cli.calls_of.get("Coder")  # nothing ran on it
    else:
        assert brook.opened == [expected], (brook.opened, said)


def test_going_on_with_an_unmatched_reported_name_is_not_the_default(brook, wait_run):
    """Turn 1 picks "tiny"; its CLI reported a name no row holds. Turn 2 goes on where its role
    runs today, the balanced "mid" - not on the Default "vast", which has no row (before: "vast")."""
    said = StepResult(OLD_WORDS, [], 5, 3, model="zzz-9")
    picked = spawn_with({"provider": "Brook", "model": "tiny", "why": "It is the quick one."})
    client, cid, started = brook(
        [picked, text("made"), GO_ON, text("done")],
        [said, text("ON-BROOK went on")],
        WITH_BALANCED,
        default_model="vast",
    )
    snap, first = turn(client, wait_run, cid, FIRST)
    (old,) = [a for a in agents_of(snap, first["id"]) if a["name"] == "Coder"]
    assert "Asked for tiny; Brook reported running on zzz-9." in (old["effort_note"] or "")
    brook.opened.clear()
    turn(client, wait_run, cid, SECOND)
    assert brook.opened == [("Brook", "mid")], brook.opened


API = {"kind": "openai_compat", "base_url": "http://127.0.0.1:9/v1"}


@pytest.mark.parametrize(
    "how,models,expected",
    [
        ("named_provider", LISTED, ("Brook", "tiny")),  # no balanced one: the first allowed
        ("role_on_provider", LISTED, ("Brook", "tiny")),
        ("role_on_provider", WITH_BALANCED, ("Brook", "mid")),
    ],
)
def test_an_api_provider_with_a_list_is_never_started_with_no_model(
    brook, wait_run, how, models, expected
):
    """An API provider with a list and no Default: no model is the server's own first one, which
    is no model of the list (before: opened with none)."""
    lead = NAMED if how == "named_provider" else PLAIN
    client, cid, started = brook([lead, text("done")], [text("ON-BROOK")], models, **API)
    if how == "role_on_provider":
        on_provider(client)
    snap, run = turn(client, wait_run, cid, FIRST)
    coders, status, said = opened(snap, run)
    if expected is None:
        assert not coders and status == "failed" and "Brook" in said, said
        assert not brook.cli.calls_of.get("Coder")  # nothing ran on it
    else:
        assert brook.opened == [expected], (brook.opened, said)


def test_a_carried_tier_with_nothing_listed_is_not_the_conversations_model(brook, wait_run):
    """Turn 1 on the strongest tier ("huge"); the user closes "huge" to agents; turn 2 goes on as
    a fresh agent of its role would: the balanced "mid" - not the conversation's Local (before)."""
    said = StepResult(OLD_WORDS, [], 5, 3, model="huge")
    hard = spawn_with({"tier": "strongest", "why": "A hard one."})
    client, cid, started = brook(
        [hard, text("made"), GO_ON, text("done")], [said, text("ON-BROOK went on")], FULL
    )
    turn(client, wait_run, cid, FIRST)
    assert brook.opened == [("Brook", "huge")]
    _coder, pid = ids(client)
    narrowed = [*FULL[:2], {**FULL[2], "agents": False}]
    assert client.patch(f"/api/providers/{pid}", json={"models": narrowed}).status_code == 200
    brook.opened.clear()
    turn(client, wait_run, cid, SECOND)
    assert brook.opened == [("Brook", "mid")], brook.opened


def test_a_part_match_does_not_go_on_with_a_dearer_model(brook, wait_run):
    """Turn 1 on "gpt-6-mini" (fast), reported dated; the user drops its row. "gpt-6" is in the
    name but is another, dearer model: not gone on with (before: it was)."""
    both = [{"name": "gpt-6", "tier": "strongest"}, {"name": "gpt-6-mini", "tier": "fast"}]
    said = StepResult(OLD_WORDS, [], 5, 3, model="gpt-6-mini-2026-10-01")
    client, cid, started = brook(
        [TIERED, text("made"), GO_ON, text("done")], [said, text("ON-BROOK went on")], both
    )
    turn(client, wait_run, cid, FIRST)
    _coder, pid = ids(client)
    assert client.patch(f"/api/providers/{pid}", json={"models": both[:1]}).status_code == 200
    brook.opened.clear()
    turn(client, wait_run, cid, SECOND)
    assert ("Brook", "gpt-6") not in brook.opened, brook.opened


@pytest.mark.parametrize(
    "model,listed,expected",
    [
        ("gpt-6-mini-2026-10-01", ("gpt-6",), None),  # another model whose name holds it
        ("gpt-6-pro", ("gpt-6",), None),
        ("claude-opus-5-5-fast", ("opus",), None),
        ("claude-haiku-4-5-20251001", ("haiku",), "haiku"),  # a version and a date after it
        ("gpt-6-2026-01-01", ("gpt-6",), "gpt-6"),
    ],
)
def test_a_longer_name_stands_for_a_listed_one_only_with_a_version_after_it(
    model, listed, expected
):
    entry = Entry("b", "Brook", "Claude Code", "x", None, tuple((n, None) for n in listed), None)
    assert listed_as(entry, model, None) == expected


def test_a_reported_model_closed_to_agents_is_said():
    """Asked for "gpt-6", the CLI reported "gpt-6-pro" - a row with agents off: said (before: not,
    "gpt-6" being in its name)."""
    rows = [{"name": "gpt-6"}, {"name": "gpt-6-pro", "agents": False}]
    said = reported_off(brook_row(rows), "gpt-6", "gpt-6-pro")
    assert said == "Asked for gpt-6; Brook reported running on gpt-6-pro."
    assert reported_off(brook_row(rows), "gpt-6", "gpt-6-2026-01-01") is None


def test_a_dated_form_of_another_listed_model_is_said():
    """Asked for "gpt-6-mini", the provider reported "gpt-6-1" - a dated form of ANOTHER listed
    row, "gpt-6": not the model asked for, so said (before: not)."""
    cheap = [{"name": "gpt-6"}, {"name": "gpt-6-mini"}]
    said = reported_off(brook_row(cheap), "gpt-6-mini", "gpt-6-1")
    assert said == "Asked for gpt-6-mini; Brook reported running on gpt-6-1."


def test_the_table_of_who_uses_what_says_what_the_gate_refuses(brook, wait_run):
    """The role's own model "huge" is closed to agents: the table says why it cannot run, as the
    spawn refuses it (before: null there)."""
    client, cid, started = brook([PLAIN, text("done")], [text("ON-BROOK")])
    on_provider(client, model_id="huge")
    table = client.get("/api/roles/models", params={"conversation_id": cid}).json()
    (row,) = [one for one in table if one["role"] == "Coder"]
    assert row["cannot_run"] and '"huge"' in row["cannot_run"], row
    snap, run = turn(client, wait_run, cid, FIRST)
    _coders, status, said = opened(snap, run)
    assert status == "failed" and row["cannot_run"].split(" Tick")[0] in said, (row, said)


def test_the_table_shows_the_first_allowed_model_the_gate_takes(brook, wait_run):
    """The role on Brook, a model server, with no model, no balanced model listed, no Default: the
    table of who uses what shows "tiny" (the gate's first allowed one) and why, as the spawn opens
    it. (A CLI is named one before the gate: `stand_in`.)"""
    client, cid, started = brook([PLAIN, text("done")], [text("ON-BROOK")], **API)
    on_provider(client)
    table = client.get("/api/roles/models", params={"conversation_id": cid}).json()
    (row,) = [one for one in table if one["role"] == "Coder"]
    assert (row["model_id"], row["cannot_run"]) == ("tiny", None), row
    assert (row["moved"] or "").startswith("the first model allowed for agents on Brook: "), row
    turn(client, wait_run, cid, FIRST)
    assert brook.opened == [("Brook", "tiny")], brook.opened


def test_a_roles_list_passes_over_a_model_off_the_list(brook, wait_run):
    """The role's list: "vast" (no row) first, then "tiny": it runs on "tiny" (before: refused
    whole, for "vast")."""
    client, cid, started = brook([PLAIN, text("done")], [text("ON-BROOK")])
    _coder, pid = ids(client)
    on_provider(
        client,
        provider_id=None,
        models=[{"provider_id": pid, "model_id": m} for m in ("vast", "tiny")],
    )
    snap, run = turn(client, wait_run, cid, FIRST)
    assert brook.opened == [("Brook", "tiny")], (brook.opened, opened(snap, run))


@pytest.mark.parametrize(
    "models,lead,own,says,not_says",
    [
        # no row agents may use at all, the role on that provider with no model: the tick
        ([{"name": "tiny", "agents": False}], PLAIN, "", 'Tick "Agents may use"', "tier"),
        # a model with no row: it is not on the list
        (LISTED, PLAIN, "vast", "not on its list", "Tick"),
        # a row with agents off: the tick
        (LISTED, PLAIN, "huge", 'Tick "Agents may use"', "not on its list"),
    ],
)
def test_a_refusal_says_the_true_remedy(brook, wait_run, models, lead, own, says, not_says):
    client, cid, started = brook([lead, text("done")], [text("ON-BROOK")], models)
    if own is not None:
        on_provider(client, **({"model_id": own} if own else {}))
    snap, run = turn(client, wait_run, cid, FIRST)
    coders, status, said = opened(snap, run)
    assert not coders and status == "failed", said
    assert says in said and not_says not in said, said
    assert not brook.cli.calls_of.get("Coder")


@pytest.mark.parametrize(
    "models,default",
    [
        ([], "base"),  # no list
        (LISTED, "tiny"),  # a list, its Default a row agents may use
        (LISTED, "vast"),  # a list, its Default no row
        (LISTED, "huge"),  # a list, its Default a row agents may not use
        (LISTED, None),  # a list, no Default
    ],
)
def test_the_pages_offer_is_the_gate(models, default):
    """What the team guide offers an agent to name (`guide`, `Entry.allows`) is what the gate lets
    start (`on_list`): one rule, two readers."""
    provider = brook_row(models, default_model=default)
    (entry,) = guide([provider])
    names = {row["name"] for row in models} | ({default} if default else set())
    for name in names:
        assert entry.allows(name) == on_list(provider, name), name
    assert (entry.default is not None) == bool(default and on_list(provider, default))
    # no model named: what the gate starts on is one the page offers (or, with no list, none)
    model, off, _took = for_agent(Would(provider, None, "role", [entry]), CODER, provider, None)
    assert off is None and (entry.allows(model) if models else model is None), model


CODER = Role(name="Coder", tools=[])


@pytest.mark.parametrize(
    "models,default,expected,said",
    [
        # 1. the role's tier (balanced) on the list
        (
            [{"name": "tiny", "tier": "fast"}, {"name": "mid", "tier": "balanced"}],
            None,
            "mid",
            None,
        ),
        # 2. else the Default, a row agents may use
        ([{"name": "tiny", "tier": "fast"}, {"name": "base"}], "base", "base", None),
        # 3. else the list's first row agents may use, in the user's order - and said
        (
            [{"name": "huge", "agents": False}, {"name": "tiny"}, {"name": "mid"}],
            None,
            "tiny",
            "the first model allowed for agents on Brook: no model is named for it, and none"
            " of Brook's models for agents has the balanced tier",
        ),
        # 4. no row agents may use at all: refused
        ([{"name": "huge", "agents": False}], None, None, 'Tick "Agents may use"'),
    ],
)
def test_no_model_named_takes_the_tier_then_the_default_then_the_first_allowed(
    models, default, expected, said
):
    provider = brook_row(models, default_model=default)
    would = Would(provider, None, "role", guide([provider]))
    model, off, took = for_agent(would, CODER, provider, None)
    if expected is None:
        assert off is not None and said in str(off) and model is None, off
    else:
        assert (model, off, took) == (expected, None, said)
