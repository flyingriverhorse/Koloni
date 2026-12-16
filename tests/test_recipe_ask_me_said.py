"""k-ask-me: a recipe's drawn "Ask me" step goes on without a card where the user's message already
said not to ask them. The Orchestrator reads that once, as it opens the recipe's lead, and gives the
user's sentence as spawn_agent's `said` (route B: no model call per card). KOLONİ checks only that
the words are the user's own in this turn (`preference_words.sentence_of`, as suggest_preference's
quote); whether they mean "don't ask me" is the Orchestrator's reading - no word list. Only the Ask
me step: a failure's card and the recipe's drawn end (`ASK_FIRST_END`, words) are as they were, and
the user's Stop still stops the row. Seen live: "... don't ask me, decide yourselves" - two teams sat
at their Ask me cards till morning."""

import pytest

from app.agent import take_in_gates
from app.agent.chat_rows_mixin import ASK_FIRST_END, NOT_ASKED
from app.db.models import Project
from app.toolbox.tools_at_work import NOT_THEIRS as TURN_NOT_THEIRS
from tests.conftest import over
from tests.fakes import ScriptedExecutor
from tests.test_chat_flow import not_the_users, text
from tests.test_chat_teams_scenarios import OWN, pick, teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import OWN_TEST, answer, asked, by_call, made, row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, spawn, step
from tests.test_take_in_scenarios import LONG, needs_git, ready

LEAD = "Web app lead"
MESSAGE = "Build the greeting page. Don't ask me along the way, decide yourselves."
SAID = "don't ask me along the way, decide yourselves"
SENTENCE = "Don't ask me along the way, decide yourselves."
NOT_THEIRS = "said: the user's own sentence that states it, word for word"


def opens(lead=LEAD, said=SAID, id="l1"):
    """The Orchestrator's spawn of a recipe's lead, with the user's sentence where `said`."""
    args = {"role": lead, "task": "the user's message"} | ({"said": said} if said else {})
    return step(call("spawn_agent", args, id))


def asks_after(client, name, role, step_name, then=None):
    """A recipe whose first step (`role`) is drawn Ask me; `then`: a role of a step after it."""
    steps = [part("first", step_name, {"role": role}, ask_me=True)]
    arrows = [("start", "first"), ("first", "then" if then else "end")]
    if then:
        steps.append(part("then", "Build it", {"role": then}))
        arrows.append(("then", "end"))
    return made(client, name, graph(steps, arrows))


def chat(client, project_dir, *rows, content=MESSAGE, repo=False, mode="manual"):
    """A chat whose teams run `rows` (team, recipe) in Manual; the user's message `content`."""
    if repo:
        ready(project_dir)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN).json()[
        "id"
    ]
    with client.app.state.session_factory() as session:
        session.get_one(Project, pid).test_commands = {"./": OWN_TEST}
        session.commit()
    return begin(
        client,
        project_dir,
        mode="auto_edit",
        content=content,
        spawn_approval="never",
        teams_mode=mode,
        teams=[{"team_id": team["id"], "recipe_id": recipe["id"]} for team, recipe in rows],
    )


