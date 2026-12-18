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
- "Ask me" on a step: KOLONİ's question card ("Go on" / "Stop") in the spawn call that finished
  it. At its end the lead's work waits on its branch card (T2; in this module take_in is off: it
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

from app.agent import recover_interrupted
from app.db.models import ConversationTeam, Team
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.llm.model_client import ModelUnavailable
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
from tests.turn_helpers import HeldClock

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


def strip(state):
    return [(s["id"], s["state"], s["round"]) for s in state["steps"]]


def test_one_team_runs_its_recipe_step_by_step_and_its_work_waits_for_take_in(
    make_client, wait_run, project_dir
):
    # T1 (`k-tarif-lider`): the team's lead runs it, one team in the chat too.
    client, model = make_client(
        {
            "Lead": [spawn("Web app lead", "the user's message", "l1"), text("its lead reports")],
            "Web app lead": [
                spawn("Spec writer", "write the spec", "s1"),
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

    # The spec's "ask me": KOLONİ's card in the call that finished it.
    snap = until(client, cid, asked)
    card = asked(snap)
    assert (
        "Write the spec" in card["question"]
        and card["options"] == ["Go on", "Ask for changes", "Stop"]
        and card["leave"]
    )
    assert strip(row(snap))[:2] == [("spec", "now", 0), ("build", "next", 0)]
    # The step's roles open whatever team they are in: Spec writer is in no Web app stage. (A later
    # step's Tester was refused here until k-tarif: `test_r146` opens one outside its step.)
    offered = next(  # (the lead's first step: the Orchestrator's opened it)
        t["function"] for t in model.tool_args[1] if t["function"]["name"] == "spawn_agent"
    )
    assert "Spec writer" in offered["description"]
    answer(client, card, "Go on")

    # (T2: no Ready for you card - in this module take_in is off, and the lead's work goes in by
    # 0.1.13's way in at its end; the findings its one round left stay the row's why.)
    snap = wait_run(client, cid, run_id)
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


def test_beside_two_led_teams_the_chats_teams_still_hold_the_orchestrator_not_the_recipe(
    make_client, wait_run, project_dir
):
    # (k-tarif: no step door - the Orchestrator was held to the teams' leads while their recipes
    # ran. A role in no chosen team is still refused, by the chat's teams; a team's role it opens
    # itself opens, its own, in no team's row.)
    client, _model = make_client(
        {
            "Lead": [
                spawn("Data analyst", "look at the numbers", "a0"),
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
    snap = wait_run(client, cid, run_id)
    refused, opened = by_call(snap)[:2]
    assert refused[0] == "failed", refused
    assert (
        "the Data analyst role is neither in nor the lead of any of this chat's teams"
        in (refused[1])
    ), refused
    assert opened[0] == "succeeded", opened
    ids = {a["name"]: a["id"] for a in snap["agents"]}
    assert ids["Coder"] not in row(snap, 0)["agents"] + row(snap, 1)["agents"]
    assert [row(snap, 0)["status"], row(snap, 1)["status"]] == ["done", "done"]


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


def test_at_full_auto_the_lead_answers_ask_me_and_the_work_goes_in_by_itself(
    make_client, wait_run, project_dir
):
    """K-fullauto-sorma 2: the Ask me card is the Lead's at once (its reason on record); the end
    asks nobody."""
    from tests.test_lead_decides import says

    client, _model = make_client(
        {
            # (the card is the Orchestrator's to answer at Full auto, its lead's call waiting)
            "Lead": [spawn(LEAD, "the user's message", "l1"), says("Go on", "The spec covers it.")]
            + opens(LEAD)[1:],
            LEAD: [
                spawn("Spec writer", "write the spec", "s1"),
                spawn("Coder", "build it", "c1"),
                text("done"),
            ],
            "Spec writer": [text("the spec")],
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
    snap = wait_run(client, cid, run_id, timeout=10)
    (card,) = snap["questions"]
    assert "Write the spec" in card["question"] and card["leave"]
    assert (card["answer"], card["lead_why"]) == ("Go on", "The spec covers it.")
    assert (project_dir / "a.py").exists() and row(snap)["status"] == "done"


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


def test_a_turn_that_ends_mid_recipe_stops_the_row_where_it_was_and_keeps_its_work(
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
    assert (row(snap)["status"], row(snap)["why"]) == (
        "stopped",
        f"{LEAD} ended before its end: Test it was not run as a step",
    )
    assert [s["state"] for s in row(snap)["steps"]] == ["done", "skipped", "next"]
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
            "Lead": opens(LEAD),
            LEAD: [
                spawn("Spec writer", "write the spec", "s1"),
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
    answer(client, asked(until(client, cid, asked)), "Go on")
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


def test_stop_answers_the_card_its_step_waits_on(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: [spawn("Coder", "build"), text("done")],
            "Coder": [text("built")],
        }
    )
    # (0.2.1: a failed step's card is KOLONİ's own word at Full auto, the one level - the card the
    # step waits on is its Ask me, the Orchestrator's at once: its clock held, it waits for the user)
    client.app.state.runner.call_later = HeldClock()
    web = teams_of(client)["Web app"]
    build = made(
        client,
        "Just build",
        graph(
            [part("do", "Just build", {"role": "Coder"}, ask_me=True)],
            [("start", "do"), ("do", "end")],
        ),
    )
    cid, run_id = manual(client, project_dir, (web, build))
    until(client, cid, asked)
    assert (
        client.post(f"/api/conversations/{cid}/teams/{web['id']}/stop", headers=OWN).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id)
    assert row(snap)["status"] == "stopped" and not [
        q for q in snap["questions"] if q["status"] == "pending"
    ]


# --- third review round (84b-2) ---------------------------------------------------------------


# (Go on: the spec's step done, the lead's end at Build it, which nobody opened - T1's lead names no
# step there: "<lead> ended before its end".)
@pytest.mark.parametrize(
    ("word", "then"), [("Go on", f"{LEAD} ended before its end"), ("Stop", "Stopped by you")]
)
def test_the_word_on_a_card_in_a_declined_agents_call_is_heard(
    make_client, wait_run, project_dir, word, then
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
    answer(client, asked(until(client, cid, asked)), word)
    snap = wait_run(client, cid, run_id, timeout=10)
    assert then in (row(snap)["why"] or "")
    if word == "Go on":
        assert strip(row(snap))[0] == ("spec", "done", 0), row(snap)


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


def build_then_review(client):
    return made(
        client,
        "Build then review",
        graph(
            [
                part("build", "Build it", {"role": "Coder"}),
                part("review", "Code review", {"role": "Reviewer"}, done_when="no_findings"),
            ],
            [("start", "build"), ("build", "review"), ("review", "end")],
            loops=[{"from": "review", "to": "build", "rounds": 1}],
        ),
    )


def test_a_review_that_found_nothing_and_wrote_no_checked_line_passes_its_record_is_told(
    make_client, wait_run, project_dir
):
    # k-tarif (block 11): a review with no `Checked:` line was a blocking finding ("no pass") and
    # sent the recipe back along its loop. Now it is no finding: the lead reads its report and the
    # "What it did" line KOLONİ adds from its record, and judges - the recipe goes on.
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("its lead reports")],
            LEAD: [
                spawn("Coder", "build greet.py", "c1"),
                spawn("Reviewer", "review it", "r1"),
                text("all done"),
            ],
            "Coder": [step(write("greet.py", "print('Hello')\n")), text("built")],
            "Reviewer": [
                step(call("read_file", {"path": "greet.py"}, "rd")),
                text("Looks fine.\n\nFindings: none"),
            ],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, build_then_review(client)))
    snap = wait_run(client, cid, run_id)
    reviewer = next(a for a in snap["agents"] if a["role_name"] == "Reviewer")
    assert reviewer["findings"] == []
    assert strip(row(snap)) == [("build", "done", 0), ("review", "done", 0), ("end", "done", 0)]
    assert [a["role_name"] for a in snap["agents"]].count("Coder") == 1  # (not sent back)
    said = by_call(snap)[-1][1]  # (the lead's spawn of the Reviewer)
    assert "What it did" in said and "no pass" not in said, said


def test_a_leads_step_agents_do_not_use_up_the_limit_on_its_agents_of_no_step(
    make_client, wait_run, project_dir
):
    # (k-tarif: a lead's Coder at Build it counted against "sub-agents per turn" for its agents
    # the steps do not name, so in a longer recipe the freedom to open another role went.)
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("its lead reports")],
            LEAD: [
                spawn("Coder", "build greet.py", "c1"),
                spawn("Debugger", "look at a flaky line", "x1"),
                spawn("Debugger", "look at another", "x2"),
                spawn("Reviewer", "review it", "r1"),
                text("all done"),
            ],
            "Coder": [step(write("greet.py", "print('Hello')\n")), text("built")],
            "Debugger": [text("looked")],
            "Reviewer": [text(NONE)],
        }
    )
    web = teams_of(client)["Web app"]
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        spawn_max_agents=1,
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": build_then_review(client)["id"]}],
    )
    snap = wait_run(client, cid, run_id)
    calls = by_call(snap)[1:]  # (the lead's)
    assert [status for status, _ in calls] == ["succeeded", "succeeded", "failed", "succeeded"]
    assert "limit of 1 sub-agents per agent" in calls[2][1], calls[2]
    assert row(snap)["status"] == "done", row(snap)
