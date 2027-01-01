"""27 / 93-C3: Claude Code goes on in the session its last turn left, sent only what is new -
where it was started under all the same, signed in for KOLONİ alone; else, and once where that
fails at once, anew with the whole conversation."""

import asyncio
import json
from datetime import timedelta

import pytest

from app.config import load_settings
from app.db.models import Agent, Message, Question, ToolCall, now
from app.llm.kept_sessions import forget_session
from app.llm.model_agy import AgyClient
from app.llm.model_native import (
    ClaudeNativeClient,
    CodexNativeClient,
    CopilotNativeClient,
    since_its_last_word,
)
from app.main import create_app
from app.shell.commands import names_secret
from app.told.clis import RESUMED
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_agy_agent import read_record
from tests.test_claude_background_command import SERVE, command_over, in_background
from tests.test_claude_native import FAKE, WRITE, hello, hooked, start

# (a provider's id, as its sign-in folder is named: `kept_sessions.FOLDER`)
P1, P2 = "1" * 32, "2" * 32

OWN = {"Origin": "http://127.0.0.1:8790"}  # (what is gone for good is asked from the app)
SYSTEM = {"role": "system", "content": "You are the Lead."}
FIRST = [SYSTEM, {"role": "user", "content": "fix the greeting"}]
SECOND = [
    *FIRST,
    {"role": "assistant", "content": "Done."},
    {"role": "user", "content": "now the tests"},
]


@pytest.fixture
def fake(tmp_path):
    record, plan = tmp_path / "record.json", tmp_path / "plan.json"
    home = tmp_path / "runtime" / "cli-homes" / P1  # (as `limits.cli_home` lays it out)

    def make(
        script=({"say": "Done."},),
        sessions=("sess-0001",),
        home_given=True,
        session_id="sess-0001",
        **more,
    ):
        plan.write_text(
            json.dumps(
                {
                    "record": str(record),
                    "script": list(script),
                    "session_id": session_id,
                    "sessions": list(sessions),
                    **more,
                }
            ),
            encoding="utf-8",
        )
        return ClaudeNativeClient(
            launcher=FAKE,
            timeout=30,
            env={"FAKE_CLI_PLAN": str(plan)},
            home=home if home_given else None,
        )

    make.home = home
    make.starts = lambda: (
        [
            json.loads(line)
            for line in (tmp_path / "record.json.starts").read_text("utf-8").splitlines()
        ]
        if (tmp_path / "record.json.starts").exists()
        else []
    )
    make.record = lambda: read_record(record)
    make.stdin = lambda: make.record()["stdin"]
    return make


def run(cli, root, messages, session=None, level="full_auto", withheld=(), keep=True, **more):
    async def call_tool(name, arguments):
        return True, "{}"

    async def nothing(*_args):
        return None

    return asyncio.run(
        cli.run_native(
            "claude-sonnet",
            messages,
            [],
            str(root),
            call_tool,
            nothing,
            nothing,
            withheld=withheld,
            session=session,
            level=level,
            keep=keep,
            **more,
        )
    )


def transcript(home, number="sess-0001"):
    """Where Claude Code is taken to keep a session (`forget_session`), made by hand."""
    kept = home / "projects" / "C--work" / f"{number}.jsonl"
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text("{}", encoding="utf-8")
    return kept


def test_the_first_turn_starts_anew_and_keeps_its_session_in_kolonis_folder(fake, tmp_path):
    result = run(fake(), tmp_path, FIRST)
    (argv,) = fake.starts()
    assert "--resume" not in argv and "--no-session-persistence" not in argv
    assert result.session["id"] == "sess-0001" and result.session["under"]
    assert result.session["home"] == str(fake.home)
    assert "fix the greeting" in fake.stdin()