def lines(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def card_or_end(snap):
    return asked(snap) is not None or over(snap)


def spawn_offered(model, at):
    return next(
        t["function"] for t in model.tool_args[at] if t["function"]["name"] == "spawn_agent"
    )


def test_a_lead_opened_on_the_users_word_goes_past_its_ask_me_step_with_no_card(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [opens(), text("its lead reports")],
            LEAD: [spawn("Spec writer", "write the spec", "s1"), spawn("Coder", "build", "c1")]
            + [text("done")],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("greet.py", "print('hi')\n")), text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = chat(
        client,
        project_dir,
        (web, asks_after(client, "Spec", "Spec writer", "Write the spec", "Coder")),
    )
    snap = until(client, cid, card_or_end)
    assert asked(snap) is None, asked(snap)  # (nobody answered anything: no card waited)
    snap = wait_run(client, cid, run_id)
    assert row(snap)["status"] == "done", row(snap)
    assert "Next: Build it" in by_call(snap)[1][1], by_call(snap)
    # On record as an answered card is - KOLONİ's Go on, where an answered Ask me shows.
    (card,) = snap["questions"]
    assert (card["status"], card["answer"], card["leave"]) == ("answered", "Go on", True), card
    assert "Write the spec" in card["question"], card
    # The chat says it, with the user's own sentence.
    told = NOT_ASKED.format(step="Write the spec", team="Web app", said=f'"{SENTENCE}"')
    assert told in lines(snap), lines(snap)
    # Offered to the Orchestrator, which opens the recipe's lead - not to the lead itself.
    assert "said" in spawn_offered(model, 0)["parameters"]["properties"]
    assert "said" not in spawn_offered(model, 1)["parameters"]["properties"]


def test_without_the_users_sentence_the_ask_me_card_asks_as_before(
    make_client, wait_run, project_dir
):
    # (The message says "don't ask me" all the same: KOLONİ reads no words of its own.)
    client, _model = make_client(
        {
            "Lead": [opens(said=None), text("its lead reports")],
            LEAD: [spawn("Spec writer", "write the spec", "s1"), text("stopped")],
            "Spec writer": [text("the spec")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = chat(
        client, project_dir, (web, asks_after(client, "Spec", "Spec writer", "Write the spec"))
    )
    card = asked(until(client, cid, asked))
    assert "Write the spec" in card["question"] and card["options"] == [
        "Go on",
        "Ask for changes",
        "Stop",
    ]
    answer(client, card, "Stop")
    snap = wait_run(client, cid, run_id)
    assert row(snap)["status"] == "stopped", row(snap)
    assert not [one for one in lines(snap) if "not asked" in one], lines(snap)


@pytest.mark.parametrize(
    "said, content, refused",
    [
        # (Words of the Orchestrator's own, or of an agent's report: never the user's leave.)
        ("decide everything yourselves", "Build the greeting page.", NOT_THEIRS),
        # (A word or two is in any message: as suggest_preference's quote, at least QUOTE_LEAST.)
        ("ask", MESSAGE, NOT_THEIRS),
        # (A turn KOLONİ started itself: its message is not the user's.)
        (SAID, None, TURN_NOT_THEIRS),
    ],
)
def test_a_sentence_that_is_not_the_users_is_refused_and_the_lead_is_not_opened(
    make_client, wait_run, project_dir, said, content, refused
):
    client, _model = make_client(
        {"Lead": [opens(said=said), text("refused")], LEAD: [text("never opened")]}
    )
    web = teams_of(client)["Web app"]
    rows = (web, asks_after(client, "Spec", "Spec writer", "Write the spec"))
    if content is None:
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        teams = [{"team_id": web["id"], "recipe_id": rows[1]["id"]}]
        patched = client.patch(
            f"/api/conversations/{cid}",
            json={"spawn_approval": "never", "teams_mode": "manual", "teams": teams},
            headers=OWN,
        )
        assert patched.status_code == 200, patched.text
        run_id = not_the_users(client, cid, MESSAGE)
    else:
        cid, run_id = chat(client, project_dir, rows, content=content)
    snap = wait_run(client, cid, run_id)
    opened = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent" and t["run_id"] == run_id]
    assert [(t["status"], refused in t["result"]) for t in opened] == [("failed", True)], opened
    assert not [a for a in snap["agents"] if a["name"] == LEAD], snap["agents"]


def test_a_card_of_a_step_that_showed_no_bug_still_asks(make_client, wait_run, project_dir):
    # (Bugfix's Reproduce it with no failing test: KOLONİ's card of the same options, not a drawn
    # Ask me - whether to go on to Fix it with nothing shown is asked all the same.)
    from tests.test_bugfix_reproduce_scenarios import GREEN, card_at_reproduce, passing
    from tests.test_bugfix_reproduce_scenarios import LEAD as BACKEND_LEAD
    from tests.test_chat_teams_scenarios import former
    from tests.test_recipe_cost_scenarios import THIN, fixed

    client, _model = make_client(
        {
            "Lead": [opens(lead=BACKEND_LEAD), text("its lead reports")],
            BACKEND_LEAD: [*THIN, text("done again")],
            "Debugger": passing(),
            "Coder": fixed(),
        },
        executor=ScriptedExecutor([GREEN]),
    )
    backend = former(client, "Backend / API")["Backend / API"]
    cid, run_id = begin(
        client,
        project_dir,
        content=MESSAGE,
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": backend["id"], "recipe_id": None}],
    )
    card = asked(card_at_reproduce(client, cid))
    assert "Go on to Fix it" in card["question"], card
    answer(client, card, "Stop")
    snap = wait_run(client, cid, run_id)
    assert row(snap)["status"] == "stopped", row(snap)
    assert not [one for one in lines(snap) if "not asked" in one], lines(snap)


def test_the_sentence_does_not_answer_a_failed_steps_card_and_stop_still_stops(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [opens(), text("its lead reports")],
            LEAD: [spawn("Coder", "build", "c1"), text("stopped")],
            "Coder": [RuntimeError("its model broke")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = chat(client, project_dir, (web, asks_after(client, "Build", "Coder", "Build it")))
    card = asked(until(client, cid, asked))
    assert card["options"] == ["Try again", "Skip", "Stop"], card
    answer(client, card, "Stop")
    snap = wait_run(client, cid, run_id)
    assert (row(snap)["status"], row(snap)["why"]) == ("stopped", "Stopped by you"), row(snap)
    assert not [one for one in lines(snap) if "not asked" in one], lines(snap)


def test_the_users_stop_on_the_team_still_stops_a_row_that_asks_nothing(
    make_client, wait_run, project_dir, gate
):
    client, _model = make_client(
        {
            "Lead": [opens(), text("its lead reports")],
            LEAD: [spawn("Spec writer", "write the spec", "s1"), spawn("Coder", "b", "c1")]
            + [text("stopped")],
            "Spec writer": [gate.step(step(write("spec.md", "s\n"))), text("never said")],
            "Coder": [text("never opened")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = chat(
        client,
        project_dir,
        (web, asks_after(client, "Spec", "Spec writer", "Write the spec", "Coder")),
    )
    gate.wait_partial()
    stop = f"/api/conversations/{cid}/teams/{web['id']}/stop"
    assert client.post(stop, headers=OWN).status_code == 200
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert (row(snap)["status"], row(snap)["why"]) == ("stopped", "Stopped by you"), row(snap)
    assert "Coder" not in [a["role_name"] for a in snap["agents"]], snap["agents"]


def test_said_on_an_agent_that_runs_no_recipe_is_left_aside(make_client, wait_run, project_dir):
    # (As a provider for a role with its own model: an argument that does not apply is not read -
    # nor checked: the Coder is opened all the same.)
    client, _model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "b", "said": "not theirs"}, "c")
                ),
                text("done"),
            ],
            "Coder": [text("built")],
        }
    )
    cid, run_id = begin(client, project_dir, content=MESSAGE, spawn_approval="never")
    snap = wait_run(client, cid, run_id)
    assert by_call(snap)[0][0] == "succeeded", by_call(snap)


def test_two_teams_each_go_past_their_ask_me_and_each_is_said(make_client, wait_run, project_dir):
    # (The live case: two teams. Each lead the Orchestrator opens carries the user's sentence; one
    # KOLONİ opens beside it (`_leads_beside`) is given it too.)
    client, _model = make_client(
        {
            "Lead": [
                pick(
                    {"team": "Web app", "recipe": "Spec", "why": "the page"},
                    {"team": "Docs", "recipe": "Words", "why": "its words"},
                ),
                opens(),
                text("done"),
            ],
            LEAD: [spawn("Spec writer", "write the spec", "s1"), text("web done")],
            "Docs lead": [spawn("Docs writer", "write the words", "d1"), text("docs done")],
            "Spec writer": [text("the spec")],
            "Docs writer": [text("the words")],
        }
    )
    asks_after(client, "Spec", "Spec writer", "Write the spec")
    asks_after(client, "Words", "Docs writer", "Write the spec")  # (the same step's name)
    cid, run_id = begin(
        client, project_dir, content=MESSAGE, spawn_approval="never", teams_mode="lead"
    )
    snap = until(client, cid, card_or_end)
    assert asked(snap) is None, asked(snap)
    snap = wait_run(client, cid, run_id)
    assert [row(snap, at)["status"] for at in range(2)] == ["done", "done"], snap["conversation"]
    said = f'"{SENTENCE}"'
    for team in ("Web app", "Docs"):
        told = NOT_ASKED.format(step="Write the spec", team=team, said=said)
        assert told in lines(snap), lines(snap)


@needs_git
def test_the_recipes_drawn_end_still_tells_the_orchestrator_to_ask_first(
    make_client, wait_run, project_dir, monkeypatch
):
    # (The end "Ask me, then in" is words to the Orchestrator - unless the user's message asked for
    # the work to go in: its reading, as before. The sentence for the steps does not reach it.)
    monkeypatch.setattr(take_in_gates, "ON", True, raising=False)
    client, _model = make_client(
        {
            "Lead": [opens(), text("its lead reports")],
            LEAD: [spawn("Coder", "build a.py", "c1"), text("done")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    drawn = graph(
        [part("do", "Build it", {"role": "Coder"}, ask_me=True)],
        [("start", "do"), ("do", "end")],
        ends=({"id": "end", "then": "in"},),
    )
    web = teams_of(client)["Web app"]
    cid, run_id = chat(client, project_dir, (web, made(client, "Ask first", drawn)), repo=True)
    snap = until(client, cid, card_or_end, timeout=LONG)
    assert asked(snap) is None, asked(snap)
    snap = wait_run(client, cid, run_id, LONG)
    (opened,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == "l1"]
    assert ASK_FIRST_END in opened["result"], opened["result"]
    assert NOT_ASKED.format(step="Build it", team="Web app", said=f'"{SENTENCE}"') in lines(snap)
