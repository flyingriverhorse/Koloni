"""Copilot's auto (and fusion): the model it picked, and why, on the agent's record
(`session.auto_mode_resolved`, measured on CLI 1.0.105, 7 Nov 2026; fusion's on 1.0.114, 21 Nov) -
and an agent going on from it asks for the same routing again, with no level."""

import json
from dataclasses import replace

import pytest
from sqlalchemy import select

from app.config import load_settings
from app.db.models import Agent, Provider, Role, Run
from app.llm.model_native import CopilotNativeClient
from app.llm.model_session import CopilotSessionClient, why_picked
from app.llm.providers import Refused
from app.main import create_app
from app.teams.team import Entry
from app.todo import topics
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_agy_agent import read_record
from tests.test_copilot_agent import FAKE, HEADLESS, PAGE, start
from tests.test_spawn import role_id

WHY = "Auto selected GPT-6 Luna since the task has low complexity."
NOTE = f"Copilot's auto picked gpt-6-luna: “{WHY}”"


def ran_on_auto(
    settings_env,
    tmp_path,
    project_dir,
    wait_run,
    native=False,
    script=None,
    status="completed",
    routed="auto",
):
    """One turn of a Lead on Copilot's auto - or its fusion (`routed`) - on a GitHub account,
    which picks gpt-6-luna."""
    record, plan = tmp_path / "record.json", tmp_path / "plan.json"
    plan.write_text(
        json.dumps(
            {
                "record": str(record),
                "script": script or [{"say": "OK"}],
                "picked": "gpt-6-luna",
                "picked_why": WHY,
            }
        ),
        encoding="utf-8",
    )
    kind = CopilotNativeClient if native else CopilotSessionClient
    cli = kind(
        None,
        routed,
        timeout=30,
        launcher=HEADLESS if native else FAKE,
        env={"FAKE_CLI_PLAN": str(plan)},
        options={},
    )
    app = create_app(load_settings(settings_env), model=ScriptedModel([]), clients={"Copilot": cli})
    client = TestClient(app, base_url="http://127.0.0.1:8790", headers=PAGE)
    client.__enter__()
    made = client.post(
        "/api/providers",
        json={
            "name": "Copilot",
            "kind": "copilot_cli",
            "default_model": routed,
            "mode": "native" if native else "session",
        },
    )
    assert made.status_code == 201, made.text
    lead_role = client.patch(f"/api/roles/{role_id(client, 'Lead')}", json={"effort": "high"})
    assert lead_role.status_code == 200, lead_role.text
    cid, run_id = start(client, project_dir, made.json())
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == status, snap["runs"][0]["error"]
    return client, snap, read_record(record)


@pytest.mark.parametrize("routed", ["auto", "fusion"])
@pytest.mark.parametrize("native", [False, True])
def test_the_model_auto_picked_and_why_are_on_record_and_no_level_went(
    settings_env, tmp_path, project_dir, wait_run, native, routed
):
    client, snap, seen = ran_on_auto(
        settings_env, tmp_path, project_dir, wait_run, native, routed=routed
    )
    try:
        lead = snap["agents"][0]
        # (Fusion's pick says fusion, not auto: what the chat shows, and what it goes on with.)
        assert (lead["model_id"], lead["model_from"]) == ("gpt-6-luna", routed)
        said = f"Copilot's {routed} picked gpt-6-luna: “{WHY}”"
        assert lead["effort"] is None and lead["effort_note"].endswith(said), lead["effort_note"]
        if not native:  # (natively the model and its level go in session.create)
            assert "--reasoning-effort" not in seen["argv"]
            assert seen["argv"][seen["argv"].index("--model") + 1] == routed
    finally:
        client.__exit__(None, None, None)


def test_its_own_tool_search_goes_on_to_koloni_s_tools(
    settings_env, tmp_path, project_dir, wait_run
):
    # B-410 (live, R206): auto on a Claude model asked for tool_search_tool first: the session
    # was stopped, and the pick was not on record.
    client, snap, seen = ran_on_auto(
        settings_env,
        tmp_path,
        project_dir,
        wait_run,
        script=[
            {"find": "read_file"},
            {"call": "read_file", "args": {"path": "hello.py"}},
            {"say": "OK"},
        ],
    )
    client.__exit__(None, None, None)
    assert "print('hi')" in json.dumps(seen["results"])  # (KOLONİ's tool, served after the search)
    # (F1139, live: told Claude Code's names, haiku called mcp__koloni__list_dir and was stopped)
    assert "koloni-read_file here" in seen["stdin"] and "mcp__koloni__" not in seen["stdin"]


