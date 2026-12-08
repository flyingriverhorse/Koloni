"""K-tarif-yaz (the owner's report, 8 Dec 2026): "Or write it" draws Candidates and Evolve where
the sentence asks for them - the question tells their stored form and the app's Evolve rounds; a
drawn one is read, given back to the page as drawn and saved; one the save refuses comes back and
the save says why at its step. And `scripts/measure_draw.py`'s checker, on canned answers only."""

import importlib.util
import json
from pathlib import Path

import pytest

from tests.test_chat_flow import text
from tests.test_recipes_scenarios import OWN, graph, problems, save, step

SCRIPT = Path(__file__).parent.parent / "scripts" / "measure_draw.py"

CASES = Path(__file__).parent / "data" / "recipe_draw_cases.json"
REVIEW = {"role": "Reviewer"}
# (the loop's rounds to write: Settings' rounds in all less the first)
ROUNDS = 'Where the sentence names no rounds for an Evolve: {} rounds in all, so "rounds": {}'


def coder(who):
    return step("c", "Code it", who)


def review(id="r"):
    return step(id, "Review it", REVIEW, done_when="no_findings")


# A Candidates step with a review loop back to it; an Evolve (no "models": absent is "auto");
# Candidates on one branch of a group that waits for all.
CANDIDATES = graph(
    [coder({"candidates": "Coder", "most": 3, "models": "auto"}), review()],
    [("start", "c"), ("c", "r"), ("r", "end")],
    loops=[{"from": "r", "to": "c", "rounds": 2}],
)
EVOLVE = graph(
    [coder({"candidates": "Coder", "most": 3, "target": 80}), review()],
    [("start", "c"), ("c", "r"), ("r", "end")],
    loops=[{"from": "c", "to": "c", "rounds": 3}],
)
IN_A_GROUP = graph(
    [
        {**coder({"candidates": "Coder", "most": 2}), "group": "g"},
        {**step("t", "Write tests", {"role": "Tester"}), "group": "g"},
        review(),
    ],
    [("start", "g"), ("g", "r"), ("r", "end")],
    groups=[{"id": "g", "name": "Code and tests"}],
)


def drafted(make_client, answer, sentence="try it three ways and keep the best"):
    client, model = make_client([text(json.dumps(answer))])
    drawn = client.post("/api/recipes/draft", json={"text": sentence}, headers=OWN)
    return client, model, drawn


def test_the_question_tells_candidates_and_evolve_and_the_settings_rounds(make_client):
    answer = text(json.dumps({"name": "x", "graph": EVOLVE}))
    client, model = make_client([answer, answer])
    assert client.post("/api/recipes/draft", json={"text": "evolve it"}, headers=OWN).is_success
    system, question = (said["content"] for said in model.calls[0])
    for told in ('{"candidates": a role', '"target": 0 to 100', "from the step to itself"):
        assert told in system and told in question, told
    # (the old rules stay: a role's "most", a review's loop back)
    assert '"most": 2 to 5' in system and "each loop the sentence names" in system
    assert ROUNDS.format(4, 3) in question  # (Settings' 4)
    patched = client.patch("/api/settings", json={"evolve_rounds": 6}, headers=OWN)
    assert patched.status_code == 200, patched.text
    assert client.post("/api/recipes/draft", json={"text": "evolve it"}, headers=OWN).is_success
    assert ROUNDS.format(6, 5) in model.calls[1][1]["content"]


@pytest.mark.parametrize("drawn", [CANDIDATES, EVOLVE, IN_A_GROUP], ids=["cand", "evolve", "group"])
def test_a_drawn_candidates_or_evolve_comes_back_as_drawn_and_saves(make_client, drawn):
    client, _model, answer = drafted(make_client, {"name": "Tried", "graph": drawn})
    assert answer.status_code == 200, answer.text
    back = answer.json()["graph"]
    # ("auto" is left out of what is given back, and an absent target is null: the page's comb)
    assert [one["who"] for one in back["steps"]] == [
        {"target": None, **{k: v for k, v in one["who"].items() if k != "models"}}
        if "candidates" in one["who"]
        else one["who"]
        for one in drawn["steps"]
    ]
    assert back["loops"] == drawn["loops"]
    saved = save(client, "Tried", back)
    assert saved.status_code == 201, saved.text


