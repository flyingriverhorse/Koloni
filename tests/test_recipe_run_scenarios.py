"""Slice 84b-2's acceptance set: a chat's teams run by their recipes. Written before the code.

Design: `tasarim/specs/2026-10-23-dilim-63-84-takimlar-tarifler-design.md` §3, §4, §5 (M, N), §7
"Satır durumu (84b)".

Contract:
- A chat team's row with a recipe (its own, else its team's default) runs it in the turn: the Lead
  - beside another team, the team's lead - opens each step's roles itself with spawn_agent, and
  the server keeps it to the step: spawn_agent opens only the current step's roles (the step's,
  not the team's: a recipe may name a role of another team), refused with the recipe and its step
  named. The recipe is checked again as it starts (`app.recipes.problems`); one that cannot run
  is refused with why.
- A step is done when each of its roles has an agent that finished; an "all at once" group when
  all of its steps are. A review step (done when "no findings") whose report leaves findings goes
  back along its loop while rounds are left, else on: what is left goes to the user.
- "Ask the Orchestrator" on a step (`ask_me`, k-soru-2): no card of KOLONİ's - the spawn call that
  finished it tells its runner to ask the Orchestrator for approval with ask_user (a lead's goes to
  the Orchestrator, which answers from the user's words or asks them). At its end the lead's work waits on its branch card (T2; in this module take_in is off: it
  goes in by 0.1.13's way at the lead's end, no card asked).
- The row's `state` on the conversation: {"run_id", "team", "recipe", "status" (running / ready / done /
  in / failed / stopped / interrupted), "why", "steps": [{"id", "name", "state": done|now|next,
  "round"}], "agents": [ids]}. A failed step whose if_fails is "ask": "Try again" / "Skip" /
  "Stop". "Ask for changes" - or the user's own words - sends the rows back to their loop's step.
- Two or more rows: each team's lead (`lead_on`) is opened by the Lead and runs its row; the Lead
  opens only the leads (and the steps of a team whose lead is off).
- `POST /api/conversations/{id}/teams/{team_id}/stop` (the app's own page): that team's agents
  stop at their next step, its row "stopped"; the other teams go on.
- A restart: a row that was running says "Interrupted by a server restart".
"""

import pytest

from app.agent import ASK_ME_STEP, recover_interrupted
from app.agent.lead_questions import LEAD_ANSWER
from app.db.models import ConversationTeam, Team
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.llm.model_client import ModelUnavailable
from app.teams.team import quoted
from tests.conftest import over as over
from tests.conftest import ready_recipe as recipe_named
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, teams_of
from tests.test_claim_scenarios import write
from tests.test_discussion import discuss
from tests.test_limits_scenarios import provider
from tests.test_parallel import until
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_recovery import seed
from tests.test_spawn import begin, call, opens, role_id, spawn, step

READY = "Ready for you"  # (an older chat's card: T2 asks none at a recipe's end)


FOUND = "Found one.\n\n## Findings\n- greet says Helo | kind: code | role: Coder\n"
NONE = "Fine.\n\nChecked: read greet.py\n\nFindings: none"
LEAD = "Web app lead"  # (runs a recipe's row of its team, one team in the chat too: T1)


# Kanıtlı bitiş R3: a Tester at a recipe's review step passes only on a command it ran that is no
# mere read - here the project's own test command (`own_test`), which runs unasked at every level.
# (`git version`, not `git --version`: a version or help checks nothing - CL-305.)
OWN_TEST = "git version"


def own_test(client, project_dir):
    """The project of `project_dir` (made now where it is not) with OWN_TEST as its own test
    command - what `checked` runs."""
    from app.db.models import Project

    pid = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN).json()[
        "id"
    ]
    with client.app.state.session_factory() as session:
        session.get_one(Project, pid).test_commands = {"./": OWN_TEST}
        session.commit()


def checked(report=NONE, id="t1"):
    """A Tester's run that passes: the project's own test command (`own_test`), then `report`."""
    return [step(call("run_command", {"command": OWN_TEST}, id)), text(report)]


def made(client, name, drawn):
    saved = client.post("/api/recipes", json={"name": name, "graph": drawn}, headers=OWN)
    assert saved.status_code == 201, saved.text
    return saved.json()


def small_feature(client, rounds=1):
    return made(
        client,
        "Small feature",
        graph(
            [
                part("spec", "Write the spec", {"role": "Spec writer"}, ask_me=True),
                part("build", "Build it", {"role": "Coder"}),
                part(
                    "code",
                    "Code review",
                    {"role": "Reviewer"},
                    group="reviews",
                    done_when="no_findings",
                ),
                part(
                    "tests", "Test it", {"role": "Tester"}, group="reviews", done_when="no_findings"
                ),
            ],
            [("start", "spec"), ("spec", "build"), ("build", "reviews"), ("reviews", "end")],
            loops=[{"from": "reviews", "to": "build", "rounds": rounds}],
            groups=[{"id": "reviews", "name": "Reviews"}],
        ),
    )


def one_step(client, name, role):
    return made(
        client, name, graph([part("do", name, {"role": role})], [("start", "do"), ("do", "end")])
    )


def manual(client, project_dir, *rows):
    # (At Full auto, the one level, a recipe's cards go to the Lead or nobody - K-fullauto-sorma 2.)
    own_test(client, project_dir)
    return begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": team["id"], "recipe_id": recipe["id"]} for team, recipe in rows],
    )


def let_lead(client, cid, lead=LEAD):
    """At spawn_approval "always" the team's lead, which runs the row, is the user's to let open
    first."""
    snap = until(
        client,
        cid,
        lambda s: any(a["name"] == lead and a["status"] == "proposed" for a in s["agents"]),
    )
    opened = next(a for a in snap["agents"] if a["name"] == lead)
    assert client.post(f"/api/agents/{opened['id']}/approve", headers=OWN).status_code == 200


def asked(snap):
    return next((q for q in snap["questions"] if q["status"] == "pending"), None)


def answer(client, question, word):
    said = client.post(
        f"/api/questions/{question['id']}/answer", json={"answer": word}, headers=OWN
    )
    assert said.status_code == 200, said.text


def by_call(snap):
    """Each spawn call's (status, result), in order."""
    return [(t["status"], t["result"]) for t in snap["tool_calls"] if t["name"] == "spawn_agent"]


def row(snap, at=0):
    return snap["conversation"]["teams"][at]["state"]


def asks_approval(id="a1", question="Is the spec approved?"):
    """A lead's question for approval at a step marked Ask the Orchestrator (`ASK_ME_STEP`)."""
    return step(call("ask_user", {"question": question}, id))


