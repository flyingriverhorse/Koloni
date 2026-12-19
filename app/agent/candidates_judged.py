"""The Judge asked at a pick (`candidates_pick.card`, `CandidatesMixin._judge_now`): where no
measured fact decides - none of those that passed KOLONİ's gate has a score, the highest is shared,
or the one with it is flagged - the built-in Judge role's model reads each of them ONCE, and the one
it scores highest goes on. Its flags are facts it is shown, as items of KOLONİ's evidence line
(`candidates.said`): "changed what the measure runs (measure.py)" is read by the Judge and kept on
record, never a rank lowered in code. Anything else - the role off, no model, a limit reached, a
time-out, a failure, an answer not read, level scores, the work changed after it was read - is a
constant line on the record, and the pick's next rule (`candidates_pick`).

Whom: the Judge role's own model where the user gave it one (its list, its model, its tier) and it
can answer with every tool off now (`judge_choices`); else the judges' model (`judge_pick`:
Settings' Judge model, else the Fast tier's first) - never the strongest by default. The Judge
role's switch is the user's word for asking it. Before the request: the month's budget, the
provider's limits and the turn's token limit (`_risk_no_room`). The request is KOLONİ's own, in the
turn's usage, bounded as Full auto's judge's (`_judge_once`); once a round, never asked again for
it: the verdict is kept on the row by the part's round (`state["judged"]`), with its candidates.

What it is shown: the user's request (`typed_of`; none typed: the step's task as an agent wrote
it, fenced as data and never called the user's), each candidate's diff - cut where its window
asks (`candidates_judge.fitted`, from the catalogue's window of its model) - and KOLONİ's evidence
line - never a name, a model, a score - with KOLONİ's record of what it ran (`ledger.did_parts`:
its last test run and how it ended first). Its sentence on the work picked is said as its words,
quoted and masked as Decided for you shows a judge's (`candidates_judge._words`, then
`decisions.said`)."""

import asyncio
import contextlib
import hashlib
import json
import logging
import re
import secrets
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.risk_judge_mixin import FAILED, OVER_LIMIT, UNREAD
from app.checked import ledger
from app.checked.did_grades import AGAIN
from app.checked.proof import is_test
from app.db.judge_models import PICK, JudgedRead
from app.db.models import Agent, Conversation, Message, Project, Run
from app.teams import candidates, candidates_judge, evolve, handoff, recipe_run
from app.teams.candidates import Change
from app.teams.candidates_judge import Judged
from app.teams.roles import LEAD, find_role, judge_role
from app.teams.team import judge_choices, judge_chosen, judge_pick, quoted, would_run
from app.workspace import copies, secret_in_project, unified_diff

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx


def typed_of(session, run_id: str) -> str:
    """What the user typed for a turn - the one source of "the request" the candidates' judges and
    an approved plan's work read: where KOLONİ or the page wrote the turn's message
    around the user's words, those words alone (`Message.typed`, set by the path that built it);
    else the message itself where it is the user's own from the app's page (`Run.by_user`); else
    nothing - a trigger's, a task's, a night's, an agent's words are never taken for the user's."""
    first = session.scalar(
        select(Message)
        .where(Message.run_id == run_id, Message.role == "user")
        .order_by(Message.created_at, literal_column("messages.rowid"))
        .limit(1)
    )
    if first is None or first.typed is not None:
        return first.typed if first is not None else ""
    run = session.get(Run, run_id)
    return first.content if run is not None and run.by_user else ""


log = logging.getLogger(__name__)