def test_the_old_answers_read_as_before(make_client):
    old = graph(
        [coder({"role": "Coder", "most": 2}), review()],
        [("start", "c"), ("c", "r"), ("r", "end")],
        loops=[{"from": "r", "to": "c", "rounds": 2}],
    )
    client, _model, answer = drafted(make_client, {"name": "Old", "graph": old}, "two coders")
    assert answer.status_code == 200, answer.text
    assert answer.json()["graph"]["steps"][0]["who"] == {"role": "Coder", "most": 2}
    assert save(client, "Old", answer.json()["graph"]).status_code == 201


GROUPED_EVOLVE = graph(
    [
        {**coder({"candidates": "Coder", "most": 3, "target": 80}), "group": "g"},
        {**step("t", "Write tests", {"role": "Tester"}), "group": "g"},
    ],
    [("start", "g"), ("g", "end")],
    loops=[{"from": "c", "to": "c", "rounds": 3}],
    groups=[{"id": "g", "name": "Code and tests"}],
)
REVIEWING_CANDIDATES = graph(
    [{**coder({"candidates": "Reviewer", "most": 2}), "done_when": "no_findings"}],
    [("start", "c"), ("c", "end")],
)
TWO_IN_A_GROUP = graph(
    [
        {**coder({"candidates": "Coder", "most": 2}), "group": "g"},
        {**step("t", "Write tests", {"candidates": "Tester", "most": 2}), "group": "g"},
    ],
    [("start", "g"), ("g", "end")],
    groups=[{"id": "g", "name": "Code and tests"}],
)


@pytest.mark.parametrize(
    ("drawn", "why"),
    [
        (GROUPED_EVOLVE, ("c", "Code it: its rounds go round on their own, not in a group")),
        (
            REVIEWING_CANDIDATES,
            ("c", "Code it: candidates do the work; a review is a step of its own"),
        ),
        (TWO_IN_A_GROUP, ("g", "Code and tests: a group has one step of candidates at most")),
    ],
    ids=["evolve-in-group", "reviewing-candidates", "two-in-a-group"],
)
def test_a_draft_the_save_refuses_is_shown_and_the_save_says_why(make_client, drawn, why):
    # (Never thrown away: the board opens it unsaved, and Save shows the server's words at its part.)
    client, _model, answer = drafted(make_client, {"name": "Tried", "graph": drawn})
    assert answer.status_code == 200, answer.text
    assert why in problems(save(client, "Tried", answer.json()["graph"]))


def test_an_evolve_asked_on_a_review_is_drawn_there_and_saves(make_client):
    # (The user's own wish, as both cheap models read "evolve the review": the save takes it.)
    drawn = graph(
        [coder({"role": "Coder"}), step("r", "Review it", {"candidates": "Reviewer", "most": 3})],
        [("start", "c"), ("c", "r"), ("r", "end")],
        loops=[{"from": "r", "to": "r", "rounds": 3}],
    )
    client, _model, answer = drafted(make_client, {"name": "Tried", "graph": drawn})
    assert save(client, "Tried", answer.json()["graph"]).status_code == 201


def test_a_candidates_answer_with_no_number_is_said_not_drawn(make_client):
    # (A slip of the schema itself: the page has nothing to open, and the 502 says where.)
    _client, _model, answer = drafted(
        make_client, {"name": "x", "graph": graph([coder({"candidates": "Coder"})], [])}
    )
    assert answer.status_code == 502, answer.text
    assert answer.json()["detail"] == (
        "the model's answer is not a recipe: Step “Code it”: its Who, as Candidates: most: Field "
        "required. Asking again may help."
    )


