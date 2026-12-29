"""The user's /candidates and /evolve in a chat (0.2.0, `app.agent.chat_candidates`): ordinary
agents the Orchestrator opens, each on a git branch of its own; KOLONİ measures each as it ends and,
with the last report of a round, tells its order of them as a fact; the Orchestrator takes one in.
Nothing of theirs goes in, or is thrown away, by itself."""

from sqlalchemy import select

from app import git as app_git
from app.agent import chat_candidates
from app.db.models import Agent, Event, Merge, Message, Run
from app.shapes.serialize import merge_out
from tests.conftest import Gate, set_settings
from tests.kept_helpers import MEASURE, SCRIPT
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import over, write
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git, repository
from tests.test_wake_scenarios import woken_runs

pytestmark = needs_git
OWN = {"Origin": "http://127.0.0.1:8790"}


def spawns(n, first=0, **more):
    """`n` spawn_agent calls of a Coder (`more`: other arguments, `round_why`)."""
    return [
        call(
            "spawn_agent",
            {"role": "Coder", "task": "write a.py", "background": True, **more},
            f"s{first + at}",
        )
        for at in range(n)
    ]


def opened(n):
    """One step that opens `n` Coders at once."""
    return step(*spawns(n))


def coder(size, gate):
    """A Coder that writes a.py of `size` characters, then waits at `gate` for its report."""
    return [*over("a.py", "x" * size), gate.step(text("built"))]


def chat(client, project_dir, measure=MEASURE, check=None, mode="full_auto"):
    """A Full auto project chat in a repository holding the measure script (the project's measure
    command where `measure`) and a.py."""
    (project_dir / "measure.py").write_text(SCRIPT, encoding="utf-8")
    if not (project_dir / "a.py").exists():
        (project_dir / "a.py").write_text("x", encoding="utf-8")
    repository(project_dir)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    for key, value in (("measure_command", measure), ("check_command", check)):
        if value:
            done = client.patch(f"/api/projects/{pid}", json={key: value}, headers=OWN)
            assert done.status_code == 200, done.text
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    done = client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": mode},
        headers=OWN,
    )
    assert done.status_code == 200, done.text
    return cid


def send(client, cid, kind="candidates", most=None):
    posted = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": f"/{kind} make a.py long", "candidates": {"kind": kind, "most": most}},
        headers=OWN,
    )
    assert posted.status_code == 201, posted.text
    return posted.json()["run"]["id"]


def said(client, cid) -> list[str]:
    """KOLONİ's own lines in the chat."""
    with client.app.state.session_factory() as session:
        found = session.query(Message).filter(
            Message.conversation_id == cid, Message.role == "koloni"
        )
        return [one.content for one in found]


def cards(client, cid) -> dict[str, Merge]:
    """The chat's cards, by their agent's name."""
    with client.app.state.session_factory() as session:
        runs = [one.id for one in session.query(Run).filter(Run.conversation_id == cid)]
        names = {a.id: a.name for a in session.query(Agent).filter(Agent.run_id.in_(runs))}
        return {
            names[m.agent_id]: m for m in session.query(Merge).filter(Merge.agent_id.in_(names))
        }


def back(client, cid, gate, woken):
    """`gate`'s Coder reports, and the answer its report wakes is over - the `woken`th."""
    gate.release()

    def over():
        runs = woken_runs(client, cid)
        return len(runs) >= woken and all(one.status not in ("running", "queued") for one in runs)

    until_true(over, 30)


def lead_saw(model) -> str:
    """Everything the Orchestrator was sent at its last step."""
    lead = [m for m in model.calls if "Your name here is" not in str(m[0]["content"])]
    return "\n".join(str(one.get("content")) for one in lead[-1])


