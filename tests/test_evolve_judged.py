"""What is left of the Judge's Evolve (0.1.12) since T4 (0.2.0): with no measure command an Evolve
is ONE round, as Candidates is - the Judge reads its candidates once, at the pick
(`tests/test_candidates_pick.py`); its rounds scored by the Judge, the work kept read again beside
them and "nothing missing" are gone. Here: the helpers the suite's Evolve tests share, and the
readers the step's start still has. The texts asserted are written out, not imported."""

import json

import pytest
from sqlalchemy import select

from app.agent import candidates_judged
from app.db.models import BoardPost, ConversationTeam
from app.teams import candidates_judge, evolve, recipe_run
from app.teams.candidates_judge import Shown
from tests.conftest import over
from tests.test_candidates_kept_record import FILL
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_evolve_rounds import rounds
from tests.test_recipe_evolve_scenarios import TWO
from tests.test_recipe_run_scenarios import asked, run_of
from tests.test_spawn import led_by, step

LEAD_OF_WEB = "Web app lead"


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2)."""
    return led_by(make_client, LEAD_OF_WEB)


def scored(table: dict[str, int], default: int = 40, misses: list[str] | None = None):
    """A judge that scores each letter by the first of `table`'s words its part of the brief holds
    (else `default`) - and gives each the same `misses`."""

    def rule(parts):
        scores = {
            one: next((n for word, n in table.items() if word in said), default)
            for one, said in parts.items()
        }
        return json.dumps(
            {
                "scores": scores,
                "why": dict.fromkeys(scores, "It does part of what was asked."),
                "misses": dict.fromkeys(scores, ["a gap"] if misses is None else misses),
            }
        )

    return rule


def coders(*contents: str) -> dict:
    """Each Coder of a run, in the order opened, writing a.py with that content."""
    return {
        f"Coder {n}" if n > 1 else "Coder": [
            step(write("a.py", content, id=f"w{n}")),
            text("built"),
            *FILL,
        ]
        for n, content in enumerate(contents, 1)
    }


def lead(rounds_: int) -> dict:
    return {"Lead": [*[TWO] * rounds_, text("done"), *FILL]}


def state_of(client) -> dict:
    with client.app.state.runner._factory() as session:
        (state,) = [one for one in session.scalars(select(ConversationTeam.state)) if one]
    return state


def notes(client) -> list[str]:
    with client.app.state.runner._factory() as session:
        return list(
            session.scalars(
                select(BoardPost.content).where(
                    BoardPost.koloni, BoardPost.content.startswith(evolve.ROUND_RESULT)
                )
            )
        )


def brought(project_dir) -> str:
    return (project_dir / "a.py").read_text(encoding="utf-8")


def evolve_state(target=None, most=1, scores=None) -> dict:
    state = run_of(rounds(target, most))
    for agent in scores or {}:
        recipe_run.opened(state, agent, "Coder")["ok"] = True
    state["scores"] = {
        agent: {"score": score, "why": None if score is not None else recipe_run.NO_MEASURE}
        | {"part": "build", "round": 0, "name": agent}
        for agent, score in (scores or {}).items()
    }
    return state


def asked_when(client, cid, word: str, seconds=120) -> dict:
    """The card whose question holds `word`; each measure run asked about meanwhile is let run
    (below Full auto the measure command is asked about, as any command)."""

    def ready(snap) -> bool:
        for one in snap["commands"]:
            if one["status"] == "proposed":
                client.post(f"/api/commands/{one['id']}/approve", json={"remember": False})
        return bool(asked(snap)) and word in asked(snap)["question"]

    return asked(until(client, cid, ready, seconds))


def ready_and_take_in(client, cid, run_id, wait_run):
    until(client, cid, over, 60)
    return wait_run(client, cid, run_id, timeout=60)


def test_the_table_says_whose_a_score_is():
    # (a row kept before 0.2.0 may hold a score of the Judge's: said so)
    said = evolve.table({"Coder": 60, "Coder 2": 70}, {}, None, None, {"Coder 2": "judge"})
    assert said == "Coder 2: 70 by the Judge · Coder: 60"


def test_one_candidate_alone_is_scored_not_compared():
    said, letters = candidates_judge.brief("Add first().", [Shown("a1", [("a.py", "+x")])], seed=1)
    assert said.startswith(
        "KOLONİ asks you to score 1 candidate. It was given a task - the user's request below - "
        "and did it in its own copy of the project. It is named by a letter only."
    )
    assert "\n\nScore each candidate from 0 to 100" in said and letters == {"A": "a1"}
    assert candidates_judge.read(json.dumps({"scores": {"A": 55}}), letters).scores == {"a1": 55}


def test_texts_tries_so_many_files_at_most_whatever_each_gives():
    """The step's start keeps what a step before changed (`_texts`): 200 such files - each
    tried is counted, read or not, and no more than `MOST_TEXTS` are tried."""
    opened = []

    class Place:
        def __init__(self, path):
            self.path = path

        def is_file(self):
            opened.append(self.path)
            return len(opened) % 2 == 0  # (every other one is no file: still a try)

        def stat(self):
            return type("S", (), {"st_size": 4})()

        def read_bytes(self):
            return b"seed"  # (4 bytes, never its digest: nothing kept)

    class Recipe:
        base: dict = {}

        def here(self, path):
            return Place(path)

    runner = type("R", (), {})()
    runner._copies = {"c": Recipe()}
    runner._lead_copy_of = lambda agent, _run: {"a1": "c"}[agent]  # (the candidate's own lead)
    seed = {f"f{n}.py": f"digest{n}" for n in range(200)}
    assert candidates_judged._texts(runner, "r", seed, "a1") == {}
    assert len(opened) == candidates_judged.MOST_TEXTS == 64