def haikus(name, sid, target):
    """Claude Code haiku's answers of 8 Dec 2026 (measure_draw, evolve-until-tests-pass-en and
    evolve-numbers-tr): an Evolve's Who written as a role's - their first step as it said it."""
    return {
        "name": "x",
        "graph": graph(
            [step(sid, name, {"role": "Coder", "most": 3, "target": target})],
            [("start", sid), (sid, "end")],
        ),
    }


@pytest.mark.parametrize(
    ("name", "sid", "target"),
    [
        ("Refactor the payment module", "refactor", 80),
        ("Evolve search page code for speed", "speed_search", 90),
    ],
)
def test_an_evolve_written_as_a_roles_who_is_said_in_the_users_words(
    make_client, name, sid, target
):
    # (It was "graph.steps.0.who.WhoRole.target: Extra inputs are not permitted".)
    _client, _model, answer = drafted(make_client, haikus(name, sid, target))
    assert answer.status_code == 502, answer.text
    assert answer.json()["detail"] == (
        f"the model's answer is not a recipe: Step “{name}”: “target” and “models” go only with "
        "“candidates” (Candidates or Evolve), never with “role”. Asking again may help."
    )


def test_a_who_of_no_kind_is_said_by_the_kind_it_comes_nearest_and_other_faults_as_before():
    from app.teams.recipes import drafted as read

    def said(who, **more):
        with pytest.raises(ValueError) as raised:
            read(json.dumps({"name": "x", "graph": graph([step("c", "Code it", who, **more)], [])}))
        return str(raised.value)

    assert said({"candidates": "Coder", "most": 7}) == (
        "Step “Code it”: its Who, as Candidates: most: Input should be less than or equal to 5"
    )
    assert said({"role": "Coder", "models": "auto"}).endswith("never with “role”")
    assert (
        said({"team": 3})
        == "Step “Code it”: its Who, as Team: team: Input should be a valid string"
    )
    assert said({"role": "Coder"}, done_when="maybe") == (
        "graph.steps.0.done_when: Input should be 'done' or 'no_findings'"
    )


# --- scripts/measure_draw.py's checker ----------------------------------------------------------


