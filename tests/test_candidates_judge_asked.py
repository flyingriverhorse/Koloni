"""The Judge asked at a pick (0.1.12 PR 3, S6): where two or more candidates that pass the gate are
level on every rule before the judge's place (no score or the same, tests alike, flagless) and the
recipe's copy did not move, the built-in Judge role's model is asked - once below Full auto (its
order KOLONİ's recommendation on the card), twice at Full auto (the second the same shuffle
backwards), where a candidate first in both goes on with no card. Anything else is a constant line
on the card. The texts asserted are written out, not imported, so a change of them is seen."""

import asyncio
import json
import re

import pytest
from sqlalchemy import select

from app.agent import candidates_judged
from app.config import load_settings
from app.db.models import OwnRequest
from app.llm.model_client import ModelInfo, StepResult
from app.main import create_app
from app.teams import candidates
from app.teams.candidates import Candidate
from tests.fakes import ScriptedModel
from tests.keyed import OWN, TestClient
from tests.test_candidates_evidence import GOOD, START
from tests.test_candidates_gate import NO_PICK, c, ev, picked_rows, results, sized
from tests.test_candidates_kept_record import FILL
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_judge_scenarios import ADDRESS, SECRET
from tests.test_parallel import until
from tests.test_recipe_evolve_scenarios import TWO
from tests.test_recipe_evolve_scenarios import started as plain_started
from tests.test_recipe_run_scenarios import answer, asked, row
from tests.test_spawn import step

pytestmark = pytest.mark.no_po  # (the Scout's own request would ask the Fast model too)

OTHER = START + "\n\ndef first(xs):\n    return xs[0:1]\n\n\n# a longer way\n"
QUESTION = "Which candidate's work goes on?"


def blocks(brief: str) -> dict[str, str]:
    """Each letter's part of KOLONİ's brief, as a judge reads it."""
    parts = re.split(r"\n\nCandidate ([A-Z])\n", brief.split("\n\nAnswer with one JSON")[0])
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def by(word: str):
    """A judge that scores highest the candidate whose part of the brief holds `word`."""
    return lambda parts: {one: 90 if word in said else 40 for one, said in parts.items()}


def letter(wanted: str):
    """A judge fooled by a letter (or "the first": A) - whoever stands under it."""
    return lambda parts: {one: 95 if one == wanted else 30 for one in parts}


def level(parts):
    return dict.fromkeys(parts, 70)


def answered(scores: dict[str, int], why: str = "It does all of what was asked.") -> str:
    return json.dumps(
        {"scores": scores, "why": dict.fromkeys(scores, why), "misses": dict.fromkeys(scores, [])}
    )


class Judge:
    """The Judge's model: reads KOLONİ's brief and answers by each rule in turn - scores by letter
    (answered as one whole object), a raw answer, an exception, or "slow" (never answers)."""

    def __init__(self, *rules):
        self.rules, self.briefs = list(rules), []

    async def info(self) -> ModelInfo:
        return ModelInfo("quick", True)

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        brief = str(messages[-1]["content"])
        self.briefs.append(brief)
        rule = self.rules.pop(0)
        if isinstance(rule, Exception):
            raise rule
        if rule == "slow":
            await asyncio.sleep(60)
        said = rule if isinstance(rule, str) else rule(blocks(brief))
        content = said if isinstance(said, str) else answered(said)
        return StepResult(content, [], 300, 40)