def approves(to=LEAD, words="Approved - go on.", id="m1"):
    """The Orchestrator's answer to its lead's question (k-soru: message_agent is its answer)."""
    return step(call("message_agent", {"to": to, "message": words}, id))


def strip(state):
    return [(s["id"], s["state"], s["round"]) for s in state["steps"]]


def test_one_team_runs_its_recipe_step_by_step_and_its_work_waits_for_take_in(
    make_client, wait_run, project_dir
):
    # T1 (`k-tarif-lider`): the team's lead runs it, one team in the chat too.
    client, model = make_client(
        {
            "Lead": [
                spawn("Web app lead", "the user's message", "l1"),
                approves(),
                text("its lead goes on"),
                text("its lead reports"),
            ],
            "Web app lead": [
                spawn("Spec writer", "write the spec", "s1"),
                asks_approval(),
                spawn("Coder", "build greet.py", "c1"),
                step(
                    call("spawn_agent", {"role": "Reviewer", "task": "review"}, "r1"),
                    call("spawn_agent", {"role": "Tester", "task": "test"}, "t1"),
                ),
                step(
                    call(
                        "spawn_agent",
                        {"role": "Coder", "task": "fix", "findings_from": "Reviewer"},
                        "c2",
                    )
                ),
                step(
                    call("spawn_agent", {"role": "Reviewer", "task": "review"}, "r2"),
                    call("spawn_agent", {"role": "Tester", "task": "test"}, "t2"),
                ),
                text("all done"),
            ],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("greet.py", "print('Helo')\n")), text("built")],
            "Reviewer": [step(call("read_file", {"path": "greet.py"}, "rd")), text(FOUND)],
            "Tester": [text(NONE)],
            "Coder 2": [step(write("greet.py", "print('Hello')\n", id="w2")), text("fixed")],
            "Reviewer 2": [text(FOUND)],
            "Tester 2": [text(NONE)],
        }
    )
    web, recipe = teams_of(client)["Web app"], small_feature(client)
    cid, run_id = manual(client, project_dir, (web, recipe))

    # (T2: no Ready for you card - in this module take_in is off, and the lead's work goes in by
    # 0.1.13's way in at its end; the findings its one round left stay the row's why.)
    snap = wait_run(client, cid, run_id)
    # The step's roles open whatever team they are in: Spec writer is in no Web app stage. (A later
    # step's Tester was refused here until k-tarif: `test_r146` opens one outside its step.)
    offered = next(  # (the lead's first step: the Orchestrator's opened it)
        t["function"] for t in model.tool_args[1] if t["function"]["name"] == "spawn_agent"
    )
    assert "Spec writer" in offered["description"]
    state = row(snap)
    assert state["why"].endswith("1 round of Reviews"), state
    assert len(state["agents"]) == 8  # (its lead among them)
    assert not [q for q in snap["questions"] if READY in q["question"]]
    assert (project_dir / "greet.py").read_bytes() == b"print('Hello')\n"
    state = row(snap)
    assert (state["status"], state["team"], state["recipe"]) == ("done", "Web app", "Small feature")
    assert strip(row(snap))[-1] == ("end", "done", 0)
    calls = by_call(snap)[1:]  # (the lead's: the Orchestrator's one opened it first)
    assert "Next: Build it" in calls[0][1]
    # The spec's Ask the Orchestrator: no card - its call told the lead to ask the Orchestrator,
    # which answered it in its own words (k-soru-2).
    assert ASK_ME_STEP.format(step="Write the spec") in calls[0][1], calls[0][1]
    assert snap["questions"] == []
    asked_it = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "a1")
    assert asked_it["result"] == LEAD_ANSWER.format(answer=quoted("Approved - go on."))
    # The group goes on once both are done; its findings send it back once, then on.
    first_round = calls[2:4]
    assert any("back to Build it, round 1 of 1" in said for _, said in first_round)
    assert any("at its end" in said for _, said in calls[5:7])
    # The Reviewer read the Coder's change: they work in one copy.
    read = next(t for t in snap["tool_calls"] if t["name"] == "read_file")
    assert "Helo" in read["result"]
    # Its parts as they ran, for the canvas's work line - the loop back to Build it a pass of its
    # own - and which part is a group.
    names = {a["id"]: a["name"] for a in snap["agents"]}
    assert [(p["part"], sorted(names[a] for a in p["agents"])) for p in row(snap)["passes"]] == [
        ("spec", ["Spec writer"]),
        ("build", ["Coder"]),
        ("reviews", ["Reviewer", "Tester"]),
        ("build", ["Coder 2"]),
        ("reviews", ["Reviewer 2", "Tester 2"]),
    ]
    assert [s["group"] for s in row(snap)["steps"]] == [False, False, True, False]
    # B-107: the turn keeps its row as it left it; the chat's teams changed after do not change it.
    changed = client.patch(
        f"/api/conversations/{cid}", json={"teams_mode": "none", "teams": []}, headers=OWN
    )
    assert changed.status_code == 200, changed.text
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["conversation"]["teams"] == []
    kept = next(r for r in snap["runs"] if r["id"] == run_id)["teams"]
    assert [(t["team_id"], t["state"]["status"], len(t["state"]["passes"])) for t in kept] == [
        (web["id"], "done", 5)
    ]


def test_two_teams_run_by_their_leads_each_on_its_own_row(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                spawn("Coder", "look first", "c0"),
                step(
                    call("spawn_agent", {"role": "Web app lead", "task": "the page"}, "l1"),
                    call("spawn_agent", {"role": "Docs lead", "task": "the words"}, "l2"),
                ),
                text("both done"),
            ],
            "Web app lead": [spawn("Coder", "build a.py", "c"), text("web done")],
            "Docs lead": [spawn("Docs writer", "write b.md", "d"), text("docs done")],
            "Coder": [text("looked")],
            "Coder 2": [step(write("a.py", "a\n")), text("built")],
            "Docs writer": [step(write("b.md", "b\n", id="w2")), text("written")],
        }
    )
    teams = teams_of(client)
    build, words = (
        one_step(client, "Just build", "Coder"),
        one_step(client, "Just write", "Docs writer"),
    )
    cid, run_id = manual(client, project_dir, (teams["Web app"], build), (teams["Docs"], words))
    # (No git here: each lead works in the project itself, T2 - in a repository, two branches and
    # two cards: `test_recipe_branch`.)
    snap = wait_run(client, cid, run_id)
    assert (project_dir / "a.py").exists() and (project_dir / "b.md").exists()
    assert [row(snap, 0)["status"], row(snap, 1)["status"]] == ["done", "done"]
    # (Until k-tarif the Orchestrator's own Coder was refused - "open Web app lead": now its own
    # agent, in no team's row.)
    assert by_call(snap)[0][0] == "succeeded", by_call(snap)[0]
    depth = {a["name"]: (a["depth"], a["parent_agent_id"]) for a in snap["agents"]}
    ids = {a["name"]: a["id"] for a in snap["agents"]}
    assert depth["Web app lead"][0] == 1 and depth["Coder 2"] == (2, ids["Web app lead"])
    assert depth["Coder"][0] == 1 and ids["Coder"] not in row(snap, 0)["agents"]
    assert depth["Docs writer"] == (2, ids["Docs lead"])
    assert {ids["Coder 2"], ids["Web app lead"]} <= set(row(snap, 0)["agents"])


