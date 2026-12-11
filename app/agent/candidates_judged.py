"""The Judge asked at a pick (`candidates_pick.card`, `CandidatesMixin._judge_now`). Where two or
more candidates that pass the gate are level on every rule before the judge's place in the order
(`candidates.tied`: no score or the same, tests alike, each flagless) and the recipe's copy did
not move under the round, the card waits for the built-in Judge role's model: below Full auto one
request, whose order is KOLONİ's recommendation on the card (the card still comes); at Full auto
two - the second the same shuffle backwards (`candidates_judge.brief`, one seed), so the one shown
first is shown last - which count only where both are read and the same candidate is first in
both (`candidates_judge.agree`): that one goes on with no card - only where, besides, the Judge
was shown all of every tied candidate's work (nothing cut, no file named alone), no KOLONİ note
stood on anything it was shown, the work picked is still what it read (`fresh`: a digest of it),
the pick's sentence is the Judge's, and the chat is still at Full auto when the card is built;
else its readings are a recommendation on the card, as below Full auto. Anything else - the role
off, no model, a limit reached, a time-out, a failure, an answer not read, level scores, two
orders that disagree, the work changed after it was read - is a constant line on the card and the
order's next rule (no pick). Not asked in a measured Evolve round whose tie cannot beat the work
kept (where the Judge scores the round, the work kept is read again in its request: below).

Whom: the Judge role's own model where the user gave it one (its list, its model, its tier) and it
can answer with every tool off now (`judge_choices`); else the judges' model (`judge_pick`:
Settings' Judge model, else the Fast tier's first) - never the strongest by default. The Judge
role's switch is the user's word for asking it (Full auto's judge's switch in Settings is for
commands); candidates never run in a job while the user is away (`CANDIDATES_WATCHED`). Before
each request: the month's budget, the provider's limits and the turn's token limit
(`_risk_no_room`). Each request is KOLONİ's own, in the turn's usage, bounded as Full auto's
judge's (`_judge_once`); at most two a round, never asked again for it: the verdict is kept on the
row by the part's round (`state["judged"]`), with the candidates it was of.

What it is shown: the user's request (`typed_of`; none typed: the step's task as an agent wrote
it, fenced as data and never called the user's), each candidate's diff - cut where its window
asks (`candidates_judge.fitted`, from the catalogue's window of its model) - and KOLONİ's evidence
line - never a name, a model, a score. Its sentence on the
work picked is said as its words, quoted and masked as Decided for you shows a judge's.

Evolve's scores (`by_judge`, the one rule: a round of an Evolve step none of whose candidates has a
measure's number): the Judge is asked of each flagless candidate that passed - one alone too -, and
from round 2 on the work kept rides in the same request(s) as one more letter, shuffled with them,
every letter's change shown from the step's start (`remember`: the recipe's copy as its first round
was seeded) - read with the same reader. Its readings are kept on the verdict (`read`, with the
request's own id); its order and the no-card rules are the round's candidates' alone, as above - a
lone candidate's pick is a card. `score` writes them on the row as the card is built: each row's
score is the lower of its readings; the work kept's, of this request - only where it was shown
whole. `candidates.beats` compares readings of one request alone.

Later: the gate's own reading of a change (`candidates._lines`: the flags and the "+N −M" count)
has the same blind spot - a line break a diff cannot show, a dropped character - for a score's
no-card pick; listed, not fixed here."""

import asyncio
import contextlib
import hashlib
import json
import logging
import re
import secrets
from typing import TYPE_CHECKING

from app.agent.risk_judge_mixin import FAILED, OVER_LIMIT, UNREAD
from app.agent.stronger_mixin import typed_of
from app.checked.proof import is_test
from app.db.judge_models import PICK, JudgedRead
from app.db.models import Agent, Conversation, Project, Provider
from app.judge import measured
from app.teams import candidates, candidates_judge, evolve, recipe_run
from app.teams.candidates import Change
from app.teams.candidates_judge import Judged
from app.teams.roles import LEAD, find_role, judge_role
from app.teams.team import judge_choices, judge_chosen, judge_pick, quoted, would_run
from app.workspace import copies, secret_in_project, unified_diff

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

log = logging.getLogger(__name__)

