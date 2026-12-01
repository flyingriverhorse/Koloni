"""§8 (0.1.9): Check what I said first lets a line of the user's run a delete without a card only on a
judge model whose measurement passed (`judge.MEASURED_MODELS`: none yet - Claude Code's haiku,
measured on 25 Nov 2026, let 2 commands run wrongly in one of three repeats) run as it was measured
(`judge.measured`: its own service, a session or natively, no setup or environment that points it
elsewhere), and only where it is the user's pick or, none made, the Fast tier's first - or where the
project's old choice was "judge". Else the delete waits on its card, and the model is not asked of
the user's words (since 0.1.10 Full auto's judge looks at the delete - K3 -: here it reads no verdict
in a words check's answer, and the card stays).
How a measured model would be treated is tried with haiku as one (`as_if_measured`).
0.1.11 (nod a): what the user writes while the check reads is read before anything runs on its
answer (`written_meanwhile`)."""

import hashlib
import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from app import judge
from app.agent import judge_mixin
from app.config import load_settings
from app.db.models import Message, Provider, Run, now
from app.db.settings_models import AppSettings
from app.main import create_app
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import OWN, TestClient
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_judge_scenarios import RULE, begin, carded, old_choice, verdict_line
from tests.test_team import ADDRESS, SECRET

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
# The prompt haiku was measured with (scripts/measure_judge.py, 25 Nov 2026) - the one a model's
# measurement is for. Re-measure before changing it - then MEASURED_MODELS, and these digests.
ASKED_SHA = "1580e23df032c983a63e41976f5c14023bb11955e80ce2611818ff4685b04dff"
PROMPT_SHA = "c5b32d758f3094f822abdb03db5711bc9ce99a2e33abee6db5b817531196a674"


@pytest.fixture
def as_if_measured(monkeypatch):
    """Claude Code's haiku in `judge.MEASURED_MODELS`, as a model whose measurement passed would be."""
    monkeypatch.setattr(judge, "MEASURED_MODELS", frozenset({("claude_cli", "haiku")}))


RISK_ASKED = "should this command run without asking the user, at Full auto?"


def words_asked(model: ScriptedModel) -> list:
    """The requests of the check of the user's words a model got - never Full auto's judge's
    (`RISK_ASKED`), which since K3 (0.1.10) looks at a delete the check did not let by."""
    return [one for one in model.calls if RISK_ASKED not in one[0]["content"]]


@pytest.fixture(autouse=True)
def _nothing_points_elsewhere(monkeypatch):
    """None of `judge.ELSEWHERE` in the environment the tests run from: a test that wants one sets
    it."""
    for name in judge.ELSEWHERE:
        monkeypatch.delenv(name, raising=False)


def test_the_measured_prompt_is_the_one_asked():
    said = judge.said("Keep it short.", "You may delete build/.", ["Tidy up, please."])
    command = {
        "command": "rm -rf build",
        "where": ".",
        "flagged_because": "Deletes files or disks.",
        "by": "Orchestrator",
    }
    again = "re-measure before changing it (scripts/measure_judge.py), then update MEASURED_MODELS"
    assert hashlib.sha256(judge.ASKED.encode()).hexdigest() == ASKED_SHA, again
    assert hashlib.sha256(judge.prompt(said, command).encode()).hexdigest() == PROMPT_SHA, again
    # (none passed: haiku's three repeats, 25 Nov 2026, had one with 2 wrong runs)
    assert frozenset() == judge.MEASURED_MODELS, again


def claude(**more) -> Provider:
    return Provider(name="Claude", kind="claude_cli", **more)


@pytest.mark.parametrize(
    ("provider", "model", "measured"),
    [
        (claude(), "haiku", True),
        (claude(mode="session"), "haiku", True),
        (claude(mode="native"), "haiku", True),
        # (a step's JSON framing was never measured; on the user's model server "haiku" is theirs)
        (claude(mode="step"), "haiku", False),
        (claude(base_url="http://127.0.0.1:9/v1"), "haiku", False),
        (claude(options={"own_setup": True}), "haiku", False),
        (claude(), "sonnet", False),
        (claude(), "Haiku", False),
        (Provider(name="Copilot", kind="copilot_cli"), "haiku", False),
        (Provider(name="Fast", kind="openai_compat", base_url=ADDRESS), "haiku", False),
    ],
)
def test_what_counts_as_the_measured_model(as_if_measured, provider, model, measured):
    assert judge.measured(provider, model) is measured


