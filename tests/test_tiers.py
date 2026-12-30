"""Slice 28a's edges: what the acceptance set (tests/test_tier_scenarios.py) leaves open."""

import pytest
from sqlalchemy import select

from app.db.models import Agent, Conversation, OwnRequest, Provider, Role
from app.teams.roles import seed_builtin_roles
from tests.test_chat_flow import text
from tests.test_spawn import begin, call, role_id, step
from tests.test_team import results, team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import ORIGIN, WHY, role_tier, spawn, tiered


def table(client, cid=None):
    return {
        row["role"]: row
        for row in client.get(
            "/api/roles/models", params={"conversation_id": cid} if cid else None
        ).json()
    }


# --- a tier on a model ----------------------------------------------------------------------


def test_agents_read_a_models_tier_beside_it_and_a_model_without_one_reads_as_before():
    from app.teams.team import describe, guide

    listed = describe(
        guide(
            [
                Provider(
                    id="fast",
                    name="Fast",
                    kind="openai_compat",
                    for_agents=True,
                    default_model="quick",
                    models=[
                        {"name": "quick", "tier": "fast"},
                        {"name": "plain", "note": None},
                        {"name": "deep", "note": "slow", "tier": "balanced"},
                    ],
                )
            ]
        )
    )
    assert 'Models: "quick" (fast tier), "plain", "deep" (balanced tier; "slow").' in listed


def test_a_models_tier_stays_when_something_else_of_its_provider_is_saved(team):  # noqa: F811
    client, _default, _fast = team([text("x")])
    _local, fast = tiered(team, client)
    kept = client.patch(f"/api/providers/{fast}", json={"note": "Another note."}).json()
    assert kept["models"] == [
        {
            "name": "quick",
            "note": None,
            "tier": "fast",
            "agents": True,
            "enabled": None,
            "off_why": None,
            "inputs": None,
            "context": None,
            "routing": None,
        },
        {
            "name": "deep",
            "note": "slow",  # (its own, which the request did not speak of)
            "tier": "balanced",
            "agents": True,
            "enabled": None,
            "off_why": None,
            "inputs": None,
            "context": None,
            "routing": None,
        },
    ]
    # and a list sent without one takes it away again
    cleared = client.patch(f"/api/providers/{fast}", json={"models": [{"name": "quick"}]}).json()
    assert cleared["models"] == [
        {
            "name": "quick",
            "note": None,
            "tier": None,
            "agents": True,
            "enabled": None,
            "off_why": None,
            "inputs": None,
            "context": None,
            "routing": None,
        }
    ]


# --- a role's tier --------------------------------------------------------------------------


def test_the_table_says_when_a_roles_tier_has_no_model_and_what_decided_then(team):  # noqa: F811
    client, _default, _fast = team([text("x")])
    client.headers["Origin"] = ORIGIN  # no model has a tier here
    role_tier(client, "Reviewer", "strongest")
    row = table(client)["Reviewer"]
    assert (row["provider_name"], row["source"], row["tier"]) == ("Local", "default", "strongest")
    assert table(client)["Tester"]["tier"] == "balanced"  # its own, since slice 43


def test_a_tier_is_looked_for_only_among_what_may_be_picked_for_the_role(team):  # noqa: F811
    client, _default, _fast = team([text("x")])
    local, _fast_id = tiered(team, client)
    role_tier(client, "Reviewer", "balanced")
    assert table(client)["Reviewer"]["source"] == "tier"
    assert (
        client.patch(
            f"/api/roles/{role_id(client, 'Reviewer')}", json={"pick_from": [local["id"]]}
        ).status_code
        == 200
    )
    row = table(client)["Reviewer"]  # Fast, which has the balanced one, is out
    assert (row["provider_name"], row["source"]) == ("Local", "default")


def test_a_lead_with_a_tier_runs_on_it_as_the_table_says(team, wait_run, project_dir):  # noqa: F811
    client, default, fast = team([], [text("the lead answers")])
    tiered(team, client)
    role_tier(client, "Lead", "balanced")
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    lead = snap["agents"][0]
    assert (lead["provider_name"], lead["chosen"], lead["chosen_why"]) == ("Fast", False, None)
    assert ("Fast", "deep") in team.asked and default.calls == []
    row = table(client, cid)["Lead"]
    assert (row["provider_name"], row["model_id"], row["source"]) == ("Fast", "deep", "tier")