NOT_ASKED = "Judge not asked: {why}"
NOT_COUNTED = "Judge not counted: {why}"
# Where its readings are an Evolve round's scores (`by_judge`) but put no one first: the scores
# stand, the pick is the card's.
ORDER_ONLY = "The Judge's scores stand, not its order: {why}"
ROLE_OFF = "the Judge role is off"
NO_MODEL = "no model can be asked"
TURN_LIMIT = "the turn is past its token limit"
NO_ROOM = "its model has no room now (the month's budget or its provider's limits)"
LEVEL = "it scored them level"
# (Q7, F605: the card showed 92 and 86 beside "level" - one reading's tie, the other's not.)
LEVEL_ONE = "it scored them level in one of its two readings"
APART = "the two orders did not agree"
HIGHER = "the Judge scored its work higher ({n} against {m})"
HIGHER_BOTH = (
    "the Judge scored its work higher in both orders ({n} against {m}, then {n2} against {m2})"
)
WORDS = "The Judge's words on {name}'s work: {why}"
CHANGED = "the work changed after it was read"
# Where its two orders agree but the pick still asks (a recommendation): why.
PARTIAL = "The Judge was not shown all of {names}'s work: its word is a recommendation"
NOTED = "KOLONİ noted instructions in what the Judge read: its word is a recommendation"
KEPT_UNSEEN = "The Judge was not shown all of the work kept: it stays, whatever this round scores"
# A change's counts in KOLONİ's evidence line (`candidates.said`): "2 files, +18 −3".
COUNTS = re.compile(r"\d+ files?, (?:\+\S+ −\S+|lines not counted)")
# The items that are the same kind of fact for every letter, the work kept's too: whether its
# tests passed in its copy, or were not run, and why. Every other item (`candidates.said`) is
# counted from a letter's own start - its seed, or the step's for the work kept: the change's
# counts, new test files, failures against the start and its names, a flag.
SAME_KIND = re.compile(r"(?:related )?tests passed(?:: \d+)?|tests not run \(.+\)")
MOST_TEXTS = 64  # (an Evolve's base: the files a step before changed, kept as they were - `_texts`)
# Line breaks `str.splitlines` (and so a diff) splits on that a diff cannot show; `\r\n` is one.
ODD_BREAKS = re.compile("[\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]|\r(?!\n)")
# The (provider kind, model) pairs whose "misses": [] passed `scripts/measure_judge_misses.py` on
# `tests/data/judge_misses_cases.json` (no "nothing missing" of work with a planted gap), read with
# `judge.measured`. Only for those does a Judge's Evolve stop where both readings name nothing
# missing (`nothing_missing`). 11 Dec 2026, two runs each: Codex gpt-6-luna 0 / 9 gaps called
# nothing missing, 7 / 7 complete cases would stop; Claude Code haiku 0 / 9, but it named a miss
# on nearly every complete case (1 / 7, then 1 / 6 with one errored): left out, the stop would
# never come.
MEASURED_NOTHING_MISSING: frozenset[tuple[str, str]] = frozenset({("codex_cli", "gpt-6-luna")})


def nothing_missing(readings: list[Judged], partial: set[str], noted: bool, on: bool) -> list[str]:
    """Who both of the Judge's readings said misses nothing (`Judged.clear`) - shown whole, nothing
    noted like orders in what it read, its model measured for it (`on`); one reading names none."""
    if not on or noted or len(readings) != 2:
        return []
    return sorted(who for who in readings[0].clear & readings[1].clear if who not in partial)


def round_key(state: dict) -> str:
    """The part at work and its round, as a row keeps what is of that round ("build 1")."""
    return f"{state['at']} {recipe_run.round_at(state, recipe_run.graph_of(state), state['at'])}"


def due_key(run_id: str, state: dict) -> tuple[str, ...]:
    """Which pick waits on the Judge, as its card and `now` both read it from the row: the turn
    and the candidates of the step due."""
    step = recipe_run.pick_due(state)
    here = [e["agent"] for e in recipe_run.at_work(state) if step and e["step"] == step.id]
    return (run_id, *here)


def kept(state: dict, agents: list[str]) -> dict | None:
    """The verdict kept for the round, where it was of these candidates; None: none."""
    found = state.get("judged", {}).get(round_key(state))
    return found if found and found["who"] == agents else None


def ranks(verdict: dict | None, here: list[str], level: list[int]) -> tuple[list[int] | None, str]:
    """The Judge's ranks by position (`candidates.judged`) and KOLONİ's because with its numbers,
    from a counted verdict of two or more level candidates; (None, "") from none - one scored
    alone (an Evolve round, `by_judge`) is no order of the Judge's."""
    if not verdict or not verdict["first"] or len(level) < 2:
        return None, ""
    first, scores = verdict["first"], verdict["scores"]
    pairs = [(one[first], max(n for a, n in one.items() if a != first)) for one in scores]
    because = (
        HIGHER_BOTH.format(n=pairs[0][0], m=pairs[0][1], n2=pairs[1][0], m2=pairs[1][1])
        if len(pairs) == 2
        else HIGHER.format(n=pairs[0][0], m=pairs[0][1])
    )
    return [1 if here[at] == first else 2 for at in range(len(here))], because


