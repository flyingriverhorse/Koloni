"""K-evrim slice 2: a recipe step of candidates (`WhoCandidates`). Up to N agents of one role each
do the whole task their own way, each in a copy of its own seeded from the recipe's; each that
finishes is scored by the project's measure command in its copy (the last line of its output, a
number 0-100). At Full auto KOLONİ picks the best; at Ask / Auto-edit a card shows the scores and
the user picks; with no score at all there is a card at every level. The losers' copies go, the
winner's work is brought into its team lead's worktree - the recipe's work, on the lead's card (T2).
K3b-2: the project is a git repository (`started`), and the Orchestrator takes the lead's card in
once it reports (`taking_in`) - a project with no git takes no candidate's work in by itself."""

import json

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.db.models import Agent, ConversationTeam, FileChange
from app.llm.model_client import ModelUnavailable
from app.shapes.schemas import RecipeGraph, RecipeStep
from app.teams import recipe_run
from app.teams.recipes import problems
from app.workspace import copies
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import made, recipe_named, row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, spawn, step
from tests.test_take_in_scenarios import repository
from tests.test_take_in_tool import take

# (At Full auto its python runs through the shell unasked: the one running these tests.)
pytestmark = pytest.mark.usefixtures("this_python_first")


LEAD_OF_WEB = "Web app lead"


def taken(script, lead=LEAD_OF_WEB):
    """`script`'s "Lead" steps its team lead's (`led_by`), the Orchestrator opening it and taking
    its branch in once it reports: the recipe's work waits on the lead's card in a git project
    (K3b-2)."""
    if isinstance(script, dict) and "Lead" in script and lead not in script:
        opens = [spawn(lead, "the user's message", "l1"), take(lead, id="tl"), text("in")]
        script = {**script, "Lead": opens, lead: script["Lead"]}
    return script


def taking_in(make_client, lead=LEAD_OF_WEB):
    """`make_client` whose scripts are `taken`."""
    return lambda script, *args, **more: make_client(taken(script, lead), *args, **more)


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2) - taken in."""
    return taking_in(make_client)


OWN = {"Origin": "http://127.0.0.1:8790"}
MEASURE = "python measure.py"
# Its length: the longer a.py, the better. A file saying "bad" is a measure that fails.
SCRIPT = (
    "import sys\nsaid = open('a.py', encoding='utf-8').read()\n"
    "sys.exit(1) if 'bad' in said else print('measuring', '\\n', len(said))\n"
)
BUILD = part("build", "Build it", {"candidates": "Coder", "most": 2})
ONE = graph([BUILD], [("start", "build"), ("build", "end")])
TWO = step(
    call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "c1"),
    call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "c2"),
)


def scripts(first, second):
    """The Lead opens two Coders in one reply; "Coder" writes `first` into a.py, "Coder 2"
    `second`."""
    return {
        "Lead": [TWO, text("done")],
        "Coder": [step(write("a.py", first)), text("built")],
        "Coder 2": [step(write("a.py", second, id="w2")), text("built")],
    }


def started(
    client, project_dir, mode, measure=MEASURE, drawn=ONE, ready=None, approval="never", repo=True
):
    (project_dir / "measure.py").write_text(SCRIPT, encoding="utf-8")
    if repo and not (project_dir / ".git").exists():
        repository(project_dir)  # (K3b-2: the lead's branch holds the recipe's work)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    if measure:
        assert (
            client.patch(
                f"/api/projects/{pid}", json={"measure_command": measure}, headers=OWN
            ).status_code
            == 200
        )
    recipe = recipe_named(client, ready) if ready else made(client, "Tries", drawn)
    return begin(
        client,
        project_dir,
        mode=mode,
        spawn_approval=approval,
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
    )


def measures(snap):
    return [c for c in snap["commands"] if c["command"] == MEASURE]


def approve_measures(client, cid, count):
    """The user's yes on each of `count` measure cards - one Full auto still asks about (it names
    the project folder: `test_a_measure_asked_at_every_level_is_asked_each_time_after_a_yes`)."""
    done: set[str] = set()
    while len(done) < count:
        snap = until(
            client,
            cid,
            lambda s: any(c["status"] == "proposed" and c["id"] not in done for c in s["commands"]),
            timeout=30,
        )
        for one in snap["commands"]:
            if one["status"] == "proposed" and one["id"] not in done:
                assert (
                    client.post(
                        f"/api/commands/{one['id']}/approve", json={"remember": False}
                    ).status_code
                    == 200
                )
                done.add(one["id"])


def scores(client, snap):
    """Each candidate's measure, by its name, as its row keeps it."""
    names = {a["id"]: a["name"] for a in snap["agents"]}
    with client.app.state.runner._factory() as session:
        (state,) = session.scalars(select(ConversationTeam.state)).all()
    return {names[a]: one for a, one in state["scores"].items()}


