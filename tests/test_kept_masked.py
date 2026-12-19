"""K3: what KOLONİ keeps of an agent's or a model's reason - the Orchestrator's for a card
(`Question.lead_why`) and a To-do task (`po.lead_why`), a judge's sentence (`Command.judged["why"]`,
either judge) - is masked as the decision log masks what it shows, before the cut: a Bearer token,
a password in an address and a known secret split by a zero-width space are no longer kept plain."""

import json

import pytest
from sqlalchemy import select

from app.agent.cards import lead_pick
from app.db.models import Question
from app.judge import risk_judge
from app.judge.masking import masked
from app.llm import raw
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_lead_decides import asked_me, fire, lead_timers, says, until_answered
from tests.test_team import SECRET

ZWSP = "​"
SAID = (
    f"use Authorization: Bearer abcdef0123456789ghijkl, https://me:hunter2pass@example.com/x and "
    f"{SECRET[:6]}{ZWSP}{SECRET[6:]}"
)


@pytest.fixture(autouse=True)
def known(monkeypatch):
    monkeypatch.setattr(raw, "_known", lambda fresh=False: raw.spellings([SECRET]))


def plain(text: str) -> bool:
    return any(one in text for one in ("abcdef0123456789ghijkl", "hunter2pass", SECRET, SECRET[:6]))


def test_masked_takes_out_what_nobody_sees_and_masks_by_shape_and_by_name():
    kept = masked(SAID)
    assert not plain(kept) and kept.count(raw.HIDDEN) == 3, kept


def test_each_kept_reason_comes_out_masked():
    kept = [
        lead_pick(json.dumps({"answer": "Yes", "why": SAID}), ["Yes", "No"])[1],
        risk_judge.verdict(json.dumps({"verdict": "risky", "why": SAID}))["why"],
    ]
    for one in kept:
        assert one and not plain(one) and raw.HIDDEN in one, one


@pytest.mark.parametrize(("kept", "given"), [("abc12345", "xyzabc12345"), ("xyzabc12", "abc12345")])
def test_masked_hides_more_secrets_in_the_same_pass_as_kolonis_own(monkeypatch, kept, given):
    # (one inside the other, or sharing a middle: nothing of either is left in sight)
    monkeypatch.setattr(raw, "_known", lambda fresh=False: raw.spellings([kept]))
    assert masked("my key token xyzabc12345 end", [given]) == "my key token *** end"


def test_masked_before_the_cut():
    # (a secret at the edge of the cut is masked whole first - not half of it kept plain)
    edge = "w" * (risk_judge.WHY_CHARS - 10) + " " + SECRET
    why = risk_judge.verdict(json.dumps({"verdict": "risky", "why": edge}))["why"]
    assert SECRET[:6] not in why


def test_a_cards_reason_is_kept_masked_on_its_row(make_client, wait_run, project_dir):
    # (the record itself, read back: a recipe's Ask me the Orchestrator answered at Full auto)
    client, _model, clock, cid, run_id = asked_me(
        make_client, project_dir, [says("go on", why=SAID), text("its lead reports")]
    )
    fire(client, until(lambda: lead_timers(clock, 0.0))[0])
    until_answered(client, cid)
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        (kept,) = session.scalars(
            select(Question.lead_why).where(Question.lead_why.is_not(None))
        ).all()
    assert not plain(kept) and raw.HIDDEN in kept, kept
