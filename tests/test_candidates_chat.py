"""Candidates from the chat, through the real runner with the fake model: a message whose wish asks
for candidates (`MessageIn.candidates`, the app's own page only) lets its turn's Orchestrator open
them with spawn_agent's `ways` - the role, how many (the user's number kept) and the models its own
choice. KOLONİ opens the others beside the call, each in a copy of its own; the pick and Take in go
as a recipe's step of candidates does. The turn's Run holds it all (`Run.teams`): no team, no row
of the chat's."""

import json
import time

from sqlalchemy import select

from app.db.models import ConversationTeam, Run, Team
from app.teams import candidates_chat, recipe_run
from tests.conftest import Gate, scaled
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_evolve_scenarios import MEASURE, SCRIPT, leftover_copies, measures
from tests.test_recipe_run_scenarios import answer, asked, one_step
from tests.test_spawn import call, step

OWN = {"Origin": "http://127.0.0.1:8790"}


def ways(n, role="Coder", task="write a.py", id="c1", **more):
    return call("spawn_agent", {"role": role, "task": task, "ways": n, **more}, id)


def coders(*sizes):
    """Coder, Coder 2, ... each writes a.py of `sizes[i]` characters, then answers."""
    names = ["Coder", *(f"Coder {n}" for n in range(2, len(sizes) + 1))]
    return {
        name: [step(write("a.py", "x" * size, id=f"w{i}")), text("built")]
        for i, (name, size) in enumerate(zip(names, sizes, strict=True))
    }


def chat(client, project_dir, mode="full_auto", measure=MEASURE, **patch):
    """A project chat at `mode`, the measure script in the folder (and as the project's measure
    command where `measure`)."""
    (project_dir / "measure.py").write_text(SCRIPT, encoding="utf-8")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    if measure:
        patched = client.patch(
            f"/api/projects/{pid}", json={"measure_command": measure}, headers=OWN
        )
        assert patched.status_code == 200, patched.text
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": mode, "spawn_approval": "never", **patch},
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    return cid


def send(client, cid, content="fix the login form", wish=None, headers=OWN, **more):
    body = {"content": content, **more}
    if wish is not None:
        body["candidates"] = wish
    return client.post(f"/api/conversations/{cid}/messages", json=body, headers=headers)


def sent(client, cid, content="fix the login form", wish=None, **more):
    posted = send(client, cid, content, wish, **more)
    assert posted.status_code == 201, posted.text
    return posted.json()["run"]["id"]


def turn(snap, run_id):
    return next(run for run in snap["runs"] if run["id"] == run_id)


def drawn(snap, run_id):
    """The turn's Candidates entry as the page draws it (`RunOut.teams`)."""
    (one,) = [t for t in turn(snap, run_id)["teams"] or [] if t["team_id"] == "koloni-candidates"]
    return one["state"]


def held(client, run_id):
    """The turn's Candidates entry as the Run holds it (extra keys and all)."""
    with client.app.state.runner._factory() as session:
        return candidates_chat.wish_of(session.get_one(Run, run_id))


def offered(model, name="Lead"):
    """Each step of `name`'s: its spawn_agent schema's properties, and its description."""
    found = []
    for messages, tools in zip(model.calls, model.tool_args, strict=True):
        system = str(messages[0]["content"])
        said = system.split("Your name here is ", 1)
        if (said[1].split(".", 1)[0] if len(said) > 1 else "Lead") != name:
            continue
        spawn = next(
            (t["function"] for t in tools or [] if t["function"]["name"] == "spawn_agent"), None
        )
        found.append((spawn["parameters"]["properties"], spawn["description"]) if spawn else None)
    return found


def spawns(snap):
    return [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]


# --- the run ---------------------------------------------------------------------------------


