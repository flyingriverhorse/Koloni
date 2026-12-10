"""The user's list of models for agents holds for every agent KOLONİ starts (`app.agent.model_gate`).

Seen live (0.1.12): the list for agents of a CLI held one model. An agent opened on it with a tier
ran on that model; the next turn went on with it (`message_agent`) and KOLONİ started the CLI with
no model at all, so it ran on the CLI's own default - a model off the list, picked by nobody."""

import pytest

from app.agent.model_gate import listed_as, on_list
from app.config import load_settings
from app.db.models import Agent, Provider
from app.llm.model_client import ModelUnavailable, StepResult
from app.main import create_app
from app.teams.team import Entry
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
        settings = {"permission_mode": "full_auto", "spawn_approval": "never"}
        assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
        providers, started = app.state.providers, []
        real = providers.client

        def spy(provider, model_id):
            started.append((provider.name, model_id))
            return real(provider, model_id)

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
        # the provider named, no model: the CLI's own default is no model of the list - the
        # list's of the role's tier is taken (before: the CLI was started with none) ...
        ({"provider": "Brook", "why": "The quick one."}, WITH_BALANCED, "mid"),
        # ... and where the list has none of that tier, it is not opened
        ({"provider": "Brook", "why": "The quick one."}, LISTED, None),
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


def test_where_the_list_has_no_model_of_the_tier_the_agent_is_not_started(brook, wait_run):
    """No model named and none of the role's tier on the list: KOLONİ does not fall back on the
    CLI's own default - the opener is told which provider's list has nothing for it."""
    untiered = [{"name": "tiny"}]  # on the list, given no tier
    client, cid, started = brook(
        [spawn_with({"provider": "Brook", "why": "The quick one."}), text("done")],
        [text("ON-BROOK")],
        untiered,
    )
    snap, run = turn(client, wait_run, cid, FIRST)
    coders, status, said = opened(snap, run)
    assert not coders and status == "failed", said
    assert "Brook would run on its own default model" in said and "balanced model" in said, said
    assert not brook.cli.calls_of.get("Coder")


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
    # the provider's Default model the user set: as the team guide offers it, unless a row closes it
    assert on_list(brook_row(LISTED, default_model="base"), "base")
    assert not on_list(brook_row(LISTED, default_model="huge"), "huge")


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
        ("tiny", "settings", ("tiny",), None),  # read from the CLI's settings: none asked
        ("claude default", None, ("tiny",), None),  # the words for its own default
        (None, None, ("tiny",), None),
    ],
)
def test_the_listed_name_an_earlier_agent_asks_for_again(model, model_from, listed, expected):
    entry = Entry("b", "Brook", "Claude Code", "x", None, tuple((n, None) for n in listed), None)
    assert listed_as(entry, model, model_from) == expected
