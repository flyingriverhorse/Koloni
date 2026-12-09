"""What a recipe step of Candidates (`who: {candidates, most, target?, models?}`, rounds as a loop
`{from: X, to: X, rounds}`) does today, pinned before its code moves into a module of its own and
before its rules grow (0.1.12 part 5: S0b). Only what the other Candidates tests leave open:
where it is refused, that a recipe file of it reads and is saved back as it was, that a
round's note reaches a later turn's team lead, and what the real pick does where the recipe's copy
changed the winner's file meanwhile. The texts asserted are the stored and said ones, written out
here - not imported - so a change of them is seen."""

import json

import pytest
from sqlalchemy import select

from app.db.models import Agent, BoardPost, FileChange, Recipe
from app.teams import evolve
from app.teams.board import FOR_TEAM
from tests.conftest import Gate
from tests.test_backlog import setup
from tests.test_backlog_auto import worked
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_handoff import brief_of
from tests.test_notebook_teams_scenarios import two_teams
from tests.test_parallel import until
from tests.test_recipe_branches import spawns
from tests.test_recipe_evolve_scenarios import MEASURE, ONE, SCRIPT, TWO, scripts, started
from tests.test_recipe_run_scenarios import made, row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import spawn, step
from tests.test_take_in_scenarios import needs_git, repository
from tests.test_topic_scenarios import turn
from tests.test_topics import db

OWN = {"Origin": "http://127.0.0.1:8790"}
# What a candidates step is refused with where nobody watches (`CANDIDATES_WATCHED`), as said.
REFUSED = (
    "Build it: candidates need the user watching and the recipe's own copy - not in a job while "
    "the user is away or a turn on a branch of its own"
)


# --- a To-do task's turn ------------------------------------------------------------------------


def todo_turn(client, folder, measure=None):
    """A To-do task "Try it" done in a chat of `folder` whose one team row runs the candidates
    recipe `ONE` (two Coders), at Full auto - started (`worked` waits for its first turn). The
    chat's id and the project's."""
    pid, (task,) = setup(client, folder, "Try it")
    if measure:
        (folder / "measure.py").write_text(SCRIPT, encoding="utf-8")
        set_ = client.patch(f"/api/projects/{pid}", json={"measure_command": measure}, headers=OWN)
        assert set_.status_code == 200, set_.text
    tries = made(client, "Tries", ONE)
    cid = client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()["id"]
    changed = client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "full_auto",
            "teams_mode": "manual",
            "teams": [{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": tries["id"]}],
        },
        headers=OWN,
    )
    assert changed.status_code == 200, changed.text
    done = client.post(
        f"/api/projects/{pid}/backlog/do-in-chat",
        json={"task_ids": [task], "conversation_id": cid},
        headers=OWN,
    )
    assert done.status_code == 200, done.text
    return cid, pid


def todo_ended(client, wait_run, pid) -> None:
    """The task's first turn ended - given the 60 s the other Candidates turns are given (`scaled`
    by `wait_run`): two candidates and their measures are more than `worked`'s 20 s on a runner."""
    worked(client, lambda *one: wait_run(*one, timeout=60), pid, "Try it")


def git_folder(project_dir, monkeypatch):
    """`project_dir` as a git repository of one commit, none of the user's git settings in it."""
    empty = project_dir.parent / "gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (project_dir / "readme.txt").write_text("a project\n", encoding="utf-8")
    repository(project_dir)
    return project_dir