def test_candidates_from_the_chat_run_n_of_the_role_in_their_own_copies_and_end_with_the_pick_card(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {"Lead": [step(ways(3)), text("tried it three ways")], **coders(5, 30, 12)}
    )
    cid = chat(client, project_dir, mode="auto_edit", measure=None)
    run_id = sent(client, cid, "/candidates fix it", {"kind": "candidates", "most": None})
    snap = until(
        client, cid, lambda s: asked(s) and "Which candidate" in asked(s)["question"], timeout=60
    )
    card = asked(snap)
    assert card["question"].startswith("Candidates: Try it 3 ways:"), card["question"]
    # (Its cost: no recipe runs it, and no Reviewer looks before a pick typed in the chat.)
    assert (
        "At most, each time they are opened: 3 agent runs (3 candidates × 1 round), 2 Judge requests and"
        in card["question"]
    )
    assert "recipe" not in card["question"] and "Reviewer" not in card["question"]
    told = " ".join(t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert "each time they are opened: 3 agent runs" in told, (
        told
    )  # (the step's start says the card's line)
    assert "comes to it" not in told and "Reviewer looks" not in told, told
    names = sorted(a["name"] for a in snap["agents"] if a["name"].startswith("Coder"))
    assert names == ["Coder", "Coder 2", "Coder 3"]
    # Each in a copy of its own: nothing is in the project before the pick and Take in.
    assert not (project_dir / "a.py").exists()
    answer(client, card, "Coder 2")
    snap = until(
        client, cid, lambda s: asked(s) and "Ready for you" in asked(s)["question"], timeout=60
    )
    assert drawn(snap, run_id)["status"] == recipe_run.READY
    answer(client, asked(snap), "Take in")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
    state = drawn(snap, run_id)
    assert (state["status"], state["team"], state["recipe"]) == ("in", "Candidates", "Candidates")
    assert [s["name"] for s in state["steps"]][0] == "Try it 3 ways"
    assert leftover_copies(client) == []
    (first,) = [t for t in spawns(snap) if t["provider_call_id"] == "c1"]
    assert (
        "Try it 3 ways takes 3 candidates, 1 opened: KOLONİ opened 2 more Coder"
        in (first["result"])
    )
    # `ways` was the Orchestrator's to give, in this turn alone.
    assert "ways" in offered(model)[0][0]


def test_at_full_auto_with_a_measure_command_koloni_picks_the_best(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {"Lead": [step(ways(3)), text("tried it three ways")], **coders(5, 30, 12)}
    )
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": None})
    snap = wait_run(client, cid, run_id, timeout=90)
    state = drawn(snap, run_id)
    assert state["status"] == "in", state
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
    assert len(measures(snap)) == 3 and state["steps"][0]["best"] == 30.0
    assert leftover_copies(client) == []
    # The note the next turn reads names them (`_continuation_note`, after the turn's end).
    with client.app.state.runner._factory() as session:
        from app.db.models import BoardPost

        notes = session.scalars(select(BoardPost.content).where(BoardPost.koloni)).all()
    assert any("Candidates (Candidates)" in one for one in notes), notes


def test_evolve_rounds_come_from_settings_and_go_round_while_under_the_target(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                step(ways(2)),
                step(call("spawn_agent", {"role": "Coder", "task": "again"}, "c2")),
                text("done"),
            ],
            **coders(10, 20, 90, 5),
        }
    )
    assert client.patch("/api/settings", json={"evolve_rounds": 2}, headers=OWN).status_code == 200
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "/evolve make it long", {"kind": "evolve", "most": None})
    snap = wait_run(client, cid, run_id, timeout=120)
    state = drawn(snap, run_id)
    assert (state["status"], state["team"], state["recipe"]) == ("in", "Evolve", "Evolve"), state
    assert state["steps"][0]["name"] == "Evolve it" and state["steps"][0]["round"] == 1
    assert state["steps"][0]["rounds"] == 2  # (in all: the page says "Round 2 of 2")
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 90
    graph = held(client, run_id)["graph"]
    assert graph["loops"] == [{"from": "try", "to": "try", "rounds": 1}]
    assert graph["steps"][0]["who"]["target"] == candidates_chat.EVOLVE_TARGET == 80
    # The round notes: a next round after the first (20, under the target), none after the last.
    from app.db.models import BoardPost
    from app.teams.evolve import ROUND_RESULT

    with client.app.state.runner._factory() as session:
        said = session.scalars(
            select(BoardPost.content).where(
                BoardPost.koloni, BoardPost.content.startswith(ROUND_RESULT)
            )
        ).all()
    notes = {one.removeprefix(ROUND_RESULT).split(" ")[0]: one for one in said}
    assert "a next round starts" in notes["1"] and "a next round" not in notes["2"], notes