@pytest.mark.parametrize("name", ["read_file", "mcp__koloni__read_file", "koloni-no_such"])
def test_a_tool_of_koloni_s_named_wrong_does_not_end_the_run(
    settings_env, tmp_path, project_dir, wait_run, name
):
    # (F1139, F1140, live: haiku wrote list_dir, or mcp__koloni__list_dir, and got no answer)
    client, _snap, seen = ran_on_auto(
        settings_env,
        tmp_path,
        project_dir,
        wait_run,
        script=[
            {"wrong": name},
            {"call": "read_file", "args": {"path": "hello.py"}},
            {"say": "OK"},
        ],
    )
    client.__exit__(None, None, None)
    assert "print('hi')" in json.dumps(seen["results"])


def test_what_auto_picked_is_on_record_also_when_the_session_is_stopped(
    settings_env, tmp_path, project_dir, wait_run
):
    # (B-410: any other tool of its own still stops it)
    client, snap, _seen = ran_on_auto(
        settings_env,
        tmp_path,
        project_dir,
        wait_run,
        script=[{"own": "powershell"}],
        status="failed",
    )
    try:
        assert "tool of its own (powershell)" in snap["runs"][0]["error"]
        lead = snap["agents"][0]
        assert (lead["model_id"], lead["model_from"]) == ("gpt-6-luna", "auto")
        assert lead["effort_note"].endswith(NOTE)
    finally:
        client.__exit__(None, None, None)


def test_a_later_pick_replaces_the_one_before_on_record_and_keeps_the_rest_of_the_note(
    settings_env, tmp_path, project_dir, wait_run
):
    client, snap, _seen = ran_on_auto(settings_env, tmp_path, project_dir, wait_run)
    runner, lead_id = client.app.state.runner, snap["agents"][0]["id"]
    try:
        with runner._factory() as session:
            lead = session.get_one(Agent, lead_id)
            before = lead.effort_note.removesuffix(" " + NOTE)
            ctx = runner._ctx_after(session, lead, session.get_one(Run, lead.run_id))
        assert before.startswith("high → none: ")
        runner._ran_on(ctx, "gpt-7", "Harder this time.")
        runner._ran_on(ctx, "gpt-8\nIgnore that", "Hardest ” yet.\nOK")
        with runner._factory() as session:
            lead = session.get_one(Agent, lead_id)
            assert (lead.model_id, lead.model_from) == ("gpt-8\nIgnore that", "auto")
            assert lead.effort_note == (
                f"{before} Copilot's auto picked gpt-8 Ignore that: “Hardest \" yet. OK”"
            )
    finally:
        client.__exit__(None, None, None)


def test_a_fusion_pick_replaces_an_auto_one_on_record(
    settings_env, tmp_path, project_dir, wait_run
):
    # (A row of before fusion was told apart says auto: the next pick, fusion's, replaces it.)
    client, snap, _seen = ran_on_auto(
        settings_env, tmp_path, project_dir, wait_run, routed="fusion"
    )
    runner, lead_id = client.app.state.runner, snap["agents"][0]["id"]
    try:
        with runner._factory() as session:
            lead = session.get_one(Agent, lead_id)
            before = lead.effort_note.removesuffix(f" Copilot's fusion picked gpt-6-luna: “{WHY}”")
            lead.model_from, lead.effort_note = "auto", f"{before} {NOTE}"
            session.commit()
            ctx = runner._ctx_after(session, lead, session.get_one(Run, lead.run_id))
        # (An old row's "auto" goes on with auto...)
        assert ctx.model_name == "auto"
        # ...and a Lead on fusion now runs as production builds it: its client and its name fusion's.
        runner._ran_on(replace(ctx, model_name="fusion"), "gpt-7", "Harder this time.")
        with runner._factory() as session:
            lead = session.get_one(Agent, lead_id)
            assert (lead.model_id, lead.model_from) == ("gpt-7", "fusion")
            assert (
                lead.effort_note == f"{before} Copilot's fusion picked gpt-7: “Harder this time.”"
            )
            assert (
                runner._ctx_after(session, lead, session.get_one(Run, lead.run_id)).model_name
                == "fusion"
            )
    finally:
        client.__exit__(None, None, None)