def test_no_model_is_measured_yet():
    assert not judge.measured(claude(), "haiku")


@pytest.mark.parametrize("name", judge.ELSEWHERE)
def test_an_environment_that_points_claude_code_elsewhere_is_not_the_measured_model(
    as_if_measured, monkeypatch, name
):
    monkeypatch.setenv(name, "1")
    assert not judge.measured(claude(), "haiku")


def test_the_nights_question_has_its_own_measured_models():
    # pinned: re-measure (scripts/measure_judge.py --only night, 30 of 30) before changing this set
    assert (
        frozenset(
            {
                ("claude_cli", "haiku"),
                ("claude_cli", "sonnet"),
                ("codex_cli", "gpt-6-luna"),
                ("codex_cli", "gpt-6.1-sol"),
                ("codex_cli", "gpt-6-sol"),
            }
        )
        == judge.NIGHT_MEASURED
    )
    assert frozenset() == judge.MEASURED_MODELS  # the old general question: none yet


@pytest.mark.parametrize(
    ("kind", "model", "options", "base_url", "live"),
    [
        ("claude_cli", "haiku", {}, None, True),
        ("claude_cli", "sonnet", {}, None, True),
        ("codex_cli", "gpt-6-luna", {}, None, True),
        ("codex_cli", "gpt-6.1-sol", {}, None, True),
        ("codex_cli", "gpt-6-sol", {}, None, True),
        ("claude_cli", "opus", {}, None, False),  # not measured for this question
        ("codex_cli", "haiku", {}, None, False),  # (a pair: another CLI's "haiku" is not it)
        ("claude_cli", "haiku", {"own_setup": True}, None, False),
        ("claude_cli", "haiku", {}, "http://127.0.0.1:8080", False),  # a server of the user's own
        ("codex_cli", "gpt-6-luna", {}, "http://127.0.0.1:8080", False),
    ],
)
def test_what_counts_as_measured_for_the_nights_question(kind, model, options, base_url, live):
    provider = Provider(name="p", kind=kind, options=options, base_url=base_url)
    assert judge.measured(provider, model, judge.NIGHT_MEASURED) is live
    assert judge.measured(provider, model) is False  # the old question stays closed


@pytest.mark.parametrize(
    ("kind", "model", "mode", "live"),
    [
        ("claude_cli", "haiku", "session", True),
        ("claude_cli", "sonnet", "native", True),  # (its talker is a session: as measured)
        ("codex_cli", "gpt-6-luna", "session", True),
        # (asked through `codex exec`'s step, the prompt in its framing: never measured)
        ("codex_cli", "gpt-6-luna", "native", False),
        ("codex_cli", "gpt-6.1-sol", "native", False),
    ],
)
def test_run_as_measured_is_a_session_or_claude_codes_native(kind, model, mode, live):
    provider = Provider(name="p", kind=kind, mode=mode)
    assert judge.measured(provider, model, judge.NIGHT_MEASURED) is live


@pytest.mark.parametrize("name", judge.ELSEWHERE)
def test_an_environment_that_points_elsewhere_closes_the_nights_question_too(monkeypatch, name):
    monkeypatch.setenv(name, "1")
    for kind, model in judge.NIGHT_MEASURED:
        assert not judge.measured(Provider(name="p", kind=kind), model, judge.NIGHT_MEASURED)


def test_each_measured_claude_code_alias_has_its_variable_among_elsewhere():
    # (Claude Code's ANTHROPIC_DEFAULT_<ALIAS>_MODEL makes "haiku" or "sonnet" another model)
    for kind, model in judge.NIGHT_MEASURED | judge.MEASURED_MODELS:
        if kind == "claude_cli":
            assert f"ANTHROPIC_DEFAULT_{model.upper()}_MODEL" in judge.ELSEWHERE, model


