"""K3: what KOLONİ keeps of an agent's or a model's reason - the Orchestrator's for a To-do task
(`po.lead_why`; for a card, `Question.lead_why`, no longer since k-soru-2), a judge's sentence (`Command.judged["why"]`,
either judge) - is masked as the decision log masks what it shows, before the cut: a Bearer token,
a password in an address and a known secret split by a zero-width space are no longer kept plain."""

import json

import pytest

from app.judge import risk_judge
from app.judge.masking import masked
from app.llm import raw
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