def test_evolve_with_no_measure_command_runs_one_round_and_says_why(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {"Lead": [step(ways(2)), text("done"), text("done")], **coders(5, 30)}
    )
    cid = chat(client, project_dir, mode="auto_edit", measure=None)
    run_id = sent(client, cid, "/evolve x", {"kind": "evolve", "most": 2})
    card = asked(
        until(client, cid, lambda s: asked(s) and "Which candidate" in asked(s)["question"], 60)
    )
    assert recipe_run.ONE_ROUND in card["question"], card["question"]
    answer(client, card, "Coder 2")
    snap = until(client, cid, lambda s: drawn(s, run_id)["status"] != "running", timeout=60)
    assert len([a for a in snap["agents"] if a["name"].startswith("Coder")]) == 2
    assert drawn(snap, run_id)["steps"][0]["round"] == 0


# --- the Orchestrator never starts it by itself ---------------------------------------------


def test_ways_is_offered_only_in_a_turn_whose_message_asked_for_candidates(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                text("plain one"),
                step(ways(2)),
                text("tried"),
                text("plain two"),
            ],
            **coders(5, 30),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, sent(client, cid, "hello"))
    wait_run(client, cid, sent(client, cid, wish={"kind": "candidates", "most": None}), 60)
    wait_run(client, cid, sent(client, cid, "/candidates 2 said in words"))
    lead = offered(model)
    assert len(lead) == 4, lead
    plain_one, before, after, plain_two = lead
    assert "ways" not in plain_one[0] and "ways" not in plain_two[0]
    # In the wish turn, before its call and after it: offered (the tools stay the same all turn).
    assert before[0]["ways"] == candidates_chat.WAYS_PROPERTY == after[0]["ways"]
    # A sub-agent of that very turn is never offered it.
    assert all(one is None or "ways" not in one[0] for one in offered(model, "Coder"))


def test_ways_outside_such_a_turn_is_refused_with_why_and_opens_nothing(
    make_client, wait_run, project_dir
):
    client, _model = make_client({"Lead": [step(ways(3)), text("done")], **coders(5, 6, 7)})
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "/candidates 3 fix it")  # (the words alone: no wish)
    snap = wait_run(client, cid, run_id)
    (refused,) = spawns(snap)
    assert refused["status"] == "failed"
    assert refused["result"] == f"error: {candidates_chat.WAYS_NOT_HERE}"
    assert not [a for a in snap["agents"] if a["name"].startswith("Coder")]
    assert turn(snap, run_id)["teams"] is None


def test_a_message_that_says_candidates_in_words_starts_none(make_client, wait_run, project_dir):
    """Words alone - the user's, an agent's to another, a sub-agent's own spawn_agent - never
    start candidates: only the field of the app's own page does."""
    client, model = make_client(
        {
            "Lead": [step(ways(2)), text("done")],
            # (one of the user's candidates asks for candidates itself: refused, nothing opened)
            "Coder": [step(ways(2, task="more", id="sub")), *coders(5)["Coder"]],
            "Coder 2": coders(5, 30)["Coder 2"],
        }
    )
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "/candidates 2 x", {"kind": "candidates", "most": 2})
    snap = wait_run(client, cid, run_id, timeout=60)
    sub = next(t for t in spawns(snap) if t["provider_call_id"] == "sub")
    assert sub["result"] == f"error: {candidates_chat.WAYS_NOT_HERE}"
    assert sorted(a["name"] for a in snap["agents"] if a["depth"] > 0) == ["Coder", "Coder 2"]
    # The next message says the same words, with no wish: no entry, no `ways`.
    later = sent(client, cid, "/candidates 2 x")
    wait_run(client, cid, later)
    assert turn(client.get(f"/api/conversations/{cid}").json(), later)["teams"] is None
    assert "ways" not in offered(model)[-1][0]