def test_stop_ends_one_teams_agents_and_the_other_team_goes_on(
    make_client, wait_run, project_dir, gate
):
    client, _model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Web app lead", "task": "the page"}, "l1"),
                    call("spawn_agent", {"role": "Docs lead", "task": "the words"}, "l2"),
                ),
                text("one stopped"),
            ],
            "Web app lead": [spawn("Coder", "build a.py", "c"), text("never said")],
            "Docs lead": [spawn("Docs writer", "write b.md", "d"), text("docs done")],
            "Coder": [gate.step(step(write("a.py", "a\n"))), text("never said")],
            "Docs writer": [step(write("b.md", "b\n", id="w2")), text("written")],
        }
    )
    teams = teams_of(client)
    build, words = (
        one_step(client, "Just build", "Coder"),
        one_step(client, "Just write", "Docs writer"),
    )
    cid, run_id = manual(client, project_dir, (teams["Web app"], build), (teams["Docs"], words))
    gate.wait_partial()
    stop = f"/api/conversations/{cid}/teams/{teams['Web app']['id']}/stop"
    assert client.post(stop).status_code == 403
    assert client.post(stop, headers=OWN).status_code == 200
    gate.release()

    snap = until(client, cid, over)
    assert (row(snap, 0)["status"], row(snap, 0)["why"]) == ("stopped", "Stopped by you")
    assert row(snap, 1)["status"] == "done"
    coder = next(a for a in snap["agents"] if a["role_name"] == "Coder")
    assert coder["status"] == "cancelled" and "stopped" in coder["error"].lower()  # (G33: Stopped)
    snap = wait_run(client, cid, run_id)
    assert (project_dir / "b.md").exists() and row(snap, 1)["status"] == "done"


SIGNED_OUT = "model server returned 401: invalid api key"


def test_a_signed_out_steps_card_takes_only_one_of_its_options(make_client, wait_run, project_dir):
    # B-326 (live): any other word was taken, and the card asked again at once - 25 times in 3 minutes.
    # (a step whose provider signed out asks on KOLONİ's own card of options at Full auto too)
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [spawn("Coder", "build", "c1"), text("done")],
            "Coder": [ModelUnavailable(SIGNED_OUT)],
        }
    )
    cid, run_id = manual(
        client, project_dir, (teams_of(client)["Web app"], one_step(client, "Just build", "Coder"))
    )
    card = asked(until(client, cid, asked))
    assert card["options"] == ["Reconnect", "Skip", "Stop"], card
    said = client.post(f"/api/questions/{card['id']}/answer", json={"answer": "maybe"}, headers=OWN)
    assert (said.status_code, said.json()["detail"]) == (
        422,
        "answer with one of its options: Reconnect, Skip, Stop",
    )
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [(q["id"], q["status"]) for q in snap["questions"]] == [(card["id"], "pending")]
    answer(client, card, "Skip")
    # (K-r144: a skipped step changed no file - nothing to take in, no Ready for you card.)
    snap = wait_run(client, cid, run_id)
    assert row(snap)["status"] == "done" and [q["id"] for q in snap["questions"]] == [card["id"]]


def test_a_step_whose_provider_is_out_of_its_limit_asks_to_run_there_on_one_with_room(
    make_client, wait_run, project_dir
):
    """B-88: Qoder ran out of credit at a step's first request; KOLONİ said who had room, and
    nobody could pick it. The step's card offers one, and Run there opens the step on it."""
    client, _model = make_client(
        {
            "Lead": [text("hello"), *opens(LEAD)],  # (a turn before, then the recipe's)
            LEAD: [
                spawn("Coder", "build", "c1"),
                spawn("Coder", "build again", "c2"),
                text("done"),
            ],
            "Coder": [
                ModelUnavailable("Qoder exited with code 1: You've reached your credit usage limit")
            ],
            "Coder 2": [step(write("a.py", "built\n")), text("built")],
        }
    )
    client.headers.update(OWN)
    local = next(p for p in client.get("/api/providers").json() if p["name"] == "Local")
    assert (
        client.patch(f"/api/providers/{local['id']}", json={"for_agents": True}).status_code == 200
    )
    qoder = provider(client, "openai_compat", "Qoder")
    assert (
        client.patch(
            f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": qoder}
        ).status_code
        == 200
    )
    # (A turn before, which ends well on Local: it is known to have room.)
    wait_run(client, *begin(client, project_dir, content="hello"))
    web, build = teams_of(client)["Web app"], one_step(client, "Just build", "Coder")
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="always",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": build["id"]}],
    )
    # (Its lead, then its first Coder, are the user's to let open: always asked.)
    let_lead(client, cid)
    snap = until(client, cid, lambda s: any(a["status"] == "proposed" for a in s["agents"]))
    first = next(a for a in snap["agents"] if a["status"] == "proposed")
    assert client.post(f"/api/agents/{first['id']}/approve").status_code == 200
    snap = until(client, cid, asked)
    card = asked(snap)
    # (Local names no model of its own: its server's.)
    assert card["question"] == (
        "Web app: Coder can't run on Qoder (its limit is reached). Run Just build on Local?"
    )
    assert card["options"] == ["Run there", "Skip", "Stop"]
    answer(client, card, "Run there")
    snap = until(client, cid, over)
    # The user's yes was the card's: the second Coder is not asked about again, and is on record
    # as their choice.
    second = next(a for a in snap["agents"] if a["name"] == "Coder 2")
    assert (second["provider_name"], second["chosen"], second["status"]) == (
        "Local",
        True,
        "completed",
    )
    assert second["chosen_why"] == (
        "the user's choice: it could not run on Qoder (its limit is reached)"
    )
    assert 'KOLONİ opens it on "Local", as the user chose' in by_call(snap)[1][1]
    assert row(wait_run(client, cid, run_id))["status"] == "done"