NOT_ASKED = "Judge not asked: {why}"
NOT_COUNTED = "Judge not counted: {why}"
ROLE_OFF = "the Judge role is off"
NO_MODEL = "no model can be asked"
TURN_LIMIT = "the work on this message is past its token limit"
NO_ROOM = "its model has no room now (the month's budget or its provider's limits)"
LEVEL = "it scored them level"
HIGHER = "the Judge scored its work higher ({n} against {m})"
WORDS = "The Judge's words on {name}'s work: {why}"
CHANGED = "the work changed after it was read"
# What the record says beside the Judge's pick where it was not shown all, or read like orders.
PARTIAL = "The Judge was not shown all of {names}'s work"
NOTED = "KOLONİ noted instructions in what the Judge read"
RECORD = "KOLONİ's record of what it ran:"  # (before the first of its record's items, `_ran_items`)
MOST_TEXTS = 64  # (an Evolve's base: the files a step before changed, kept as they were - `_texts`)
# Line breaks `str.splitlines` (and so a diff) splits on that a diff cannot show; `\r\n` is one.
ODD_BREAKS = re.compile("[\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]|\r(?!\n)")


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


def because(verdict: dict) -> str:
    """KOLONİ's because of a counted verdict, with its numbers (`HIGHER`)."""
    first, (scores, *_rest) = verdict["first"], verdict["scores"]
    return HIGHER.format(n=scores[first], m=max(n for a, n in scores.items() if a != first))


def said(verdict: dict | None, names: dict[str, str]) -> str:
    """What the record says of the verdict: the Judge's own words on the work it put first -
    quoted, masked and marked as Decided for you shows them -, and what it was not shown whole or
    read like orders (`PARTIAL`, `NOTED`); or its constant line; "" for none. `names`: by agent,
    as KOLONİ says them."""
    from app.nights.decisions import said as shown  # (the nights import the agent's modules)

    if not verdict:
        return ""
    if not verdict["first"]:
        return verdict["line"]
    words = shown(verdict["why"])
    lines = [WORDS.format(name=names[verdict["first"]], why=quoted(words))] if words else []
    return ". ".join(lines + facts(verdict, names))


def facts(verdict: dict | None, names: dict[str, str]) -> list[str]:
    """KOLONİ's own sentences on a counted verdict, kept with the pick's record (`pick_rounds`,
    Decided for you): what the Judge was not shown whole (`PARTIAL`), and that it read words like
    orders (`NOTED`). None of the Judge's own words."""
    if not verdict or not verdict["first"]:
        return []
    said = []
    if partial := [names[one] for one in verdict.get("partial", ()) if one in names]:
        said.append(PARTIAL.format(names=", ".join(partial)))
    if verdict.get("noted"):
        said.append(NOTED)
    return said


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


def fresh(runner: "AgentRunner", verdict: dict | None) -> dict | None:
    """The verdict, where the work it put first is still what it read: the same change, read the
    same way (`_digest`), gives the same digest; else one not counted (`CHANGED`), naming the
    candidate whose work changed (`changed`: out of the pick). Read at the pick, before it goes on.
    shortcut: read on the event loop at each pick built (as `_recipe_moved` walks the lead's
    worktree): the first's copy, each changed file digested whole, no size cap; hand it to a
    thread once large changes are felt."""
    if not verdict or not verdict["first"]:
        return verdict
    first = verdict["first"]
    if _digest(runner, first) == verdict.get("seen", {}).get(first):
        return verdict
    let_go = _record(verdict["who"], NOT_COUNTED.format(why=CHANGED), verdict.get("model", ""))
    return let_go | {"changed": first}


def note(runner: "AgentRunner", run_id: str, decided: tuple[str, str, str], row: str) -> None:
    """A pick on the Judge's word, kept for Decided for you (`JudgedRead`, `PICK`): the candidate,
    KOLONİ's line of it, the Judge's sentence, its model."""
    agent, why, model = decided
    with runner._factory() as session:
        session.add(
            JudgedRead(run_id=run_id, agent_id=agent, action=PICK, path=row, why=why, model=model)
        )
        session.commit()


def _record(agents: list[str], line: str, model: str = "") -> dict:
    """A verdict that does not count: its constant line."""
    return {"who": agents, "first": None, "line": line, "model": model}