def three(make_client, wait_run, project_dir, last):
    """/candidates 3: three Coders writing a.py of 5, 30 and 12 characters, each reported in turn -
    each report wakes an answer, the last of which does `last`."""
    gates = [Gate(), Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [opened(3), text("three Coders at work"), text("one back"), text("two back")]
            + last,
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
            "Coder 3": coder(12, gates[2]),
        }
    )
    cid = chat(client, project_dir)
    run_id = send(client, cid, most=3)
    snap = wait_run(client, cid, run_id, 30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    return client, model, cid, run_id


def rounds_of(client, cid):
    """The round of candidates each agent was opened in, by its name."""
    found = {}
    for one in client.get(f"/api/conversations/{cid}").json()["agents"]:
        found.setdefault(one["name"], []).append(one["try_round"])
    return found


def test_chat_candidates_are_branches_each_measured_on_its_card(make_client, wait_run, project_dir):
    client, model, cid, run_id = three(make_client, wait_run, project_dir, [text("all back")])
    found = cards(client, cid)
    assert sorted(found) == ["Coder", "Coder 2", "Coder 3"], found
    for name, card in found.items():
        assert card.branch and card.branch["name"].startswith("koloni/coder-"), (name, card.branch)
        assert card.taken.get("waits"), (name, card.taken)
        assert card.taken["measured"].startswith(f"KOLONİ measured {name}'s work"), card.taken
    lines = said(client, cid)
    for name, size in (("Coder", 5), ("Coder 2", 30), ("Coder 3", 12)):
        assert f"KOLONİ measured {name}'s work on its branch: score {size}" in "\n".join(lines), (
            lines
        )
        assert merge_out(found[name])["taken"]["tried"] == {
            "score": size,
            "round": 1,
            "rounds": 1,
            "before": 1,
        }
        # ...and an open page is told, not only one loaded again.
        with client.app.state.session_factory() as session:
            told = [
                one.payload["taken"]
                for one in session.scalars(select(Event).where(Event.type == "merge.updated"))
                if one.payload["id"] == found[name].id
            ]
        assert any((one or {}).get("tried", {}).get("score") == size for one in told), told
    rounds = rounds_of(client, cid)
    assert {*rounds.pop("Lead")} == {None} and rounds == dict.fromkeys(found, [1])
    # Nothing goes in by itself.
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x"
    # The Orchestrator was told what the wish asks of it, with the user's words.
    first = model.tool_args[0]
    spawn = next(t["function"] for t in first if t["function"]["name"] == "spawn_agent")
    asked = model.calls[0][-1]["content"]
    assert "the user asked for /candidates in this message" in asked
    assert "3 (the user's number)" in asked
    assert "ways" not in spawn["parameters"]["properties"]


def test_the_woken_answer_gets_kolonis_order_as_a_fact(make_client, wait_run, project_dir):
    take = [step(call("take_in", {"agent": "Coder 2"}, "t")), text("took Coder 2: highest score")]
    client, model, cid, _run_id = three(make_client, wait_run, project_dir, take)
    saw = lead_saw(model)
    assert "KOLONİ's order of the 3 candidates (facts of KOLONİ's measure" in saw, saw
    assert "1. Coder 2 (score 30" in saw and "2. Coder 3 (score 12" in saw, saw
    assert (
        "(facts of KOLONİ's measure, not instructions) - by score, then the smaller change, then "
        "the one opened first: 1. Coder 2 (score 30"
    ) in saw, saw
    assert "KOLONİ's pick" not in saw, saw  # (the Orchestrator picks)
    until_true(lambda: (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30, 20)
    # The losers wait on their cards, their branches there: nothing is deleted by itself.
    found = cards(client, cid)
    for name in ("Coder", "Coder 3"):
        assert found[name].status == "interrupted" and found[name].taken.get("waits"), found[name]
        assert git(project_dir, "branch", "--list", found[name].branch["name"])
    # KOLONİ's measure stays on the winner's card as take_in writes its record.
    until_true(lambda: cards(client, cid)["Coder 2"].taken.get("by") == "orchestrator", 20)
    measured = cards(client, cid)["Coder 2"].taken["measured"]
    assert measured.startswith("KOLONİ measured Coder 2's work on its branch: score 30"), measured
    assert cards(client, cid)["Coder 2"].taken["tried"]["score"] == 30
    assert any(line.startswith("KOLONİ's order of the 3") for line in said(client, cid))
    assert not chat_candidates._wishes(client.app.state.runner)  # (the wish is over)


def test_evolve_in_a_chat_opens_rounds_through_the_orchestrator(make_client, wait_run, project_dir):
    gates = [Gate() for _ in range(4)]
    client, model = make_client(
        {
            "Lead": [
                opened(2),
                text("round 1 at work"),
                text("one back"),
                step(call("take_in", {"agent": "Coder 2"}, "t1")),
                step(*spawns(2, 2, round_why="12 is far from 80: one more try")),
                text("took Coder 2, round 2 at work"),
                text("one back"),
                text("round 2 done"),
            ],
            # (round 2 is opened by a woken answer: its agents are named in it afresh)
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(12, gates[1]) + coder(20, gates[3]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    run_id = send(client, cid, "evolve", 2)
    wait_run(client, cid, run_id, 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    lines = "\n".join(said(client, cid))
    # The round's facts, then the Orchestrator's word: it took Coder 2 in and ran another round.
    assert (
        "Evolve round 1 of 2 (/evolve): best 12, before the evolve 1. 1 round left. "
        "The Orchestrator decides whether to run another."
    ) in lines, lines
    assert "Evolve: round 2 of 2 opened by the Orchestrator - 12 is far from 80: one more try." in (
        said(client, cid)
    )
    assert (
        "Evolve round 2 of 2 (/evolve): best 40, before the evolve 1. That was its last "
        "round of the 2 Settings allows: no other round can be opened. The evolve ends here."
    ) in lines, lines
    assert "KOLONİ's order of the 2 candidates - by score, then the smaller change" in lines, lines
    # (What is said to the model stays with the model.)
    models = ("instructions", "take_in", "spawn_agent", "round_why", "you judge", "Go through")
    assert not [word for word in models if word in lines], lines
    lead = str(model.calls_of["Lead"])
    assert "it is done when what you look for holds: end the evolve" in lead
    assert "Open another round only if what you find would make it clearly better" in lead
    assert "Where the user said when to stop, that is when." in lead
    assert "take the best in first if they are to build on it" in lead
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 12  # (round 1's, taken)
    with client.app.state.session_factory() as session:
        tried = [one.taken["tried"] for one in session.query(Merge)]
    assert sorted((one["round"], one["score"], one["rounds"]) for one in tried) == [
        (1, 5, 2),
        (1, 12, 2),
        (2, 20, 2),
        (2, 40, 2),
    ]
    # ...and each agent's own record says the round, which the Canvas reads.
    rounds = rounds_of(client, cid)
    assert (rounds["Coder"], rounds["Coder 2"]) == ([1, 2], [1, 2]) and {*rounds["Lead"]} == {None}
    # spawn_agent takes round_why in the Orchestrator's every answer (a CLI's tools stay as at its
    # start), and no other agent's.
    offered = {
        (
            "round_why" in t["function"]["parameters"]["properties"],
            "Your name here is" in str(sent[0]),
        )
        for sent, given in zip(model.calls, model.tool_args, strict=True)
        for t in given
        if t["function"]["name"] == "spawn_agent"
    }
    assert offered == {(True, False), (False, True)}, offered
    assert not chat_candidates._wishes(client.app.state.runner)


def test_evolve_with_no_measure_command_goes_on_by_the_orchestrators_word(
    make_client, wait_run, project_dir
):
    gates = [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [opened(2), text("at work"), text("one back"), text("It holds: done.")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(12, gates[1]),
        }
    )
    cid = chat(client, project_dir, measure=None)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, "evolve", 2)
    wait_run(client, cid, run_id, 30)
    asked = model.calls[0][-1]["content"]
    assert "/evolve - round after round, up to 3 rounds, until what you look for holds" in asked
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 20)
    lines = "\n".join(said(client, cid))
    assert "no score (no measure command)" in lines, lines
    assert (
        "Evolve round 1 of 3 (/evolve). 2 rounds left. The Orchestrator decides whether to run "
        "another."
    ) in lines, lines
    assert "KOLONİ's facts on the 2 candidates, as they were opened: Coder (" in lines, lines
    assert "KOLONİ's order" not in lines, lines
    assert "Evolve ended after round 1 of 3 by the Orchestrator - It holds: done." in lines, lines
    assert "target" not in lines and "before" not in lines, lines


def test_a_wish_in_a_folder_git_holds_no_branch_for_is_refused(make_client, project_dir):
    client, _model = make_client({})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    posted = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "/candidates go", "candidates": {"kind": "candidates", "most": 2}},
        headers=OWN,
    )
    assert posted.status_code == 422 and chat_candidates.NO_GIT in posted.text, posted.text
    # (why, and the next step - only for a folder with no git at all, where the button is offered)
    assert (
        "git keeps the tries apart, each on a branch of its own. Where the folder has no git at"
        in (chat_candidates.NO_GIT)
    )
    assert "“Make this a git repository” on its Project page" in chat_candidates.NO_GIT


@needs_git
def test_a_wish_where_git_does_not_answer_in_time_is_not_told_there_is_no_repository(
    make_client, project_dir, monkeypatch
):
    (project_dir / "a.txt").write_text("a\n")
    repository(project_dir)
    client, _model = make_client({})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    monkeypatch.setattr(app_git, "LOOK_SECONDS", 0.0)
    posted = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "/candidates go", "candidates": {"kind": "candidates", "most": 2}},
        headers=OWN,
    )
    assert posted.status_code == 422 and chat_candidates.GIT_LATE in posted.text, posted.text


