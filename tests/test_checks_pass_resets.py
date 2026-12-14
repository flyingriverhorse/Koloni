"""A run_checks pass starts clean (security review of T7): the last pass's answer is forgotten - a
pass cut short is never read as the earlier green (`JudgeMixin._tests_fact`) - and an earlier
Stop this check does not stop it too."""

import asyncio
from types import SimpleNamespace

import pytest

from app.agent import AgentRunner
from app.agent.proof_mixin import Proof


def runner(pass_):
    return SimpleNamespace(_proof_pass=pass_)


def test_a_pass_cut_short_leaves_no_earlier_green_answer():
    held = Proof()
    held.answered = ("green", [], 0, None)  # (the earlier pass: green)

    async def cut(_ctx):
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(AgentRunner._checks_asked(runner(cut), SimpleNamespace(), held))
    assert held.answered is None  # (`_tests_fact` then reads no run_checks answer: not green)


def test_an_earlier_stop_does_not_stop_the_next_pass():
    held = Proof()
    held.stopped = True  # (Stop this check, on the pass before)
    seen = []

    async def look(_ctx):
        seen.append(held.stopped)
        return None, None  # (nothing due: no pass)

    asyncio.run(AgentRunner._checks_asked(runner(look), SimpleNamespace(), held))
    assert seen == [False]