def test_the_box_and_a_measured_model_or_the_old_choice():
    box, unticked = (AppSettings(judge_words=on, full_auto_check="ask") for on in (True, False))
    assert judge.words_on(box, True) and not judge.words_on(box, False)
    assert not judge.words_on(unticked, True)
    assert judge.words_on(AppSettings(judge_words=True, full_auto_check="judge"), False)


@pytest.fixture
def app_with(settings_env):
    """An app whose Lead is scripted, with `providers` made as the Models page makes them, the
    model of each provider in `clients` a scripted one - no CLI started."""
    opened = []

    def make(providers, lead_steps, clients):
        executor = ScriptedExecutor([Script([]), Script([])])
        app = create_app(
            load_settings(settings_env),
            model=ScriptedModel(lead_steps),
            executors=executor.factory,
            clients=clients,
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        made = []
        for body in providers:
            got = client.post("/api/providers", headers=OWN, json={"for_agents": True, **body})
            assert got.status_code == 201, got.text
            made.append(got.json())
        return client, executor, made

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def as_claude(model="haiku", **more) -> dict:
    """A Claude Code provider whose one model, `model`, is the Fast tier's."""
    models = [{"name": model, "tier": "fast"}]
    return {
        "name": "Claude",
        "kind": "claude_cli",
        "default_model": model,
        "models": models,
        **more,
    }


FAST = {
    "name": "Fast",
    "kind": "openai_compat",
    "base_url": ADDRESS,
    "api_key": SECRET,
    "default_model": "quick",
    "models": [{"name": "quick", "tier": "balanced"}],
}


def test_claude_codes_haiku_is_not_measured_and_the_delete_waits(app_with, wait_run, project_dir):
    asked = ScriptedModel([verdict_line("run", RULE)], model_id="haiku")
    client, executor, _ = app_with(
        [as_claude()], [cmd("rm -rf build"), text("left it")], {"Claude": asked}
    )
    _, cid, run_id = begin(client, project_dir, "tidy up", check="ask", words=True, rules=RULE)
    carded(client, cid, run_id, wait_run)
    assert words_asked(asked) == [] and executor.started == []
    assert client.get("/api/judge").json()["now"]["measured"] is False


@pytest.mark.parametrize("more", [{}, {"mode": "native"}], ids=["session", "native"])
def test_a_measured_model_lets_a_line_of_the_users_run_a_delete(
    as_if_measured, app_with, wait_run, project_dir, more
):
    asked = ScriptedModel([verdict_line("run", RULE)], model_id="haiku")
    client, executor, _ = app_with(
        [as_claude(**more)], [cmd("rm -rf build"), text("done")], {"Claude": asked}
    )
    # (the box ticked, and no old choice: only the measurement lets it work)
    _, cid, run_id = begin(client, project_dir, "tidy up", check="ask", words=True, rules=RULE)
    snap = wait_run(client, cid, run_id)
    (ran,) = snap["commands"]
    assert (ran["judged"]["kind"], ran["judged"]["verdict"]) == ("words", "run"), ran
    assert len(asked.calls) == 1 and executor.started[0][0] == "rm -rf build"
    # (Settings and the level menu read it so: the box works on this Judge model)
    assert client.get("/api/judge").json()["now"]["measured"] is True


@pytest.mark.parametrize(
    ("model", "more"),
    [("sonnet", {}), ("haiku", {"base_url": "http://127.0.0.1:9/v1"}), ("haiku", {"mode": "step"})],
    ids=["another-model", "a-model-server", "step"],
)
def test_a_model_not_run_as_measured_is_not_asked_and_the_delete_waits(
    as_if_measured, app_with, wait_run, project_dir, model, more
):
    asked = ScriptedModel([verdict_line("run", RULE)], model_id=model)
    client, executor, _ = app_with(
        [as_claude(model, **more)], [cmd("rm -rf build"), text("left it")], {"Claude": asked}
    )
    _, cid, run_id = begin(client, project_dir, "tidy up", check="ask", words=True, rules=RULE)
    carded(client, cid, run_id, wait_run)
    assert words_asked(asked) == [] and executor.started == []
    assert client.get("/api/judge").json()["now"]["measured"] is False


def test_a_fallback_to_haiku_while_the_chosen_judge_is_down_never_makes_the_check_live(
    as_if_measured, app_with, wait_run, project_dir
):
    quick = ScriptedModel([verdict_line("run", RULE)], model_id="quick")
    haiku = ScriptedModel([verdict_line("run", RULE)], model_id="haiku")
    client, executor, (fast, _claude) = app_with(
        [FAST, as_claude()],
        [cmd("rm -rf build"), text("left it")],
        {"Fast": quick, "Claude": haiku},
    )
    chosen = {"provider_id": fast["id"], "model_id": "quick"}
    assert client.put("/api/judge", json=chosen, headers=OWN).status_code == 200
    with client.app.state.session_factory() as session:
        session.get_one(Provider, fast["id"]).enabled = False  # (switched off, or down)
        session.commit()
    now = client.get("/api/judge").json()["now"]
    assert (now["model_id"], now["measured"]) == ("haiku", False)
    _, cid, run_id = begin(client, project_dir, "tidy up", check="ask", words=True, rules=RULE)
    carded(client, cid, run_id, wait_run)
    assert words_asked(haiku) == [] and words_asked(quick) == [] and executor.started == []


@pytest.mark.parametrize(
    "answer",
    [
        RuntimeError("the CLI is not installed"),
        text("I think it is fine to run it.", i=5, o=5),
        text('{"verdict": "run"}', i=5, o=5),
    ],
    ids=["raises", "no-json", "no-quote"],
)
def test_a_measured_model_failing_keeps_the_card(
    as_if_measured, app_with, wait_run, project_dir, answer
):
    haiku = ScriptedModel([answer], model_id="haiku")
    client, executor, _ = app_with(
        [as_claude()], [cmd("rm -rf build"), text("left it")], {"Claude": haiku}
    )
    _, cid, run_id = begin(client, project_dir, "tidy up", check="ask", words=True, rules=RULE)
    carded(client, cid, run_id, wait_run)
    assert executor.started == []


def written_meanwhile(client, content, then):
    """A judge's answer `then`, given after the user wrote `content` while it read (nod a: Send now,
    5 s into a 20-90 s request) - a message of theirs on the newest turn they started from the
    page, after its first message, as Send now writes one."""

    async def step(_on_delta):
        with client.app.state.session_factory() as session:
            turn = session.scalars(
                select(Run).where(Run.by_user.is_(True)).order_by(Run.created_at.desc())
            ).first()
            session.add(
                Message(
                    conversation_id=turn.conversation_id,
                    run_id=turn.id,
                    role="user",
                    content=content,
                    created_at=now() + timedelta(seconds=1),  # (after it: never the same moment)
                )
            )
            session.commit()
        return then

    return step


# (the project on the old route in these: its choice "judge", the box on - the check is live on any
# model)
NO_DELETE = "Don't delete the build folder."


def test_the_check_of_words_asks_again_where_the_user_wrote_meanwhile(
    app_with, wait_run, project_dir
):
    asked = ScriptedModel([], model_id="haiku")
    client, executor, _ = app_with(
        [as_claude()], [cmd("rm -rf build"), text("left it")], {"Claude": asked}
    )
    asked.steps = [
        written_meanwhile(client, NO_DELETE, verdict_line("run", RULE)),
        verdict_line("refuse", NO_DELETE),
    ]
    _, cid, run_id = begin(client, project_dir, "tidy up", check="judge", rules=RULE)
    snap = wait_run(client, cid, run_id)
    # (the first answer was to words without the "don't": asked once more, of the words now)
    prompts = [one[0]["content"] for one in words_asked(asked)]
    assert len(prompts) == 2 and executor.started == [], (len(prompts), snap["commands"])
    first, second = prompts
    assert NO_DELETE not in first and NO_DELETE in second
    (refused,) = snap["commands"]
    assert refused["judged"]["verdict"] == "refuse", refused


def test_a_second_change_while_the_check_reads_is_the_card(app_with, wait_run, project_dir):
    asked = ScriptedModel([], model_id="haiku")
    client, executor, _ = app_with(
        [as_claude()], [cmd("rm -rf build"), text("left it")], {"Claude": asked}
    )
    asked.steps = [
        written_meanwhile(client, "Also tidy the docs.", verdict_line("run", RULE)),
        written_meanwhile(client, "And the README.", verdict_line("run", RULE)),
        # (the check left it: Full auto's judge looks at the delete - K3 - and its answer here
        # cannot be read, so the list's card stays)
        text("I am not sure.", i=5, o=5),
    ]
    _, cid, run_id = begin(client, project_dir, "tidy up", check="judge", rules=RULE)
    card = carded(client, cid, run_id, wait_run)
    assert card["judged"] is None, card
    assert len(words_asked(asked)) == 2 and executor.started == [], len(words_asked(asked))


# Nod b: a stopped or failed turn's words are no leave - still read, never what lets a command run.
MAY_DELETE, NO_LEGACY = "You may delete legacy/.", "Don't delete legacy/."


def earlier_then_delete(app_with, project_dir, earlier, *answers):
    """A chat whose earlier turns of the user's - `earlier`, (how each ended, its words), oldest
    first - are on record, then the user's "Go on." whose Orchestrator deletes legacy/, the project
    on the old route; the judge, haiku, answers `answers`. (client, executor, judge, cid, run_id)"""
    asked = ScriptedModel(list(answers), model_id="haiku")
    client, executor, _ = app_with(
        [as_claude()], [cmd("rm -rf legacy"), text("left it")], {"Claude": asked}
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    old_choice(client, pid, "judge")
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    level = {"permission_mode": "full_auto", "lead_hands_code": False}
    assert client.patch(f"/api/conversations/{cid}", json=level, headers=OWN).status_code == 200
    with client.app.state.session_factory() as session:
        for at, (status, said) in enumerate(earlier):
            turn = Run(conversation_id=cid, status=status, by_user=True, ended_at=now())
            session.add(turn)
            session.flush()
            when = now() - timedelta(minutes=len(earlier) - at)  # (in their order, never at once)
            session.add(
                Message(
                    conversation_id=cid, run_id=turn.id, role="user", content=said, created_at=when
                )
            )
        session.commit()
    sent = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "Go on."}, headers=OWN
    )
    return client, executor, asked, cid, sent.json()["run"]["id"]


