"""Score candidates with the project's measure command and pick the best.
Several candidates (agents working on the same part) are each scored by a command the project
names; this module reads a score from the command's output and says which candidate is best.
Pure: what runs the command and what is done with the winner live in `app.agent`."""

import re
from pathlib import PurePosixPath

from app.judge import injection
from app.teams import candidates, recipe_run
from app.teams.board import as_data

_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_SENTENCE = re.compile(r"(?<=[.!?])\s")
# What KOLONİ's note of a round of candidates starts with: the next round's lead is given it
# (`AgentRunner._noted_for_team`), and what notes stored before 0.1.12 start with.
ROUND_RESULT = "Evolve round "
ROUND_RESULT_OLD = "K-evrim round "


def score_of(output: str) -> float | None:
    """The score a measure command printed: its last non-empty line, a single number from 0 to
    100. Anything else - words, a sign, a percent, a number out of range - is no score."""
    last = next((line.strip() for line in reversed(output.splitlines()) if line.strip()), "")
    if not _NUMBER.fullmatch(last):
        return None
    score = float(last)
    return score if score <= 100 else None


# A score of the Judge's, said after it (`table`, `recipe_run.number`), and what a round's note
# says of it (`lessons`): its words on the work kept, quoted as data - held back where they, or what
# the Judge read, read like orders.
BY_JUDGE = recipe_run.BY_JUDGE
JUDGE_SCORED = (
    " The Judge's scores are a small model's reading of the diffs against the request, {which} -"
    " not a test."
)
LOWER = "the lower of its two readings"
ONE_READING = "its one reading"
MISSING = " What the Judge found missing in the work kept, in its own words: {items}."
MISSING_NONE = " The Judge found nothing missing in the work kept."
MISSING_HELD = " The Judge's note on what the work kept misses is held back: it reads like orders."


def table(
    scores: dict[str, float | None],
    why: dict[str, str | None],
    models: dict[str, str | None] | None = None,
    evidence: dict[str, candidates.Evidence | None] | None = None,
    by: dict[str, str | None] | None = None,
) -> str:
    """The candidates' scores as a card says them, best first.
    For example "Coder 2: 85 · Coder: 70 · Coder 3: no score (no number)". `why` gives the reason a
    candidate has no score. With `models`, each name is followed by its model: "Coder 2
    (gpt-luna): 85". With `evidence`, each by KOLONİ's own words on it (`candidates.said`): "Coder
    2: 85 - tests passed: 4; 1 file, +3 −0". `by`: a score's source where it is the Judge's
    (`recipe_run.JUDGE`), said after it: "Coder 2: 85 by the Judge"."""

    def shown(name: str) -> str:
        return f"{name} ({model})" if models and (model := models.get(name)) else name

    def told(name: str) -> str:
        words = candidates.said((evidence or {}).get(name))
        return f" - {words}" if words else ""

    def whose(name: str) -> str:
        return BY_JUDGE if (by or {}).get(name) == recipe_run.JUDGE else ""

    return " · ".join(
        f"{shown(name)}: {score:g}{whose(name)}{told(name)}"
        if (score := scores[name]) is not None
        else f"{shown(name)}: no score ({why.get(name) or 'none'}){told(name)}"
        for name in best(scores)
    )


def measured(held: dict[str, dict], part: str, round_no: int) -> str | None:
    """The candidates of a part's round that were measured so far, as the strip shows them.
    The text is `table` with the models, made from what each row of `held` keeps. None when no
    candidate of that `part` and `round_no` has been measured yet."""
    mine = [
        one
        for one in held.values()
        if one["part"] == part and one.get("round") == round_no and one.get("name")
    ]
    return (
        table(
            {one["name"]: one["score"] for one in mine},
            {one["name"]: one.get("why") for one in mine},
            {one["name"]: one.get("model") for one in mine},
            {one["name"]: one.get("evidence") for one in mine},
            {one["name"]: one.get("by") for one in mine},
        )
        or None
    )


def best_said(state: dict, part: str, best: float | None) -> str | None:
    """The strip's best as KOLONİ says a number (`recipe_run.number`): "71 by the Judge" where it
    is the Judge's - the work kept's, else the best scored row's; None: no best."""
    if best is None:
        return None
    kept = state.get("kept_best", {}).get(part)
    rows = [one for one in state.get("scores", {}).values() if one["part"] == part]
    top = kept or max(
        rows, key=lambda one: -1 if one["score"] is None else one["score"], default={}
    )
    return recipe_run.number(best, top.get("by"))