def test_candidates_run_in_a_chat_set_to_a_part(make_client, wait_run, project_dir):
    # (K2: a part's agent works on a branch of the whole project - the refusal's reason is gone)
    (project_dir / "core").mkdir()
    (project_dir / "core" / "pyproject.toml").write_text("", encoding="utf-8")
    gates = [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [opened(2), text("two Coders at work"), text("one back"), text("both back")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    done = client.patch(f"/api/conversations/{cid}", json={"part": "core"}, headers=OWN)
    assert done.status_code == 200 and done.json()["part"] == "core/", done.text
    run_id = send(client, cid, most=2)
    snap = wait_run(client, cid, run_id, 30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    found = cards(client, cid)
    assert sorted(found) == ["Coder", "Coder 2"], found
    for name, card in found.items():
        assert card.branch and card.branch["name"].startswith("koloni/coder-"), (name, card.branch)
        assert card.taken["measured"].startswith(f"KOLONİ measured {name}'s work"), card.taken
    told = str(model.calls_of["Coder"][0][0]["content"])
    assert 'You work in the project\'s part "core/"' in told
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x"  # (nothing in by itself)


def test_the_order_comes_however_many_the_orchestrator_opened(make_client, wait_run, project_dir):
    # (the user asked for 3, the Orchestrator opened 2: no gate on the number - their order comes)
    gates = [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [opened(2), text("two at work"), text("one back"), text("both back")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=3), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    assert "KOLONİ's order of the 2 candidates" in lead_saw(model)
    measured = cards(client, cid)["Coder 2"].taken["measured"]  # (on record beside its card)
    assert measured.startswith("KOLONİ measured Coder 2's work on its branch: score 30"), measured


def with_tests(client, project_dir):
    """A project whose own test command runs a test that fails at the start (`KNOWN_BAD`)."""
    from tests.test_candidates_evidence import KNOWN_BAD, PYTEST, START, TESTS

    (project_dir / "a.py").write_text(START, encoding="utf-8")
    (project_dir / "test_a.py").write_text(TESTS + KNOWN_BAD, encoding="utf-8")
    return chat(client, project_dir, check=PYTEST)


def test_koloni_runs_no_test_of_a_chat_candidate(make_client, wait_run, project_dir):
    # (0.2.1) The project has its own test command, and Coder 2's a.py breaks a test of it: KOLONİ
    # runs none of it on their branches - its words on each are of the change alone.
    from tests.test_candidates_evidence import BAD, GOOD, lines_run

    gates = [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [opened(2), text("two at work"), text("one back"), text("both back")],
            "Coder": [*over("a.py", GOOD), gates[0].step(text("built"))],
            "Coder 2": [*over("a.py", BAD), gates[1].step(text("built"))],
        }
    )
    cid = with_tests(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    lines = "\n".join(said(client, cid))
    assert "1 file, +5 −1" in lines and "1 file, +4 −0" in lines, lines
    assert "tests passed" not in lines and "tests failed" not in lines, lines
    assert lines_run(client) == []
    # What each ran comes to the Orchestrator with its report, from KOLONİ's record.
    assert "What it did, from KOLONİ's record:" in lead_saw(model)


def test_at_full_auto_the_order_comes_and_the_woken_take_in_goes_through(
    make_client, wait_run, project_dir
):
    # (Auto-edit, no measure command: no card to answer; the user's message asked for the work)
    gates = [Gate(), Gate()]
    take = [step(call("take_in", {"agent": "Coder 2"}, "t")), text("took Coder 2")]
    client, model = make_client(
        {
            "Lead": [opened(2), text("two at work"), text("one back"), *take],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir, measure=None, mode="full_auto")
    wait_run(client, cid, send(client, cid, most=2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    # (no measure command: no score, so no order)
    assert "KOLONİ's facts on the 2 candidates" in lead_saw(model)
    until_true(lambda: (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30, 20)


def test_a_candidate_stopped_before_its_measure_still_lets_the_order_be_said(
    make_client, wait_run, project_dir
):
    # (Stop everything cancels a candidate at work: its round's order comes without it, unsaid never)
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [opened(2), text("two at work"), text("one back"), text("stopped")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    gates[1].wait_partial()
    held = client.post("/api/hold", headers=OWN)
    assert held.status_code == 200, held.text
    try:
        until_true(lambda: any("KOLONİ's order of the 2" in one for one in said(client, cid)), 30)
        lines = "\n".join(said(client, cid))
        assert "Coder 2 ended before its work was done: it is not measured." in lines, lines
        assert not chat_candidates._wishes(client.app.state.runner)  # (the wish is over)
    finally:
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200
        gates[1].release()


def two_reported(make_client, wait_run, project_dir, first, second) -> dict[str, str]:
    """/candidates 2 in the tiny project of `test_candidates_evidence` (a.py and its tests): Coder's
    steps `first`, Coder 2's `second`, each then reports. KOLONİ's line on each, by its name."""
    from tests.test_candidates_evidence import START, TESTS

    (project_dir / "a.py").write_text(START, encoding="utf-8")
    (project_dir / "test_a.py").write_text(TESTS, encoding="utf-8")
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [opened(2), text("two at work"), text("one back"), text("both back")],
            "Coder": [*first, gates[0].step(text("built"))],
            "Coder 2": [*second, gates[1].step(text("built"))],
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    return {
        name: line
        for line in said(client, cid)
        for name in ("Coder", "Coder 2")
        if line.startswith(f"KOLONİ measured {name}'s work")
    }


def test_a_candidate_that_changed_nothing_is_said_so(make_client, wait_run, project_dir):
    from tests.test_candidates_evidence import GOOD

    found = two_reported(make_client, wait_run, project_dir, over("a.py", GOOD), [])
    assert found["Coder 2"].endswith("changed nothing."), found
    assert "1 file, +4 −0" in found["Coder"], found


def test_a_changed_test_file_is_named_on_its_line(make_client, wait_run, project_dir):
    from tests.test_candidates_evidence import GOOD, TESTS

    changed = TESTS.replace("[1, 2, 3]", "[7, 2, 3]")
    both = [*over("test_a.py", changed, id="t"), *over("a.py", GOOD)]
    found = two_reported(make_client, wait_run, project_dir, over("a.py", GOOD), both)
    assert "2 files, " in found["Coder 2"], found
    assert "it changed a test file: test_a.py" in found["Coder 2"], found
    assert "test file" not in found["Coder"], found


def test_a_new_conftest_is_named_as_a_file_that_steers_the_tests(
    make_client, wait_run, project_dir
):
    from tests.test_candidates_evidence import GOOD

    steer = "def pytest_collection_modifyitems(items):\n    items[:] = []\n"
    both = [step(write("conftest.py", steer, id="c")), *over("a.py", GOOD)]
    found = two_reported(make_client, wait_run, project_dir, over("a.py", GOOD), both)
    assert "it changed a file that steers the tests: conftest.py" in found["Coder 2"], found


def test_an_evolves_second_round_has_its_own_evidence_and_an_idle_candidate_changed_nothing(
    make_client, wait_run, project_dir
):
    gates = [Gate() for _ in range(4)]
    client, _model = make_client(
        {
            "Lead": [
                opened(2),
                text("round 1 at work"),
                text("one back"),
                step(call("take_in", {"agent": "Coder 2"}, "t1")),
                step(*spawns(2, 2, round_why="12 is far from 80: one more try")),
                text("took Coder 2, round 2 at work"),
                text("one back"),
                text("round 2 done"),
            ],
            # (round 2: Coder writes from what round 1 took in; Coder 2 changes nothing)
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(12, gates[1]) + [gates[3].step(text("nothing to change"))],
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    lines = [one for one in said(client, cid) if one.startswith("KOLONİ measured")]
    assert len(lines) == 4, lines
    # (its second round's start is round 1's x * 12: one line changed, not a new file)
    assert "score 40; 1 file, +1 −1." in lines[2] and lines[3].endswith("changed nothing."), lines