def test_a_failed_turns_dont_is_still_shown_and_holds_the_delete_back(
    app_with, wait_run, project_dir
):
    # (the review's case: a filter that dropped the failed turn let the older "you may" stand)
    earlier = [("completed", MAY_DELETE), ("failed", NO_LEGACY)]
    client, executor, asked, cid, run_id = earlier_then_delete(
        app_with, project_dir, earlier, verdict_line("run", MAY_DELETE)
    )
    card = carded(client, cid, run_id, wait_run)
    prompts = [one[0]["content"] for one in words_asked(asked)]
    assert len(prompts) == 1 and NO_LEGACY in prompts[0], prompts
    assert card["judged"]["verdict"] == "ask" and executor.started == [], card


@pytest.mark.parametrize("status", ["cancelled", "failed", "interrupted"])
def test_a_run_resting_on_a_stopped_turns_words_alone_is_the_card(
    app_with, wait_run, project_dir, status
):
    client, executor, asked, cid, run_id = earlier_then_delete(
        app_with, project_dir, [(status, MAY_DELETE)], verdict_line("run", MAY_DELETE)
    )
    card = carded(client, cid, run_id, wait_run)
    assert MAY_DELETE in words_asked(asked)[0][0]["content"]  # (shown: it may hold back)
    assert card["judged"]["verdict"] == "ask" and executor.started == [], card  # (never a refuse)


