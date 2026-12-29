"""Slice 81b's edges: what the acceptance set (tests/test_agents_teams_scenarios.py) leaves open -
what the Lead is told of the roles it may open, and the record the Agents page draws."""

import pytest

from app.teams.roles import BROWSER, READ
from tests.kept_helpers import WHY, patch_role, spawn
from tests.keyed import NO_ORIGIN
from tests.test_chat_flow import not_the_users, text
from tests.test_spawn import begin, step
from tests.test_team import results, team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import ORIGIN, tiered
from tests.test_tools_switched_off import switch

pytestmark = pytest.mark.usefixtures("kept_roles")

OWN = {"Origin": ORIGIN}


def spawn_tool(model, at=0):
    return next(
        t["function"] for t in model.tool_args[at] if t["function"]["name"] == "spawn_agent"
    )


def test_the_lead_is_told_only_the_roles_it_may_open_and_a_range_that_is_not_the_whole(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    client, default, _fast = team([text("done")])
    assert patch_role(client, "Coder", tier_max="balanced").status_code == 200
    assert patch_role(client, "Tester", tier="fast").status_code == 200
    assert patch_role(client, "Refactorer", enabled=False).status_code == 200
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    listed = spawn_tool(default)["description"]
    assert "- Coder — Writes and changes code: " in listed
    assert "databases, CI and dependencies. (can do everything) (fast to balanced)" in listed
    assert (
        "- Tester — Runs the tests, or uses the app as a user would, and reports what passes and "
        "what fails. (can only read files, run commands, open pages" in listed
    )
    assert "- Planner —" in listed and "- Debugger —" in listed
    assert "Refactorer —" not in listed  # off
    tier = spawn_tool(default)["parameters"]["properties"]["tier"]["description"]
    assert "Only where you name no model" in tier


def test_what_is_switched_on_the_agents_page_or_the_tools_page_is_what_the_lead_reads_next(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    """(Seen live, 29 Dec 2026: a Reviewer, who has no browser, opened to try three web pages.)"""
    client, default, _fast = team([text("done"), text("done")])
    mine = {"name": "Page looker", "description": "Looks.", "tools": [*READ, *BROWSER]}
    made = client.post("/api/roles", json={"instructions": "", **mine})
    assert made.status_code == 201, made.text
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)

    def line(at: int, role: str) -> str:
        listed = spawn_tool(default, at)["description"].splitlines()
        return next(one for one in listed if one.startswith(f"- {role} — "))

    assert line(0, "Page looker").endswith("Looks. (can only read files, open pages)")
    assert line(0, "Reviewer").endswith("(can only read files, run commands)")
    assert patch_role(client, "Reviewer", tools=[*READ, *BROWSER]).status_code == 200
    switch(client, "run_command")
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "b"}).json()
    wait_run(client, cid, again["run"]["id"])
    assert line(1, "Reviewer").endswith("(can only read files, open pages)")
    assert line(1, "Coder").endswith("(cannot run commands)")


def test_the_record_the_agents_page_draws(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team(
        [step(spawn("Coder", "balanced", WHY)), text("done")], [text("fixed")]
    )
    tiered(team, client)
    assert client.get("/api/roles/activity").json() == {"last": {}, "running": {}}
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    seen = client.get("/api/roles/activity").json()
    assert seen["last"]["Coder"]["tier"] == "balanced" and seen["running"] == {}
    coder = next(r for r in client.get("/api/roles").json() if r["name"] == "Coder")
    jobs = client.get(f"/api/roles/{coder['id']}/jobs").json()
    ((job,),) = [jobs["jobs"]]
    assert (job["conversation_id"], job["tier"], job["chosen_why"], job["status"]) == (
        cid,
        "balanced",
        WHY,
        "completed",
    )
    assert (jobs["days30"]["jobs"], jobs["days30"]["failed"]) == (1, 0)
    assert (
        jobs["days30"]["tokens"] + jobs["days30"]["unreported"] > 0
    )  # what was said, or that it was not


def test_the_lead_is_never_off(team):  # noqa: F811
    client, _default, _fast = team([])
    assert patch_role(client, "Lead", enabled=False).status_code == 422
    assert (
        client.patch(
            f"/api/roles/{next(r['id'] for r in client.get('/api/roles').json() if r['name'] == 'Translator')}",
            json={"enabled": False},
            headers=NO_ORIGIN,
        ).status_code
        == 403
    )  # the user's, from the own page


# --- the door, after review --------------------------------------------------------------------


def test_names_said_takes_the_longest_name_first():
    from app.teams.roles import names_said

    names = ["Reviewer", "Security reviewer", "Coder"]
    assert names_said(names, "ask the security reviewer to look") == {"security reviewer"}
    assert names_said(names, "the Reviewer and the coder's fix") == {"reviewer", "coder"}
    assert names_said(names, None) == frozenset()


def test_a_message_not_sent_from_the_own_page_names_no_role(make_client, wait_run, project_dir):
    # (A turn not the user's own: from 0.1.11 a chat above Ask takes a message from no page but
    # the app's, so the turn is made as KOLONİ makes one - `not_the_users`.)
    client, _model = make_client([step(spawn("Translator")), text("done")])
    translator = next(r for r in client.get("/api/roles").json() if r["name"] == "Translator")
    assert (
        client.patch(
            f"/api/roles/{translator['id']}", json={"enabled": False}, headers=OWN
        ).status_code
        == 200
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            headers=OWN,
            json={"permission_mode": "full_auto"},
        ).status_code
        == 200
    )
    run_id = not_the_users(client, cid, "ask the translator")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = results(snap)
    assert status == "failed" and "off" in said and len(snap["agents"]) == 1