def test_resetting_a_built_in_role_gives_it_the_tier_it_came_with(team):  # noqa: F811
    # (81b: it came with none - the Lead picks, fast to strongest - and its own kind of work.)
    client, _default, _fast = team([text("x")])
    client.headers["Origin"] = ORIGIN
    for name, kind in (("Tester", "check"), ("Coder", "build"), ("Lead", "plan")):
        assert (
            client.patch(
                f"/api/roles/{role_id(client, name)}",
                json={
                    # (a kind is a category's key since 63b: one the role does not come with)
                    "tier": "fast",
                    "tier_min": "balanced",
                    "kind": "write",
                },
            ).status_code
            == 200
        )
        reset = client.post(f"/api/roles/{role_id(client, name)}/reset").json()
        assert (reset["tier"], reset["tier_min"], reset["tier_max"], reset["kind"]) == (
            None,
            None,
            None,
            kind,
        ), name


@pytest.mark.usefixtures("kept_roles")
def test_a_role_of_the_users_own_keeps_a_built_in_one_of_its_name_from_being_added(team):  # noqa: F811
    client, _default, _fast = team([text("x")])
    with client.app.state.session_factory() as session:
        built_in = session.scalar(select(Role).where(Role.name == "Debugger"))
        session.delete(built_in)
        session.add(Role(name="debugger", description="mine", instructions="", tools=["search"]))
        session.commit()
        seed_builtin_roles(session)  # as at the next start
        named = session.scalars(select(Role).where(Role.name.ilike("debugger"))).all()
    assert [(role.name, role.builtin, role.tier) for role in named] == [("debugger", False, None)]


# --- how hard the job is --------------------------------------------------------------------