def test_a_recipe_that_cannot_run_any_more_is_refused_as_it_starts(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {"Lead": opens(LEAD), LEAD: [spawn("Coder", "build it"), text("could not")]}
    )
    web = teams_of(client)["Web app"]
    helper = client.post("/api/roles", json={"name": "Helper", "tools": ["read_file"]}, headers=OWN)
    recipe = one_step(client, "Old one", "Helper")
    # Who names a role by its name: deleted since, the recipe names none.
    assert client.delete(f"/api/roles/{helper.json()['id']}", headers=OWN).status_code == 204
    cid, run_id = manual(client, project_dir, (web, recipe))
    snap = wait_run(client, cid, run_id)
    ((status, said),) = by_call(snap)
    assert status == "failed" and "Old one" in said and "“Helper” is no role here" in said
    assert [a["role_name"] for a in snap["agents"]] == ["Lead"]


def test_a_row_running_when_koloni_restarted_says_so(tmp_path):
    db = tmp_path / "r.db"
    upgrade_db(db)
    factory = make_session_factory(make_engine(db))
    seed(factory, tmp_path)
    with factory() as s:
        s.add(Team(id="t", name="Art"))
        s.flush()
        s.add_all(
            [
                ConversationTeam(
                    id="going",
                    conversation_id="c",
                    team_id="t",
                    picked_by="user",
                    position=0,
                    state={"run_id": "r1", "status": "running", "at": "build", "why": None},
                ),
                ConversationTeam(
                    id="over",
                    conversation_id="c",
                    team_id="t",
                    picked_by="user",
                    position=1,
                    state={"run_id": "r3", "status": "in", "at": "end", "why": None},
                ),
            ]
        )
        s.commit()
    recover_interrupted(factory)
    with factory() as s:
        states = {
            r.id: (r.state["status"], r.state["why"], r.state["at"])
            for r in s.query(ConversationTeam)
        }
    assert states == {
        "going": ("interrupted", "Interrupted by a server restart", "build"),
        "over": ("in", None, "end"),
    }


@pytest.mark.parametrize("user", [False, True])
def test_ask_the_orchestrator_is_the_leads_question_the_orchestrator_answers_or_asks_the_user(
    make_client, wait_run, project_dir, user
):
    """k-soru-2: no card of KOLONİ's at a step marked Ask the Orchestrator - its lead asks the
    Orchestrator, which approves from the user's words (`user` False) or asks the user with its
    own question and passes their word on (`user` True)."""
    from app.db.models import ConversationTeam
    from tests.test_question_to_orchestrator import ask as orchestrator_asks
    from tests.test_question_to_orchestrator import when

    held: dict = {}

    def asking() -> bool:
        """The row shows Write the spec as asking the Orchestrator (`state["asks"]`)."""
        with held["client"].app.state.session_factory() as session:
            state = session.query(ConversationTeam).one().state or {}
        return any(s["id"] == "spec" and s.get("asks") for s in state.get("steps", []))

    asks_user = [orchestrator_asks("Is the spec good enough?", ("Yes", "No"), id="lq")]
    said = "Yes - the user approves." if user else "Approved - go on."
    client, _model = make_client(
        {
            "Lead": [
                spawn(LEAD, "the user's message", "l1"),
                *(asks_user if user else []),
                # (answered once the strip shows the step asking: the question is open till then)
                when(asking, approves(words=said)),
                text("its lead goes on"),
                text("its lead reports"),
            ],
            LEAD: [
                spawn("Spec writer", "write the spec", "s1"),
                asks_approval(),
                spawn("Coder", "build it", "c1"),
                text("done"),
            ],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    held["client"] = client
    recipe = made(
        client,
        "Spec first",
        graph(
            [
                part("spec", "Write the spec", {"role": "Spec writer"}, ask_me=True),
                part("build", "Build it", {"role": "Coder"}),
            ],
            [("start", "spec"), ("spec", "build"), ("build", "end")],
        ),
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
    )
    if user:  # (the card is the Orchestrator's own question - the lead's is with it)
        card = asked(until(client, cid, asked))
        assert (card["question"], card["leave"]) == ("Is the spec good enough?", False)
        answer(client, card, "Yes")
    snap = wait_run(client, cid, run_id, timeout=10)
    assert [q["question"] for q in snap["questions"]] == (
        ["Is the spec good enough?"] if user else []
    )
    asked_it = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "a1")
    assert asked_it["result"] == LEAD_ANSWER.format(answer=quoted(said))
    assert (project_dir / "a.py").exists() and row(snap)["status"] == "done"
    # (the next part's roles opened: the step no longer shows as asking)
    assert not [s["id"] for s in row(snap)["steps"] if s["asks"]], row(snap)["steps"]


def test_ask_the_orchestrator_not_approved_its_step_is_done_again(
    make_client, wait_run, project_dir
):
    """k-soru-2: the row moved on as the step's agents ended - the Orchestrator's "not approved"
    has its lead open the step's role again (outside the team too, as the step's was), as the
    row's agent in no step, then go on."""
    client, _model = make_client(
        {
            "Lead": [
                spawn(LEAD, "the user's message", "l1"),
                approves(words="Not approved: write the spec again, shorter."),
                text("its lead goes on"),
                text("its lead reports"),
            ],
            LEAD: [
                spawn("Spec writer", "write the spec", "s1"),
                asks_approval(),
                spawn("Spec writer", "write the spec again, shorter", "s2"),
                spawn("Coder", "build it", "c1"),
                text("done"),
            ],
            "Spec writer": [text("the spec")],
            "Spec writer 2": [text("the shorter spec")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    recipe = made(
        client,
        "Spec first",
        graph(
            [
                part("spec", "Write the spec", {"role": "Spec writer"}, ask_me=True),
                part("build", "Build it", {"role": "Coder"}),
            ],
            [("start", "spec"), ("spec", "build"), ("build", "end")],
        ),
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
    )
    snap = wait_run(client, cid, run_id, timeout=20)
    again = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "s2")
    assert again["status"] == "succeeded", again["result"]
    assert (row(snap)["status"], strip(row(snap))) == (
        "done",
        [("spec", "done", 0), ("build", "done", 0), ("end", "done", 0)],
    ), row(snap)
    assert snap["questions"] == [] and (project_dir / "a.py").exists()


def test_at_full_auto_a_failed_step_is_tried_once_more_then_skipped_with_no_card(
    make_client, wait_run, project_dir
):
    """K-fullauto-sorma 2: KOLONİ's own word, said to the Lead; Stop stays the user's."""
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [
                spawn("Coder", "build", "c1"),
                spawn("Coder", "build again", "c2"),
                text("done"),
            ],
            "Coder": [RuntimeError("its model broke")],
            "Coder 2": [RuntimeError("broke again")],
        }
    )
    web, build = teams_of(client)["Web app"], one_step(client, "Just build", "Coder")
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": build["id"]}],
    )
    snap = wait_run(client, cid, run_id, timeout=10)
    assert snap["questions"] == []
    first, second = by_call(snap)[1:]  # (the lead's: the Orchestrator's opened it)
    assert (
        "KOLONİ's word on" in first[1]
        and ": Try again." in first[1]
        and "Open Coder again" in first[1]
    )
    assert ": Skip." in second[1] and row(snap)["status"] == "done"  # (K-r144: nothing to take in)