def test_candidates_open_once_a_turn(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                # (two `ways` calls of one reply are one opening: 3 in all, as the user asked)
                step(ways(3, id="a"), ways(3, id="b")),
                step(ways(2, id="again")),
                text("done"),
            ],
            **coders(5, 30, 12),
        }
    )
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": 3})
    snap = wait_run(client, cid, run_id, timeout=90)
    assert sorted(a["name"] for a in snap["agents"] if a["depth"] > 0) == [
        "Coder",
        "Coder 2",
        "Coder 3",
    ]
    again = next(t for t in spawns(snap) if t["provider_call_id"] == "again")
    assert again["result"] == "error: " + candidates_chat.WAYS_TWICE.format(role="Coder")


# --- the user's number is kept -------------------------------------------------------------


def test_the_users_number_is_kept_whatever_ways_the_orchestrator_gives(
    make_client, wait_run, project_dir
):
    for given in (5, 2):
        client, _model = make_client(
            {"Lead": [step(ways(given)), text("done")], **coders(5, 30, 12)}
        )
        (folder := project_dir / str(given)).mkdir()
        cid = chat(client, folder)
        run_id = sent(client, cid, wish={"kind": "candidates", "most": 3})
        snap = wait_run(client, cid, run_id, timeout=90)
        opened = [a for a in snap["agents"] if a["depth"] > 0]
        assert len(opened) == 3, (given, [a["name"] for a in opened])
        (first,) = [t for t in spawns(snap) if t["provider_call_id"] == "c1"]
        assert candidates_chat.USERS_NUMBER.format(n=3) in first["result"], first["result"]


def test_without_a_number_the_orchestrator_chooses_within_settings_at_most(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [step(ways(4, id="four")), step(ways(3, id="three")), text("done")],
            **coders(5, 30, 12),
        }
    )
    cid = chat(client, project_dir)  # (Settings' Candidates at most: 3, its usual)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": None})
    snap = wait_run(client, cid, run_id, timeout=90)
    four = next(t for t in spawns(snap) if t["provider_call_id"] == "four")
    assert four["result"] == "error: " + candidates_chat.WAYS_BOUNDS.format(most=3)
    assert four["result"] == "error: ways is 2 to 3 (Settings › Limits and money)"
    assert len([a for a in snap["agents"] if a["depth"] > 0]) == 3
    assert held(client, run_id)["graph"]["steps"][0]["who"]["most"] == 3


def test_a_role_off_or_not_here_is_refused_with_problems_words(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                step(ways(2, role="Nobody", id="nobody")),
                step(ways(2, role="Tester", id="off")),
                text("done"),
            ]
        }
    )
    with client.app.state.runner._factory() as session:
        from app.db.models import Role

        session.scalars(select(Role).where(Role.name == "Tester")).one().enabled = False
        session.commit()
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": 2})
    snap = wait_run(client, cid, run_id, timeout=30)
    said = {t["provider_call_id"]: t["result"] for t in spawns(snap)}
    assert said["nobody"] == "error: " + candidates_chat.WAYS_WRONG.format(
        why="“Nobody” is no role here"
    )
    assert said["off"] == "error: " + candidates_chat.WAYS_OFF.format(role="Tester")
    assert not [a for a in snap["agents"] if a["depth"] > 0]
    assert not held(client, run_id).get("graph")  # (refused: `ways` may be given again)


# --- what the Orchestrator is told -----------------------------------------------------------


def test_the_orchestrator_is_told_the_wish_and_then_the_step(make_client, wait_run, project_dir):
    client, model = make_client({"Lead": [step(ways(3)), text("done")], **coders(5, 30, 12)})
    cid = chat(client, project_dir)
    wait_run(client, cid, sent(client, cid, wish={"kind": "candidates", "most": 3}), 90)
    (before, after) = offered(model)
    assert (
        "\nNow: the user asked for candidates in this message (/candidates): pick the role the "
        "task needs and open it once with spawn_agent and ways = 3, the user's number"
    ) in before[1], before[1]
    assert "Say in your first words how many of which role you open." in before[1]
    assert "the user asked for candidates in this message" not in after[1]