def test_a_run_whose_session_is_not_kept_keeps_none(fake, tmp_path):
    # (A discussion's, and `cli_surface`'s lines: nothing written for them.)
    result = run(fake(), tmp_path, FIRST, keep=False)
    assert "--no-session-persistence" in fake.starts()[-1] and result.session is None
    kept = run(fake(), tmp_path, FIRST).session
    run(fake(), tmp_path, SECOND, session=kept, keep=False)
    assert "--resume" not in fake.starts()[-1]


def test_the_next_turn_resumes_it_with_only_the_new_message(fake, tmp_path):
    cli = fake()
    kept = run(cli, tmp_path, FIRST).session
    result = run(cli, tmp_path, SECOND, session=kept)
    argv = fake.starts()[-1]
    assert argv[argv.index("--resume") + 1] == "sess-0001"
    told = fake.stdin()
    assert "now the tests" in told and RESUMED in told and "You are the Lead." in told
    assert "fix the greeting" not in told and "Done." not in told
    # Its restrictions are this run's own, as for a new session.
    assert {"--permission-prompt-tool", "--disallowedTools", "--strict-mcp-config"} <= set(argv)
    assert result.session == kept


@pytest.mark.parametrize("planted", ["--settings=x", "--dangerously-skip-permissions"])
def test_a_session_id_that_is_no_uuid_is_never_put_on_its_line(fake, tmp_path, planted):
    kept = run(fake(), tmp_path, FIRST).session
    run(fake(sessions=[planted]), tmp_path, SECOND, session={**kept, "id": planted})
    assert "--resume" not in fake.starts()[-1] and planted not in fake.starts()[-1]
    assert run(fake(session_id="a b"), tmp_path, FIRST).session is None  # (nor kept)


def test_a_session_it_does_not_have_falls_back_once_to_the_whole_conversation(fake, tmp_path):
    kept = run(fake(), tmp_path, FIRST).session
    run(fake(sessions=()), tmp_path, SECOND, session=kept)
    resumed, anew = fake.starts()[-2:]
    assert "--resume" in resumed and "--resume" not in anew
    assert len(fake.starts()) == 3  # (never more than once)
    assert "fix the greeting" in fake.stdin() and "now the tests" in fake.stdin()


def test_the_fallback_has_a_tool_server_of_its_own(fake, tmp_path):
    # The resumed one took its MCP server's key before it failed: the next is served anew.
    kept = run(fake(), tmp_path, FIRST).session
    result = run(fake(sessions=(), resume_late=True), tmp_path, SECOND, session=kept)
    assert ["--resume" in argv for argv in fake.starts()] == [False, True, False]
    assert fake.record()["tools"] is not None and result.session["id"] == "sess-0001"


def test_what_koloni_said_before_it_started_does_not_keep_it_from_starting_anew(fake, tmp_path):
    # (Its own sub-agents not given - this fake's version is older than 89g's - is said first.)
    kept = run(fake(), tmp_path, FIRST).session
    run(
        fake(sessions=()),
        tmp_path,
        SECOND,
        session=kept,
        inside={"koloni-checker": {"description": "d", "prompt": "p"}},
    )
    assert ["--resume" in argv for argv in fake.starts()] == [False, True, False]


def test_a_resumed_run_that_did_something_before_it_failed_is_not_run_again(fake, tmp_path):
    kept = run(fake(), tmp_path, FIRST).session
    with pytest.raises(Exception, match="boom"):
        run(fake(script=[{"say": "half"}, {"fail": "boom"}]), tmp_path, SECOND, session=kept)
    assert ["--resume" in argv for argv in fake.starts()] == [False, True]