def test_a_tier_is_one_of_three(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team([step(spawn("Coder", "impossible", WHY)), text("done")])
    tiered(team, client)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = results(snap)
    assert status == "failed" and len(snap["agents"]) == 1
    assert "tier is one of: fast, balanced, strongest" in said


FAST = "Tier strongest is not allowed for the Coder role: the role's own was looked for."


@pytest.mark.parametrize(
    ("rule", "named", "ran", "said"),
    [
        # (seen live: an Orchestrator gave both, was refused, and tried again in the user's sight)
        (
            {},
            {"provider": "Fast", "model": "quick", "tier": "strongest"},
            "quick",
            "The model you named was taken, not tier strongest.",
        ),
        (
            {},
            {"provider": "Fast", "tier": "balanced"},
            "deep",
            "Fast's balanced model was taken: deep.",
        ),
        (
            {},
            {"provider": "Fast", "tier": "strongest"},
            "quick",
            "Fast has no strongest model: the tier was left aside.",
        ),
        ({}, {"model": "deep"}, "deep", "deep was taken from Fast."),
        (
            {},
            {"model": "deep", "tier": "fast"},
            "deep",
            "deep was taken from Fast, not tier fast.",
        ),
        # The user's rule for the role holds: its tier within the provider named...
        (
            {"tier": "fast"},
            {"provider": "Fast", "tier": "strongest"},
            "quick",
            f"{FAST}\n\nFast's fast model was taken: quick.",
        ),
        # ...and a role with a model of its own takes the one named instead, as with no tier.
        (
            {"provider_id": "Local", "model_id": "big-model"},
            {"provider": "Fast", "tier": "balanced"},
            "deep",
            "Fast's balanced model was taken: deep.",
        ),
    ],
)
def test_a_tier_beside_a_provider_or_a_model_is_no_refusal_the_more_exact_word_holds(
    team,  # noqa: F811
    wait_run,
    project_dir,
    rule,
    named,
    ran,
    said,
):
    asked = {"role": "Coder", "task": "t", "why": WHY, **named}
    client, _default, _fast = team(
        [step(call("spawn_agent", asked, "b")), text("done")], [text("ok")]
    )
    local, _fast_id = tiered(team, client)
    if rule:
        rule = {key: local["id"] if value == "Local" else value for key, value in rule.items()}
        changed = client.patch(f"/api/roles/{role_id(client, 'Coder')}", json=rule)
        assert changed.status_code == 200, changed.text
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    ((status, told),) = results(snap)
    assert status == "succeeded" and f"\n\n{said}" in told, told
    assert snap["agents"][1]["provider_name"] == "Fast"
    assert ("Fast", ran) in team.asked


def test_a_model_named_alone_that_nobody_lists_is_refused_with_those_there_are(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    asked = {"role": "Coder", "task": "t", "model": "gpt-9", "why": WHY}
    client, _default, _fast = team([step(call("spawn_agent", asked, "b")), text("done")])
    tiered(team, client)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = results(snap)
    assert status == "failed" and len(snap["agents"]) == 1
    assert "there is no model named gpt-9 to choose. You can choose:" in said and '"deep"' in said


def test_a_role_with_its_own_model_is_given_no_tier(team, wait_run, project_dir):  # noqa: F811
    client, default, fast = team([step(spawn("Coder", "strongest", WHY)), text("done")])
    _local, fast_id = tiered(team, client)
    assert (
        client.patch(
            f"/api/roles/{role_id(client, 'Coder')}",
            json={"provider_id": fast_id, "model_id": "deep"},
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = results(snap)
    assert status == "failed" and "own model" in said and len(snap["agents"]) == 1


def test_a_tier_the_role_may_not_have_is_said_before_why_is_asked_for(team, wait_run, project_dir):  # noqa: F811
    # B-91: "give why with tier", then with a why "runs on its own model: leave tier out" -
    # two rounds where one says it.
    client, default, fast = team([step(spawn("Coder", "strongest")), text("done")])
    _local, fast_id = tiered(team, client)
    assert (
        client.patch(
            f"/api/roles/{role_id(client, 'Coder')}",
            json={"provider_id": fast_id, "model_id": "deep"},
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    ((status, said),) = results(wait_run(client, cid, run_id))
    assert status == "failed" and "own model" in said and "give why" not in said


def test_a_tier_within_the_rule_is_not_asked_about(team, wait_run, project_dir):  # noqa: F811
    # The range is the user's leave: a tier in it is the Lead's to give, and not a pick of a
    # model the user is asked about (one named by provider still is).
    client, default, fast = team(
        [step(spawn("Coder", "balanced", WHY)), text("done")], [text("ok")]
    )
    tiered(team, client)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    coder = snap["agents"][1]
    assert (coder["status"], coder["tier"], coder["chosen"], coder["chosen_why"]) == (
        "completed",
        "balanced",
        False,
        WHY,
    )
    assert ("Fast", "deep") in team.asked


def test_a_tier_given_without_why_opens_the_agent_and_its_row_shows_the_model_alone(
    team, wait_run, project_dir
):  # noqa: F811
    # Seen live: "error: give why with tier: ..." cost the model a round trip for a line of record.
    client, default, fast = team([step(spawn("Coder", "balanced")), text("done")], [text("ok")])
    tiered(team, client)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    coder = snap["agents"][1]
    assert (coder["status"], coder["tier"], coder["chosen_why"]) == (
        "completed",
        "balanced",
        None,
    ), [one["result"] for one in snap["tool_calls"]]


def test_an_opener_is_told_when_the_tier_it_gave_changed_nothing(team, wait_run, project_dir):  # noqa: F811
    client, default, fast = team([step(spawn("Coder", "fast", WHY)), text("done")], [text("ok")])
    local, _fast_id = tiered(team, client)
    # the fast model is Fast's, which may not be picked for a Coder: it runs where it would
    assert (
        client.patch(
            f"/api/roles/{role_id(client, 'Coder')}", json={"pick_from": [local["id"]]}
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = results(snap)
    assert status == "succeeded" and said.endswith(
        "\n\ntier fast changed nothing: no model of that tier may be picked for this role now, "
        "so it ran where it would without one."
    )
    # (Local lists big-model alone, no Default: the first allowed for agents is taken, `for_agent`
    # - its row is of the strongest tier; before the list for agents held, no model at all.)
    coder = snap["agents"][1]
    assert (coder["provider_name"], coder["tier"]) == ("Local", "strongest")
    assert "The first model allowed for agents on Local: no model is named" in (
        coder["chosen_why"] or ""
    ), coder


# --- a tier that cannot be had where the agent would really run decides nothing ---------------


def strongest_on_codex(team, client):  # noqa: F811
    """The only strongest model there is is native Codex's: a CLI at work with its own
    tools, which does not ask before it writes or runs."""
    client.headers["Origin"] = ORIGIN
    assert (
        client.patch(
            f"/api/providers/{team.providers['Codex']['id']}",
            json={"models": [{"name": "max", "tier": "strongest"}]},
        ).status_code
        == 200
    )


def test_a_tier_lands_on_codex_for_a_coder_the_opener_leaves_no_commands(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    # Before B-301 the tier passed Codex over (a Coder without run_command could not look at
    # files there); now Codex is started read-only for it and reads with KOLONİ's tools.
    client, default, fast = team([step(spawn("Coder")), text("the coder looked"), text("done")])
    real_codex(team.stubs["Codex"])
    strongest_on_codex(team, client)
    role_tier(client, "Coder", "strongest")
    # a Lead that may run no command leaves none to whom it opens
    lead = next(role for role in client.get("/api/roles").json() if role["name"] == "Lead")
    assert (
        client.patch(
            f"/api/roles/{lead['id']}",
            json={"tools": [tool for tool in lead["tools"] if tool != "run_command"]},
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    coder = snap["agents"][1]
    assert (coder["provider_name"], coder["chosen"]) == ("Codex", False)
    assert table(client, cid)["Coder"]["provider_name"] == "Codex"
    assert team.stubs["Codex"].started == 1


def real_codex(stub):
    """The stand-in as native Codex is: it asks first (89a), looks at files only by running
    commands, and is started read-only for a role short of the write tools, its commands in a
    read-only sandbox (B-301)."""
    stub.asks, stub.looks_by_running, stub.starts_read_only = True, True, True
    stub.read_only_commands = True


def test_a_reviewer_whose_own_model_is_codex_runs_there_read_only(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    # B-301 (live, R93): "The Reviewer role cannot work on Codex: ... write files and run
    # commands". Read-only, it reads with KOLONİ's tools: nothing stands in its way now.
    client, default, fast = team([step(spawn("Reviewer")), text("did it myself")])
    real_codex(team.stubs["Codex"])
    client.headers["Origin"] = ORIGIN
    for role in ("Reviewer", "Coder"):
        assert (
            client.patch(
                f"/api/roles/{role_id(client, role)}",
                json={"provider_id": team.providers["Codex"]["id"]},
            ).status_code
            == 200
        )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    row = table(client, cid)["Reviewer"]
    assert (row["provider_name"], row["source"]) == ("Codex", "role")
    assert (row["cannot_run"], row["cannot_pick"]) == (None, {})
    assert table(client, cid)["Coder"]["cannot_run"] is None  # at Ask too
    # opened, and the CLI is started (the stand-in fails it: it never runs here)
    reviewer = snap["agents"][1]
    assert reviewer["provider_name"] == "Codex" and team.stubs["Codex"].started == 1


# --- one tier up, said to the opener --------------------------------------------------------


def test_what_is_one_tier_up_is_said_from_the_model_the_agent_ran_on(
    team,
    wait_run,  # noqa: F811
    project_dir,
):
    looks = [step(call("list_dir", {}, f"c{n}")) for n in range(2)]
    client, default, fast = team(
        [
            step(spawn("Coder", "balanced", WHY, id="a")),
            step(spawn("Reviewer", id="b")),
            text("the reviewer finished"),
            text("done"),
        ],
        looks,
    )
    tiered(team, client)
    role_tier(client, "Reviewer", "strongest")  # on Local, which answers it
    assert (
        client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"max_tokens": 1}).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (coder, said), (reviewer, heard) = results(wait_run(client, cid, run_id))
    # it ran on the balanced model: the strongest is within its range (81b), and is named
    assert coder == "failed" and said.endswith(
        'One tier up: "Local" · "big-model" (strongest) - name it if you give the job again.'
    )
    # an agent that finished is given no advice
    assert reviewer == "succeeded" and "tier" not in heard


# --- "Orchestrator model: automatic", gone since 0.2.0 -----------------------------------------


def test_a_chat_stored_as_automatic_runs_on_its_own_model_and_asks_nobody_how_hard(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    """A chat row and a lead row of the old shape - `lead_auto` on, `asked_how_hard` and the
    model's guess as the removed question wrote them - load, and the next turn runs where any
    chat's does (its own model; here none picked, so its default) with no request before it."""
    client, default, fast = team([text("first"), text("second")], [text("hard: never asked")])
    tiered(team, client)
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        session.get_one(Conversation, cid).lead_auto = True
        lead = session.scalars(select(Agent).where(Agent.run_id == run_id)).one()
        lead.asked_how_hard = {"provider_name": "Fast", "model_id": "quick"}
        lead.chosen_why = "hard: it needs care"
        session.commit()
    snap = client.get(f"/api/conversations/{cid}").json()
    assert "lead_auto" not in snap["conversation"]
    assert "asked_how_hard" not in snap["agents"][0]
    assert snap["agents"][0]["chosen_why"] == "hard: it needs care"  # (kept as it was said)
    assert "asks_how_hard" not in table(client, cid)["Lead"]
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()
    snap = wait_run(client, cid, again["run"]["id"])
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    assert fast.calls == []  # (nobody asked how hard it is)
    lead = next(a for a in snap["agents"] if a["run_id"] == again["run"]["id"])
    assert (lead["provider_name"], lead["chosen_why"]) == ("Local", None)
    with client.app.state.session_factory() as session:
        assert session.scalars(select(OwnRequest)).all() == []


def test_of_the_real_clis_only_agy_still_has_its_own_tools_when_they_are_to_be_off():
    """What `team.asked_how_hard` (KOLONİ's own small requests) goes by, for the clients as
    they are built (none is started here): agy, however it is set to run, speaks as a CLI that reads where it
    likes; Codex, Claude Code and Copilot speak with none of their own tools."""
    from app.llm.model_agy import AgyClient
    from app.llm.model_native import ClaudeNativeClient, CodexNativeClient, CopilotNativeClient

    for agy in (AgyClient(reads=True), AgyClient(reads=False)):
        assert agy.native and agy.talker().native and agy.talker().reads
    for cli in (CodexNativeClient(), ClaudeNativeClient(), CopilotNativeClient()):
        assert cli.native and not getattr(cli.talker(), "native", False)


def test_a_tier_says_why_each_one_before_its_pick_was_passed_over_in_sentences():
    """B-76: Codex, passed over for a role with no commands, was not said; the Lead's reason
    and the tier's were joined with ".;"."""
    from app.agent import _then
    from app.teams.team import PICK_NEEDS_THE_TOOLS, Entry, Would

    def entry(name):
        return Entry(name, name, "x", "api", None, (("m", None),), None, tiers=(("m", "balanced"),))

    would = Would(
        None,
        None,
        "tier",
        [entry("Local"), entry("Codex"), entry("Claude")],  # type: ignore[arg-type]
        cannot_pick={"Codex": PICK_NEEDS_THE_TOOLS.format(role="Reviewer", provider="Codex")},
        down={"Local": "Local was not answering when last looked at"},
    )
    found, moved = would.pick("balanced")
    assert found is not None and found[0].name == "Claude"
    assert moved == (
        "Codex cannot be chosen for the Reviewer role; Local was not answering when "
        "last looked at: the next balanced model"
    )
    # not on the Lead's own row, where a reason reads as the guess of how hard the message is
    from dataclasses import replace

    assert replace(would, says_blocked=False).pick("balanced")[1] == (
        "Local was not answering when last looked at: the next balanced model"
    )
    assert _then("Check hello.py.", "local was down") == "Check hello.py. Local was down"
    assert _then("", "local was down") == "local was down" and _then("Check it", None) == "Check it"


def test_b193_a_cli_named_no_model_runs_its_lists_balanced_one_not_its_own_default(make_client):
    from app.db.models import Flag
    from app.llm.providers import FRESH, stand_in
    from app.teams.roles import find_role
    from app.teams.team import would_run

    # (live: a new chat on "Default (Claude Code)" ran the Lead on claude-fable-5-1, its dearest)
    listed = [
        {"name": "claude-fable", "tier": "strongest"},
        {"name": "claude-sonnet", "tier": "balanced"},
        {"name": "claude-haiku", "tier": "fast"},
    ]
    client, _model = make_client([])
    with client.app.state.session_factory() as session:
        session.add(Provider(name="Claude Code", kind="claude_cli", position=-1, models=listed))
        session.commit()
        if older := session.get(Flag, FRESH):
            session.delete(older)  # (an install from before: its chats run on what they did)
            session.commit()
        assert would_run(session, find_role(session, "Lead"), None).model_id == "claude-sonnet"
    cli = {"name": "C", "kind": "codex_cli"}
    assert stand_in(Provider(**cli, models=[listed[0], listed[2]])) == "claude-haiku"  # the cheaper
    assert stand_in(Provider(**cli, models=[{"name": "a"}, {"name": "b"}])) == "a"
    assert stand_in(Provider(**cli, models=None)) is None  # its own default runs: said so
    assert stand_in(Provider(name="L", kind="openai_compat", models=listed)) is None


def test_on_a_new_install_the_chats_own_model_is_the_strongest_and_its_agents_as_ever(make_client):
    """The owner, 29 Dec 2026: a strong model as the Orchestrator, cheaper ones for what it opens."""
    from app.db.models import Flag, ProjectKnowledge, new_chat
    from app.llm.providers import FRESH
    from app.memory.learning import learner
    from app.teams.roles import find_role
    from app.teams.team import would_run

    # (the fixture of models.test.tsx's `runsOn` test: the same rule on both sides)
    listed = [
        {"name": "claude-sonnet", "tier": "balanced"},
        {"name": "claude-old", "tier": "strongest", "enabled": False},
        {"name": "claude-fable", "tier": "strongest", "agents": False},
    ]
    client, _model = make_client([])

    def models(**change):
        """What the Lead and an agent on the chat's model run on, no model named."""
        with client.app.state.session_factory() as session:
            cli = session.scalar(select(Provider).where(Provider.name == "Claude Code"))
            for name, value in change.items():
                setattr(cli, name, value)
            coder = find_role(session, "Coder")
            coder.tier = "conversation"
            chat = new_chat(session, None)
            session.flush()
            return tuple(
                would_run(session, one, chat).model_id
                for one in (find_role(session, "Lead"), coder)
            )

    with client.app.state.session_factory() as session:
        session.merge(Flag(name=FRESH, value=""))
        session.add(Provider(name="Claude Code", kind="claude_cli", position=-1, models=listed))
        session.commit()
    assert models() == ("claude-fable", "claude-sonnet")
    (cli,) = [p for p in client.get("/api/providers").json() if p["name"] == "Claude Code"]
    assert cli["strong_lead"] is True
    assert models(default_model="mine") == ("mine", "mine")
    assert models(models=listed[:2]) == ("claude-sonnet", "claude-sonnet")
    assert models(models=[]) == (None, None)  # (the CLI's own default, as it marks it)
    assert models(models=listed) == ("claude-fable", "claude-sonnet")
    with client.app.state.session_factory() as session:
        # A source with no "Learn with" is read as an agent reads: up to hundreds of pages.
        assert learner(session, ProjectKnowledge())[1] == "claude-sonnet"


def test_only_the_leads_own_pick_leaves_out_who_its_tier_passed_over(make_client):
    from app.teams.roles import find_role
    from app.teams.team import would_run

    client, _model = make_client([])
    with client.app.state.session_factory() as session:
        said = {
            name: would_run(session, find_role(session, name), None).says_blocked
            for name in ("Lead", "Reviewer")
        }
    assert said == {"Lead": False, "Reviewer": True}


def test_the_table_says_where_a_roles_agents_could_run_instead_and_with_what_model(
    team,  # noqa: F811
):
    """Each provider a role's agents could run on instead, with a model it may run (batch-18
    review; 0.2.1: no recipe step to be)."""
    client, default, fast = team([text("done")])
    client.headers["Origin"] = ORIGIN
    ids = {name: provider["id"] for name, provider in team.providers.items()}
    # Paid Api runs only its listed models now, and its default is not one of them
    assert (
        client.patch(
            f"/api/providers/{ids['Paid Api']}",
            json={"only_listed": True, "models": [{"name": "silver"}]},
        ).status_code
        == 200
    )
    on = {one["provider_id"]: one for one in table(client)["Coder"]["run_on"]}
    assert (on[ids["Paid Api"]]["model_id"], on[ids["Fast"]]["model_id"]) == ("silver", "quick")
    assert all("step" not in one for one in on.values())


def test_past_its_plan_share_a_cli_steps_down_on_its_own_plan_or_another_kind_never_another_account():
    # K-claude-hesap (security review): the step-down did not ask whose plan the lower model was on.
    from app.teams.team import KIND_NAMES, Entry, Would

    def entry(name, kind, tiers):
        kind = KIND_NAMES[kind]  # (as `guide` makes one)
        return Entry(
            name, name, kind, "cli", None, tuple((m, None) for m, _ in tiers), None, tiers=tiers
        )

    work = entry("Work", "claude_cli", (("opus", "strongest"),))
    home = entry("Home", "claude_cli", (("sonnet", "balanced"),))
    codex = entry("Cx", "codex_cli", (("gpt", "balanced"),))
    would = Would(
        None,
        None,
        "tier",
        [work, home, codex],  # type: ignore[arg-type]
        plan_used={"Work": "Work's weekly plan 90% used"},
        steps=("balanced", "strongest"),
    )
    found, moved = would.pick("strongest")
    assert found is not None and found[0].name == "Cx" and "balanced instead of strongest" in moved
    # With only the other account below, it stays where it was.
    assert (
        Would(
            None,
            None,
            "tier",
            [work, home],  # type: ignore[arg-type]
            plan_used=would.plan_used,
            steps=would.steps,
        )
        .pick("strongest")[0][0]
        .name
        == "Work"
    )
