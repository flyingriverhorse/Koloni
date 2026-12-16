"""k-ask-me: a recipe's drawn "Ask me" step goes on without a card where the user's message already
said not to ask them. The Orchestrator reads that once, as it opens the recipe's lead, and gives the
user's sentence as spawn_agent's `said` (route B: no model call per card). KOLONİ checks only that
the words are the user's own in this turn (`preference_words.sentence_of`, as suggest_preference's
quote); whether they mean "don't ask me" is the Orchestrator's reading - no word list. Words that are
not theirs are set aside and said so: the lead opens all the same, its cards asked as ever. Only the
Ask me step: a failure's card and the recipe's drawn end (`ASK_FIRST_END`, words) are as they were,
and the user's Stop still stops the row. The card goes on record as the Orchestrator's answer on the
user's words (`lead_why`): never the user's own. Seen live: "... don't ask me, decide yourselves" -
two teams sat at their Ask me cards till morning."""

import pytest

from app.agent import push_words, take_in_gates
from app.agent.chat_rows_mixin import ASK_FIRST_END, NOT_ASKED, SAID_NOT_HERE
from app.db.models import Project
from app.toolbox.tools_at_work import NOT_THEIRS as TURN_NOT_THEIRS
from app.toolbox.tools_at_work import OWN_SENTENCE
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
QUOTED = f'"{SENTENCE}"'
WILL_ASK = "its Ask me steps will ask the user"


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


def chat(client, project_dir, *rows, content=MESSAGE, repo=False, **more):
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
        teams_mode="manual",
        teams=[{"team_id": team["id"], "recipe_id": recipe["id"]} for team, recipe in rows],
        **more,
    )