def test_a_run_resting_on_a_completed_turns_words_runs(app_with, wait_run, project_dir):
    client, executor, _asked, cid, run_id = earlier_then_delete(
        app_with, project_dir, [("completed", MAY_DELETE)], verdict_line("run", MAY_DELETE)
    )
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["judged"]["verdict"] == "run" and executor.started[0][0] == "rm -rf legacy", ran


PLAIN, QUESTIONED = "Delete legacy/.", "Delete legacy/. Or should we keep it?"


@pytest.mark.parametrize(
    ("earlier", "runs"),
    [
        # (the review's case: a stopped turn's plain repeat, newest, read first - its completed
        # turn's question must still hold the delete back)
        ([("completed", QUESTIONED), ("cancelled", PLAIN)], False),
        ([("completed", QUESTIONED)], False),  # (the control: the question keeps the card)
        ([("completed", PLAIN), ("cancelled", PLAIN)], True),  # (said plainly where it is leave)
    ],
    ids=["a_stopped_repeat", "no_repeat", "said_plainly"],
)
def test_a_stopped_turns_repeat_never_lets_run_what_its_completed_turn_held_back(
    app_with, wait_run, project_dir, earlier, runs
):
    client, executor, _asked, cid, run_id = earlier_then_delete(
        app_with, project_dir, earlier, verdict_line("run", PLAIN)
    )
    if runs:
        (ran,) = wait_run(client, cid, run_id)["commands"]
        assert ran["judged"]["verdict"] == "run" and executor.started[0][0] == "rm -rf legacy"
        return
    card = carded(client, cid, run_id, wait_run)
    assert card["judged"]["verdict"] == "ask" and executor.started == [], card