@needs_git
def test_a_candidates_step_is_refused_on_a_branch_turn(
    make_client, wait_run, project_dir, monkeypatch
):
    """A To-do task's turn in a git project works on a branch of its own (`_turn_on_branch`):
    candidates each need a copy seeded from the recipe's, so the step is refused there, with why -
    no Coder opened, nothing written."""
    client, _model = make_client({"Lead": [TWO, text("could not")], **scripts("x\n", "ab\n")})
    cid, pid = todo_turn(client, git_folder(project_dir, monkeypatch))
    todo_ended(client, wait_run, pid)
    snap = client.get(f"/api/conversations/{cid}").json()
    said = [t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert said and all(REFUSED in one for one in said), said
    assert not [a for a in snap["agents"] if a["name"].startswith("Coder")]
    assert not (project_dir / "a.py").exists()


def test_a_candidates_step_in_a_todo_task_s_turn_with_no_git_runs_as_in_a_chat(
    make_client, wait_run, project_dir
):
    """Off git a To-do task's turn is on no branch: its candidates run as a chat's do - each
    scored in its own copy, the best picked at Full auto and its work taken in."""
    client, _model = make_client(scripts("x\n", "a longer one\n"))
    cid, pid = todo_turn(client, project_dir, measure=MEASURE)
    todo_ended(client, wait_run, pid)
    snap = client.get(f"/api/conversations/{cid}").json()
    said = [t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert not any("candidates need the user watching" in one for one in said), said
    state = row(snap)
    assert state["status"] == "in", state
    assert state["steps"][0]["best"] == 13.0 and state["steps"][0]["draws"] == {"Coder": 2}
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "a longer one\n"


# --- a recipe of candidates, kept as it was written ---------------------------------------------


def stored(name, who, loops):
    """A recipe file as KOLONİ wrote it (`recipes.write_file`), whole, every field as it stands."""
    return {
        "name": name,
        "graph": {
            "version": 1,
            "steps": [
                {
                    "id": "try",
                    "name": "Try it",
                    "who": who,
                    "done_when": "done",
                    "if_fails": "ask",
                    "ask_me": False,
                    "group": None,
                }
            ],
            "groups": [],
            "ends": [{"id": "end", "then": "in"}],
            "arrows": [{"from": "start", "to": "try"}, {"from": "try", "to": "end"}],
            "loops": loops,
        },
    }


# Rounds and a target; a target with no rounds (one round: the target only says it was not
# reached), on the role's model.
FILES = {
    "rounds": stored(
        "Rounds",
        {"candidates": "Coder", "most": 3, "target": 80},
        [{"from": "try", "to": "try", "rounds": 3}],
    ),
    "one-round": stored(
        "One round", {"candidates": "Coder", "most": 2, "target": 60, "models": "same"}, []
    ),
}


def test_an_old_candidates_recipe_file_round_trips_byte_for_byte(make_client, project_dir):
    client, _model = make_client({})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    folder = project_dir / ".koloni" / "recipes"
    folder.mkdir(parents=True)
    written = {}
    for file, recipe in FILES.items():
        written[file] = (json.dumps(recipe, indent=2, ensure_ascii=False) + "\n").encode()
        (folder / f"{file}.json").write_bytes(written[file])
    listed = client.get("/api/recipes", params={"project_id": pid}).json()
    assert listed["broken"] == []
    read = {r["file"]: r for r in listed["recipes"] if r.get("file")}
    assert {file: one["graph"] for file, one in read.items()} == {
        file: recipe["graph"] for file, recipe in FILES.items()
    }
    for file, one in read.items():
        saved = client.put(
            f"/api/projects/{pid}/recipes/{file}",
            json={"name": one["name"], "graph": one["graph"]},
            headers=OWN,
        )
        assert saved.status_code == 200, saved.text
        assert (folder / f"{file}.json").read_bytes() == written[file], file


@pytest.mark.parametrize("own_models", [False, True])
def test_a_candidates_recipe_kept_in_koloni_is_read_and_saved_back_as_it_was(
    make_client, own_models
):
    client, _model = make_client({})
    who = {"candidates": "Coder", "most": 2, "target": 70}
    if own_models:
        local = client.get("/api/providers").json()[0]["id"]
        who["models"] = [{"provider_id": local, "model_id": None}]
    graph = stored("Kept", who, [{"from": "try", "to": "try", "rounds": 2}])["graph"]
    kept = made(client, "Kept", graph)

    def as_kept():
        with db(client) as session:
            return session.get_one(Recipe, kept["id"]).graph

    assert kept["graph"] == graph and as_kept() == graph
    saved = client.put(
        f"/api/recipes/{kept['id']}", json={"name": "Kept", "graph": kept["graph"]}, headers=OWN
    )
    assert saved.status_code == 200, saved.text
    again = next(r for r in client.get("/api/recipes").json()["recipes"] if r["id"] == kept["id"])
    assert again["graph"] == graph and as_kept() == graph


# --- a round's note, a turn later ---------------------------------------------------------------


# KOLONİ's note of a round, as one stored on the notebook reads (`evolve.lessons`).
ROUND_NOTE = "K-evrim round 1 of Tries: Coder 2 on Local went on (13); a Coder said: kept it short"


def test_a_round_note_reaches_a_later_turns_lead(make_client, wait_run, project_dir):
    """KOLONİ's note of a round of candidates (stored with `evolve.ROUND_RESULT` at its start) is
    handed to a team's new lead in the chat's next turn (`_noted_for_team`), as the leads' own
    notes for its team are - KOLONİ's other notes are not. (The Orchestrator is not given it by
    this marker: it has KOLONİ's last note of the turn, `board.pushed`.)"""
    assert evolve.ROUND_RESULT == "K-evrim round "  # (rows already stored start with it)
    client, model = make_client(
        {
            "Lead": [
                spawn("Web app lead", "build it", "l1"),
                spawn("Docs lead", "the words", "l2"),
                text("done"),
                spawn("Web app lead", "go on", "l3"),
                spawn("Docs lead", "go on", "l4"),
                text("done again"),
            ],
            "Web app lead": [text("built"), text("went on")],
            "Docs lead": [text("written"), text("went on")],
        }
    )
    client.headers.update(OWN)
    cid, run_id = two_teams(client, project_dir)
    wait_run(client, cid, run_id, timeout=30)
    with db(client) as session:
        session.add_all(
            [
                BoardPost(
                    run_id=run_id, conversation_id=cid, content=ROUND_NOTE, seq=50, koloni=True
                ),
                BoardPost(
                    run_id=run_id,
                    conversation_id=cid,
                    content="KOLONİ's other note",
                    seq=51,
                    koloni=True,
                ),
            ]
        )
        session.commit()
    turn(client, wait_run, cid, "go on with it", timeout=20)
    brief = brief_of(model, "Web app lead", -1)
    assert brief.count(FOR_TEAM) == 1, brief
    given = brief.split(FOR_TEAM)[1].strip().split("\n\n")[0]
    assert json.dumps(ROUND_NOTE, ensure_ascii=False) in given, given
    assert "KOLONİ's other note" not in brief
    assert FOR_TEAM not in brief_of(model, "Lead", -1)


# --- the pick, where the recipe's copy changed the winner's file meanwhile ---------------------


# What the Orchestrator is told where the winner's file was changed in the recipe's copy since the
# candidates began (`NOT_BROUGHT`), as said.
NOT_BROUGHT = (
    "Not brought into the recipe's copy from Coder 2's: a.py - changed there since the "
    "candidates began; the recipe's own are kept."
)


def done(snap, *ids) -> bool:
    """Whether each of these calls (by the script's ids) succeeded."""
    return all(
        any(t["provider_call_id"] == one and t["status"] == "succeeded" for t in snap["tool_calls"])
        for one in ids
    )


def test_a_measured_pick_goes_in_without_writing_over_the_recipes_copy(
    make_client, wait_run, project_dir
):
    """Through the real pick (`_pick`): a group of a Candidates step and a Docs writer's step, at
    Full auto. The Docs writer works in the recipe's copy and changes a.py there after the
    candidates were seeded and before the pick; the winner changed a.py and b.py. Its b.py goes
    in, the recipe copy's a.py stays, the Orchestrator is told so, and the winner's a.py is on
    record as thrown away. (0.1.12: the recipe's copy changed under the round, so no pick with no
    card - the Orchestrator answers the card, which names the file, at Full auto.)"""
    drawn = graph(
        [
            part("build", "Build it", {"candidates": "Coder", "most": 2}, group="g"),
            part("docs", "Write docs", {"role": "Docs writer"}, group="g"),
        ],
        [("start", "g"), ("g", "end")],
        groups=[{"id": "g", "name": "Both"}],
    )
    loser, docs = Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [
                spawns("Coder", "Coder", "Docs writer"),
                text(json.dumps({"answer": "Coder 2", "why": "it scores higher"})),
                text("done"),
            ],
            "Coder": [step(write("a.py", "x\n")), loser.step(text("built"))],
            "Coder 2": [
                step(write("a.py", "a longer one\n", id="w2")),
                step(write("b.py", "b\n", id="w3")),
                text("built"),
            ],
            "Docs writer": [docs.step(step(write("a.py", "the docs\n", id="wd"))), text("done")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=drawn)
    # Both candidates seeded and at work (the loser held at its end), then the recipe's copy
    # changes a.py, then the loser ends and KOLONİ picks.
    until(client, cid, lambda s: done(s, "w", "w2", "w3"), timeout=30)
    docs.release()
    until(client, cid, lambda s: done(s, "wd"), timeout=30)
    loser.release()
    snap = wait_run(client, cid, run_id, timeout=60)
    assert row(snap)["status"] == "in", row(snap)
    said = [t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert sum(NOT_BROUGHT in one for one in said) == 1, said
    (card,) = [q for q in snap["questions"] if "Which candidate" in q["question"]]
    assert "The recipe's copy changed while the candidates worked (a.py)" in card["question"]
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "the docs\n"
    assert (project_dir / "b.py").read_text(encoding="utf-8") == "b\n"
    with db(client) as session:
        records = set(
            session.execute(
                select(Agent.name, FileChange.path, FileChange.status).join(
                    Agent, Agent.id == FileChange.agent_id
                )
            ).tuples()
        )
    assert {
        ("Coder 2", "a.py", "discarded"),
        ("Coder 2", "b.py", "applied"),
        ("Docs writer", "a.py", "applied"),
    } <= records, records