def said(verdict: dict | None, names: dict[str, str]) -> str:
    """What the card says of the verdict: the Judge's own words on the work it put first - quoted,
    masked and marked as Decided for you shows them -, and why its word is a recommendation here
    (`PARTIAL`, `NOTED`); or its constant line; "" for none. Where the work kept was not shown
    whole (`score`), that too (`KEPT_UNSEEN`). `names`: by agent, as KOLONİ says them."""
    from app.nights.decisions import said as shown  # (the nights import the agent's modules)

    if not verdict:
        return ""
    held = (verdict.get("read") or {}).get("kept")
    unseen = [KEPT_UNSEEN] if held and held in verdict.get("partial", ()) else []
    if not verdict["first"]:
        return ". ".join([verdict["line"], *unseen])
    words = shown(verdict["why"])
    lines = [WORDS.format(name=names[verdict["first"]], why=quoted(words))] if words else []
    if partial := [names[one] for one in verdict.get("partial", ()) if one in names]:
        lines.append(PARTIAL.format(names=", ".join(partial)))
    if verdict.get("noted"):
        lines.append(NOTED)
    return ". ".join(lines + unseen)


def alone(verdict: dict | None, agent: str, its_word: bool) -> bool:
    """Whether the Judge's verdict lets `agent` go on with no card: two orders, both read, it
    first in both; all of every tied candidate's work shown whole, no KOLONİ note on any of it;
    and the pick's sentence is the Judge's (`its_word`: no other rule made it)."""
    return bool(
        verdict
        and verdict["both"]
        and verdict["first"] == agent
        and its_word
        and not verdict.get("partial", True)
        and not verdict.get("noted", True)
    )


def _digest(runner: "AgentRunner", agent: str) -> str:
    """One digest of a candidate's change by its files' own bytes: each changed path, its digest
    at the seed and now - the copies' own (`copies.digest`, as `moved_since` reads them), so a
    change a diff does not show (a line break swapped) changes it too. Blocking."""
    copy, seeded = runner._copies.get(agent), runner._seeded.get(agent)
    if copy is None or seeded is None:
        return ""
    files = [
        (path, seeded[0].get(path), copies.digest(here) if (here := copy.here(path)) else None)
        for path in copy.moved_since(seeded[0])
    ]
    return hashlib.sha256(json.dumps(files, ensure_ascii=False).encode()).hexdigest()


def fresh(runner: "AgentRunner", run_id: str, verdict: dict | None) -> dict | None:
    """The verdict, where the work it put first - every candidate it read, where its scores are the
    round's (`by_judge`) - is still what it read: the same change, read the same way (`_digest`),
    gives the same digest; else one not counted (`CHANGED`), with no scores. Read at the card,
    before it may go on.
    shortcut: read on the event loop at each card built (as `_recipe_moved` walks the recipe's
    copy): the first's copy - in a Judge's Evolve round, every copy it read -, each changed file
    digested whole, no size cap; hand it to a thread once a round's changes are felt (large files,
    five candidates)."""
    if not verdict or not (verdict["first"] or verdict.get("read")):
        return verdict
    # (Where its scores are the round's (`by_judge`), any of them may be picked: each read again.)
    seen = verdict.get("seen", {})
    who = list(seen) if verdict.get("read") else [verdict["first"]]
    if all(_digest(runner, one) == seen.get(one) for one in who):
        return verdict
    return _record(verdict["who"], NOT_COUNTED.format(why=CHANGED), verdict.get("model", ""))


def note(runner: "AgentRunner", run_id: str, decided: tuple[str, str, str], row: str) -> None:
    """A pick on the Judge's word, kept for Decided for you (`JudgedRead`, `PICK`): the candidate,
    KOLONİ's row of it, the Judge's sentence, its model."""
    agent, why, model = decided
    with runner._factory() as session:
        session.add(
            JudgedRead(run_id=run_id, agent_id=agent, action=PICK, path=row, why=why, model=model)
        )
        session.commit()


def _record(agents: list[str], line: str, model: str = "") -> dict:
    """A verdict that does not count: its constant line."""
    return {"who": agents, "both": False, "first": None, "line": line, "model": model}


