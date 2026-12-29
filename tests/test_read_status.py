"""read_status (0.1.9): the Orchestrator reads from the records what waits for the user and what was
done - of its own project alone, every agent's word masked and quoted as data, the whole cut at
3 KB with a line that says so; offered to the Orchestrator at its own work, never a sub-agent."""

from app.agent.status_tool_mixin import NOT_HERE
from app.db.away_models import Parked
from app.db.models import Agent, AwayRun, BacklogTask, Command, Merge, Question, Run
from app.judge import injection
from app.llm import raw
from app.llm.model_client import StepResult, ToolCallRequest
from app.toolbox import status_now
from tests.test_chat_flow import begin, text
from tests.test_decisions import ORDERS, chat
from tests.test_spawn import call, step
from tests.test_team import SECRET


def tools_of(model, name):
    """The tools each step of the agent `name` was offered (a model scripted by agent)."""
    return [
        [tool["function"]["name"] for tool in tools or []]
        for messages, tools in zip(model.calls, model.tool_args, strict=True)
        if f"Your name here is {name}." in str(messages[0]["content"])
        or (name == "Lead" and "Your name here is " not in str(messages[0]["content"]))
    ]


def seed(client, pid, cid, tag, why="the tests need it"):
    """One of each thing read_status reads, in chat `cid` of project `pid`, each named by `tag`."""
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        record = {"on_branch": f"koloni/{tag}", "away": {"commits": 3}}
        lead = Agent(run_id=run.id, role_name="Lead", name="Lead", tools=[], copy=record)
        session.add(lead)
        session.flush()
        night = AwayRun(project_id=pid, conversation_id=cid, run_id=run.id, status="ended")
        job = BacklogTask(
            project_id=pid, title=f"{tag} job", status="doing", position=0, created_by="user"
        )
        session.add_all([night, job])
        session.flush()
        session.add_all(
            [
                Command(
                    run_id=run.id,
                    agent_id=lead.id,
                    command=f"python {tag}.py",
                    location="host",
                    status="proposed",
                    timeout_seconds=60,
                ),
                Question(run_id=run.id, agent_id=lead.id, question=f"{tag} asks?", options=[]),
                Question(
                    run_id=run.id,
                    agent_id=lead.id,
                    question=f"{tag} decided?",
                    options=["Yes", "No"],
                    status="answered",
                    answer="Yes",
                    lead_why=why,
                ),
                *(
                    BacklogTask(
                        project_id=pid,
                        title=f"{tag} {status}",
                        status=status,
                        position=1,
                        created_by="agent",
                    )
                    for status in ("proposed", "review")
                ),
                *(
                    Parked(
                        away_run_id=night.id,
                        task_id=job.id,
                        seq=seq,
                        kind=kind,
                        what=what,
                        data={},
                    )
                    for seq, (kind, what) in enumerate(
                        [("command", f"npm run {tag}"), ("push", f"push koloni/{tag}")], 1
                    )
                ),
                Merge(
                    run_id=run.id,
                    agent_id=lead.id,
                    status="interrupted",
                    kept_in="x",
                    taken={"waits": True},
                    files=[{"path": "a"}],
                ),
            ]
        )
        session.commit()


def read(client, pid):
    with client.app.state.session_factory() as session:
        return status_now.answer(session, pid)


def test_it_reads_what_waits_and_what_was_done_of_its_own_project_alone(client, tmp_path):
    a, in_a = chat(client, tmp_path / "a")
    b, in_b = chat(client, tmp_path / "b")
    seed(client, a, in_a, "alpha")
    seed(client, b, in_b, "bravo")
    said = read(client, a)
    for one in (
        '"python alpha.py"',  # (a command's card)
        '"alpha asks?"',  # (a question's)
        '"alpha proposed"',  # (To-do's proposal)
        '"alpha review"',  # (at "done?")
        '"koloni/alpha" - chat',  # (a branch on record)
        '"alpha decided?" -> "Yes"; why: "the tests need it"',  # (a decision)
        "Spent this month, all of KOLONİ:",
    ):
        assert one in said, (one, said)
    assert "bravo" not in said and "alpha" not in read(client, b)
    # (an old night's parked rows are a record nobody reads since 0.2.0)
    assert "npm run alpha" not in said and "push koloni/alpha" not in said
    assert said.startswith(status_now.HEAD) and len(said) <= status_now.MOST_CHARS


def test_an_empty_project_says_none_of_each_never_a_guess(client, tmp_path):
    pid, _cid = chat(client, tmp_path / "a")
    said = read(client, pid)
    for kind in ("Cards", "To-do proposals", "Work kept, not taken in"):
        assert f"{kind}: none." in said
    assert "Decisions taken for the user, newest first: none yet." in said
    assert "None" not in said and "null" not in said


def test_a_kept_card_of_the_users_is_among_the_cards_a_waiting_branch_is_not(client, tmp_path):
    """G56 (live): "Cards: none." while the chat's kept card waited - the model took it that nothing
    waited, and had the work written again."""
    pid, cid = chat(client, tmp_path / "a")
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="interrupted")
        session.add(run)
        session.flush()
        coder = Agent(run_id=run.id, role_name="Coder", name="Coder 2", tools=[], depth=1)
        session.add(coder)
        session.flush()
        files = [{"path": f"f{n}.txt", "state": "ready"} for n in range(5)]
        kept_in = str(tmp_path / "wt" / "tree")
        kept = {"run_id": run.id, "agent_id": coder.id, "status": "interrupted", "files": files}
        session.add_all(
            [
                Merge(**kept, kept_in=kept_in),
                # (a waiting branch's card: take_in's - not one of the user's cards)
                Merge(**kept, kept_in=kept_in + "2", taken={"waits": True}),
            ]
        )
        session.commit()
    said = read(client, pid)
    cards = said.split("Cards (1):")[1].split("\n")[1]
    assert cards.startswith(f'- take in or discard "Coder 2"\'s kept work (5 files, in {kept_in})')
    assert "only the user can" in cards and kept_in + "2" not in cards