def test_an_orchestrator_that_answers_without_opening_is_told_to_open_the_role_with_ways(
    make_client, wait_run, project_dir
):
    client, model = make_client({"Lead": [text("one"), text("two"), text("three")]})
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": None})
    snap = wait_run(client, cid, run_id)
    told = [
        str(m["content"])
        for call_ in model.calls_of["Lead"]
        for m in call_
        if "Not the end yet" in str(m["content"])
    ]
    nudge = (
        "the Candidates team has to work on this message and did not: open "
        f"{candidates_chat.OPEN_WITH_WAYS} with spawn_agent"
    )
    assert told and all(nudge in one for one in told), told
    assert not any("one of its roles ()" in one for one in told)
    assert len(model.calls_of["Lead"]) <= 3  # (at most twice: then its answer stands)
    # It never opened them: the entry is as the message left it, waiting - not drawn.
    assert drawn(snap, run_id)["status"] == recipe_run.WAITING
    assert not held(client, run_id).get("graph")


# --- the chat's own teams, the turn, the page ------------------------------------------------


def test_the_chats_own_teams_sit_out_the_wish_turn_and_run_at_the_next_message(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                step(ways(2)),
                text("tried"),
                step(call("spawn_agent", {"role": "Spec writer", "task": "the spec"}, "s1")),
                text("specced"),
            ],
            **coders(5, 30),
            "Spec writer": [step(write("spec.md", "the spec\n", id="ws")), text("written")],
        }
    )
    spec = one_step(client, "Spec it", "Spec writer")
    web = teams_of(client)["Web app"]["id"]
    cid = chat(
        client,
        project_dir,
        teams_mode="manual",
        teams=[{"team_id": web, "recipe_id": spec["id"]}],
    )
    before = client.get(f"/api/conversations/{cid}").json()["conversation"]["teams"]
    first = sent(client, cid, wish={"kind": "candidates", "most": 2})
    snap = wait_run(client, cid, first, timeout=90)
    assert drawn(snap, first)["status"] == "in"
    # Their row, byte for byte as it was; no Candidates row in the chat's teams, ever.
    assert snap["conversation"]["teams"] == before
    assert [t["team_id"] for t in turn(snap, first)["teams"]] == ["koloni-candidates"]
    with client.app.state.runner._factory() as session:
        assert session.scalars(select(ConversationTeam.team_id)).all() == [web]
    # The next message: the chat's own team works, its recipe on that turn.
    second = sent(client, cid, "write the spec")
    snap = wait_run(client, cid, second, timeout=60)
    (row,) = snap["conversation"]["teams"]
    assert (row["state"]["run_id"], row["state"]["recipe"]) == (second, "Spec it"), row
    assert [t["team_id"] for t in turn(snap, second)["teams"]] == [web]


def test_two_wish_messages_queued_one_after_another_each_keep_their_own(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client({"Lead": [gate.step(text("one")), *[text("more")] * 6]})
    cid = chat(client, project_dir)
    first = sent(client, cid, wish={"kind": "candidates", "most": 2})
    gate.wait_partial()
    second = sent(client, cid, "/evolve", {"kind": "evolve", "most": 3})
    third = sent(client, cid, "a plain one")
    runner = client.app.state.runner
    assert runner._wish_turns == {cid: first}  # (the queued ones change nothing of it)
    assert held(client, first)["wish"] == {"kind": "candidates", "most": 2}
    assert held(client, second)["wish"] == {"kind": "evolve", "most": 3}
    assert held(client, third) is None
    gate.release()
    wait_run(client, cid, first)
    wait_run(client, cid, second)
    snap = wait_run(client, cid, third)
    assert turn(snap, third)["teams"] is None and runner._wish_turns == {}


def test_pick_teams_is_refused_in_a_wish_turn(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [
                step(call("pick_teams", {"teams": [{"team": "Web app", "why": "it is"}]}, "p1")),
                text("one"),
                text("two"),
                text("three"),
            ]
        }
    )
    cid = chat(client, project_dir, teams_mode="lead")
    run_id = sent(client, cid, wish={"kind": "candidates", "most": None})
    snap = wait_run(client, cid, run_id)
    (picked,) = [t for t in snap["tool_calls"] if t["name"] == "pick_teams"]
    assert picked["result"] == f"error: {candidates_chat.NO_PICK_HERE}"
    assert snap["conversation"]["teams"] == []
    first_tools = model.tool_args[0]
    assert "pick_teams" not in [t["function"]["name"] for t in first_tools]
    # (and, in Lead mode with no team, never "you picked no team": the user's candidates are)
    said = [str(m["content"]) for c in model.calls_of["Lead"] for m in c]
    assert not any("you picked no team" in one for one in said)