def _counted(
    agents: list[str], readings: list[Judged], model: str, said: str = NOT_COUNTED
) -> dict:
    """The readings as a verdict: counted where one candidate is first - in both, where two; else
    `said` with why (where the readings are the round's scores, `ORDER_ONLY`: they stand)."""
    if len(readings) == 2:
        rank = candidates_judge.agree(readings[0], readings[1]).ranks
    else:
        rank = {
            w: 1 + sum(o > n for o in readings[0].scores.values())
            for w, n in readings[0].scores.items()
        }
    first = [who for who, place in rank.items() if place == 1]
    if len(first) != 1:
        level = [list(one.scores.values()).count(max(one.scores.values())) > 1 for one in readings]
        why = (LEVEL_ONE if not all(level) else LEVEL) if any(level) else APART
        return _record(agents, said.format(why=why), model)
    return {
        "who": agents,
        "both": len(readings) == 2,
        "first": first[0],
        "line": "",
        "scores": [one.scores for one in readings],
        "why": readings[0].why.get(first[0], ""),
        "model": model,
    }


def _whom(session, judge, would, clients) -> tuple | None:
    """The model the Judge is asked on (the module says which)."""
    choices = judge_choices(session, would, clients)
    own = [(one["provider_id"], one["model_id"]) for one in judge.models or []]
    own += [(judge.provider_id, judge.model_id)] if judge.provider_id and judge.model_id else []
    for chosen in own:
        found = next(((e, n) for e, n, _t in choices if (e.provider_id, n) == chosen), None)
        if found:
            return found
    tiered = next(((e, n) for e, n, tier in choices if tier == judge.tier), None)
    return tiered or judge_pick(session, would, clients, judge_chosen(session))


def _room(runner: "AgentRunner", session, ctx: "Ctx", picked) -> str:
    """Why the Judge may not be asked now ("": it may)."""
    project = session.get_one(Project, session.get_one(Conversation, ctx.cid).project_id)
    why = runner._risk_no_room(session, ctx, picked, project)
    return TURN_LIMIT if why == OVER_LIMIT else NO_ROOM if why else ""


def _shown(change: Change) -> str | None:
    """A changed file's diff where it shows the change as it is: read (`Change.known`), neither
    text holding a line break a diff splits on but cannot show (`ODD_BREAKS`: the line after it
    would read as unchanged), and not empty (a new empty file); None: named alone, not whole."""
    if not change.known or any(
        ODD_BREAKS.search(one or "") for one in (change.before, change.after)
    ):
        return None
    return unified_diff(change.before, change.after or "", change.path)[0] or None


def _files(
    runner: "AgentRunner", run_id: str, agent: str, base: dict | None = None
) -> tuple[list, str]:
    """A candidate's changed files as the Judge is shown them (`_shown`; KOLONİ's read caps:
    `_changes_of`), and the digest of their bytes (`_digest`) - taken first, so a change made
    while they are read shows as one at the card (`fresh`). Its change since its seed, or since
    `base` (`remember`: the recipe's copy as the step's first round started - from round 2 on,
    every letter's change is from there, the work kept's too: one base, the same reader).
    Blocking: in a thread."""
    copy, seeded = runner._copies.get(agent), runner._seeded.get(agent)
    if copy is None or seeded is None:
        return [], ""
    digest = _digest(runner, agent)
    since, texts = (seeded[0], None) if base is None else (base["seed"], base["texts"])
    changes = runner._changes_of(run_id, copy, since, copy.moved_since(since), texts)
    return [(one.path, _shown(one)) for one in changes], digest


def _kept_files(runner: "AgentRunner", run_id: str, base: dict) -> list | None:
    """The work kept as the Judge is shown it (`_files`' reader): what the recipe's copy holds
    against `base`; None: no recipe's copy. Blocking: in a thread."""
    recipe = runner._copies.get(runner._recipe_copy.get(run_id, ""))
    if recipe is None:
        return None
    since = base["seed"]
    changes = runner._changes_of(run_id, recipe, since, recipe.moved_since(since), base["texts"])
    return [(one.path, _shown(one)) for one in changes]


def remember(runner: "AgentRunner", run_id: str, state: dict, here: list[str]) -> None:
    """An Evolve step's base (`_files`, `changes_of`): the recipe's copy as its candidates were
    seeded, kept at each card of a round with no work kept yet - the first, or one after Ask for
    changes -, measured or the Judge's."""
    if not recipe_run.goes_round(state) or state.get("kept_best", {}).get(state["at"]):
        return
    seed = next((runner._seeded[one][1] for one in here if one in runner._seeded), None)
    bases = runner.__dict__.setdefault("_evolve_base", {}).setdefault(run_id, {})
    if seed is None:  # (none known now: no stale one stands for it)
        bases.pop(base_key(state), None)
    elif (bases.get(base_key(state)) or {}).get("seed") is not seed:
        bases[base_key(state)] = {"seed": seed, "texts": _texts(runner, run_id, seed)}