def leftover_copies(client):
    root = client.app.state.runner.settings.runtime_root
    return [one for held in copies.folders(root) if held.is_dir() for one in held.iterdir()]


# --- the step as drawn ---------------------------------------------------------------------------


def test_candidates_are_two_to_five_of_a_role_with_a_target_of_0_to_100():
    assert RecipeStep.model_validate(BUILD).who.most == 2
    for who in (
        {"candidates": "Coder", "most": 1},
        {"candidates": "Coder", "most": 6},
        {"candidates": "Coder", "most": 2, "target": 101},
        {"candidates": "Coder", "most": 2, "role": "Coder"},
    ):
        with pytest.raises(ValidationError):
            RecipeStep.model_validate(part("a", "Build it", who))
    drawn = RecipeGraph.model_validate(
        graph(
            [part("b", "Build it", {"candidates": "Coder", "most": 3})],
            [("start", "b"), ("b", "end")],
        )
    )
    assert recipe_run.size(drawn, {"b": [["b", ["Coder"]]]}, "b") == 3


def test_candidates_only_do_the_work(make_client):
    # (K-tarif-kol: one step of them may be in a group - `test_recipe_branches`.)
    client, _model = make_client({})
    drawn = RecipeGraph.model_validate(
        graph(
            [
                part("b", "Build it", {"candidates": "Coder", "most": 2}, group="g"),
                part("t", "Test it", {"role": "Tester"}, group="g"),
                part("c", "Pick", {"candidates": "Nobody", "most": 2}, done_when="no_findings"),
            ],
            [("start", "g"), ("g", "c"), ("c", "end")],
            groups=[{"id": "g", "name": "Both"}],
        )
    )
    with client.app.state.runner._factory() as session:
        said = [one["msg"] for one in problems(session, drawn, client.app.state.providers)]
    assert not any(one.startswith("Build it") for one in said)
    assert "Pick: candidates do the work; a review is a step of its own" in said
    assert "Pick: “Nobody” is no role here" in said


def test_a_candidates_copy_starts_from_the_recipes(tmp_path):
    project, runtime = tmp_path / "p", tmp_path / "rt"
    project.mkdir()
    for name, said in (("same.txt", "same"), ("changed.txt", "old"), ("gone.txt", "bye")):
        (project / name).write_text(said, encoding="utf-8")
    recipe = copies.make(project, runtime, "lead")
    (recipe.root / "changed.txt").write_text("new", encoding="utf-8")
    (recipe.root / "made.txt").write_text("made", encoding="utf-8")
    (recipe.root / "gone.txt").unlink()
    mine = copies.make(project, runtime, "cand")
    assert copies.seed(mine, recipe) == []
    assert {p: k for p, k, _s in mine.changes()} == {
        "changed.txt": "changed",
        "made.txt": "new",
        "gone.txt": "deleted",
    }
    assert (mine.root / "same.txt").read_text(encoding="utf-8") == "same"
    assert not (project / "made.txt").exists()  # (the project is not touched)


# --- live ---------------------------------------------------------------------------------------