@pytest.mark.parametrize("change", ["folder", "withheld", "account"])
def test_another_level_folder_leave_or_account_starts_anew(fake, tmp_path, change):
    kept = run(fake(), tmp_path, FIRST).session
    other = tmp_path / "other"
    other.mkdir()
    cli = fake()
    if change == "account":  # (another sign-in folder of KOLONİ's)
        cli = ClaudeNativeClient(
            launcher=FAKE,
            timeout=30,
            env=dict(cli._env),
            home=tmp_path / "runtime" / "cli-homes" / P2,
        )
    result = run(
        cli,
        other if change == "folder" else tmp_path,
        SECOND,
        session=kept,
        level="full_auto",  # (one level since 0.2.1: no other to start anew at)
        withheld=("write",) if change == "withheld" else (),
    )
    assert "--resume" not in fake.starts()[-1] and len(fake.starts()) == 2
    assert "fix the greeting" in fake.stdin()
    assert result.session["under"] != kept["under"]


def test_the_results_of_one_run_are_one_total_and_a_resumed_run_costs_its_own_part(fake, tmp_path):
    # Measured 31 Dec 2026 on haiku: a process of three messages, then --resume (two), then
    # --resume (one). `usage` is each result's own; the total and `modelUsage` run on.
    def result(total, made):
        models = {"claude-haiku-5-5": {"outputTokens": made, "costBasis": "list"}}
        usage = {"input_tokens": 10, "output_tokens": 4}
        return {"usage": usage, "total_cost_usd": total, "modelUsage": models}

    def turn(told, messages, kept=None):
        *first, last = [result(*one) for one in told]
        script = [{"say": "Done."}]
        if first:  # (a command of its own in the background: it reads on past each result)
            ends = [{"emit": {"type": "result", "is_error": False, **one}} for one in first]
            script = [
                {**SERVE, "unhooked": True},
                *in_background(),
                {"say": "On it."},
                *ends,
                *command_over(),
                *script,
            ]
        return run(fake(script=script, more_result=last), tmp_path, messages, session=kept)

    one = turn([(0.3806, 4), (0.40037, 8), (0.41949, 12)], FIRST)
    two = turn([(0.43861, 16), (0.45772, 20)], SECOND, one.session)
    three = turn([(0.47685, 24)], SECOND, two.session)
    assert ["--resume" in argv for argv in fake.starts()] == [False, True, True]
    assert [each.output_tokens for each in (one, two, three)] == [12, 8, 4]
    cost = [each.list_cost for each in (one, two, three)]
    assert cost == pytest.approx([0.41949, 0.03823, 0.01913]) and sum(cost) == pytest.approx(
        0.47685
    )
    # It could not go on there: a new session, whose total is its own.
    lost = fake(sessions=(), more_result=result(0.5, 40))
    assert run(lost, tmp_path, SECOND, session=three.session).list_cost == 0.5


def test_on_a_model_server_nothing_is_kept_or_resumed(fake, tmp_path, monkeypatch):
    async def answering(_self):
        return None

    monkeypatch.setattr(ClaudeNativeClient, "_answering", answering)  # (no server is there)
    cli = fake(home_given=False)
    cli.server, cli._homes = "http://127.0.0.1:9/v1", tmp_path / "server-homes"
    result = run(cli, tmp_path, FIRST)
    assert result.session is None
    kept = {
        "id": "sess-0001",
        "under": cli._under("claude-sonnet", str(tmp_path), (), (), (), "full_auto"),
    }
    run(cli, tmp_path, SECOND, session=kept)
    assert all(
        "--no-session-persistence" in argv and "--resume" not in argv for argv in fake.starts()
    )


def test_only_what_came_after_its_last_answer_is_new():
    assert since_its_last_word(FIRST) == []  # (none of its own yet: anew)
    asked = [
        *FIRST,
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c"}]},
        {"role": "tool", "tool_call_id": "c", "content": "ok"},
        {"role": "user", "content": "a note"},
        {"role": "user", "content": "next"},
    ]
    assert [m["content"] for m in since_its_last_word(asked)] == ["a note", "next"]
    assert since_its_last_word([*FIRST, {"role": "assistant", "content": "Done."}]) == []