def base_key(state: dict) -> tuple:
    """Whose base it is: the part, and the row - by the first agent it opened (two teams of one
    turn may run a part of the same id)."""
    return state["at"], next(iter(state.get("agents") or ()), None)


def _texts(runner: "AgentRunner", run_id: str, seed: dict) -> dict[str, bytes]:
    """What the files of the recipe's copy that a step before changed held at `seed` - neither
    the copy (the work kept changes them) nor the project (`Copy.started_from`) holds that later,
    and `_changes_of` takes them as a file's text then. By digest, never a secret's.
    shortcut: read on the event loop at the card: `MOST_TEXTS` files tried at most (each of
    `TEXT_READ` at most), whatever each gives; past them a file is named alone (partial: a card) -
    read them in a thread if many are met."""
    from app.agent.candidates_mixin import TEXT_READ  # (it imports this module)

    recipe = runner._copies.get(runner._recipe_copy.get(run_id, ""))
    texts: dict[str, bytes] = {}
    if recipe is None:
        return texts
    tries = 0
    for path, digest in seed.items():
        if tries >= MOST_TEXTS:
            break
        if digest in (None, recipe.base.get(copies._key(path))):
            continue  # (as the project has it: `started_from` reads it)
        tries += 1  # (a try, whatever it gives: so many files looked at, at most)
        place = None if secret_in_project(path) else recipe.here(path)
        with contextlib.suppress(OSError):
            if place is not None and place.is_file() and place.stat().st_size <= TEXT_READ:
                data = place.read_bytes()
                if hashlib.sha256(data).hexdigest() == digest:
                    texts[path] = data
    return texts


def changes_of(
    runner: "AgentRunner", child: "Ctx", copy: copies.Copy, seeded: dict, moved: list[str]
) -> tuple[list[Change], tuple[str, ...], list[Change] | None, frozenset[str] | None]:
    """What `CandidatesMixin._evidence` reads of a candidate before its tests run: its change
    since its seed (`seeded`, `moved`), the changed files its project's measure command names, and
    - in an Evolve round after work was kept - its change since the step's start (`remember`; the
    reader `_files` shows the Judge), the start its test files are old against
    (`candidates._test_changed`). None for that: one round, the first, the step started again
    (Ask for changes) or its start not known (a restart lets it go; a row from before it): every
    test file there at the round's start is old, as ever. And what the conftest.py files over its
    changed test files ask for (`_asked`). Blocking: in a thread."""
    changes = runner._changes_of(child.run_id, copy, seeded, moved)
    asked = _asked(copy, changes)
    with runner._factory() as session:
        measure = runner._project(session, child.cid)
        command = measure.measure_command if measure else None
    measured = tuple(p for p in moved if command and evolve.names_one(command, [p]))
    held = runner._candidates_round(child)
    state = held[0] if held else {"at": None}
    base = runner.__dict__.get("_evolve_base", {}).get(child.run_id, {}).get(base_key(state))
    if base is None or not state.get("kept_best", {}).get(state["at"]):
        return changes, measured, None, asked
    seed = base["seed"]
    since = runner._changes_of(child.run_id, copy, seed, copy.moved_since(seed), base["texts"])
    # (A test file the step began with that is gone - deleted, moved, renamed - since: its tests
    # may live on under another name, which would read as the candidates' own: the round's start.)
    if any(one.existed and one.gone and is_test(one.path) for one in since):
        return changes, measured, None, asked
    return changes, measured, since, asked


def _asked(copy: copies.Copy, changes: list[Change]) -> frozenset[str] | None:
    """`candidates.conftest_names` of the conftest.py files from each changed Python test file's
    folder up to the project's root - each as the candidate's copy holds it and as it was at its
    seed (`changes`' text then, where it changed). None: one not read (too big, not text, its
    text then not known) - every name an added import binds is refused. Blocking."""
    from app.agent.candidates_mixin import TEXT_READ  # (it imports this module)

    then = {one.path: one for one in changes}
    over = {
        "/".join((*parts[:at], "conftest.py"))
        for one in changes
        if is_test(one.path) and one.path.casefold().endswith(".py")
        for parts in [one.path.replace("\\", "/").split("/")[:-1]]
        for at in range(len(parts) + 1)
    }
    if not over:  # (no Python test file changed: nothing an added import could bind)
        return frozenset()
    texts: list[str | None] = []
    for path in sorted(over):
        place = copy.here(path)
        now = None
        with contextlib.suppress(OSError, UnicodeDecodeError):
            if place is not None and place.is_file() and place.stat().st_size <= TEXT_READ:
                now = place.read_bytes().decode("utf-8")
        changed = then.get(path)
        if changed is None and place is not None and place.exists():
            texts.append(now)  # (as it was at the seed: not changed since)
        elif changed is not None:
            texts += [now] if not changed.gone else []
            texts += [changed.before] if changed.existed else []
    return None if _plugin_named(copy, then) else candidates.conftest_names(texts)