def test_take_in_and_discard_after_the_turn_find_the_candidates_row(
    make_client, wait_run, project_dir
):
    client, _model = make_client({"Lead": [step(ways(2)), text("done")], **coders(5, 30)})
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": 2})
    wait_run(client, cid, run_id, timeout=90)
    runner, seen, events = client.app.state.runner, [], []
    emit = runner.bus.emit
    runner.bus.emit = lambda *a, **k: (events.append(a[2]), emit(*a, **k))[1]

    def how(row, team, lead, state):  # (as Take in or Discard moves the turn's rows on)
        seen.append(row.team_id)
        state["why"] = "moved on after the turn"
        return True

    # The turn let go of its Candidates as it ended (its `finally` may come just after its status).
    deadline = time.monotonic() + scaled(10)
    while runner._wish_turns and time.monotonic() < deadline:
        time.sleep(0.05)
    assert runner._wish_turns == {}
    runner._change_rows(cid, run_id, how)
    assert seen == ["koloni-candidates"]
    assert held(client, run_id)["live"]["why"] == "moved on after the turn"
    assert held(client, run_id)["state"]["why"] == "moved on after the turn"
    assert "run.updated" in events  # (the page draws it from the turn)


def test_the_frame_and_the_strip_are_drawn_from_the_run_and_survive_a_reload(
    make_client, wait_run, project_dir
):
    client, _model = make_client({"Lead": [step(ways(2)), text("done")], **coders(5, 30)})
    runner, updates = client.app.state.runner, []
    emit = runner.bus.emit

    def kept(cid, run_id, kind, payload, *more, **named):
        if kind == "run.updated" and payload.get("teams"):
            updates.append(payload["teams"][0]["state"]["status"])
        return emit(cid, run_id, kind, payload, *more, **named)

    runner.bus.emit = kept
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": 2})
    wait_run(client, cid, run_id, timeout=90)
    # (waiting while the message's turn starts; then the step, from its begin to its Take in)
    assert "running" in updates and updates[-1] == "in", updates
    again = drawn(client.get(f"/api/conversations/{cid}").json(), run_id)  # (a reload)
    assert again["status"] == "in" and again["steps"][0]["draws"] == {"Coder": 2}
    assert len(again["agents"]) == 2


def test_a_restart_marks_an_open_candidates_entry_interrupted_and_send_again_runs_it(
    make_client, wait_run, project_dir
):
    from app.agent.merge import _recover_teams

    gate = Gate()
    client, _model = make_client(
        {"Lead": [gate.step(text("first")), step(ways(2)), text("done")], **coders(5, 30)}
    )
    cid = chat(client, project_dir)
    first = sent(client, cid, "first")
    gate.wait_partial()
    queued = sent(client, cid, wish={"kind": "candidates", "most": 2})
    runner = client.app.state.runner
    with runner._factory() as session:
        # A step open when KOLONİ stopped (made by hand: a restart is not run here)...
        open_run = session.get_one(Run, first)
        open_run.teams = [
            {
                **candidates_chat.entry(first, candidates_chat.CandidatesWish(kind="candidates")),
                "live": {"run_id": first, "status": "running"},
            }
        ]
        # ...and the wish message still queued, as a restart leaves it.
        session.get_one(Run, queued).status = "interrupted"
        _recover_teams(session)
        session.commit()
        marked = candidates_chat.wish_of(session.get_one(Run, first))
        waiting = candidates_chat.wish_of(session.get_one(Run, queued))
    assert (marked["live"]["status"], marked["state"]["status"]) == ("interrupted",) * 2
    assert marked["state"]["why"] == recipe_run.RESTARTED
    assert waiting["state"]["status"] == recipe_run.WAITING  # (never begun: nothing to mark)
    gate.release()
    wait_run(client, cid, first)
    again = client.post(f"/api/runs/{queued}/send", json={}, headers=OWN)
    assert again.status_code == 200, again.text
    snap = wait_run(client, cid, queued, timeout=90)
    assert drawn(snap, queued)["status"] == "in"
    assert len([a for a in snap["agents"] if a["run_id"] == queued and a["depth"]]) == 2