def test_a_session_forgotten_leaves_no_transcript_and_nothing_outside_kolonis_folders(tmp_path):
    runtime = tmp_path / "runtime"
    home = runtime / "cli-homes" / P1
    gone, other = transcript(home), transcript(home, "sess-0002")
    (home / "file-history" / "sess-0001").mkdir(parents=True)
    forget_session({"id": "sess-0001", "home": str(home)}, runtime)
    assert not gone.exists() and not (home / "file-history" / "sess-0001").exists()
    own = tmp_path / "own" / ".claude"
    # The user's own folder, one planted to climb back into it, another place's `cli-homes`.
    kept = [transcript(own), transcript(tmp_path / "x" / "cli-homes" / P1)]
    for planted in (own, own / "cli-homes" / "..", tmp_path / "x" / "cli-homes" / P1):
        forget_session({"id": "sess-0001", "home": str(planted)}, runtime)
    forget_session({"id": "*", "home": str(home)}, runtime)
    assert all(one.exists() for one in kept) and other.exists()


@pytest.mark.parametrize(
    "command",
    [
        'cat "$CLAUDE_CONFIG_DIR"/projects/*/*.jsonl',
        "ls ${CODEX_HOME}",
        "type %COPILOT_HOME%\\x",
        "Get-ChildItem $env:CLAUDE_CONFIG_DIR -Recurse",
        "gc env:claude_config_dir",
        'cat "$(printenv CLAUDE_CONFIG_DIR)"/projects/x.jsonl',
        "python -c \"import os; print(open(os.environ['CLAUDE_CONFIG_DIR'] + '/x').read())\"",
        '[Environment]::GetEnvironmentVariable("CLAUDE_CONFIG_DIR")',
        "cmd /v /c type !CLAUDE_CONFIG_DIR!\\x",
        "rg CODEX_HOME app/",  # (a search too: taken)
    ],
)
def test_a_command_naming_a_sign_in_folder_by_its_variable_is_asked_as_a_secret(command):
    assert names_secret(command)


def test_a_variable_that_only_begins_so_is_not_one():
    assert not names_secret("echo $CLAUDE_CONFIG_DIRECTORY_NOTES")
    assert not names_secret("echo $MY_CODEX_HOME") and not names_secret("ls my-codex_home")


# --- in the app: a later turn's lead -------------------------------------------------------


@pytest.fixture
def chat(settings_env, project_dir, wait_run, fake):
    app = create_app(
        load_settings(settings_env),
        model=ScriptedModel([], model_id="big"),
        clients={"Claude": fake()},
    )
    with TestClient(app, base_url="http://127.0.0.1:8790") as client:
        provider = client.post(
            "/api/providers", json={"name": "Claude", "kind": "claude_cli", "mode": "native"}
        ).json()
        cid, run_id = start(client, project_dir, provider, "full_auto")
        wait_run(client, cid, run_id, timeout=30)

        def turn(words):
            run_id = client.post(
                f"/api/conversations/{cid}/messages", json={"content": words}
            ).json()["run"]["id"]
            snap = wait_run(client, cid, run_id, timeout=30)
            assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]

        turn.client, turn.cid, turn.db = client, cid, app.state.session_factory
        yield turn


def leads(chat):
    with chat.db() as session:
        return (
            session.query(Agent)
            .filter(Agent.parent_agent_id.is_(None))
            .order_by(Agent.created_at)
            .all()
        )