# A runner's config at the project's root that may load a plugin (`-p`) for every test.
CONFIGS = ("pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "pyproject.toml")
CONFIGS += ("setup.cfg", "tox.ini")
PLUGIN_OPTION = re.compile(r"(?:^|[\s\"'\[,=])-p(?:[\s=\"']|$)|(?:^|[\s\"'=])-p\w", re.M)


def _plugin_named(copy: copies.Copy, then: dict[str, Change]) -> bool:
    """Whether a runner config at the project's root names a plugin with -p (its fixtures reach
    every test: `addopts = -p fix.parcels_fixtures`) - as the copy holds it, or as it was at the
    seed; one not read (too big, not text, its text then not known) counts as naming one."""
    from app.agent.candidates_mixin import TEXT_READ  # (it imports this module)

    for name in CONFIGS:
        place, changed = copy.here(name), then.get(name)
        texts: list[str | None] = []
        with contextlib.suppress(OSError, UnicodeDecodeError):
            if place is not None and place.is_file():
                big = place.stat().st_size > TEXT_READ
                texts.append(None if big else place.read_bytes().decode("utf-8"))
        if changed is not None and changed.existed:
            texts.append(changed.before)
        if any(one is None or PLUGIN_OPTION.search(one) for one in texts):
            return True
    return False


def forget(runner: "AgentRunner", run_id: str) -> None:
    """The turn's bases let go with it (`_forget_turn`)."""
    runner.__dict__.get("_evolve_base", {}).pop(run_id, None)


def by_judge(state: dict, agents: list[str]) -> bool:
    """Measure or Judge - the one rule: a round of an Evolve step (its part loops to itself) is
    scored by the Judge only where no measure command was set for it: each of its candidates
    (`agents`) has KOLONİ's measure row, whose reason is `NO_MEASURE` - read from the row as its
    measure left it (`_base`) -, and the work kept, where there is one, holds no measure's number.
    Anything else - a row missing, any other reason (a measure that failed or gave no number, no
    copy, a candidate stopped), a measure's number on the work kept - is a measured step's round,
    as before 0.1.12: the Judge there only breaks a tie (`candidates.tied`). Fails closed."""
    rows = state.get("scores", {})
    top = state.get("kept_best", {}).get(state["at"])
    kept = _base(top) if top else {}
    return (
        recipe_run.goes_round(state)
        and bool(agents)
        and all(_base(rows.get(one) or {}).get("why") == recipe_run.NO_MEASURE for one in agents)
        and (kept.get("score") is None or kept.get("by") == recipe_run.JUDGE)
    )


def kept_measured(state: dict, agents: list[str]) -> bool:
    """An Evolve round whose candidates all say "no measure command" while its work kept holds a
    measure's number (the command taken away between rounds): not the Judge's (`by_judge`), and
    nothing of it can beat that work - its last round (`recipe_run.KEPT_MEASURED`)."""
    rows = state.get("scores", {})
    top = state.get("kept_best", {}).get(state["at"])
    kept = _base(top) if top else {}
    return (
        recipe_run.goes_round(state)
        and bool(agents)
        and all(_base(rows.get(one) or {}).get("why") == recipe_run.NO_MEASURE for one in agents)
        and kept.get("score") is not None
        and kept.get("by") != recipe_run.JUDGE
    )


def _base(row: dict) -> dict:
    """A score row as its measure left it, before the Judge's score was written on it (`score`)."""
    return row.get("measured", row)


def base_of(state: dict, agent: str) -> dict:
    """`agent`'s score row as its measure left it (`_base`); {}: none."""
    return _base(state.get("scores", {}).get(agent) or {})


def _judged(base: dict, read: dict | None, agent: str) -> dict:
    """`base` with the Judge's score of `agent` in that request, where it has one: the lower of its
    readings (so a target is reached only where each reading reaches it), its words and what it
    found missing (where KOLONİ noted nothing like orders in what it read: `noted`), the readings
    and the request they are of (`candidates.beats`). Never over a measure's number."""
    measured = base.get("score") is not None and base.get("by") != recipe_run.JUDGE
    if read is None or agent not in read["scores"] or measured:
        return base
    readings = read["scores"][agent]
    return {
        **base,
        "score": min(readings),
        "why": None,
        "by": recipe_run.JUDGE,
        "line": read["why"].get(agent) or None,
        "tail": read["misses"].get(agent, []),
        "noted": read["noted"],
        "readings": readings,
        "asked": read["asked"],
        "measured": base,
    }


def score(state: dict, here: list[str], verdict: dict | None, scorable: bool) -> None:
    """The Judge's scores of an Evolve round (`by_judge`) written on the row, as the card is built
    - again at each build, from the measure's rows (`_base`), so a verdict let go (`fresh`) leaves
    none: each candidate's row, and the work kept's (`kept_best`) with its score in the same
    request - only where it was shown whole (`partial`): else it keeps its earlier one, which no
    score of this request beats (`candidates.beats`). The work kept keeps the score it was kept
    with (F605: "88 by the Judge", then "Best so far: 84"): this request's readings of it are only
    for comparing within them (`beats`), and said so (`candidates_pick._kept_said`); a work kept
    with no score takes this one. `scorable`: some candidate passed with no
    flag - where none of them got a reading (the Judge not asked, not read, the recipe's copy
    moved), the round is said unscored (`state["unscored"]`): the step goes no further round
    (`recipe_run.goes_again`). Where none passed with no flag, nothing was the Judge's to score:
    it goes on as a measured step does - with no measure command, as before (`_none_passed`)."""
    read = (verdict or {}).get("read")
    rows, at = state.setdefault("scores", {}), state["at"]
    for agent in here:
        if agent in rows:
            rows[agent] = _judged(_base(rows[agent]), read, agent)
    tops = state.get("kept_best", {})
    if tops.get(at):
        whole = read is not None and tops[at]["agent"] not in (verdict or {}).get("partial", ())
        base = _base(tops[at])
        again = _judged(base, read if whole else None, tops[at]["agent"])
        tops[at] = again if base.get("score") is None else {**again, "score": base["score"]}
    if scorable and read is None:
        state["unscored"] = at
    else:
        state.pop("unscored", None)
    if clear := (read or {}).get("clear"):  # (this request's "nothing missing": `goes_again`)
        state["clear"] = clear
    else:
        state.pop("clear", None)


async def _verdict(
    runner: "AgentRunner",
    ctx: "Ctx",
    shown: list[tuple[str, str]],
    full: bool,
    scoring: tuple[tuple[str, str] | None, dict | None] | None = None,
) -> dict:
    """The Judge asked of the tied candidates (`shown`: each one's agent and KOLONİ's line of its
    evidence) - once, or at Full auto twice -, as a verdict to keep. `scoring`: the round's scores
    are the Judge's (`by_judge`) - the work kept (its agent and evidence line; None: none yet) and
    the step's base (`remember`): the work kept rides in the same request(s) as one more letter,
    shuffled with the others, and the verdict keeps every reading (`read`); its order and its
    count are of the round's candidates alone."""
    agents = [agent for agent, _line in shown]
    with runner._factory() as session:
        judge = judge_role(session)
        if judge is None or not judge.enabled:
            return _record(agents, NOT_ASKED.format(why=ROLE_OFF))
        conversation = session.get_one(Conversation, ctx.cid)
        would = would_run(session, find_role(session, LEAD), conversation)
        picked = _whom(session, judge, would, runner.providers)
        why = NO_MODEL if picked is None else _room(runner, session, ctx, picked)
        if picked is None or why:
            return _record(agents, NOT_ASKED.format(why=why))
        asking, mode = runner._on(session, ctx, *picked)
        typed = typed_of(session, ctx.run_id)
        request = typed or getattr(session.get(Agent, agents[0]), "task", None) or ""
        guidance = judge.instructions
        window = runner._catalogued_window(session, asking, asking.model_name)
        provider = session.get_one(Provider, picked[0].provider_id)
        on = measured(provider, picked[1], MEASURED_NOTHING_MISSING)
    model = f"{asking.provider} · {asking.model_name}"
    work, base = scoring or (None, None)
    read = {
        agent: await asyncio.to_thread(_files, runner, ctx.run_id, agent, base) for agent in agents
    }
    files = {agent: one for agent, (one, _digest) in read.items()}
    each = [
        candidates_judge.Shown(agent, files[agent], _items(line, work is not None))
        for agent, line in shown
    ]
    held = (
        None
        if work is None or base is None
        else await asyncio.to_thread(_kept_files, runner, ctx.run_id, base)
    )
    if work is not None and held is not None:
        each.append(candidates_judge.Shown(work[0], held, _items(work[1], True)))
    chars = candidates_judge.fitted(len(each), window)
    seed = secrets.randbelow(2**31)  # (one a round: the second order is the first backwards)
    readings: list[Judged] = []
    seen = candidates_judge.Seen(frozenset(agents), True)
    for reverse in (False, True) if full else (False,):
        if reverse:
            with runner._factory() as session:
                if why := _room(runner, session, ctx, picked):
                    return _record(agents, NOT_COUNTED.format(why=why), model)
        text, letters, seen = candidates_judge.briefed(
            request,
            each,
            guidance=guidance,
            seed=seed,
            reverse=reverse,
            chars=chars,
            task=not typed,
        )
        answer, failed = await runner._judge_once(ctx, asking, mode, text)
        got = candidates_judge.read(answer, letters) if answer is not None else None
        if got is None:
            return _record(agents, NOT_COUNTED.format(why=failed or UNREAD), model)
        readings.append(got)
    mine = [Judged({one: got.scores[one] for one in agents}, got.why, {}) for got in readings]
    # (The work kept not shown - no base, no copy to read: not shown whole.)
    unshown = {work[0]} if work is not None and held is None else set()
    order = NOT_COUNTED if scoring is None else ORDER_ONLY
    verdict = _counted(agents, mine, model, order) | {
        "seen": {agent: digest for agent, (_files, digest) in read.items()},
        "partial": sorted(seen.partial | unshown),
        "noted": seen.noted,
    }
    if scoring is not None:  # (every reading, the work kept's too, by agent: `score`)
        verdict["read"] = {
            "asked": secrets.token_hex(8),  # (this request's: `candidates.beats`)
            "scores": {who: [got.scores[who] for got in readings] for who in readings[0].scores},
            "why": dict(readings[0].why),
            "misses": {who: list(lacks) for who, lacks in readings[0].misses.items()},
            "clear": nothing_missing(readings, set(seen.partial) | unshown, seen.noted, on),
            "noted": seen.noted,  # (its "missing" items are then not handed on: `evolve.lessons`)
            "kept": work and work[0],
        }
    return verdict


def _items(line: str, kept: bool) -> tuple[str, ...]:
    """KOLONİ's evidence line of a letter as items; where the work kept rides in the request
    (`kept`), only those of `SAME_KIND`: any item counted from a letter's own start (its seed, or
    the step's start for the work kept: the change's counts, "new tests: N", failures against the
    start) would tell the work kept apart. Left out of every letter, never counted again."""
    items = tuple(line.split("; ")) if line else ()
    return tuple(one for one in items if SAME_KIND.fullmatch(one)) if kept else items


def _scoring(runner: "AgentRunner", state: dict, found: tuple[str, ...]) -> tuple | None:
    """What `_verdict` takes where the round's scores are the Judge's (`by_judge`): the work kept
    - its agent and KOLONİ's line of its evidence, of the same form as a candidate's - and the
    step's base; None: the measure's round."""
    if not by_judge(state, list(found[1:])):
        return None
    top = state.get("kept_best", {}).get(state["at"])
    if not top:
        return None, None
    row = _base(state.get("scores", {}).get(top["agent"]) or {})
    base = runner.__dict__.get("_evolve_base", {}).get(found[0], {}).get(base_key(state))
    return (top["agent"], candidates.said(row.get("evidence"))), base


async def now(runner: "AgentRunner", ctx: "Ctx", child: "Ctx") -> None:
    """The Judge asked for the pick `card` left due (`_judge_due`), its verdict kept on the row
    for the round - on every way out: a failure is "not counted", never a card asked again for
    the Judge. One at a time a row's round; a verdict found once its turn came is not asked again.
    By the turn and the step's candidates (`due_key`): two rows of a turn may wait on it at once."""
    held = runner._candidates_round(child)
    found = due_key(child.run_id, held[0]) if held else ()
    due = runner.__dict__.get("_judge_due", {}).pop(found, None)
    if due is None:
        return
    key, shown, full = due
    agents = [agent for agent, _line in shown]
    locks = runner.__dict__.setdefault("_judge_locks", {})
    try:
        async with locks.setdefault(found, asyncio.Lock()):
            held = runner._candidates_round(child)
            if held is None or held[1] != key or kept(held[0], agents) is not None:
                return
            try:
                verdict = await _verdict(runner, ctx, shown, full, _scoring(runner, held[0], found))
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("run %s: the Judge was not asked", child.run_id, exc_info=True)
                verdict = _record(agents, NOT_COUNTED.format(why=FAILED))
            runner._keep_round(child, "judged", key, verdict)
    finally:  # (a Stop while it is asked too)
        with contextlib.suppress(KeyError):
            del locks[found]