def lines(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def not_asked_lines(snap):
    return [one for one in lines(snap) if "not asked" in one]


def card_or_end(snap):
    return asked(snap) is not None or over(snap)


def offered_said(model, at):
    """Whether spawn_agent's `said` was offered at the model's `at`th step (of any agent)."""
    spawn_of = next(
        t["function"] for t in model.tool_args[at] if t["function"]["name"] == "spawn_agent"
    )
    return "said" in spawn_of["parameters"]["properties"]


def results(snap, run_id=None):
    return [
        t["result"]
        for t in snap["tool_calls"]
        if t["name"] == "spawn_agent" and run_id in (None, t["run_id"])
    ]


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
    # On record as a card of KOLONİ's the Orchestrator answered, on the user's words - never theirs.
    (card,) = snap["questions"]
    assert (card["status"], card["answer"], card["leave"]) == ("answered", "Go on", True), card
    assert card["lead_why"] == f"you said {QUOTED}", card
    assert "Write the spec" in card["question"], card
    # The chat says it, with the user's own sentence.
    told = NOT_ASKED.format(step="Write the spec", team="Web app", said=QUOTED)
    assert told in lines(snap), lines(snap)
    # The push judge's timeline does not hold it as the user's answer.
    with client.app.state.session_factory() as session:
        assert card["id"] not in [one[1] for one in push_words._others(session, cid)]
    # Decided for you lists it as the Orchestrator's, with nothing to Change: the next step ran.
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions", headers=OWN).json()["rows"]
    (decided,) = [one for one in rows if one["id"] == f"answer:{card['id']}"]
    assert (decided["who"], decided["why"], decided["undo"]) == (
        "orchestrator",
        f"you said {QUOTED}",
        "none",
    ), decided
    changed = client.post(
        f"/api/questions/{card['id']}/change", json={"answer": "Stop"}, headers=OWN
    )
    assert changed.status_code == 409, changed.text
    redone = client.post(
        f"/api/projects/{pid}/decisions/{card['id']}/redo", json={"answer": "Stop"}, headers=OWN
    )
    assert redone.status_code == 409, redone.text
    # Offered to the Orchestrator, which opens the recipe's lead - not to the lead itself.
    assert offered_said(model, 0) and not offered_said(model, 1)
    assert not [one for one in results(snap) if WILL_ASK in one or SAID_NOT_HERE.strip() in one]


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
    assert not not_asked_lines(snap), lines(snap)


def not_users_turn(client, project_dir, team, recipe):
    """A chat of `team` by `recipe` whose turn KOLONİ starts itself on MESSAGE: its run's id."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    teams = [{"team_id": team["id"], "recipe_id": recipe["id"]}]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={"spawn_approval": "never", "teams_mode": "manual", "teams": teams},
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    return cid, not_the_users(client, cid, MESSAGE)


@pytest.mark.parametrize(
    "said, content, why",
    [
        # (Words of the Orchestrator's own, or of an agent's report: never the user's leave.)
        ("decide everything yourselves", "Build the greeting page.", OWN_SENTENCE),
        # (A word or two is in any message: as suggest_preference's quote, at least QUOTE_LEAST.)
        ("ask", MESSAGE, OWN_SENTENCE),
        # (A turn KOLONİ started itself: its message is not the user's - nor is `said` offered.)
        (SAID, None, TURN_NOT_THEIRS),
    ],
)
def test_words_that_are_not_the_users_are_set_aside_and_the_card_asks(
    make_client, wait_run, project_dir, said, content, why
):
    client, model = make_client(
        {
            "Lead": [opens(said=said), text("its lead reports")],
            LEAD: [spawn("Spec writer", "write the spec", "s1"), text("stopped")],
            "Spec writer": [text("the spec")],
        }
    )
    web = teams_of(client)["Web app"]
    recipe = asks_after(client, "Spec", "Spec writer", "Write the spec")
    if content is None:
        cid, run_id = not_users_turn(client, project_dir, web, recipe)
    else:
        cid, run_id = chat(client, project_dir, (web, recipe), content=content)
    # The lead is opened all the same, and its card asks.
    card = asked(until(client, cid, asked))
    assert "Write the spec" in card["question"], card
    answer(client, card, "Stop")
    snap = wait_run(client, cid, run_id)
    assert not not_asked_lines(snap), lines(snap)
    said_aside = [one for one in results(snap, run_id) if WILL_ASK in one]
    assert len(said_aside) == 1 and why in said_aside[0], results(snap, run_id)
    assert offered_said(model, 0) == (content is not None)


def test_an_approved_plans_work_quotes_the_request_the_user_typed(
    make_client, wait_run, project_dir
):
    # (Plan first: the work's turn is the user's click, its message the plan; what they typed is
    # kept with it - `Message.typed` - and that is what `said` quotes, never the plan's text.)
    from tests.test_plan_take_in import approve

    client, model = make_client(
        {
            "Lead": [text("PLAN: 1. the team builds the page."), opens(), text("its lead reports")],
            LEAD: [spawn("Spec writer", "write the spec", "s1"), text("done")],
            "Spec writer": [text("the spec")],
        }
    )
    web = teams_of(client)["Web app"]
    recipe = asks_after(client, "Spec", "Spec writer", "Write the spec")
    cid, planned = chat(client, project_dir, (web, recipe), plan_first=True)
    wait_run(client, cid, planned)
    work = approve(client, planned)
    snap = until(client, cid, card_or_end)
    assert asked(snap) is None, asked(snap)
    snap = wait_run(client, cid, work)
    told = NOT_ASKED.format(step="Write the spec", team="Web app", said=QUOTED)
    assert told in lines(snap), lines(snap)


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
    assert not not_asked_lines(snap), lines(snap)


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
    assert not not_asked_lines(snap), lines(snap)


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


def test_said_on_an_agent_that_runs_no_recipe_is_said_to_do_nothing(
    make_client, wait_run, project_dir
):
    # (Not checked: the Coder is opened all the same, and its result says `said` did nothing.)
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
    ((status, result),) = by_call(snap)
    assert status == "succeeded" and SAID_NOT_HERE.strip() in result, result


def test_a_later_message_s_recipe_in_the_same_chat_asks_again(make_client, wait_run, project_dir):
    # (The sentence is kept for that run of the recipe alone: the next message's needs its own.)
    client, _model = make_client(
        {
            "Lead": [opens(), text("first done"), opens(said=None, id="l2"), text("stopped")],
            LEAD: [spawn("Spec writer", "write the spec", "s1"), text("done")]
            + [spawn("Spec writer", "the footer's spec", "s2"), text("stopped")],
            "Spec writer": [text("the spec"), text("the footer's spec")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = chat(
        client, project_dir, (web, asks_after(client, "Spec", "Spec writer", "Write the spec"))
    )
    snap = wait_run(client, cid, run_id)
    assert row(snap)["status"] == "done", row(snap)
    later = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "Now the footer."}, headers=OWN
    ).json()["run"]["id"]
    card = asked(until(client, cid, asked))
    assert "Write the spec" in card["question"] and card["run_id"] == later, card
    answer(client, card, "Stop")
    snap = wait_run(client, cid, later)
    assert len(not_asked_lines(snap)) == 1, lines(snap)


def two_teams(client):
    """Web app by Spec and Docs by Words, each with an Ask me step of the same name."""
    teams = teams_of(client)
    return (
        (teams["Web app"], asks_after(client, "Spec", "Spec writer", "Write the spec")),
        (teams["Docs"], asks_after(client, "Words", "Docs writer", "Write the spec")),
    )


def test_two_teams_each_go_past_their_ask_me_and_each_is_said(make_client, wait_run, project_dir):
    # (The live case: two teams. Each lead the Orchestrator opens carries the user's sentence; one
    # KOLONİ opens beside it (`_leads_beside`) is given it too.)
    client, model = make_client(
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
    two_teams(client)
    cid, run_id = begin(
        client, project_dir, content=MESSAGE, spawn_approval="never", teams_mode="lead"
    )
    snap = until(client, cid, card_or_end)
    assert asked(snap) is None, asked(snap)
    snap = wait_run(client, cid, run_id)
    assert [row(snap, at)["status"] for at in range(2)] == ["done", "done"], snap["conversation"]
    for team in ("Web app", "Docs"):
        told = NOT_ASKED.format(step="Write the spec", team=team, said=QUOTED)
        assert told in lines(snap), lines(snap)
    assert offered_said(model, 1)  # (the Orchestrator's step after its pick)


def test_a_row_whose_lead_was_not_given_the_sentence_asks(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": LEAD, "task": "the page", "said": SAID}, "l1"),
                    call("spawn_agent", {"role": "Docs lead", "task": "the words"}, "l2"),
                ),
                text("one stopped"),
            ],
            LEAD: [spawn("Spec writer", "write the spec", "s1"), text("web done")],
            "Docs lead": [spawn("Docs writer", "write the words", "d1"), text("stopped")],
            "Spec writer": [text("the spec")],
            "Docs writer": [text("the words")],
        }
    )
    cid, run_id = chat(client, project_dir, *two_teams(client))
    card = asked(until(client, cid, asked))
    assert card["question"].startswith("Docs: Write the spec"), card
    answer(client, card, "Stop")
    snap = wait_run(client, cid, run_id)
    assert [row(snap, at)["status"] for at in range(2)] == ["done", "stopped"], snap["conversation"]
    told = NOT_ASKED.format(step="Write the spec", team="Web app", said=QUOTED)
    assert not_asked_lines(snap) == [told], lines(snap)


@needs_git
def test_the_recipes_drawn_end_still_tells_the_orchestrator_to_ask_first(
    make_client, wait_run, project_dir, monkeypatch
):
    # (The end "Ask me, then in" is words to the Orchestrator - unless the user's message asked for
    # the work to go in: its reading, as before. The sentence for the steps does not reach it.)
    # (take_in on - `tests/conftest` turns it off in a module not in TAKE_IN_ON, and the end's
    # words wait on the lead's branch card; dead, and harmless, once the plain way in is gone.)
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
    assert NOT_ASKED.format(step="Build it", team="Web app", said=QUOTED) in lines(snap)