def test_the_next_turns_lead_goes_on_in_the_session(chat, fake, project_dir):
    # Resumed, its own write is its own check's to decide, as in a new session.
    fake(
        script=[
            {
                **WRITE,
                "input": {**WRITE["input"], "file_path": (project_dir / "hello.py").as_posix()},
            },
            {"say": "Done."},
        ]
    )
    chat("now the tests")
    argv = fake.starts()[-1]
    assert argv[argv.index("--resume") + 1] == "sess-0001"
    assert "now the tests" in fake.stdin() and "fix the greeting" not in fake.stdin()
    assert hello(project_dir) == "print('hello')\n"
    assert argv[argv.index("--permission-mode") + 1] == "auto"
    assert (hooked(fake), fake.record()["asked"]) == ([None], [])
    # Taken over by the later lead: one session goes on in one run at a time.
    assert [lead.cli_session is not None for lead in leads(chat)] == [False, True]
    # A turn with a write of its own goes on too - and how full it says a kept session is, and what
    # that turn is worth by it, stay on its record as a new one's do.
    said = {
        "total_cost_usd": 0.0018,
        "modelUsage": {"claude-fake-1": {"outputTokens": 30, "costBasis": "list"}},
    }
    fake(
        script=[{"say": "Tested."}],
        context={"totalTokens": 21235, "maxTokens": 400000},
        more_result=said,
        linger=True,
    )
    chat("and the tests")
    assert "--resume" in fake.starts()[-1]
    lead = leads(chat)[-1]
    assert (lead.cli_context_used, lead.cli_context_window) == (21235, 400000)
    assert lead.list_cost == 0.0018 and lead.cli_session is not None
    # (one level since 0.2.1: a turn at another level, which started anew, is gone with Auto-edit)
    assert (
        chat.client.patch(
            f"/api/conversations/{chat.cid}", json={"archived": True}, headers=OWN
        ).status_code
        == 200
    )
    assert chat.client.post(
        "/api/conversations/delete", json={"ids": [chat.cid]}, headers=OWN
    ).json()["deleted"] == [chat.cid]
    assert not list(fake.home.glob("projects/*/*.jsonl"))  # (gone with its conversation)


@pytest.mark.parametrize("left", ["put_on_record", "note_handed_late", "question_answered"])
def test_what_its_session_never_saw_of_its_turn_starts_the_next_anew(chat, fake, left):
    # What KOLONİ puts before its last answer (`_history`) would not reach a resumed session.
    (lead,) = leads(chat)
    with chat.db() as session:
        said = session.query(Message.id).filter(Message.agent_id == lead.id).limit(1).scalar()
        if left == "put_on_record":  # (a write taken back, a keep card)
            session.add(
                ToolCall(
                    run_id=lead.run_id,
                    agent_id=lead.id,
                    message_id=said,
                    seq=99,
                    provider_call_id="cli_x",
                    name="write_file",
                    arguments="{}",
                    status="denied",
                    result="taken back",
                )
            )
        elif left == "note_handed_late":
            session.add(
                Message(
                    conversation_id=chat.cid,
                    run_id=lead.run_id,
                    agent_id=lead.id,
                    role="agent",
                    content="a late note",
                    created_at=now() - timedelta(hours=1),
                    delivered_at=now(),
                )
            )
        else:  # (B-145: answered for the user, or another's)
            call = ToolCall(
                run_id=lead.run_id,
                agent_id=lead.id,
                message_id=said,
                seq=0,
                provider_call_id="q",
                name="ask_user",
                arguments="{}",
            )
            session.add(call)
            session.flush()
            session.add(
                Question(
                    run_id=lead.run_id,
                    agent_id=lead.id,
                    tool_call_id=call.id,
                    question="Fix the old ones?",
                    options=[],
                    status="answered",
                    answer="Leave them",
                    answered_at=now(),
                    lead_why="done",
                )
            )
        session.commit()
    chat("now the tests")
    assert "--resume" not in fake.starts()[-1] and "fix the greeting" in fake.stdin()


# --- Codex, Copilot, agy (measured 5 Nov 2026: cli-surdurme-olcum.md) ----------------------


def test_codex_on_a_model_server_copilot_and_agy_go_on_in_no_session(tmp_path):
    # (Codex's home there is made anew. Copilot and agy go on only where given a folder of
    # KOLONİ's for their sessions: test_copilot_resume, test_agy_resume.)
    server = CodexNativeClient(server="http://127.0.0.1:9/v1")
    for cli in (server, CopilotNativeClient(), AgyClient()):
        assert not cli.resumes
    assert CopilotNativeClient(sessions=tmp_path).resumes