def test_at_full_auto_koloni_picks_the_best_and_its_work_goes_in(
    make_client, wait_run, project_dir
):
    client, model = make_client(scripts("x\n", "a longer one\n"))
    cid, run_id = started(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    state = row(snap)
    assert state["status"] == "done", state
    # B-384 (R188): told with its copy to run the measure word for word (`-B` was a card)
    assert (
        "run the project's measure command exactly as written, adding no flags: "
        "`python measure.py`. git does not work"
    ) in str(model.calls_of["Coder"][1])
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "a longer one\n"
    # Each scored in its own copy, on its own record; the strip says the best.
    assert sorted(c["status"] for c in measures(snap)) == ["exited", "exited"]
    assert {name: one["score"] for name, one in scores(client, snap).items()} == {
        "Coder": 2.0,
        "Coder 2": 13.0,
    }
    assert state["steps"][0]["best"] == 13.0 and state["steps"][0]["draws"] == {"Coder": 2}
    assert len(leftover_copies(client)) == 1  # (the loser's copy stays on disk: T4)


def test_the_winners_copy_holds_the_steps_before_and_the_steps_after_work_in_it(
    make_client, wait_run, project_dir
):
    drawn = graph(
        [
            part("spec", "Write the spec", {"role": "Spec writer"}),
            BUILD,
            part("test", "Test it", {"role": "Tester"}),
        ],
        [("start", "spec"), ("spec", "build"), ("build", "test"), ("test", "end")],
    )
    held = Gate()
    client, _model = make_client(
        {
            **scripts("x", "a longer one\n"),
            "Lead": [
                step(call("spawn_agent", {"role": "Spec writer", "task": "spec"}, "s1")),
                TWO,
                step(call("spawn_agent", {"role": "Tester", "task": "test"}, "t1")),
                text("done"),
            ],
            "Spec writer": [step(write("spec.md", "the spec\n", id="ws")), text("written")],
            "Tester": [step(call("read_file", {"path": "a.py"}, "rd")), held.step(text("tested"))],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=drawn)
    held.wait_partial()
    # Picked: the lead's copy is the one it always was - the winner's work brought into it -
    # and no candidate holds a file any more (review 2, 6).
    runner = client.app.state.runner
    snap = until(client, cid, lambda s: any(a["name"] == "Tester" for a in s["agents"]))
    ids = {a["name"]: a["id"] for a in snap["agents"]}
    lead_copy = next(a["copy"] for a in snap["agents"] if a["name"] == LEAD_OF_WEB)
    assert runner.claims.held_by(ids["Coder"]) == runner.claims.held_by(ids["Coder 2"]) == []
    assert ids[LEAD_OF_WEB] in runner._copies and ids["Coder 2"] not in runner._copies
    held.release()
    snap = wait_run(client, cid, run_id, timeout=60)
    assert next(a["copy"] for a in snap["agents"] if a["name"] == LEAD_OF_WEB) == lead_copy
    assert row(snap)["status"] == "done", row(snap)
    assert (project_dir / "spec.md").read_text(encoding="utf-8") == "the spec\n"
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "a longer one\n"
    # The Tester after the pick worked in the winner's copy.
    read = next(t for t in snap["tool_calls"] if t["name"] == "read_file")
    assert "a longer one" in read["result"]
    with client.app.state.runner._factory() as session:
        records = dict(
            session.execute(
                select(Agent.name, FileChange.status).join(Agent, Agent.id == FileChange.agent_id)
            )
            .tuples()
            .all()
        )
    assert records == {"Spec writer": "merged", "Coder 2": "merged", "Coder": "discarded"}
    assert len(leftover_copies(client)) == 1  # (the loser's, on disk: T4)


def test_the_ready_evolve_recipe_runs_to_its_end_once_one_reaches_its_target(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                step(
                    *(
                        call("spawn_agent", {"role": "Coder", "task": "write a.py"}, f"c{n}")
                        for n in (1, 2, 3)
                    )
                ),
                text("done"),
            ],
            "Coder": [step(write("a.py", "x" * 50)), text("built")],
            "Coder 2": [step(write("a.py", "y" * 85, id="w2")), text("built")],
            "Coder 3": [step(write("a.py", "z" * 20, id="w3")), text("built")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", ready="Evolve")
    snap = wait_run(client, cid, run_id, timeout=90)
    state = row(snap)
    assert (state["status"], state["recipe"]) == ("done", "Evolve"), state
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "y" * 85
    # 85 reached its target of 80: no round again, and nothing missed.
    first = state["steps"][0]
    assert (first["round"], first["best"], first["missed"], first["draws"]) == (
        0,
        85.0,
        None,
        {"Coder": 3},
    )
    assert len(measures(snap)) == 3 and len(leftover_copies(client)) == 2  # (the losers')


def test_the_ready_evolve_recipe_with_no_measure_command_runs_one_round_and_says_why(
    make_client, wait_run, project_dir
):
    """K-evolve-tek: with no score nothing reaches the target of 80 and no later round beats the
    first pick - its four rounds would open 12 Coders for nothing: one round, 3, and the line says
    why (T4: no card - no Judge model here, KOLONİ's order picks)."""
    client, _model = make_client(
        {
            "Lead": [
                step(
                    *(
                        call("spawn_agent", {"role": "Coder", "task": "write a.py"}, f"c{n}")
                        for n in (1, 2, 3)
                    )
                ),
                text("done"),
                text("done"),
            ],
            "Coder": [step(write("a.py", "x" * 50)), text("built")],
            "Coder 2": [step(write("a.py", "y" * 85, id="w2")), text("built")],
            "Coder 3": [step(write("a.py", "z" * 20, id="w3")), text("built")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", measure=None, ready="Evolve")
    snap = until(client, cid, lambda s: (row(s) or {}).get("status") not in (None, "running"), 60)
    said = " ".join(t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert recipe_run.ONE_ROUND in said, said
    assert not [q for q in snap["questions"] if "Which candidate" in q["question"]]
    coders = [a for a in snap["agents"] if a["name"].startswith("Coder")]
    assert len(coders) == 3, [a["name"] for a in snap["agents"]]
    assert row(snap)["steps"][0]["round"] == 0 and measures(snap) == []


def test_the_winners_work_never_writes_over_what_the_recipes_copy_changed_meanwhile(tmp_path):
    project, runtime = tmp_path / "p", tmp_path / "rt"
    project.mkdir()
    (project / "a.py").write_text("a", encoding="utf-8")
    (project / "b.py").write_text("b", encoding="utf-8")
    recipe = copies.make(project, runtime, "lead")
    winner = copies.make(project, runtime, "cand")
    was = recipe.snapshot()[0]
    mine = winner.snapshot()[0]
    (winner.root / "a.py").write_text("winner a", encoding="utf-8")
    (winner.root / "b.py").write_text("winner b", encoding="utf-8")
    (winner.root / "new.py").write_text("new", encoding="utf-8")
    (recipe.root / "b.py").write_text("the Lead's b", encoding="utf-8")  # (meanwhile)
    assert copies.bring(winner, recipe, winner.moved_since(mine), was) == ["b.py"]
    assert {
        p: (recipe.root / p).read_text(encoding="utf-8") for p in ("a.py", "b.py", "new.py")
    } == {"a.py": "winner a", "b.py": "the Lead's b", "new.py": "new"}


def test_a_measure_an_agents_command_would_be_asked_about_is_asked_at_full_auto_too(
    make_client, wait_run, project_dir
):
    # Review 3: one that names the project (it could reach it from the copy) is asked at every
    # level, as an agent's own run_command would be - here declined, so no score.
    client, _model = make_client(scripts("x", "ab\n"))
    named = f'python "{project_dir / "measure.py"}"'
    cid, run_id = started(client, project_dir, "full_auto", measure=named)
    for _ in range(2):
        snap = until(
            client, cid, lambda s: any(c["status"] == "proposed" for c in s["commands"]), timeout=30
        )
        asked_ = next(c for c in snap["commands"] if c["status"] == "proposed")
        call_ = next(t for t in snap["tool_calls"] if t["id"] == asked_["tool_call_id"])
        assert call_["why_asked"].startswith("it names the project folder"), call_
        assert client.post(f"/api/commands/{asked_['id']}/reject").status_code == 200
    # (T4: no card - no score, no Judge model here: KOLONİ's order picks, said on the lead's line.)
    snap = wait_run(client, cid, run_id, timeout=60)
    said = " ".join(t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert "no score (the measure command was declined)" in said, said
    assert "neither a score nor the tests tell them apart" in said, said


def test_a_candidate_whose_measure_fails_is_left_out(make_client, wait_run, project_dir):
    client, _model = make_client(scripts("bad and long\n", "ok\n"))
    cid, run_id = started(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "ok\n"
    assert {name: one["why"] for name, one in scores(client, snap).items()} == {
        "Coder": "the measure command failed (exit code 1)",
        "Coder 2": None,
    }


def test_a_candidate_that_stopped_before_its_end_is_said_so_on_the_line(
    make_client, wait_run, project_dir
):
    # (Its words were written over by a merge's "nobody is watching this turn" of the same name.)
    client, _model = make_client({**scripts("x", "ab\n"), "Coder": [ModelUnavailable("it broke")]})
    cid, run_id = started(client, project_dir, "full_auto")  # (the measure: no card)
    snap = wait_run(client, cid, run_id, timeout=60)
    said = " ".join(t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert (
        "Coder 2 (Local): 3 - 1 file, +1 −0 · Coder (Local): no score (stopped before its end)"
        in said
    ), said
    assert "KOLONİ's pick: Coder 2, because no other passed KOLONİ's gate." in said, said


def test_a_lead_that_opens_one_of_three_candidates_has_koloni_open_the_other_two(
    make_client, wait_run, project_dir
):
    # R169: the Lead opened one Coder, and one alone was "picked".
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "c1")),
                text("done"),
            ],
            "Coder": [step(write("a.py", "x")), text("built")],
            "Coder 2": [step(write("a.py", "abc", id="w2")), text("built")],
            "Coder 3": [step(write("a.py", "ab", id="w3")), text("built")],
        }
    )
    three = graph(
        [part("build", "Build it", {"candidates": "Coder", "most": 3})],
        [("start", "build"), ("build", "end")],
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=three)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert row(snap)["status"] == "done", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "abc"
    assert len(measures(snap)) == 3
    first = next(
        t
        for t in snap["tool_calls"]
        if t["name"] == "spawn_agent" and json.loads(t["arguments"])["task"] == "write a.py"
    )
    assert "Build it takes 3 candidates, 1 opened: KOLONİ opened 2 more Coder" in first["result"]
    tasks = [a["task"] for a in snap["agents"] if a["name"] in ("Coder 2", "Coder 3")]
    assert all(one.startswith("KOLONİ opened you as one more candidate") for one in tasks)


def test_koloni_s_candidates_do_not_wait_forever_on_one_that_broke_before_it_started(
    make_client, wait_run, project_dir
):
    # (Review: the Lead's candidate broke between its opening and its start - KOLONİ's two
    # waited for it to arrive, and the turn with them.)
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "c1")),
                text("done"),
            ],
            "Coder 2": [step(write("a.py", "abc", id="w2")), text("built")],
            "Coder 3": [step(write("a.py", "ab", id="w3")), text("built")],
        }
    )
    runner, handed = client.app.state.runner, []
    hand_files = runner._hand_files

    def breaks_once(*args):
        if not handed and args[0].depth:  # (the lead's Coder, not the lead)
            handed.append(True)
            raise RuntimeError("broke before it started")
        return hand_files(*args)

    runner._hand_files = breaks_once
    three = graph(
        [part("build", "Build it", {"candidates": "Coder", "most": 3})],
        [("start", "build"), ("build", "end")],
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=three)
    snap = wait_run(client, cid, run_id, timeout=60)
    ended = {a["name"]: a["status"] for a in snap["agents"] if a["name"] in ("Coder 2", "Coder 3")}
    assert ended == {"Coder 2": "completed", "Coder 3": "completed"}, snap["agents"]


@pytest.mark.parametrize(
    ("measure", "why"), [("python -c \"print('oops')\"", "no number"), (None, "no measure command")]
)
def test_with_no_score_and_no_judge_kolonis_order_picks_with_no_card(
    make_client, wait_run, project_dir, measure, why
):
    client, _model = make_client(scripts("x\n", "ab\n"))
    cid, run_id = started(client, project_dir, "full_auto", measure)  # (the measure: no card)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert not [q for q in snap["questions"] if "Which candidate" in q["question"]]
    said = " ".join(t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert (
        f"Coder (Local): no score ({why}) - 1 file, +1 −0 · Coder 2 (Local): no score ({why}) - 1 file, +1 −0"
        in said
    ), said
    assert (
        "KOLONİ's pick: Coder, the first in its order - neither a score nor the tests tell them "
        "apart. Judge not asked: no model can be asked." in said
    ), said
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x\n"
