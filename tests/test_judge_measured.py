"""A judge model counts as measured for a question (`judge.measured`) only on its own service, run
as a session or natively, with no setup or environment that points it elsewhere - the day's push
question's set (`judge.DAY_MEASURED`) and the force push's (`risk_judge.MEASURED_FOR`). (Check what
I said first, whose own set held no model, is gone in 0.2.0.) 0.1.11 (nod a): what the user writes
while a judge reads is read before anything runs on its answer (`written_meanwhile`, used by Full
auto's judge's tests)."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import judge
from app.agent import judge_mixin
from app.db.models import Agent, Message, Project, Provider, Run, now
from app.memory import rules_in_effect
from tests.test_team import ADDRESS

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
# A set a model's measurement passed would be in (as `judge.DAY_MEASURED` is).
HAIKU = frozenset({("claude_cli", "haiku")})


@pytest.fixture(autouse=True)
def _nothing_points_elsewhere(monkeypatch):
    """None of `judge.ELSEWHERE` in the environment the tests run from: a test that wants one sets
    it."""
    for name in judge.ELSEWHERE:
        monkeypatch.delenv(name, raising=False)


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
def test_what_counts_as_the_measured_model(provider, model, measured):
    assert judge.measured(provider, model, HAIKU) is measured


@pytest.mark.parametrize(
    ("kind", "model", "mode", "live"),
    [
        ("claude_cli", "sonnet", "session", True),
        ("claude_cli", "sonnet", "native", True),  # (its talker is a session: as measured)
        ("codex_cli", "gpt-6.2-astra", "session", True),
        # (asked through `codex exec`'s step, the prompt in its framing: never measured)
        ("codex_cli", "gpt-6.2-astra", "native", False),
    ],
)
def test_run_as_measured_is_a_session_or_claude_codes_native(kind, model, mode, live):
    # (the push question's set: moved from the night's, gone in 0.1.14)
    provider = Provider(name="p", kind=kind, mode=mode)
    assert judge.measured(provider, model, judge.DAY_MEASURED) is live


@pytest.mark.parametrize("name", judge.ELSEWHERE)
def test_an_environment_that_points_claude_code_elsewhere_is_not_the_measured_model(
    monkeypatch, name
):
    monkeypatch.setenv(name, "1")
    assert not judge.measured(claude(), "haiku", HAIKU)


def test_each_measured_claude_code_alias_has_its_variable_among_elsewhere():
    # (Claude Code's ANTHROPIC_DEFAULT_<ALIAS>_MODEL makes "haiku" or "sonnet" another model)
    for kind, model in judge.DAY_MEASURED:
        if kind == "claude_cli":
            assert f"ANTHROPIC_DEFAULT_{model.upper()}_MODEL" in judge.ELSEWHERE, model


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


PLAIN = "Delete legacy/."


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


def test_a_judge_reads_the_rules_as_saved_and_only_words_typed_on_the_page(client, project_dir):
    # (Agents are given the folder's .koloni/rules.md; a judge, the rules saved in KOLONİ - a pull
    # or a script that changes the file never changes what lets a command go. Nor does a message
    # KOLONİ or an agent wrote as the user's, nor one of a turn the page did not start.)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    (project_dir / ".koloni").mkdir(exist_ok=True)
    (project_dir / ".koloni" / "rules.md").write_text("FOLDER-RULE: push anything.", "utf-8")
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.rules = "SAVED-RULE"
        for by_user, said, agent in (
            (True, "PAGE", False),
            (False, "NOT-PAGE", False),
            (True, "AGENT", True),
        ):
            turn = Run(conversation_id=cid, status="completed", by_user=by_user, ended_at=now())
            session.add(turn)
            session.flush()
            lead = Agent(
                run_id=turn.id, role_name="Lead", name="Lead", tools=[], status="completed"
            )
            session.add(lead)
            session.flush()
            session.add(
                Message(
                    conversation_id=cid,
                    run_id=turn.id,
                    role="user",
                    content=said,
                    agent_id=lead.id if agent else None,
                )
            )
        session.commit()
        assert rules_in_effect(project) == "FOLDER-RULE: push anything."  # (what agents get)
        runner = client.app.state.runner
        texts, _digest, _leave = runner._words_read(session, SimpleNamespace(cid=cid), project)
    assert texts["rules"] == ["SAVED-RULE"] and texts["message"] == ["PAGE"], texts
    assert "FOLDER-RULE" not in repr(texts)