def test_an_earlier_agent_in_a_role_now_off_is_not_gone_on_with(make_client, wait_run, project_dir):
    from tests.test_spawn import call
    from tests.test_topic_scenarios import (
        FIRST,
        MORE,
        OLD_TASK,
        OLD_WORDS,
        SECOND,
        agents_of,
        calls_of,
        setup,
        turn,
    )

    spawn_one = step(call("spawn_agent", {"role": "Refactorer", "task": OLD_TASK}, "s1"))
    go_on = step(call("message_agent", {"to": "Refactorer", "message": MORE}, "m1"))
    scripts = {
        "Lead": [spawn_one, text("made"), go_on, text("done")],
        "Refactorer": [text(OLD_WORDS), text("must not be asked")],
    }
    client, _model, _pid, cid = setup(make_client, project_dir, scripts)
    turn(client, wait_run, cid, FIRST)
    refactorer = next(r for r in client.get("/api/roles").json() if r["name"] == "Refactorer")
    assert (
        client.patch(f"/api/roles/{refactorer['id']}", json={"enabled": False}).status_code == 200
    )
    snap, second = turn(client, wait_run, cid, SECOND)
    ((status, said),) = calls_of(snap, second["id"], "message_agent")
    assert status == "failed" and "Refactorer role is off" in said
    assert [a["name"] for a in agents_of(snap, second["id"])] == ["Lead"]