def test_stop_and_finish_now_on_the_frame_stop_the_candidates(make_client, wait_run, project_dir):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(ways(2)), text("done")],
            "Coder": [gate.step(text("built"))],
            "Coder 2": [text("built")],
        }
    )
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": 2})
    gate.wait_partial()
    stopped = client.post(f"/api/conversations/{cid}/teams/koloni-candidates/stop", headers=OWN)
    assert stopped.status_code in (200, 204), stopped.text
    gate.release()
    snap = wait_run(client, cid, run_id, timeout=60)
    state = drawn(snap, run_id)
    assert (state["status"], state["why"]) == ("stopped", "Stopped by you"), state


def test_it_does_not_need_the_ready_evolve_recipe(make_client, wait_run, project_dir):
    client, _model = make_client({"Lead": [step(ways(2)), text("done")], **coders(5, 90)})
    ready = next(r for r in client.get("/api/recipes").json()["recipes"] if r["name"] == "Evolve")
    assert client.delete(f"/api/recipes/{ready['id']}", headers=OWN).status_code == 204
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "/evolve", {"kind": "evolve", "most": None})
    snap = wait_run(client, cid, run_id, timeout=90)
    assert drawn(snap, run_id)["status"] == "in"


def test_no_team_row_is_made_and_no_team_list_changes(make_client, wait_run, project_dir):
    client, _model = make_client({"Lead": [step(ways(2)), text("done")], **coders(5, 30)})
    teams = client.get("/api/teams").json()
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": 2})
    snap = wait_run(client, cid, run_id, timeout=90)
    assert client.get("/api/teams").json() == teams
    assert snap["conversation"]["teams"] == []
    with client.app.state.runner._factory() as session:
        assert session.get(Team, candidates_chat.CANDIDATES_TEAM) is None
        assert session.scalars(select(ConversationTeam)).all() == []
    # (History lists the user's teams and recipes: a message's Candidates are neither)
    history = client.get("/api/roles/history").json()
    assert "Candidates" not in json.dumps([history["teams"], history["recipes"]]), history


def test_the_candidates_have_no_shared_folder_and_no_you_picked_no_team_line(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [step(ways(2)), text("done")],
            "Coder": [
                step(call("write_shared", {"path": "candidates/x.md", "text": "hi"}, "sh")),
                *coders(5)["Coder"],
            ],
            "Coder 2": coders(5, 30)["Coder 2"],
        }
    )
    cid = chat(client, project_dir, teams_mode="lead")  # (the Orchestrator picks: none picked)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": 2})
    snap = wait_run(client, cid, run_id, timeout=90)
    (shared,) = [t for t in snap["tool_calls"] if t["name"] == "write_shared"]
    assert shared["status"] == "failed", shared
    assert not (project_dir / ".koloni" / "shared").exists()
    offered_names = {
        t["function"]["name"]
        for messages, tools in zip(model.calls, model.tool_args, strict=True)
        for t in tools or []
    }
    assert not {"read_shared", "write_shared"} & offered_names
    said = [str(m["content"]) for c in model.calls_of["Lead"] for m in c]
    assert not any("you picked no team" in one for one in said)