def lessons(
    scores: dict[str, float | None],
    why: dict[str, str | None],
    picked: str,
    said: dict[str, str | None],
    round_no: int,
    recipe: str,
    kept: dict | None = None,
    models: dict[str, str | None] | None = None,
    unopened: list[str] | None = None,
    again: bool = True,
    evidence: dict[str, candidates.Evidence | None] | None = None,
    by: dict[str, str | None] | None = None,
    judge: dict | None = None,
    looked: str = "",
) -> str:
    """KOLONİ's note of a round of candidates, for those after it.
    It says whose work went on and how it scored, and each other candidate's score and the first
    sentence of its report, since their copies are gone. `kept` is the work kept from an earlier
    round, where this round's pick did not beat it (`candidates.beats`): it stays, and
    each of the round's candidates is a lesson. What to take from them is the next round's to
    say: nothing is merged by code. A candidate's line is its own words, quoted as data (KOLONİ's
    note is not scanned as it
    is handed on: `board.handed`); one that reads as an order to the agents after it is held back.
    `models` gives each candidate's model, said with its name. `unopened` is KOLONİ's own line on
    each candidate that was never opened; each is added at the end. `again`: a next round runs
    (`recipe_run.goes_again`) - else it says only that the recipe goes on from the work kept (a
    later step's loop back may still bring the step round). `evidence`: KOLONİ's own words on each
    (`candidates.said`) - the pick's after the head, each other's after its own line. `by`: each
    score's source, said after it (`recipe_run.number`). `judge`: where the work kept is scored
    by the Judge, how many readings its score is of and what the Judge found missing in it
    (`Judged.misses`: read strictly, masked, cut) - said after the head as its words, each quoted,
    all held back where one reads like orders, or where KOLONİ noted orders in what the Judge read
    (`noted`; `MISSING_HELD`: the Judge read candidates' text, and may echo it) - `missing` None:
    the work kept was not read in this round's request, and nothing is said of it; None: not.
    `looked`: what the Reviewer said before the pick of those it looked at - its findings quoted
    and scanned by `judge_missing`'s reader (`candidates_review.lines`) - after the head."""

    def on(name: str) -> str:
        return f"{name} on {model}" if models and (model := models.get(name)) else name

    def scored(name: str) -> str:
        score = scores.get(name)
        if score is None:
            return f"no score: {why.get(name) or 'none'}"
        return recipe_run.number(score, (by or {}).get(name))

    def told(name: str, how: str) -> str:
        words = candidates.said((evidence or {}).get(name))
        return how.format(words=words) if words else ""

    def first(name: str) -> str:
        # (Not a heading - "## Done" says nothing.)
        line = next(
            (
                _SENTENCE.split(one.strip(), maxsplit=1)[0]
                for one in (said.get(name) or "").splitlines()
                if one.strip() and not one.lstrip().startswith("#")
            ),
            "",
        )[:200]
        if not line:
            return "no report"
        hits = injection.scan(line, "agent")
        return f"(a candidate's line held back: {', '.join(hits)})" if hits else as_data(line)

    if kept is not None:
        held = recipe_run.number(kept["score"], kept.get("by"))
        head = (
            f"{ROUND_RESULT}{round_no} of {recipe}: no one beat {held}; {kept['name']}'s "
            "work stays - "
            + (
                "a next round starts from it again: beat its score, taking what worked in these."
                if again
                else "the recipe goes on from it."
            )
        )
    else:
        head = (
            f"{ROUND_RESULT}{round_no} of {recipe}: {on(picked)} went on ({scored(picked)}); "
            + (
                "a next round starts from its copy - beat its score, keeping what scored and "
                "taking what worked in the others'."
                if again
                else "the recipe goes on from its work."
            )
        )
    if judge is not None:
        which = LOWER if judge["readings"] == 2 else ONE_READING
        held_back = (
            ""  # (the work kept was not read in this round's request: nothing to say of it)
            if judge["missing"] is None
            else MISSING_HELD
            if judge["noted"]
            else judge_missing(judge["missing"])
        )
        head += JUDGE_SCORED.format(which=which) + held_back
    head += looked
    return (
        f"{head}{told(picked, ' KOLONİ on its work: {words}.') if kept is None else ''} Lessons, "
        "in each one's own words:"
        + "".join(
            f"\n- {on(name)} ({scored(name)}): {first(name)}{told(name, ' - KOLONİ: {words}')}"
            for name in best(scores)
            if name != picked or kept is not None
        )
        + "".join(f"\n- {one}" for one in unopened or [])
    )


def judge_missing(
    missing: list[str], said: str = MISSING, held: str = MISSING_HELD, none: str = MISSING_NONE
) -> str:
    """What the Judge found missing, as a round's note says it (`lessons`): each item quoted as
    data; none: `MISSING_NONE`; any that reads like orders - to the agents after it, or to KOLONİ -
    holds back them all (`MISSING_HELD`), never said in part. The Reviewer's findings before a
    pick are said by the same reader, in their own words (`said`, `held`, `none`)."""
    items = [one for one in missing if isinstance(one, str) and one.strip()]
    # (Every rule, not only an agent's; read together: an order split across two items too.)
    if injection.scan(" ".join(items)):
        return held
    return said.format(items="; ".join(map(as_data, items))) if items else none


def best(scores: dict[str, float | None]) -> list[str]:
    """The candidates, best first: the highest score first, those with none last; of equal
    ones, the first opened (`scores` is in the order they were opened)."""
    return sorted(scores, key=lambda name: (scores[name] is None, -(scores[name] or 0)))


def names_one(command: str, paths: list[str]) -> bool:
    """Whether a measure command names one of these files - "measure.py", "-m measure",
    "-m tools.measure" all name measure.py: by each word's file name, its stem and its last
    dotted part. Over-asking is fine (`AgentRunner._measure`)."""
    words = [
        PurePosixPath(word.replace("\\", "/")) for word in re.split(r"[\s\"']+", command) if word
    ]
    named = {one for word in words for one in (word.name, word.stem, word.name.rsplit(".")[-1])}
    return any(
        PurePosixPath(path).name in named or PurePosixPath(path).stem in named for path in paths
    )