def test_a_lead_that_reports_mid_recipe_ends_the_row_with_its_step_left_and_keeps_its_work(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [
                spawn("Coder", "build"),
                text("I stop here"),
                text("still here"),
                text("no tester"),
            ],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    two = made(
        client,
        "Build then test",
        graph(
            [
                part("build", "Build it", {"role": "Coder"}),
                part("test", "Test it", {"role": "Tester"}),
            ],
            [("start", "build"), ("build", "test"), ("test", "end")],
        ),
    )
    cid, run_id = manual(client, project_dir, (web, two))
    snap = wait_run(client, cid, run_id)
    # B-83: its answer was no end while Test it was left - told, an answer with no call is its why.
    told = "Not the end yet: the Build then test recipe's next step is Test it (Tester): open it with spawn_agent"
    calls = model.calls_of[LEAD]
    assert (
        len(calls) == 3 and told in str(calls[2][-1]) and calls[2][-2]["content"] == "I stop here"
    )
    # (k-tarif-3: its lead reported, told twice what was left - the row's end, Test it left out;
    # before, "stopped", "<lead> ended before its end: Test it was not run as a step".)
    assert (row(snap)["status"], row(snap)["why"]) == ("done", "Test it was not run as a step")
    assert [s["state"] for s in row(snap)["steps"]] == ["done", "skipped", "done"]
    # What it made: no git here - its lead worked in the project itself (T2), no card. (In a
    # repository it waits on the lead's branch card: `test_recipe_branch`.)
    assert (project_dir / "a.py").exists() and snap["merges"] == []


def test_the_ready_feature_recipe_runs_to_its_end_on_a_default_chat(
    make_client, wait_run, project_dir
):
    # (T3, 0195: Write the spec, Build it, UI review - its loop back once: 5 agents. Before, its
    # four reviews at once each round opened 11. The Lead approves itself: no "Reviewer 3" for an
    # Approve step, batch-16.)
    client, _model = make_client(
        {
            "Lead": [*opens(LEAD)[:1], approves(), text("goes on"), *opens(LEAD)[1:]],
            LEAD: [
                spawn("Spec writer", "write the spec", "s1"),
                asks_approval(),  # (its Write the spec is marked Ask the Orchestrator)
                spawn("Coder", "build", "c1"),
                spawn("UI designer", "review", "u1"),
                step(
                    call(
                        "spawn_agent",
                        {"role": "Coder", "task": "fix", "findings_from": "UI designer"},
                        "c2",
                    )
                ),
                spawn("UI designer", "review", "u2"),
                text("all done"),
            ],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("greet.py", "print('Helo')\n")), text("built")],
            "Coder 2": [step(write("greet.py", "print('Hello')\n", id="w2")), text("fixed")],
            "UI designer": [text(FOUND)],
            "UI designer 2": [text(NONE)],
        }
    )
    web, feature = teams_of(client)["Web app"], recipe_named(client, "Feature")
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": feature["id"]}],
    )
    assert client.get("/api/settings").json()["spawn_max_agents"] == 6
    snap = until(client, cid, over, timeout=10)
    assert len(snap["agents"]) == 7 and not [c for c in by_call(snap) if c[0] == "failed"]
    assert [s["id"] for s in row(snap)["steps"]] == ["spec", "build", "ui", "end"]
    snap = wait_run(client, cid, run_id)
    assert (project_dir / "greet.py").read_bytes() == b"print('Hello')\n" and row(snap)[
        "status"
    ] == "done"
    # (R116: the review that sent the work back ran again too - its round, not only build's)
    assert [(s["id"], s["round"]) for s in row(snap)["steps"]] == [
        ("spec", 0),
        ("build", 1),
        ("ui", 1),
        ("end", 0),
    ]


def test_one_step_opens_what_it_draws_whatever_the_chats_limit(make_client, wait_run, project_dir):
    # (Slice 84e: the drawing sets the limit; the chat's is for agents outside a recipe.)
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [
                step(
                    call("spawn_agent", {"role": "Reviewer", "task": "review"}, "r1"),
                    call("spawn_agent", {"role": "Tester", "task": "test"}, "t1"),
                ),
                text("stopped"),
            ],
            "Reviewer": [text(NONE)],
            "Tester": checked(),
        }
    )
    web = teams_of(client)["Web app"]
    both = made(
        client,
        "Two at once",
        graph(
            [
                part(
                    "code", "Code review", {"role": "Reviewer"}, group="g", done_when="no_findings"
                ),
                part("tests", "Test it", {"role": "Tester"}, group="g", done_when="no_findings"),
            ],
            [("start", "g"), ("g", "end")],
            groups=[{"id": "g", "name": "Reviews"}],
        ),
    )
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        spawn_max_agents=1,
        teams=[{"team_id": web["id"], "recipe_id": both["id"]}],
    )
    snap = wait_run(client, cid, run_id)  # (K-r144: two reviews change no file - no card)
    assert not [said for status, said in by_call(snap) if status == "failed"]
    assert snap["questions"] == [] and row(snap)["status"] == "done"


# --- review round (84b-2) ---------------------------------------------------------------------


def two_steps(client):
    return made(
        client,
        "Build then test",
        graph(
            [
                part("build", "Build it", {"role": "Coder"}),
                part("test", "Test it", {"role": "Tester"}),
            ],
            [("start", "build"), ("build", "test"), ("test", "end")],
        ),
    )


def two_builds(client):
    """Two Coders at once: a step opens as many as it draws (slice 84e)."""
    return made(
        client,
        "Two builds",
        graph(
            [
                part("a", "Build a", {"role": "Coder"}, group="g"),
                part("b", "Build b", {"role": "Coder"}, group="g"),
            ],
            [("start", "g"), ("g", "end")],
            groups=[{"id": "g", "name": "Builds"}],
        ),
    )