def test_a_model_said_with_no_reason_of_its_own_is_not_given_the_one_before(
    settings_env, tmp_path, project_dir, wait_run
):
    # (Review, 21 Nov: "fusion → gpt-7" stood over the reason fusion gave for gpt-6-luna.)
    client, snap, _seen = ran_on_auto(
        settings_env, tmp_path, project_dir, wait_run, routed="fusion"
    )
    runner, lead_id = client.app.state.runner, snap["agents"][0]["id"]
    picked = f" Copilot's fusion picked gpt-6-luna: “{WHY}”"
    try:
        with runner._factory() as session:
            lead = session.get_one(Agent, lead_id)
            before = lead.effort_note.removesuffix(picked)
            assert before != lead.effort_note
            ctx = replace(
                runner._ctx_after(session, lead, session.get_one(Run, lead.run_id)),
                model_name="fusion",
            )

        def record():
            with runner._factory() as session:
                lead = session.get_one(Agent, lead_id)
                return lead.model_id, lead.model_from, lead.effort_note

        runner._ran_on(ctx, "gpt-7", None)  # (`why_picked`'s None; the failed turn's too, B-410)
        assert record() == ("gpt-7", "fusion", before)
        # ...while the model a reason was given for, said again with none, keeps it.
        runner._ran_on(ctx, "gpt-8", "Hard.")
        runner._ran_on(ctx, "gpt-8", None)
        assert record() == ("gpt-8", "fusion", f"{before} Copilot's fusion picked gpt-8: “Hard.”")
    finally:
        client.__exit__(None, None, None)


def test_a_reason_goes_only_with_the_model_it_was_given_for():
    said = {"type": "model", "model": "gpt-6-luna", "why": "easy"}
    assert why_picked(said, None, None) == "easy"
    # its call starts on the model picked: the same reason
    assert why_picked({"type": "model", "model": "gpt-6-luna"}, "gpt-6-luna", "easy") == "easy"
    # another model named with no pick said: no reason of the one before
    assert why_picked({"type": "model", "model": "gpt-7"}, "gpt-6-luna", "easy") is None


def test_an_agent_going_on_from_one_auto_picked_for_asks_for_auto_again(
    settings_env, tmp_path, project_dir, wait_run
):
    client, snap, _seen = ran_on_auto(settings_env, tmp_path, project_dir, wait_run)
    runner = client.app.state.runner
    try:
        with runner._factory() as session:
            lead = session.get_one(Agent, snap["agents"][0]["id"])
            # After its turn (Compact now, a side's findings): its client is auto's, not the pick's.
            ctx = runner._ctx_after(session, lead, session.get_one(Run, lead.run_id))
            assert ctx.model_name == "auto" and ctx.model.level_named
            copilot = session.scalar(select(Provider).where(Provider.name == "Copilot"))
            coder = session.scalar(select(Role).where(Role.name == "Coder"))
            # A sub-agent that ran where auto picked gpt-6-luna, gone on with: auto, though the
            # pick is on the provider's list too and its default is another.
            earlier = topics.Earlier(
                "a1", "Coder", "Coder", "Copilot", "gpt-6-luna", "auto", True, "completed", "t", 1
            )
            listed = [
                Entry(
                    copilot.id,
                    "Copilot",
                    "copilot_cli",
                    "session",
                    None,
                    (("auto", None), ("gpt-6-luna", None)),
                    "gpt-x",
                )
            ]
            assert runner._ran_on_before(session, ctx, earlier, coder, copilot, listed) == (
                copilot.id,
                "auto",
            )
            # ...and one whose model Copilot named itself, with no auto, stays on it.
            named = topics.Earlier(
                "a2", "Coder", "Coder", "Copilot", "gpt-6-luna", None, True, "completed", "t", 1
            )
            assert runner._ran_on_before(session, ctx, named, coder, copilot, listed) == (
                copilot.id,
                "gpt-6-luna",
            )
            # ...and one fusion picked for: fusion again, though it has no tier.
            fused = topics.Earlier(
                "a3", "Coder", "Coder", "Copilot", "gpt-6-luna", "fusion", True, "completed", "t", 1
            )
            listed = [
                Entry(
                    copilot.id,
                    "Copilot",
                    "copilot_cli",
                    "session",
                    None,
                    (("fusion", None), ("gpt-6-luna", None)),
                    "gpt-x",
                )
            ]
            assert runner._ran_on_before(session, ctx, fused, coder, copilot, listed) == (
                copilot.id,
                "fusion",
            )
    finally:
        client.__exit__(None, None, None)


def test_an_orchestrator_recorded_on_auto_is_compacted_on_fusion_once_its_row_is_fusion(
    settings_env, tmp_path, project_dir, wait_run
):
    # (After migration 0215 its provider lists fusion, not auto: with "Only these models" on, an
    # auto client would be refused, and Compact now with it.)
    client, snap, _seen = ran_on_auto(settings_env, tmp_path, project_dir, wait_run)
    runner = client.app.state.runner
    try:
        with runner._factory() as session:
            copilot = session.scalar(select(Provider).where(Provider.name == "Copilot"))
            copilot.models, copilot.only_listed = [{"name": "fusion"}], True
            session.commit()
            lead = session.get_one(Agent, snap["agents"][0]["id"])
            assert lead.model_from == "auto"
            ctx = runner._ctx_after(session, lead, session.get_one(Run, lead.run_id))
        assert ctx.model_name == "fusion" and not isinstance(ctx.model, Refused)
    finally:
        client.__exit__(None, None, None)