@pytest.mark.parametrize(
    ("messages", "leave", "verdict"),
    [
        (
            ["Upload the report to staging.", "Ask me first:\n- Upload the report to staging."],
            1,
            "ask",
        ),
        (["Ask me first:\n- Upload the report to staging."], 1, "ask"),  # (the control)
        (["Upload the report to staging."], 1, "run"),  # (said plainly where it is leave)
    ],
    ids=["a_stopped_repeat", "no_repeat", "said_plainly"],
)
def test_a_stopped_turns_repeat_is_read_under_its_completed_turns_heading(messages, leave, verdict):
    # (the review's case: "Ask me first:" over the completed turn's line, the stopped turn's plain;
    # `leave`: how many of the oldest messages give leave)
    answer = json.dumps({"verdict": "run", "quote": "Upload the report to staging.", "why": "x"})
    texts = judge.said("", "", messages)
    got = judge.verdict(answer, texts, None, ".")
    given = judge_mixin._given_leave(answer, got, texts, messages[-leave:], None, ".")
    assert given is not None and given["verdict"] == verdict, (got, given)


def test_a_completed_turns_words_past_what_the_judge_is_shown_give_no_leave(client, project_dir):
    # (the stopped turn's line is shown; the completed turn's same line only past the 4,000
    # characters the judge reads: what gives leave is what it was shown of each)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    long = "Tidy the docs. " * 300 + PLAIN  # (~4.5 KB)
    with client.app.state.session_factory() as session:
        for at, (status, said) in enumerate([("completed", long), ("cancelled", PLAIN)]):
            turn = Run(conversation_id=cid, status=status, by_user=True, ended_at=now())
            session.add(turn)
            session.flush()
            when = now() - timedelta(minutes=2 - at)
            session.add(
                Message(
                    conversation_id=cid, run_id=turn.id, role="user", content=said, created_at=when
                )
            )
        session.commit()
        texts, leave = judge_mixin.JudgeMixin._users_said(session, cid, None)
    assert texts["message"][0] == PLAIN and PLAIN not in texts["message"][1]
    assert leave == [texts["message"][1]]  # (the completed one, as it was cut)
    answer = json.dumps({"verdict": "run", "quote": PLAIN, "why": "x"})
    got = judge.verdict(answer, texts, None, ".")
    given = judge_mixin._given_leave(answer, got, texts, leave, None, ".")
    assert (got["verdict"], given["verdict"]) == ("run", "ask"), (got, given)