def test_a_step_is_done_only_once_every_agent_of_it_has_finished(
    make_client, wait_run, project_dir, gate
):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "a"}, "c1"),
                    call("spawn_agent", {"role": "Coder", "task": "b"}, "c2"),
                ),
                text("done"),
            ],
            "Coder": [gate.step(text("built a"))],
            "Coder 2": [step(write("b.txt", "b\n")), text("built b")],  # (K-r144: work to take in)
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, two_builds(client)))
    gate.wait_partial()
    until(
        client,
        cid,
        lambda s: any(a["name"] == "Coder 2" and a["status"] == "completed" for a in s["agents"]),
    )
    snap = client.get(f"/api/conversations/{cid}").json()
    assert asked(snap) is None and row(snap)["status"] == "running"
    gate.release()
    assert row(wait_run(client, cid, run_id))["status"] == "done"


def test_a_teams_lead_has_its_own_roles_tools_and_its_agents_still_write(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Web app lead", "task": "the page"}, "l1"),
                    call("spawn_agent", {"role": "Docs lead", "task": "the words"}, "l2"),
                ),
                text("done"),
            ],
            "Web app lead": [spawn("Coder", "build a.py", "c"), text("web done")],
            "Docs lead": [spawn("Docs writer", "write b.md", "d"), text("docs done")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
            "Docs writer": [step(write("b.md", "b\n", id="w2")), text("written")],
        }
    )
    teams = teams_of(client)
    build, words = (
        one_step(client, "Just build", "Coder"),
        one_step(client, "Just write", "Docs writer"),
    )
    cid, run_id = manual(client, project_dir, (teams["Web app"], build), (teams["Docs"], words))
    snap = until(client, cid, over)
    lead = next(a for a in snap["agents"] if a["role_name"] == "Web app lead")
    assert "write_file" not in lead["tools"] and "run_command" not in lead["tools"]
    wait_run(client, cid, run_id)
    assert (project_dir / "a.py").exists() and (project_dir / "b.md").exists()


def test_a_recipe_deleted_mid_run_runs_on_as_it_started(make_client, wait_run, project_dir, gate):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [spawn("Coder", "build"), spawn("Tester", "test", "t"), text("done")],
            "Coder": [step(write("c.txt", "c\n")), gate.step(text("built"))],
            "Tester": [text("tested")],
        }
    )
    web, recipe = teams_of(client)["Web app"], two_steps(client)
    cid, run_id = manual(client, project_dir, (web, recipe))
    gate.wait_partial()
    assert client.delete(f"/api/recipes/{recipe['id']}", headers=OWN).status_code == 204
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert row(snap)["status"] == "done" and row(snap)["recipe"] == "Build then test"


def test_kolonis_own_try_again_opens_a_steps_agent_anew_within_what_it_draws(
    make_client, wait_run, project_dir
):
    # (Slice 84e: one that failed gives its place back. At Full auto nobody is asked: KOLONİ's own
    # Try again tells the lead, and its next open fits in what the run draws, 1 agent.)
    broke = RuntimeError("its model broke")
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [spawn("Coder", "a", "c1"), spawn("Coder", "b", "c2"), text("done")],
            "Coder": [broke],
            "Coder 2": [step(write("c.txt", "c\n")), text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    build = one_step(client, "Just build", "Coder")
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        spawn_max_agents=1,
        teams=[{"team_id": web["id"], "recipe_id": build["id"]}],
    )
    snap = wait_run(client, cid, run_id)
    calls = by_call(snap)[1:]
    assert [status for status, _ in calls] == ["failed", "succeeded"], calls
    assert ": Try again." in calls[0][1] and "Open Coder again" in calls[0][1], calls[0][1]
    assert snap["questions"] == []


def test_a_step_whose_role_is_off_is_refused_as_the_recipe_starts(
    make_client, wait_run, project_dir
):
    # (0.2.1: a failed step's Try again / Skip / Stop card went with Auto-edit - at Full auto it is
    # tried once more, then skipped, nobody asked; another word on a card of options stays refused,
    # test_a_signed_out_steps_card_takes_only_one_of_its_options)
    client2, _ = make_client(
        {"Lead": opens(LEAD), LEAD: [spawn("Helper", "help"), text("could not")]}
    )
    helper = client2.post(
        "/api/roles", json={"name": "Helper", "tools": ["read_file"]}, headers=OWN
    ).json()
    off = one_step(client2, "Off one", "Helper")
    assert (
        client2.patch(
            f"/api/roles/{helper['id']}", json={"enabled": False}, headers=OWN
        ).status_code
        == 200
    )
    cid, run_id = manual(client2, project_dir, (teams_of(client2)["Web app"], off))
    ((status, said),) = by_call(wait_run(client2, cid, run_id))
    assert status == "failed" and "no role that is on" in said