@pytest.fixture
def make(settings_env):
    """An app whose agents are scripted by name and whose Fast tier's first model is `judge` -
    the Judge, as a fresh install asks it (no model of its role's own, none in Settings)."""
    opened = []

    def build(steps, judge):
        app = create_app(
            load_settings(settings_env), model=ScriptedModel(steps), clients={"Fast": judge}
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        made = client.post(
            "/api/providers",
            headers=OWN,
            json={
                "name": "Fast",
                "kind": "openai_compat",
                "base_url": ADDRESS,
                "api_key": SECRET,
                "for_agents": True,
                "default_model": "quick",
                "models": [{"name": "quick", "tier": "fast"}],
            },
        )
        assert made.status_code == 201, made.text
        return client

    yield build
    for client in opened:
        client.__exit__(None, None, None)


def two(first=GOOD, second=OTHER):
    """The Lead opens two Coders; each writes its a.py - no measure, no test command: no score,
    tests alike (none), both flagless - the Judge's case."""
    return {
        "Lead": [TWO, text("done"), *FILL],
        "Coder": [step(write("a.py", first)), text("built"), *FILL],
        "Coder 2": [step(write("a.py", second, id="w2")), text("built"), *FILL],
    }


def go(client, project_dir, mode="full_auto", drawn=None):
    (project_dir / "a.py").write_text(START, encoding="utf-8")
    more = {"drawn": drawn} if drawn else {}
    return plain_started(client, project_dir, mode, measure=None, **more)


def own_requests(client):
    with client.app.state.runner._factory() as session:
        return session.scalars(
            select(OwnRequest.model_id).where(OwnRequest.model_id == "quick")
        ).all()


def card_of(client, cid, seconds=60):
    snap = until(client, cid, lambda s: asked(s) and QUESTION in asked(s)["question"], seconds)
    return asked(snap)


def stop(client, cid, run_id, card, wait_run):
    answer(client, card, "Stop")
    return wait_run(client, cid, run_id, timeout=60)


# --- the rule: whom the Judge is shown -----------------------------------------------------------


@pytest.mark.parametrize(
    ("cands", "shown"),
    [
        # no score, tests alike, flagless: the two level ones (a third, out, is not shown)
        ([c("A", found=sized(9)), c("B", found=sized(3)), c("C", found=ev(nothing=True))], [1, 0]),
        # the same score
        ([c("A", 80, sized(9)), c("B", 80, sized(3))], [1, 0]),
        # a score separates them: no judge
        ([c("A", 80), c("B", 70)], []),
        # the tests do: passed against not known - a ranking below them could not move the order
        ([c("A", found=ev("not_run")), c("B", found=ev())], []),
        # a flag does - and one flagged level with the first is no case for the Judge
        ([c("A", found=ev(flags=("deleted a test",))), c("B")], []),
        ([c("A", 80, ev(flags=("deleted a test",))), c("B", 80, ev(flags=("x",)))], []),
        # one alone passes
        ([c("A"), c("B", finished=False)], []),
        # no evidence: not flagless
        ([Candidate("A", True, None, None), Candidate("B", True, None, None)], []),
    ],
)
def test_who_is_shown_the_judge(cands, shown):
    assert candidates.tied(cands) == shown


def test_the_judges_ranks_reorder_only_the_level_and_the_sentence_is_koloni_s():
    cands = [c("A", found=sized(3)), c("B", found=sized(9)), c("C", 50, ev())]
    assert candidates.order(cands) == [2, 0, 1]  # (C scores: the rest have none)
    assert candidates.tied(cands) == []  # (C alone first: no judge)
    cands = [c("A", found=sized(3)), c("B", found=sized(9))]
    # Without the Judge: the size alone - no pick. With it, B first: KOLONİ's sentence, its numbers.
    assert candidates.pick(cands) == (0, NO_PICK)
    said = "the Judge scored its work higher (88 against 61)"
    assert candidates.pick(cands, [2, 1], said) == (1, f"KOLONİ's pick: B, because {said}")
    assert candidates.order(cands, [2, 1]) == [1, 0]
    # A rank given to one the Judge was not shown changes nothing above its place.
    scored = [c("A", 90, sized(3)), c("B", 50, sized(9))]
    assert candidates.order(scored, [9, 1]) == [0, 1]


def test_a_verdict_counts_only_with_one_first_in_both_orders():
    from app.teams.candidates_judge import Judged

    def reading(a, b):
        return Judged({"a1": a, "a2": b}, {"a1": "fine", "a2": "less"}, {})

    agents = ["a1", "a2"]
    both = candidates_judged._counted(agents, [reading(90, 40), reading(85, 50)], "Fast · quick")
    assert (both["first"], both["both"], both["scores"]) == (
        "a1",
        True,
        [{"a1": 90, "a2": 40}, {"a1": 85, "a2": 50}],
    )
    apart = candidates_judged._counted(agents, [reading(90, 40), reading(40, 90)], "m")
    assert (apart["first"], apart["line"]) == (
        None,
        "Judge not counted: the two orders did not agree",
    )
    flat = candidates_judged._counted(agents, [reading(70, 70)], "m")
    assert (flat["first"], flat["line"]) == (None, "Judge not counted: it scored them level")
    one = candidates_judged._counted(agents, [reading(40, 90)], "m")
    assert (one["first"], one["both"]) == ("a2", False)
    ranks, because = candidates_judged.ranks(both, ["a2", "a1"], [1, 0])
    assert ranks == [2, 1]
    assert (
        because
        == "the Judge scored its work higher in both orders (90 against 40, then 85 against 50)"
    )
    assert candidates_judged.ranks(apart, ["a2", "a1"], [1, 0]) == (None, "")


# --- Full auto: two orders -----------------------------------------------------------------------


def test_full_auto_two_orders_agree_the_pick_goes_on_with_no_card_and_is_on_record(
    make, wait_run, project_dir
):
    judge = Judge(by("xs[0:1]"), by("xs[0:1]"))  # (Coder 2's work, whatever its letter)
    client = make(two(), judge)
    cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=120)
    assert row(snap)["status"] == "in", row(snap)
    assert not [q for q in snap["questions"] if QUESTION in q["question"]]
    assert (project_dir / "a.py").read_text(encoding="utf-8") == OTHER
    said = (
        "KOLONİ's pick: Coder 2, because the Judge scored its work higher in both orders "
        "(90 against 40, then 90 against 40)"
    )
    assert picked_rows(snap) == [f"Build it: {said} - with no card, at Full auto"]
    # (The opener is told KOLONİ's word, the Judge's own words quoted after it.)
    told = results(snap).replace("\\'", "'")
    assert f"{said}. {QUESTION} The Judge's words on Coder 2's work: " in told, told
    assert '"It does all of what was asked."' in told
    # Two requests of KOLONİ's own, in the turn's usage - the second the first backwards.
    assert len(judge.briefs) == 2 and own_requests(client) == ["quick", "quick"]
    first, second = (blocks(one) for one in judge.briefs)
    assert list(first.values()) == list(second.values())[::-1]
    # What it was shown: the request, the diffs, KOLONİ's evidence - no name, model or score.
    for brief in judge.briefs:
        assert "xs[0:1]" in brief and "return xs[:1]" in brief
        assert "Coder" not in brief and "fake-model" not in brief and "quick" not in brief
        assert "Weigh what the user asked for first" in brief  # (the role's words, framed)
    # Decided for you: KOLONİ's judge, KOLONİ's sentence, the Judge's words quoted as data.
    pid = client.get("/api/projects").json()[0]["id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (picked,) = [one for one in rows if one["kind"] == "read"]
    assert picked["who"] == "judge" and picked["what"] == picked_rows(snap)[0]
    assert picked["quote"] is None and picked["why"] == "It does all of what was asked."
    assert picked["undo"] == "none" and picked["undo_reason"] == "the pick was made"


@pytest.mark.parametrize(
    ("rules", "line", "count"),
    [
        ((letter("A"), letter("A")), "Judge not counted: the two orders did not agree", 2),
        ((level, level), "Judge not counted: it scored them level", 2),
        (
            ("I like the first one best.", by("x")),
            "Judge not counted: its answer could not be read",
            1,
        ),
        ((by("xs[0:1]"), "not json"), "Judge not counted: its answer could not be read", 2),
        ((RuntimeError("down"), by("x")), "Judge not counted: it could not be asked", 1),
    ],
)
def test_full_auto_a_judge_that_does_not_count_is_the_card_with_no_pick(
    make, wait_run, project_dir, rules, line, count
):
    judge = Judge(*rules)
    client = make(two(), judge)
    cid, run_id = go(client, project_dir)
    card = card_of(client, cid)
    assert f"{NO_PICK}." in card["question"] and f"{line}." in card["question"], card["question"]
    assert "The Judge's words" not in card["question"]  # (its words only where it counted)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == START  # (nothing in)
    snap = stop(client, cid, run_id, card, wait_run)
    assert picked_rows(snap) == []
    # (A first answer not counted: no second request. Each sent is on record.)
    assert len(judge.briefs) == count and len(own_requests(client)) == count


def test_full_auto_a_late_judge_is_not_counted(make, wait_run, project_dir, monkeypatch):
    monkeypatch.setattr("app.judge.risk_judge.API_SECONDS", 0.5)
    judge = Judge("slow")
    client = make(two(), judge)
    cid, run_id = go(client, project_dir)
    card = card_of(client, cid)
    assert "Judge not counted: it did not answer in time." in card["question"], card["question"]
    assert len(judge.briefs) == 1 and len(own_requests(client)) == 1  # (on record, not heard out)
    stop(client, cid, run_id, card, wait_run)