def test_a_discussion_invites_no_role_that_is_off_nor_lists_one(make_client, wait_run, project_dir):
    from tests.test_spawn import call

    client, _model = make_client(
        [
            step(call("discuss", {"topic": "Tabs?", "with": ["Translator"], "rounds": 1}, "d")),
            text("done"),
        ]
    )
    translator = next(r for r in client.get("/api/roles").json() if r["name"] == "Translator")
    assert (
        client.patch(
            f"/api/roles/{translator['id']}", json={"enabled": False}, headers=OWN
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    (said,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "discuss"]
    assert "Translator role is off" in said and "Translator," not in said.split("Roles:")[1]


def test_a_model_named_is_held_to_the_roles_tier_rule(team, wait_run, project_dir):  # noqa: F811
    from tests.test_spawn import call

    client, _default, _fast = team(
        [
            step(
                call(
                    "spawn_agent",
                    {
                        "role": "Coder",
                        "task": "t",
                        "provider": "Local",
                        "model": "big-model",
                        "why": WHY,
                    },
                    "p",
                )
            ),
            text("done"),
        ]
    )
    tiered(team, client)
    assert patch_role(client, "Coder", tier="fast").status_code == 200
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = results(snap)
    assert (
        status == "failed" and "always runs on the fast tier" in said and len(snap["agents"]) == 1
    )


def test_the_tier_rule_is_changed_only_from_the_own_page_and_its_ends_stay_in_order(team):  # noqa: F811
    client, _default, _fast = team([])
    coder = next(r for r in client.get("/api/roles").json() if r["name"] == "Coder")
    for body in ({"tier": "fast"}, {"tier_min": "balanced"}, {"kind": "mine"}):
        refused = client.patch(f"/api/roles/{coder['id']}", json=body, headers=NO_ORIGIN)
        assert refused.status_code == 403, body
    assert patch_role(client, "Coder", tier_max="fast").status_code == 200
    assert (
        patch_role(client, "Coder", tier_min="balanced").status_code == 422
    )  # above the stored end
    # a new role is on: saying so is no leave to ask for
    made = client.post(
        "/api/roles", json={"name": "Helper", "tools": ["read_file"], "enabled": True}
    )
    assert made.status_code == 201, made.text


def test_a_role_can_run_on_the_conversations_model_as_before(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team(
        [step(spawn("Coder")), step(spawn("Coder", "fast", WHY, "s2")), text("coded"), text("done")]
    )
    tiered(team, client)
    assert patch_role(client, "Coder", tier="conversation").status_code == 200
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    (first, _), (second, said) = results(snap)
    assert first == "succeeded" and snap["agents"][1]["provider_name"] == "Local"
    assert ("Fast", "deep") not in team.asked
    assert second == "failed" and "conversation's model" in said
    rows = {row["role"]: row for row in client.get("/api/roles/models").json()}
    assert (rows["Coder"]["source"], rows["Coder"]["tier"]) == ("default", None)


# --- G115: the user's answer to the Orchestrator's own question names a role too ----------------


def _translator_off(client):
    translator = next(r for r in client.get("/api/roles").json() if r["name"] == "Translator")
    off = client.patch(f"/api/roles/{translator['id']}", json={"enabled": False}, headers=OWN)
    assert off.status_code == 200, off.text


def test_an_off_role_opens_where_the_users_answer_to_its_question_names_it(
    make_client, wait_run, project_dir
):
    # G115 (live): Translator off, a message that does not name it - refused; the Orchestrator
    # asked on its question card, the user chose "Use the Translator" - and it was refused again.
    from tests.conftest import answer_question, asks_user
    from tests.test_parallel import until

    client, _model = make_client(
        {
            "Lead": [
                step(spawn("Translator", id="s1")),
                asks_user("q1", "Shall I bring in a translator for this?"),
                step(spawn("Translator", id="s2")),
                text("done"),
            ],
            "Translator": [text("bonjour")],
        }
    )
    _translator_off(client)
    cid, run_id = begin(client, project_dir, content="make it French")
    until(client, cid, lambda s: any(q["status"] == "pending" for q in s["questions"]))
    answer_question(client, cid, "Use the Translator")
    snap = wait_run(client, cid, run_id)
    (first, second) = results(snap)
    assert first[0] == "failed" and (
        "the Translator role is off: it is opened only in a chat where the user named it, in a "
        "message or in their answer to a question of yours" in first[1]
    ), first
    assert second[0] == "succeeded", second
    assert [a["role_name"] for a in snap["agents"]] == ["Lead", "Translator"]


def test_only_the_users_own_answer_names_a_role(make_client, wait_run, project_dir):
    # (the question's own words are the model's; an answer that went on unanswered, or one the
    # Orchestrator gave for them names nothing)
    from app.agent.spawn_mixin import SpawnMixin
    from app.db.models import Agent, Question

    client, _model = make_client([text("one"), text("two")])
    _translator_off(client)
    cid, first = begin(client, project_dir, content="hello")
    wait_run(client, cid, first)
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "again"}, headers=OWN
    )
    run_id = posted.json()["run"]["id"]
    wait_run(client, cid, run_id)
    factory = client.app.state.session_factory

    def named(run, **asked) -> frozenset:
        with factory() as session:
            lead = session.query(Agent).filter(Agent.run_id == run, Agent.depth == 0).one()
            row = {"question": "Use the Translator?", "options": [], "status": "answered", **asked}
            session.add(Question(run_id=run, agent_id=lead.id, **row))
            session.commit()
            found = SpawnMixin._named(session, run_id)
            session.query(Question).delete()
            session.commit()
            return found

    assert "translator" in named(run_id, answer="Use the Translator")
    assert "translator" not in named(run_id, answer="No")  # (the question named it, not they)
    assert "translator" not in named(run_id, answer="Translator", status="went_on")
    lead_said = {"answer": "Translator", "lead_why": "the user is away"}
    assert "translator" not in named(run_id, **lead_said)
    assert "translator" in named(first, answer="Use the Translator")  # (an earlier message's: K43)


def test_an_off_role_named_once_stays_open_in_that_chat_until_it_is_closed_there(
    make_client, wait_run, project_dir
):
    """K43: the user named it once, and had to name it in each message. What "do not use it any
    more" means is the Orchestrator's to read: it closes the role (close_role)."""
    from tests.test_spawn import call

    shut = step(call("close_role", {"role": "translator"}, "x"))
    client, model = make_client(
        {
            "Lead": [
                *(step(spawn("Translator", id="s1")), text("one")),
                *(step(spawn("Translator", id="s2")), text("two")),
                *(shut, step(spawn("Translator", id="s3")), text("three")),
                *(step(spawn("Translator", id="s4")), text("four")),
                *(step(spawn("Translator", id="s5")), text("five")),
                *(step(spawn("Translator", id="s6")), shut, text("other chat")),
            ],
            "Translator": [text("bonjour")] * 4,
        }
    )
    _translator_off(client)
    cid, run_id = begin(client, project_dir, content="ask the Translator")
    asked = [wait_run(client, cid, run_id)["runs"][-1]["id"]]
    _translator_off(client)  # (off already, saved again: no new switching off)
    for words in ("and this page too", "no more Translator", "go on", "the Translator again"):
        sent = client.post(
            f"/api/conversations/{cid}/messages", json={"content": words}, headers=OWN
        )
        asked.append(sent.json()["run"]["id"])
        snap = wait_run(client, cid, asked[-1])
    ended = [
        {c["name"]: c["status"] for c in snap["tool_calls"] if c["run_id"] == run} for run in asked
    ]
    assert ended == [
        {"spawn_agent": "succeeded"},
        {"spawn_agent": "succeeded"},  # (not named in this message)
        {"close_role": "succeeded", "spawn_agent": "failed"},  # (though the message names it)
        {"spawn_agent": "failed"},
        {"spawn_agent": "succeeded"},
    ], snap["tool_calls"]
    offered = {tool["function"]["name"] for tool in model.tool_args[0]}
    assert "close_role" in offered
    sent_before = len(model.tool_args)
    cid, run_id = begin(client, project_dir, content="make it French")
    snap = wait_run(client, cid, run_id)
    assert [c["status"] for c in snap["tool_calls"]] == ["failed", "failed"]
    assert "close_role" not in {tool["function"]["name"] for tool in model.tool_args[sent_before]}


def test_a_role_switched_off_after_the_user_named_it_is_closed_in_that_chat_too(
    make_client, wait_run, project_dir
):
    """Their last word counts: the click on its card, until they name it again."""
    client, _model = make_client(
        {
            "Lead": [
                one
                for n in range(3)
                for one in (step(spawn("Translator", id=f"s{n}")), text(str(n)))
            ],
            "Translator": [text("bonjour")] * 2,
        }
    )
    cid, run_id = begin(client, project_dir, content="ask the Translator")
    wait_run(client, cid, run_id)
    _translator_off(client)
    asked = [run_id]
    for words in ("go on", "the Translator again"):
        said = {"content": words}
        sent = client.post(f"/api/conversations/{cid}/messages", json=said, headers=OWN)
        asked.append(sent.json()["run"]["id"])
        snap = wait_run(client, cid, asked[-1])
    ended = {c["run_id"]: c["status"] for c in snap["tool_calls"]}
    opened = [ended[run] for run in asked]
    assert opened == ["succeeded", "failed", "succeeded"], snap["tool_calls"]


def test_an_answer_that_names_the_role_after_it_was_closed_opens_it_again(
    make_client, wait_run, project_dir
):
    from tests.conftest import answer_question, asks_user
    from tests.test_parallel import until
    from tests.test_spawn import call

    client, _model = make_client(
        {
            "Lead": [
                step(call("close_role", {"role": "Translator"}, "x")),
                step(spawn("Translator", id="s1")),
                asks_user("q1", "Who does it then?"),
                step(spawn("Translator", id="s2")),
                text("done"),
            ],
            "Translator": [text("bonjour")],
        }
    )
    _translator_off(client)
    cid, run_id = begin(client, project_dir, content="no Translator here")
    until(client, cid, lambda s: any(q["status"] == "pending" for q in s["questions"]))
    answer_question(client, cid, "The Translator after all")
    snap = wait_run(client, cid, run_id)
    opened = [c["status"] for c in snap["tool_calls"] if c["name"] == "spawn_agent"]
    assert opened == ["failed", "succeeded"], snap["tool_calls"]


def test_kolonis_own_message_names_no_role_nor_does_an_odd_close_role_stop_the_chat(
    make_client, wait_run, project_dir
):
    """A Change's turn that a word sent now made the user's holds the Orchestrator's words; a CLI's
    own server may have a tool called close_role."""
    from app.agent.spawn_mixin import SpawnMixin
    from app.db.models import Message, Run, ToolCall, now

    client, _model = make_client([text("one")])
    _translator_off(client)
    cid, first = begin(client, project_dir, content="hello")
    snap = wait_run(client, cid, first)
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed", by_user=True)
        session.add(run)
        session.flush()
        told = 'KOLONİ: the user changed your decision "the Translator does the page": "no".'
        session.add(Message(conversation_id=cid, run_id=run.id, role="user", content=told))
        session.commit()
        assert SpawnMixin._said_in_chat(session, first) == {}
        said = "KOLONİ is fine, use the Translator"
        theirs = Run(conversation_id=cid, status="completed", by_user=True)
        session.add(theirs)
        session.flush()
        session.add(Message(conversation_id=cid, run_id=theirs.id, role="user", content=said))
        call = {"run_id": first, "agent_id": snap["agents"][0]["id"], "provider_call_id": "x"}
        call["message_id"] = snap["messages"][-1]["id"]
        call |= {"name": "close_role", "status": "succeeded", "ended_at": now()}
        odd = enumerate(("[1]", "{", "{}"), 50)
        session.add_all([ToolCall(arguments=one, seq=seq, **call) for seq, one in odd])
        session.commit()
        assert SpawnMixin._named(session, first) == {"translator"}


def test_an_off_role_is_closed_again_in_a_chat_with_no_folder_too(make_client, wait_run):
    from tests.test_spawn import call

    shut = step(call("close_role", {"role": "Translator"}, "x"))
    client, _model = make_client([shut, text("closed")])
    _translator_off(client)
    cid = client.post("/api/conversations", json={}, headers=OWN).json()["id"]
    said = {"content": "do not use the Translator here"}
    sent = client.post(f"/api/conversations/{cid}/messages", json=said, headers=OWN)
    snap = wait_run(client, cid, sent.json()["run"]["id"])
    assert [c["status"] for c in snap["tool_calls"]] == ["succeeded"], snap["tool_calls"]


def test_an_agent_whose_role_is_gone_says_it_will_not_come_back(make_client, wait_run, project_dir):
    # (live: "its role, Web app lead, no longer exists" - and the model offered the user to wait for
    # the team to be restored)
    from app.db.models import Role
    from tests.test_spawn import call
    from tests.test_topic_scenarios import FIRST, MORE, SECOND, calls_of, setup, turn

    go_on = step(call("message_agent", {"to": "Scribe", "message": MORE}, "m1"))
    made = {"name": "Scribe", "description": "Writes notes.", "tools": ["read_file"]}
    scripts = {
        "Lead": [step(spawn("Scribe")), text("made"), go_on, text("done")],
        "Scribe": [text("noted"), text("must not be asked")],
    }
    client, _model, _pid, cid = setup(make_client, project_dir, scripts)
    assert client.post("/api/roles", json=made, headers=OWN).status_code in (200, 201)
    turn(client, wait_run, cid, FIRST)
    with client.app.state.session_factory() as session:
        session.query(Role).filter(Role.name == "Scribe").delete()
        session.commit()
    snap, second = turn(client, wait_run, cid, SECOND)
    ((status, said),) = calls_of(snap, second["id"], "message_agent")
    assert status == "failed" and said.endswith(
        "Scribe cannot be gone on with: its role, Scribe, no longer exists - it will not come "
        "back: open a sub-agent in a role that exists with spawn_agent and tell it what it needs "
        "to know."
    ), said


def test_the_planner_switched_off_is_not_offered_and_opens_where_the_user_names_it(
    make_client, wait_run, project_dir
):
    # k-uzman-kutucuk: the Planner has the switch every role has; off, it is opened only where the
    # user's own message names it (`roles.closed`) - as any role that is off.
    client, model = make_client(
        {
            "Lead": [
                step(spawn("Planner", id="p1")),
                text("refused"),
                step(spawn("Planner", id="p2")),
                text("done"),
            ],
            "Planner": [text("1. read 2. change")],
        }
    )
    assert patch_role(client, "Planner", enabled=False).status_code == 200
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = results(snap)
    assert status == "failed" and "Planner role is off" in said, said
    assert "- Planner —" not in spawn_tool(model)["description"]
    cid, run_id = begin(client, project_dir, mode="full_auto", content="ask the Planner")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = results(snap)
    assert status == "succeeded" and "1. read 2. change" in said, said