def test_a_declined_agent_does_not_use_up_its_step(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [spawn("Coder", "a", "c1"), spawn("Coder", "b", "c2"), text("done")],
            "Coder 2": [step(write("c.txt", "c\n")), text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    build = one_step(client, "Just build", "Coder")
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="always",
        teams_mode="manual",
        spawn_max_agents=1,
        teams=[{"team_id": web["id"], "recipe_id": build["id"]}],
    )
    let_lead(client, cid)
    first = until(client, cid, lambda s: any(a["status"] == "proposed" for a in s["agents"]))
    proposed = next(a for a in first["agents"] if a["status"] == "proposed")
    assert client.post(f"/api/agents/{proposed['id']}/reject", headers=OWN).status_code == 200
    second = until(
        client,
        cid,
        lambda s: [
            a for a in s["agents"] if a["status"] == "proposed" and a["id"] != proposed["id"]
        ],
    )
    nxt = next(
        a for a in second["agents"] if a["status"] == "proposed" and a["id"] != proposed["id"]
    )
    assert client.post(f"/api/agents/{nxt['id']}/approve", headers=OWN).status_code == 200
    assert row(wait_run(client, cid, run_id))["status"] == "done"


# --- second review round (84b-2) --------------------------------------------------------------


def test_a_step_agents_own_helpers_are_held_to_the_chats_limit_per_agent(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [spawn("Coder", "build"), text("done")],
            "Coder": [
                step(
                    *(
                        call("spawn_agent", {"role": "Coder", "task": f"part {i}"}, f"n{i}")
                        for i in range(4)
                    )
                ),
                text("built"),
            ],
            **{f"Coder {i}": [text("part done")] for i in range(2, 6)},
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        spawn_max_agents=1,
        teams=[{"team_id": web["id"], "recipe_id": one_step(client, "Just build", "Coder")["id"]}],
    )
    snap = until(client, cid, lambda s: asked(s) or s["runs"][0]["status"] != "running", timeout=10)
    opened = [
        c for c in by_call(snap)[2:] if c[0] != "failed"
    ]  # (after the lead's and its Coder's)
    if asked(snap):
        answer(client, asked(snap), "Ask for changes")
    wait_run(client, cid, run_id, timeout=10)
    assert len(opened) <= 1


def pair(client, name, roles=("Coder", "Debugger"), **more):
    """The team Pair, whose one stage holds two roles of a kind: one place, which two agents may
    work at (slice 84e: a step draws each role of a team's stages) - and a one-step recipe by it
    (`name` None: none)."""
    team = client.post("/api/teams", json={"name": "Pair"}, headers=OWN).json()
    for role in client.get("/api/roles").json():
        if role["name"] in roles:
            assert (
                client.patch(
                    f"/api/roles/{role['id']}",
                    json={"teams": [*role["teams"], team["id"]]},
                    headers=OWN,
                ).status_code
                == 200
            )
    return name and made(
        client,
        name,
        graph([part("do", "Build", {"team": "Pair"}, **more)], [("start", "do"), ("do", "end")]),
    )


def test_a_declined_agent_does_not_leave_a_finished_step_waiting(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "a"}, "c1"),
                    call("spawn_agent", {"role": "Coder", "task": "b"}, "c2"),
                ),
                text("done"),
            ],
            "Coder": [step(write("a.py", "a\n")), text("built a")],
            "Coder 2": [text("built b")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="always",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": pair(client, "Just build")["id"]}],
    )
    let_lead(client, cid)
    snap = until(
        client, cid, lambda s: len([a for a in s["agents"] if a["status"] == "proposed"]) == 2
    )
    first, second = sorted(
        (a for a in snap["agents"] if a["status"] == "proposed"), key=lambda a: a["name"]
    )
    assert client.post(f"/api/agents/{first['id']}/approve", headers=OWN).status_code == 200
    until(
        client,
        cid,
        lambda s: any(a["id"] == first["id"] and a["status"] == "completed" for a in s["agents"]),
    )
    assert client.post(f"/api/agents/{second['id']}/reject", headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=10)  # (the step done: the turn ends - T2)
    assert row(snap)["status"] == "done", row(snap)


def test_an_extra_agents_failure_does_not_fail_a_step_another_filled(
    make_client, wait_run, project_dir, gate
):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "a"}, "c1"),
                    call("spawn_agent", {"role": "Coder", "task": "b"}, "c2"),
                ),
                text("done"),
            ],
            "Coder": [
                gate.step(step(call("read_file", {"path": "hello.py"}, "rd"))),
                RuntimeError("its model broke"),
            ],
            "Coder 2": [text("built b")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, pair(client, "Build or stop", if_fails="stop")))
    until(
        client,
        cid,
        lambda s: any(a["name"] == "Coder 2" and a["status"] == "completed" for a in s["agents"]),
    )
    gate.release()
    snap = wait_run(client, cid, run_id, timeout=10)
    assert row(snap)["status"] != "failed"


# --- third review round (84b-2) ---------------------------------------------------------------


# (The spec's step done with one agent declined, the lead's end at Build it, which nobody opened -
# T1's lead names no step there: "<lead> ended before its end". Its Ask the Orchestrator asks no
# card of the user's since k-soru-2: the lead's own question, which this lead does not ask.)
def test_a_step_done_beside_a_declined_agent_goes_on_with_no_card(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [
                step(
                    call("spawn_agent", {"role": "Spec writer", "task": "a"}, "s1"),
                    call("spawn_agent", {"role": "Spec writer", "task": "b"}, "s2"),
                ),
                text("done"),
            ],
            "Spec writer": [text("spec a")],
            "Spec writer 2": [text("spec b")],
        }
    )
    web = teams_of(client)["Web app"]
    pair(client, None, ("Spec writer", "Translator"))
    two = made(
        client,
        "Spec then build",
        graph(
            [
                part("spec", "Write the spec", {"team": "Pair"}, ask_me=True),
                part("build", "Build it", {"role": "Coder"}),
            ],
            [("start", "spec"), ("spec", "build"), ("build", "end")],
        ),
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="always",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": two["id"]}],
    )
    let_lead(client, cid)
    snap = until(
        client, cid, lambda s: len([a for a in s["agents"] if a["status"] == "proposed"]) == 2
    )
    first, second = sorted(
        (a for a in snap["agents"] if a["status"] == "proposed"), key=lambda a: a["name"]
    )
    assert client.post(f"/api/agents/{first['id']}/approve", headers=OWN).status_code == 200
    until(
        client,
        cid,
        lambda s: any(a["id"] == first["id"] and a["status"] == "completed" for a in s["agents"]),
    )
    assert client.post(f"/api/agents/{second['id']}/reject", headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=10)
    assert f"{LEAD} ended before its end" in (row(snap)["why"] or "")
    assert strip(row(snap))[0] == ("spec", "done", 0), row(snap)
    assert not [q for q in snap["questions"] if q["leave"]]


def test_a_teams_lead_opens_no_more_planners_than_the_chat_allows(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [
                step(
                    call("spawn_agent", {"role": "Web app lead", "task": "the page"}, "l1"),
                    call("spawn_agent", {"role": "Docs lead", "task": "the words"}, "l2"),
                ),
                text("done"),
            ],
            "Web app lead": [
                step(
                    *(
                        call("spawn_agent", {"role": "Planner", "task": f"plan {i}"}, f"p{i}")
                        for i in range(4)
                    )
                ),
                text("web done"),
            ],
            "Docs lead": [text("docs done")],
            **{n: [text("a plan")] for n in ("Planner", "Planner 2", "Planner 3", "Planner 4")},
        }
    )
    teams = teams_of(client)
    build, words = (
        one_step(client, "Just build", "Coder"),
        one_step(client, "Just write", "Docs writer"),
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        spawn_max_agents=1,
        teams=[
            {"team_id": teams["Web app"]["id"], "recipe_id": build["id"]},
            {"team_id": teams["Docs"]["id"], "recipe_id": words["id"]},
        ],
    )
    snap = wait_run(client, cid, run_id, timeout=15)
    assert len([a for a in snap["agents"] if a["role_name"] == "Planner"]) <= 1