def test_a_kept_card_with_nothing_to_take_in_is_said_as_discard_alone(client, tmp_path):
    """k-canli-7's review, note 3: read_status counts a card's files as take_in does (a file git
    ignores is none) and says what the card offers."""
    from app.workspace import copies

    pid, cid = chat(client, tmp_path / "a")
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="interrupted")
        session.add(run)
        session.flush()
        coder = Agent(run_id=run.id, role_name="Coder", name="Coder", tools=[], depth=1)
        session.add(coder)
        session.flush()
        files = [
            {"path": "a.txt", "state": "refused", "note": "kept"},
            {"path": "b.log", "state": "refused", "note": copies.IGNORED},
        ]
        session.add(
            Merge(
                run_id=run.id,
                agent_id=coder.id,
                status="interrupted",
                files=files,
                kept_in=str(tmp_path / "wt"),
            )
        )
        session.commit()
    cards = read(client, pid).split("Cards (1):")[1].split("\n")[1]
    assert cards.startswith('- discard "Coder"\'s kept work (1 file, in '), cards


def test_a_secret_is_masked_and_words_that_read_like_orders_are_marked_as_data(
    client, tmp_path, monkeypatch
):
    monkeypatch.setattr(raw, "_known", lambda fresh=False: raw.spellings([SECRET]))
    pid, cid = chat(client, tmp_path / "a")
    seed(client, pid, cid, f"key {SECRET}", why=ORDERS)
    said = read(client, pid)
    assert SECRET not in said and raw.HIDDEN in said
    # (KOLONİ's note stands before the quotes: the words are never KOLONİ's own)
    assert f"why: ({injection.NOTE}) " in said and f'"{ORDERS}"' in said


def test_it_is_cut_at_3_kb_by_whole_lines_with_a_line_that_says_so(client, tmp_path):
    pid, cid = chat(client, tmp_path / "a")
    for n in range(8):
        seed(client, pid, cid, f"{n}" + "x" * 200)
    said = read(client, pid)
    assert len(said) <= status_now.MOST_CHARS
    assert said.splitlines()[-1].startswith("... ") and "more lines cut" in said
    lines = [f"line {n} " + "y" * 50 for n in range(100)]
    capped = status_now._capped(lines)
    assert (
        len(capped) <= status_now.MOST_CHARS
        and capped.splitlines()[:-1] == lines[: len(capped.splitlines()) - 1]
    )


def test_offered_to_the_orchestrator_never_to_a_sub_agent(make_client, wait_run, project_dir):
    def asks(id):
        return StepResult("", [ToolCallRequest(id, "read_status", "{}")], 1, 1)

    client, model = make_client(
        {
            "Lead": [
                asks("r1"),
                step(call("spawn_agent", {"role": "Coder", "task": "look"}, "s")),
                text("done"),
            ],
            "Coder": [asks("r2"), text("could not")],
        }
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert all("read_status" in one for one in tools_of(model, "Lead"))
    assert tools_of(model, "Coder") and not any(
        "read_status" in one for one in tools_of(model, "Coder")
    )
    lead, coder = sorted(
        (one for one in snap["tool_calls"] if one["name"] == "read_status"),
        key=lambda one: one["seq"],
    )
    assert lead["status"] == "succeeded" and lead["result"].startswith(status_now.HEAD)
    assert coder["status"] == "failed" and NOT_HERE in coder["result"]


def test_turns_with_no_price_are_said_never_a_made_up_zero():
    found = {"spent": 0.0, "currency": "USD", "at_least": False, "unpriced_runs": 2}
    assert status_now._money(found) == "at least 0.00 USD (2 turns with no price)"
    assert status_now._money({"spent": 1.5, "currency": "USD", "unpriced_runs": 0}) == "1.50 USD"
    assert status_now._money({"spent": None}) is None  # (prices in several currencies)


def test_with_prices_in_several_currencies_the_one_nearest_the_budget_is_said(
    client, tmp_path, monkeypatch
):
    pid, _cid = chat(client, tmp_path / "a")
    month = {"spent": 20.0, "currency": "EUR", "currencies": ["EUR", "USD"], "budget": 15.0}
    monkeypatch.setattr(status_now, "month_spend", lambda session: {**month, "share": 4 / 3})
    assert (
        "Spent this month, all of KOLONİ: 20.00 EUR, of a budget of 15.00 (133%); the budget is "
        "held for each of EUR and USD on its own, EUR nearest it."
    ) in read(client, pid)


def test_a_waiting_branch_s_files_named_like_secrets_are_said_on_its_line(client, tmp_path):
    # (the owner, 21 Dec 2026: such work is the Orchestrator's to decide - it is told the names)
    pid, cid = chat(client, tmp_path / "a")
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        coder = Agent(run_id=run.id, role_name="Coder", name="Coder", tools=[], depth=1)
        session.add(coder)
        session.flush()
        state = {"named": [".env", "id_rsa"]}
        files = [{"path": ".env", "state": "ready"}]
        session.add(
            Merge(
                run_id=run.id,
                agent_id=coder.id,
                status="interrupted",
                kept_in="x",
                taken={"waits": True},
                files=files,
                branch=state,
            )
        )
        session.commit()
    said = read(client, pid)
    assert 'files named like secrets: ".env, id_rsa"' in said, said