def _counted(agents: list[str], reading: Judged, model: str) -> dict:
    """The reading as a verdict: counted where one candidate scores highest; else not counted,
    with why (`LEVEL`)."""
    top = max(reading.scores.values())
    first = [who for who, score in reading.scores.items() if score == top]
    if len(first) != 1:
        return _record(agents, NOT_COUNTED.format(why=LEVEL), model)
    return {
        "who": agents,
        "first": first[0],
        "line": "",
        "scores": [reading.scores],
        "why": reading.why.get(first[0], ""),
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


def _files(runner: "AgentRunner", run_id: str, agent: str) -> tuple[list, str]:
    """A candidate's changed files as the Judge is shown them (`_shown`; KOLONİ's read caps:
    `_changes_of`) since its seed, and the digest of their bytes (`_digest`) - taken first, so a
    change made while they are read shows as one at the pick (`fresh`). Blocking: in a thread."""
    copy, seeded = runner._copies.get(agent), runner._seeded.get(agent)
    if copy is None or seeded is None:
        return [], ""
    digest = _digest(runner, agent)
    changes = runner._changes_of(run_id, agent, copy, seeded[0], copy.moved_since(seeded[0]))
    return [(one.path, _shown(one)) for one in changes], digest


def remember(runner: "AgentRunner", run_id: str, state: dict, here: list[str]) -> None:
    """An Evolve step's base (`changes_of`): its lead's worktree as its candidates were seeded,
    kept at each pick of a round with no work kept yet - the first, or one after Ask for
    changes."""
    if not recipe_run.goes_round(state) or state.get("kept_best", {}).get(state["at"]):
        return
    # (Its lead works in the project - no worktree seeded them, `_lead_in_project`: the step's start
    # is a candidate's own copy as it was made, of the project then. Never an empty seed: every file
    # would read as new since the step began, an old test changed later as the candidates' own.)
    seed = next((held[1] or held[0] for one in here if (held := runner._seeded.get(one))), None)
    bases = runner.__dict__.setdefault("_evolve_base", {}).setdefault(run_id, {})
    if not seed:  # (none known now: no stale one stands for it)
        bases.pop(base_key(state), None)
    elif (bases.get(base_key(state)) or {}).get("seed") is not seed:
        bases[base_key(state)] = {"seed": seed, "texts": _texts(runner, run_id, seed, here[0])}


def base_key(state: dict) -> tuple:
    """Whose base it is: the part, and the row - by the first agent it opened (two teams of one
    turn may run a part of the same id)."""
    return state["at"], next(iter(state.get("agents") or ()), None)


def _texts(runner: "AgentRunner", run_id: str, seed: dict, agent: str) -> dict[str, bytes]:
    """What the files of `agent`'s lead's worktree that a step before changed held at `seed` -
    neither the worktree (the work kept changes them) nor the project (`Copy.started_from`) holds
    that later, and `_changes_of` takes them as a file's text then. By digest, never a secret's.
    shortcut: read on the event loop at the card: `MOST_TEXTS` files tried at most (each of
    `TEXT_READ` at most), whatever each gives; past them a file's text then is not known -
    read them in a thread if many are met."""
    from app.agent.candidates_mixin import TEXT_READ  # (it imports this module)

    recipe = runner._copies.get(runner._lead_copy_of(agent, run_id))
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
    """What `CandidatesMixin._evidence` reads of a candidate: its change
    since its seed (`seeded`, `moved`), the changed files its project's measure command names, and
    - in an Evolve round after work was kept - its change since the step's start (`remember`),
    the start its test files are old against (`candidates._test_changed`). None for that: one
    round, the first, the step started again (Ask for changes) or its start not known (a restart
    lets it go; a row from before it): every test file there at the round's start is old. And what
    the conftest.py files over its changed test files ask for (`_asked`). Blocking: in a thread."""
    changes = runner._changes_of(child.run_id, child.agent_id, copy, seeded, moved)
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
    since = runner._changes_of(
        child.run_id, child.agent_id, copy, seed, copy.moved_since(seed), base["texts"]
    )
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


def base_of(state: dict, agent: str) -> dict:
    """`agent`'s score row as its measure left it; {}: none."""
    return state.get("scores", {}).get(agent) or {}


async def _verdict(runner: "AgentRunner", ctx: "Ctx", shown: list[tuple[str, str]]) -> dict:
    """The Judge asked once of the candidates `shown` (each one's agent and KOLONİ's line of its
    evidence, its flags in it), as a verdict to keep."""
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
        # (KOLONİ's record of what each ran - read here: the last one's `_did` is set after this -
        # its zeros said where its opener's line says them: `handoff.counted_on` its model; its
        # context gone - the turn over - none is said.)
        records = {
            agent: ledger.did_parts(session, agent, _seen(runner, agent)) for agent in agents
        }
        guidance = judge.instructions
        window = runner._catalogued_window(session, asking, asking.model_name)
    model = f"{asking.provider} · {asking.model_name}"
    read = {agent: await asyncio.to_thread(_files, runner, ctx.run_id, agent) for agent in agents}
    each = [
        candidates_judge.Shown(agent, read[agent][0], (*_items(line), *_ran_items(records[agent])))
        for agent, line in shown
    ]
    text, letters, seen = candidates_judge.briefed(
        request,
        each,
        guidance=guidance,
        seed=secrets.randbelow(2**31),
        chars=candidates_judge.fitted(len(each), window),
        task=not typed,
    )
    answer, failed = await runner._judge_once(ctx, asking, mode, text)
    got = candidates_judge.read(answer, letters) if answer is not None else None
    if got is None:
        return _record(agents, NOT_COUNTED.format(why=failed or UNREAD), model)
    return _counted(agents, got, model) | {
        "seen": {agent: digest for agent, (_files, digest) in read.items()},
        "partial": sorted(seen.partial),
        "noted": seen.noted,
    }


def _items(line: str) -> tuple[str, ...]:
    """KOLONİ's evidence line of a candidate as items - its flags among them."""
    return tuple(line.split("; ")) if line else ()


# KOLONİ's record of a candidate as the Judge is shown it: its last test run first - past
# `MOST_EVIDENCE` items the last are counted, not shown, and the test is what matters most.
RECORD_ORDER = ("test", "ran", "wrote", "read", "web")


def _seen(runner: "AgentRunner", agent: str) -> bool:
    """Whether a candidate's work is on record whole, as its opener's line takes it
    (`spawn_mixin`'s `ledger.did`): `handoff.counted_on` its model; False where its context is
    gone."""
    ctx = runner._ctxs.get(agent)
    return ctx is not None and handoff.counted_on(ctx.model)


def _ran_items(parts: dict[str, str]) -> tuple[str, ...]:
    """`ledger.did_parts` of a candidate as evidence items, in `RECORD_ORDER`; the first said as
    KOLONİ's record. A pass is said without its word to the opener (`did_grades.AGAIN`)."""
    items = [parts[key].removesuffix(AGAIN) for key in RECORD_ORDER if key in parts]
    return (f"{RECORD} {items[0]}", *items[1:]) if items else ()


async def now(runner: "AgentRunner", ctx: "Ctx", child: "Ctx") -> None:
    """The Judge asked for the pick `card` left due (`_judge_due`), its verdict kept on the row
    for the round - on every way out: a failure is "not counted", never asked again. One at a time
    a row's round; a verdict found once its turn came is not asked again. By the turn and the
    step's candidates (`due_key`): two rows of a turn may wait on it at once."""
    held = runner._candidates_round(child)
    found = due_key(child.run_id, held[0]) if held else ()
    due = runner.__dict__.get("_judge_due", {}).pop(found, None)
    if due is None:
        return
    key, shown = due
    agents = [agent for agent, _line in shown]
    locks = runner.__dict__.setdefault("_judge_locks", {})
    try:
        async with locks.setdefault(found, asyncio.Lock()):
            held = runner._candidates_round(child)
            if held is None or held[1] != key or kept(held[0], agents) is not None:
                return
            try:
                verdict = await _verdict(runner, ctx, shown)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("run %s: the Judge was not asked", child.run_id, exc_info=True)
                verdict = _record(agents, NOT_COUNTED.format(why=FAILED))
            runner._keep_round(child, "judged", key, verdict)
    finally:  # (a Stop while it is asked too)
        with contextlib.suppress(KeyError):
            del locks[found]