@pytest.mark.parametrize("two_teams", [False, True])
def test_a_step_agent_may_open_a_helper_with_one_team_or_two_and_no_more_below(
    make_client, wait_run, project_dir, two_teams
):
    # K-takim-kat: beside another team the levels are counted from the team's lead, its team's
    # own Lead there - at the chat's default of 2, a helper's helper is refused either way.
    leads = (
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Web app lead", "task": "the page"}, "l1"),
                    call("spawn_agent", {"role": "Docs lead", "task": "the words"}, "l2"),
                ),
                text("both done"),
            ],
            "Web app lead": [spawn("Coder", "build", "c"), text("web done")],
            "Docs lead": [spawn("Docs writer", "write", "d"), text("docs done")],
            "Docs writer": [text("written")],
        }
        if two_teams
        else {"Lead": opens(LEAD), LEAD: [spawn("Coder", "build", "c"), text("done")]}
    )
    client, _model = make_client(
        {
            **leads,
            "Coder": [spawn("Coder", "help", "h1"), text("built")],
            "Coder 2": [spawn("Coder", "help more", "h2"), text("helped")],
        }
    )
    teams = teams_of(client)
    rows = [(teams["Web app"], one_step(client, "Just build", "Coder"))]
    if two_teams:
        rows.append((teams["Docs"], one_step(client, "Just write", "Docs writer")))
    cid, run_id = manual(client, project_dir, *rows)

    snap = wait_run(client, cid, run_id)
    depth = {
        a["role_name"] if a["role_name"] != "Coder" else a["name"]: a["depth"]
        for a in snap["agents"]
    }
    base = 1  # (from its team's lead: one team or two)
    assert (depth["Coder"], depth["Coder 2"]) == (base + 1, base + 2)
    assert "Coder 3" not in depth
    helped = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "h2")
    assert helped["status"] == "failed" and "depth limit" in helped["result"]


def test_a_discussion_beside_another_team_opens_members_by_the_levels_from_the_teams_lead(
    make_client, wait_run, project_dir
):
    # K-takim-kat, as for spawn_agent: the step's agent (a level below its team's lead) may open
    # a member; its helper (two below) may not.
    client, _model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Web app lead", "task": "the plan"}, "l1"),
                    call("spawn_agent", {"role": "Docs lead", "task": "the words"}, "l2"),
                ),
                text("both done"),
            ],
            "Web app lead": [spawn("Planner", "plan", "p"), text("web done")],
            "Docs lead": [spawn("Docs writer", "write", "d"), text("docs done")],
            "Docs writer": [text("written")],
            "Planner": [
                discuss("How to plan it?", ["Reviewer"], rounds=1, id="d1"),
                text("Short."),
                spawn("Planner", "help", "h1"),
                text("planned"),
            ],
            "Reviewer": [text("Fine.")],
            "Planner 2": [discuss("And more?", ["Tester"], rounds=1, id="d2"), text("helped")],
        }
    )
    teams = teams_of(client)
    # (The Lead picks: any role may be asked into the step's discussion.)
    plan = made(
        client,
        "Just plan",
        graph([part("do", "Plan", {"lead": True})], [("start", "do"), ("do", "end")]),
    )
    cid, run_id = manual(
        client,
        project_dir,
        (teams["Web app"], plan),
        (teams["Docs"], one_step(client, "Just write", "Docs writer")),
    )

    snap = wait_run(client, cid, run_id)
    calls = {t["provider_call_id"]: t for t in snap["tool_calls"] if t["name"] == "discuss"}
    assert calls["d1"]["status"] == "succeeded", calls["d1"]["result"]
    assert calls["d2"]["status"] == "failed" and "depth limit" in calls["d2"]["result"]
    depth = {a["name"]: a["depth"] for a in snap["agents"]}
    assert (depth["Planner"], depth["Reviewer"], depth["Planner 2"]) == (2, 3, 3)
    assert "Tester" not in depth


def test_the_ready_quality_check_recipe_runs_the_tests_then_two_reviews_at_once_and_no_ui_designer(
    make_client, wait_run, project_dir
):
    # B-172 (the user's): Review only, Quality's default, called a UI designer - not in Quality - and
    # never its Tester. Quality check, its default now: its Tester, then its Reviewer and Security
    # reviewer at once.
    reviewers = ("Reviewer", "Security reviewer")
    client, _model = make_client(
        {
            "Lead": opens("Quality lead"),
            "Quality lead": [
                spawn("Tester", "run the tests", "t1"),
                step(
                    *(
                        call("spawn_agent", {"role": role, "task": "review"}, f"r{at}")
                        for at, role in enumerate(reviewers)
                    )
                ),
                text("all checked"),
            ],
            "Tester": checked(),
            **{role: [text(NONE)] for role in reviewers},
        }
    )
    quality = teams_of(client)["Quality"]
    assert quality["default_recipe_id"] == recipe_named(client, "Quality check")["id"]
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": quality["id"], "recipe_id": None}],
    )
    snap = wait_run(client, cid, run_id)
    assert not [c for c in by_call(snap) if c[0] == "failed"]
    # (The two reviews open at once: they can share a timestamp, and their order is then their ids'.)
    first, *others = [a["role_name"] for a in snap["agents"] if a["depth"] == 2]
    assert (first, sorted(others)) == ("Tester", sorted(reviewers))
    # (0102: the tests passed - its Debugger, which runs only on a problem found, was never opened.)
    assert strip(row(snap)) == [
        ("test", "done", 0),
        ("fix", "skipped", 0),
        ("reviews", "done", 0),
        ("end", "done", 0),
    ]
    assert [s["unmet"] for s in row(snap)["steps"]] == [None, "no problem found", None, None]
    assert "Skipped, no problem found: Find and fix the cause." in by_call(snap)[1][1]
    assert row(snap)["status"] == "done"


def build_review_ship(client):
    return made(
        client,
        "Build review ship",
        graph(
            [
                part("build", "Build it", {"role": "Coder"}),
                part("review", "Code review", {"role": "Reviewer"}, done_when="no_findings"),
                part("ship", "Ship it", {"role": "Tester"}),
            ],
            [("start", "build"), ("build", "review"), ("review", "ship"), ("ship", "end")],
            loops=[{"from": "review", "to": "build", "rounds": 1}],
        ),
    )


def reviews_at_once(client):
    return made(
        client,
        "Reviews at once",
        graph(
            [
                part(
                    "code", "Code review", {"role": "Reviewer"}, group="g", done_when="no_findings"
                ),
                part("tests", "Test it", {"role": "Tester"}, group="g", done_when="no_findings"),
            ],
            [("start", "g"), ("g", "end")],
            groups=[{"id": "g", "name": "All at once"}],
        ),
    )


def run_of(drawn, picks=("Coder", "Reviewer")):
    from app.shapes.schemas import RecipeGraph, WhoRole
    from app.teams import recipe_run

    def who(one):
        return [(one.who.role,)] if isinstance(one.who, WhoRole) else [picks]

    return recipe_run.begin(RecipeGraph.model_validate(drawn), "r", "x", who)