@pytest.fixture(scope="module")
def measure():
    spec = importlib.util.spec_from_file_location("measure_draw", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_checker_passes_a_right_drawing_and_says_what_is_wrong(measure):
    from app.shapes.schemas import RecipeIn

    def checked(expect, drawn):
        case = {"sentence": "s", "roles": ["Coder", "Reviewer", "Tester"], "expect": expect}
        return measure.check(case, RecipeIn.model_validate({"name": "x", "graph": drawn}))

    assert checked({"candidates": [{"role": "Coder", "most": 3}]}, CANDIDATES) == []
    assert checked({"evolve": [{"role": "coder", "rounds_total": 4, "target": 80}]}, EVOLVE) == []
    assert checked({"none": True}, graph([coder({"role": "Coder", "most": 2})], [])) == []
    assert checked({"candidates": [{"role": "Coder"}]}, IN_A_GROUP) == []
    assert checked({"none": True}, CANDIDATES) == ["candidates or Evolve drawn unasked: Coder"]
    assert checked({"evolve": [{"role": "Coder"}]}, CANDIDATES) == ["no Evolve on Coder"]
    assert checked({"candidates": [{"role": "Coder"}]}, EVOLVE) == ["no Candidates on Coder"]
    assert checked({"evolve": [{"rounds_total": 5}]}, EVOLVE) == ["no Evolve of 5 rounds in all"]
    assert checked({"candidates": [{"most": 2}]}, CANDIDATES) == ["no Candidates of 2"]
    assert checked({"evolve": [{"role": "Coder"}], "not_on": ["Reviewer"]}, EVOLVE) == []
    on_review = graph([coder({"candidates": "Reviewer", "most": 2}), review()], [])
    assert "Candidates or Evolve on Reviewer" in checked({"not_on": ["Reviewer"]}, on_review)
    # (a drawing the save would refuse is no pass, whatever it holds)
    assert "Code it: an Evolve in a group" in checked({"evolve": [{}]}, GROUPED_EVOLVE)
    assert "Code it: a candidates step that only checks" in checked({}, REVIEWING_CANDIDATES)
    assert "g: two candidates steps in one group" in checked({}, TWO_IN_A_GROUP)
    # (a role among several, a target in a range, any Candidates or Evolve at all)
    assert checked({"evolve": [{"role": ["Reviewer", "Coder"], "target": [80, 100]}]}, EVOLVE) == []
    assert checked({"evolve": [{"target": [85, 100]}]}, EVOLVE) == [
        "no Evolve with target 85 or 100"
    ]
    assert checked({"some": True}, IN_A_GROUP) == []
    assert checked({"some": True}, graph([coder({"role": "Coder"})], [])) == [
        "no Candidates or Evolve"
    ]
    named = graph([step("e", "Evolve ve candidate kullanan", {"role": "Coder"})], [])
    assert checked({"not_named": ["evolve ve candidate"]}, named) == [
        "a step named for the sentence's words: Evolve ve candidate kullanan"
    ]


def test_the_cases_are_whole_and_small():
    assert CASES.stat().st_size <= 16 * 1024
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    assert len(cases) >= 16 and len({one["id"] for one in cases}) == len(cases)
    keys = {"candidates", "evolve", "some", "none", "not_on", "not_named", "loops"}
    for one in cases:
        expect = one["expect"]
        assert one["sentence"] and one["roles"] and set(expect) <= keys, one["id"]
        wants = expect.get("candidates") or expect.get("evolve") or expect.get("some")
        assert not (expect.get("none") and wants), one["id"]
    assert cases[0]["sentence"] == (
        "evolve ve candidate kullanan hataları düzeltmeye yönelik bir recipe oluşturur musun"
    )


class Canned:
    """A model that draws an Evolve for "evolve it", else a Candidates step: each ask kept."""

    def __init__(self):
        self.asked = []

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        from app.llm.model_client import StepResult

        self.asked.append(messages)
        drawn = EVOLVE if "evolve it" in messages[1]["content"] else CANDIDATES
        return StepResult(json.dumps({"name": "x", "graph": drawn}), [], 30, 10, model="m")


def test_the_script_asks_each_case_with_the_apps_question_and_counts(measure):
    canned = Canned()
    roles = ["Coder", "Reviewer"]
    cases = [
        {"id": "e", "sentence": "evolve it", "roles": roles, "expect": {"evolve": [{}]}},
        {"id": "n", "sentence": "just code it", "roles": roles, "expect": {"none": True}},
    ]
    rows = measure.run(cases, canned, "m", rounds=3)
    assert [(row["id"], row["pass"]) for row in rows] == [("e", True), ("n", False)]
    assert rows[1]["why"] == ["candidates or Evolve drawn unasked: Coder"]
    system, question = canned.asked[0]
    assert system["role"] == "system" and "from the step to itself" in system["content"]
    assert ROUNDS.format(4, 3) in question["content"]
    assert "evolve it" in question["content"]
    assert measure.totals(rows) == {"cases": 2, "passed": 1, "failed": 1, "errors": 0}


def test_the_script_runs_from_its_command_line_and_writes_its_report(measure, tmp_path, capsys):
    out = tmp_path / "new" / "draw.json"
    argv = ["--kind", "openai_compat", "--model", "quick", "--base-url", "http://127.0.0.1:9/v1"]
    ids = "owner-tr,evolve-target-en"
    assert measure.main([*argv, "--ids", ids, "--out", str(out)], Canned()) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert [one["id"] for one in report["cases"]] == ["owner-tr", "evolve-target-en"]
    assert report["totals"]["cases"] == 2 and report["rounds"] == 3 and not report["old"]
    shown = capsys.readouterr().out
    assert "PASS  owner-tr" in shown, shown
    assert "FAIL  evolve-target-en: no Evolve on Coder of 4 rounds in all with target 90" in shown
    assert "drew: Code it (Coder ⑂3) → Review it (Reviewer); loops r→c×2" in shown, shown
    assert measure.main(["--dry-run", "--ids", "neither-tr"]) == 0
    assert "Önce testleri yaz" in capsys.readouterr().out
    assert measure.main(["--dry-run", "--ids", "no-such"]) == 2


# --- a Room step of before 0.1.10 beside a Who fault (the review of k-tarif-yaz) ------------------
# Pydantic counts the steps after `without_rooms` made a Room step into several: the fault's step
# is found among those, never by the index in the file's own list.

ROOM = {"id": "r", "name": "Meet", "who": {"room": ["Coder", "Reviewer"]}}
BAD_AFTER = {"id": "s", "name": "Speed it up", "who": {"role": "Coder", "target": 2}}
TARGET_ONLY = "“target” and “models” go only with “candidates”"


@pytest.mark.parametrize(
    ("steps", "groups", "named"),
    [
        # (its roles' steps first: one too long is the fault, at an index the file has not)
        ([{**ROOM, "who": {"room": ["Coder", "b" * 61]}}], [], "Step “Meet · bbb"),
        ([ROOM, BAD_AFTER], [], "Step “Speed it up”: " + TARGET_ONLY),
        # (an index the file has, at another step)
        (
            [
                {**ROOM, "group": "g"},
                BAD_AFTER,
                {"id": "t", "name": "Test it", "who": {"role": "Tester"}},
            ],
            [{"id": "g", "name": "G"}],
            "Step “Speed it up”: " + TARGET_ONLY,
        ),
    ],
    ids=["in-the-room", "after-the-room", "wrong-step"],
)
def test_a_who_fault_beside_a_room_step_names_the_right_step(steps, groups, named):
    from app.teams.recipes import drafted as read

    with pytest.raises(ValueError) as raised:
        read(json.dumps({"name": "x", "graph": {"steps": steps, "groups": groups}}))
    assert str(raised.value).startswith(named), str(raised.value)


def test_a_folders_room_era_file_with_a_who_fault_is_said_never_a_failure(make_client, project_dir):
    from app.teams.recipes import folder_recipes

    folder = project_dir / ".koloni" / "recipes"
    folder.mkdir(parents=True)
    drawn = {"name": "Old", "graph": graph([ROOM, BAD_AFTER], [("start", "r"), ("r", "s")])}
    (folder / "old.json").write_text(json.dumps(drawn), encoding="utf-8")
    found, broken = folder_recipes(str(project_dir))
    assert found == [] and len(broken) == 1, broken
    assert "is not read - it is not a recipe (Step “Speed it up”: " in broken[0], broken
    # (the whole list answers, the file said under it)
    client, _model = make_client([])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    listed = client.get("/api/recipes", params={"project_id": pid})
    assert listed.status_code == 200 and listed.json()["broken"] == broken, listed.text


def test_a_drafted_room_step_beside_a_who_fault_is_a_502(make_client):
    _client, _model, answer = drafted(
        make_client, {"name": "x", "graph": graph([ROOM, BAD_AFTER], [])}
    )
    assert answer.status_code == 502, answer.text
    assert "Step “Speed it up”: " + TARGET_ONLY in answer.json()["detail"]


def test_a_fault_the_lookup_cannot_follow_keeps_the_old_words():
    from app.teams.recipes import _who_fault

    fault = [{"loc": ("graph", "steps", 3, "who", "WhoRole", "target"), "msg": "m"}]
    # (no such step, no graph, steps not a list, a step not an object, text not JSON: never raised)
    for answer in (
        '{"graph": {"steps": []}}',
        "{}",
        '{"graph": {"steps": 5}}',
        '{"graph": {"steps": [1, 2, 3, 4]}}',
        "{",
    ):
        assert _who_fault(answer, fault) is None, answer
