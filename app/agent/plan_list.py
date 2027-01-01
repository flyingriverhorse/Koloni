"""The Orchestrator's list of steps (update_plan), as KOLONİ keeps and shows it: a call's own steps
read (`shown_steps`), set beside the list as it stood (`brought_up`), and told again to an answer
that goes on with it (`told`). What the model says of its steps is its word: nothing here holds an
agent to an order.

Plain functions: they read and write no record."""

from collections.abc import Iterable
from itertools import pairwise

from app.judge import masking
from app.llm.model_native import PLAN_STATUSES, PLAN_STEPS, PLAN_WORDS
from app.teams.roles import ORCHESTRATOR

LEFT_OUT = "left_out"
OVER = ("completed", LEFT_OUT)  # nothing more is done in such a step
# What update_plan's result says besides, where the approved plan's steps were not kept as they are.
NO_WHY = " Left out with no reason given: {ids}. Send why, or their status if they are still to do."
NOT_SENT = (
    " Your list misses these steps of the approved plan, which stand as they were: {ids}. Send "
    "each with its status: left_out, with why, only where it is not needed any more."
)
# A list refused (`nobodys`): said beside a list that was taken, haiku read past it twice.
NO_IDS = (
    "Not shown: your steps have no ids, so nobody can tell which steps of the approved plan they "
    "are. The list as it stands:\n{steps}\nSend it again, each step with its id from this list; "
    "work the plan does not have is a step with a new id."
)
WORDS_KEPT = (
    " Approved steps keep their words: {ids}. Work the plan does not have is a step with a new id."
)
TAKEN_BACK = " Back from inProgress to pending: {ids}; one that is done is sent as completed."
NUMBERS = " Numbers of this list: {ids}."
LET_GO = (
    " The old list is gone, so these agents at work are of no step now: {names}; message_agent "
    "with `step` ties one to a step again."
)
NOT_FIT = f" At most {PLAN_STEPS} steps fit. Not shown: the last ones{{which}}."
NOT_MET = " Not ticked, as nothing was said that shows it (shown_by): {points}."
READ_MOST = 100  # steps of a call read at all
POINTS = 10  # of `done_when`, most


# Told to the opener of an agent it gave a step.
ON_STEP = "It is on step {id} of your list: “{words}”."


def number(said: object) -> int | None:
    """A step's number as a model may write it (3, "3"); None for anything else."""
    if isinstance(said, str) and said.strip().isdecimal() and len(said.strip()) < 4:
        said = int(said)
    return said if type(said) is int and 0 < said < 1000 else None


def is_for(step: dict, role: str) -> bool:
    """Whether a step's `who` is this role: "a Security reviewer", "Coder"."""
    return _same(step.get("who", "")).removeprefix("a ").removeprefix("the ") == _same(role)


def _words(said: object) -> str:
    """A model's words on one line, masked, what nobody sees taken out, cut."""
    return masking.masked(said)[:PLAN_WORDS] if isinstance(said, str) else ""


def shown_steps(said: object) -> list[dict]:
    """The steps of a call as they are shown and kept: `step` and `status`, and `id`, `after`, `who`
    and `why` only where they were written."""
    steps = []
    for one in said[:READ_MOST] if isinstance(said, list) else ():
        if isinstance(one, str):
            one = {"step": one}
        if not isinstance(one, dict):
            continue
        status, after = one.get("status"), one.get("after")
        step: dict = {
            # (haiku writes the words under another name at times)
            "step": _words(str(one.get("step") or one.get("title") or one.get("text") or "")),
            "status": status if status in (*PLAN_STATUSES, LEFT_OUT) else "pending",
        }
        if own := number(one.get("id")):
            step["id"] = own
        if isinstance(after, list):
            step["after"] = [at for each in after if (at := number(each))]
        step |= {key: words for key in ("who", "why") if (words := _words(one.get(key)))}
        steps.append(step)
    return steps


def shown_points(said: object) -> tuple[list[dict], str]:
    """`done_when` of a call as it is shown and kept - `point`, `met`, and `shown_by` where it was
    said -, and what the call's result says of it: a point nothing shows is not met."""
    points, bare = [], []
    for one in said[:POINTS] if isinstance(said, list) else ():
        if not isinstance(one, dict) or not (point := _words(one.get("point")).strip()):
            continue
        met, shown = one.get("met") is True, _words(one.get("shown_by")).strip()
        if met and not shown:
            bare.append(f"“{point}”")
        points.append(
            {"point": point, "met": met and bool(shown)} | ({"shown_by": shown} if shown else {})
        )
    return points, NOT_MET.format(points=", ".join(bare)) if bare else ""


def _same(words: str) -> str:
    return " ".join(words.casefold().split()).rstrip(".")


def _known(steps: list[dict], was: dict[int, dict]) -> list[int | None]:
    """Of each step the number of the known one with its words: of several the one of its number,
    else the first left. None: no such one."""
    ids: list[int | None] = [None] * len(steps)
    for by_number in (True, False):
        for at, one in enumerate(steps):
            if ids[at] is None and one["step"]:
                ids[at] = next(
                    (
                        own
                        for own, old in was.items()
                        if own not in ids
                        and _same(old["step"]) == _same(one["step"])
                        and (not by_number or own == one.get("id"))
                    ),
                    None,
                )
    return ids


def _in_place(steps: list[dict], was: dict[int, dict], ids: list[int | None]) -> None:
    """Gives the steps no words tell (None in `ids`) the numbers of the old ones that stood there:
    where as many of them stand between two known steps, or an end of the list, as did before. A
    step that was over is not begun again so: that is other work."""
    order = [*was]
    known = [(at, order.index(own)) for at, own in enumerate(ids) if own]
    for (start, first), (end, last) in pairwise([(-1, -1), *known, (len(ids), len(order))]):
        old = [own for own in order[first + 1 : last] if own not in ids]
        if len(old) != end - start - 1 or not all(one["step"] for one in steps[start + 1 : end]):
            continue
        for at, own in enumerate(old, start + 1):
            if was[own]["status"] not in OVER or was[own]["status"] == steps[at]["status"]:
                ids[at] = own


def _numbered(
    steps: list[dict],
    was: dict[int, dict],
    closed: Iterable[int | None] = (),
    by_place: bool = False,
) -> dict[int, dict]:
    """The steps by their numbers, in their order. One with a known step's words is that step,
    whatever number it was sent under (models number a list anew): of several with the same words
    the one of its number, else the first left. Another keeps the number it gave, where that is
    free, else takes the next - as other work does under the number of a done step (`closed`), which
    has its agent and its result. `by_place`: what its words do not tell, its place may
    (`_in_place`; haiku sends no ids, and words a step anew as it goes). Its `after` says the
    numbers of this call, and goes with them: in a call with no numbers at all, the places of its
    steps."""
    ids = _known(steps, was)
    if by_place:
        _in_place(steps, was, ids)
    for at, one in enumerate(steps):
        other = one.get("id") in closed and one["step"] and one["status"] != "completed"
        if ids[at] is None and one.get("id") not in ids and not other:
            ids[at] = one.get("id")
    last = max([0, *was, *(own for own in ids if own)])
    found, now, bare = {}, {}, not any("id" in one for one in steps)
    for place, (own, one) in enumerate(zip(ids, steps, strict=True), 1):
        last += own is None
        found[own or last] = one
        if "id" in one or bare:
            now.setdefault(one.get("id", place), own or last)
    return {
        own: one | ({"after": [now.get(on, on) for on in one["after"]]} if "after" in one else {})
        for own, one in found.items()
    }


def _waits(own: int, on: int, after: dict[int, list[int]]) -> bool:
    """Whether step `own` waits for step `on`, itself or through others."""
    seen, left = {own}, [own]
    while left:
        for one in after.get(left.pop(), ()):
            if one not in seen:
                seen.add(one)
                left.append(one)
    return on in seen


def _ordered(steps: list[dict]) -> None:
    """Each step's `after` with the steps the list has, once each, and none that would close a
    circle."""
    known, after = {one["id"] for one in steps}, {}
    for one in steps:
        if "after" in one:
            kept = after[one["id"]] = []
            for on in one["after"]:
                if on in known and on not in kept and not _waits(on, one["id"], after):
                    kept.append(on)
            one["after"] = kept


def begun(steps: Iterable[dict]) -> bool:
    """Whether any of these is more than meant."""
    return any(one["status"] != "pending" for one in steps)


def begun_anew(steps: list[dict], before: list[dict]) -> bool:
    """Whether these steps are a new list: there was one, and none of them has the words of one of
    its steps, or none at all. One with nothing left to do is no new list: work does not begin done
    (seen live: haiku's last call had the same steps in other words)."""
    old = {_same(one["step"]) for one in before} | {""}
    return (
        bool(before)
        and any(one["status"] not in OVER for one in steps)
        and not any(_same(one["step"]) in old for one in steps)
    )


def nobodys(given: list[dict], before: list[dict], approved: dict[int, str]) -> bool:
    """Whether nobody can tell which steps these are: none has an id, one has words the list does
    not have, and a step of the approved plan that is still to do is not among them. (Seen live:
    haiku sent the six in its own words: the map showed twelve, the approved ones never done.)"""
    known = {_same(one["step"]) for one in before}
    sent = {_same(one["step"]) for one in given}
    return (
        not any("id" in one for one in given)
        and not sent <= known
        and any(
            one["status"] not in OVER and _same(one["step"]) not in sent
            for one in before
            if one.get("id") in approved
        )
    )


def taken_back(steps: list[dict], before: list[dict]) -> str:
    """What a call's result says of the steps that were inProgress and are pending again (haiku did
    four and sent each so, and the finished work stood with none ticked). It changes none."""
    begun = [(one.get("id"), _same(one["step"])) for one in before if one["status"] == "inProgress"]
    back = [
        str(one["id"]) if "id" in one else f"“{one['step']}”"
        for one in steps
        if one["status"] == "pending" and (one.get("id"), _same(one["step"])) in begun
    ]
    return TAKEN_BACK.format(ids=", ".join(back)) if back else ""


def brought_up(
    given: list[dict], before: list[dict], approved: dict[int, str]
) -> tuple[list[dict], str]:
    """The request's list as a call leaves it, and what its result says besides. `before`: the list
    as it stood; `approved`: the words of the approved plan's steps, by number ({}: no such plan).

    A list nobody numbered stays as it was sent. In a numbered one a step keeps its number
    (`_numbered`; in a call with no ids also by its place), and what a call leaves unsaid of it
    (`after`, `who`; `why` while its status is the same) stands; where its words are others now,
    only what it waits for. A step of an approved
    plan is never lost: it keeps its words, and one the call dropped stands as it was - only the
    model says that one is left out (seen live: haiku forgot two of seven and did them, and they
    read "Left out"). One the plan did not have is `added`; with no such plan, one that came after
    work on the list had begun, where every other stands in its own words - else it may be an old
    one (seen live: haiku put the new one in as 4, and the old 4 under it as 5, in other words).
    Any step that was done stays, done, where a call with ids drops it (models send what is left) -
    but where none of the call's steps has the words of one from before: that is a new list."""
    if not approved and not any("id" in one or "after" in one for one in (*given, *before)):
        return _fitted(given, approved)
    was = {one["id"]: one for one in before if "id" in one}
    unsaid = not any("id" in one for one in given)
    anew = begun_anew(given, [*was.values()])
    done = {own for own, one in was.items() if one["status"] == "completed" and not anew}
    numbered = _numbered(given, was, done - approved.keys(), by_place=unsaid and not anew)
    kept = set() if unsaid else done
    goes_on = len(was) == len(before) and begun(before) and not anew
    goes_on = goes_on and was.keys() - numbered.keys() <= kept
    goes_on = goes_on and all(
        _same(one["step"]) in ("", _same(was[own]["step"]))
        for own, one in numbered.items()
        if own in was
    )
    steps, reworded = [], []
    for own, one in numbered.items():
        if one["status"] == LEFT_OUT and own not in {**was, **approved}:
            continue  # (never on the list: a step the user struck from the plan, as models tell it)
        old = was.get(own, {})
        stands = ("after", "who", "why") if old.get("status") == one["status"] else ("after", "who")
        if own not in approved and one["step"] and _same(one["step"]) != _same(old.get("step", "")):
            stands = ("after",) if not anew else ()
        words = approved.get(own) or one["step"] or old.get("step", "")
        if own in approved and one["step"] and _same(one["step"]) != _same(words):
            reworded.append(own)
        came = goes_on if own not in was else "added" in old and not anew
        if approved:
            came = own not in approved
        steps.append(
            {key: old[key] for key in stands if key in old}
            | one
            | {"id": own, "step": words}
            | ({"added": True} if came else {})
        )
    dropped = []
    for own in sorted((approved.keys() | kept) - {one["id"] for one in steps}):
        one = was[own]
        if one["status"] not in OVER:
            dropped.append(own)
        last = max((each["id"] for each in steps if each["id"] < own), default=0)
        at = next((n for n, each in enumerate(steps, 1) if each["id"] == last), 0)
        steps.insert(at, one)
    steps, not_fit = _fitted(steps, approved)
    _ordered(steps)
    told = NOT_SENT.format(ids=_listed(dropped)) if dropped else ""
    # (One with no id is taken for the number of its place: haiku opens agents by that. One known
    # by its place alone is said too: the model can tell whether it is that step.)
    placed = {
        own
        for own, one in numbered.items()
        if unsaid and own in was and _same(one["step"]) != _same(was[own]["step"])
    }
    if moved := [
        f"“{one['step']}” is {own}"
        for place, (own, one) in enumerate(numbered.items(), 1)
        if one.get("id", place) != own or own in placed
    ]:
        told += NUMBERS.format(ids=", ".join(moved))
    if unexplained := [
        one["id"]
        for one in steps
        if one["status"] == LEFT_OUT
        and "why" not in one
        and was.get(one["id"], {}).get("status") != LEFT_OUT
    ]:
        told += NO_WHY.format(ids=_listed(unexplained))
    told += WORDS_KEPT.format(ids=_listed(reworded)) if reworded else ""
    return steps, told + not_fit


def _by_place(card: list[dict], sent: list[dict]) -> dict[int, dict]:
    """The steps sent beside a plan by their places on its card, `after` too: a step put between
    others has the next number, and the others keep theirs (seen live: 1, 2, 5, 3, 4). {} where
    they are not as many, a number is missing, there twice or waited for and none of theirs, or one
    has the words of another place: nothing is guessed. The page draws by the same (`byPlace`,
    frontend/src/canvas/planMap.ts)."""
    now = {one.get("id"): at["id"] for one, at in zip(sent, card, strict=False)}
    words = [_same(one["step"]) for one in card]
    said = [_same(one["step"]) for one in sent]
    if (
        not len(now) == len(sent) == len(card)
        or None in now
        or any(on not in now for one in sent for on in one.get("after", ()))
        or any(one != at and one in words for one, at in zip(said, words, strict=True))
    ):
        return {}
    return {
        now[one["id"]]: one
        | ({"after": [now[on] for on in one["after"]]} if "after" in one else {})
        for one in sent
    }


def _card_in(text: list[dict], card: list[dict]) -> dict[int, int]:
    """The number each step of the card has in the approved text (`as_proposed`)."""
    was = {one["id"]: one for one in card}
    ids = _known(text, was)
    if not any(ids):
        return {}
    _in_place(text, was, ids)
    return {old: one["id"] for old, one in zip(ids, text, strict=True) if old}


def as_sent(text: list[dict], card: list[dict], sent: list[dict]) -> dict[int, dict]:
    """The steps as the model itself sent them beside the plan, by their numbers in the approved
    one: it may go on with its own numbers and words. {} where `as_proposed` says nothing either."""
    now = _card_in(text, card) if _by_place(card, sent) else {}
    return {now[at["id"]]: one for at, one in zip(card, sent, strict=False) if at["id"] in now}


def meant(steps: list[dict], sent: dict[int, dict], said: int | None, role: str) -> int | None:
    """The step an agent of `role` is given with the number `said`: the one numbered so, or the one
    that had this number before the approval (`sent`: `as_sent`). That one where none is numbered so
    now; where it is meant for the role and the other, not in progress, is not; and where it is in
    progress and the other, the Orchestrator's own, cannot have begun. (Seen live: luna.)"""
    was = next((own for own, one in sent.items() if one["id"] == said), said)
    by = {one.get("id"): one for one in steps}
    now, old = by.get(said), by.get(was)
    if old is None or was == said:
        return said
    if now is None:
        return was
    if is_for(old, role) and not is_for(now, role):
        return said if now["status"] == "inProgress" else was
    waits = any(by[on]["status"] not in OVER for on in now.get("after", ()) if on in by)
    early = waits and now["status"] == "pending" and is_for(now, ORCHESTRATOR)
    return was if early and old["status"] == "inProgress" else said


def in_plans_words(
    given: list[dict], sent: dict[int, dict], approved: dict[int, str]
) -> list[dict]:
    """A call's steps, those in the words sent beside the plan (`as_sent`) in the approved ones: so
    each is that step, whatever number it has. In words neither has, by its number where the call
    has those sent before in their order, and that is no counting up (1, 2, 5, 3, 4): so nobody
    writes the numbers of the approved plan. (Words sent for two steps tell neither.)"""
    words = [_same(one["step"]) for one in sent.values()]
    sent = {n: one for n, one in sent.items() if n in approved}
    own = {_same(one["step"]): approved[n] for n, one in sent.items()}
    own = {one: at for one, at in own.items() if words.count(one) == 1}
    own |= {_same(one): one for one in approved.values()}
    ids = [one["id"] for one in sent.values()]
    old = ids != sorted(ids) and ids == [one.get("id") for one in given]
    places = [approved[n] for n in sent] if old else [one["step"] for one in given]
    return [
        one | {"step": own.get(_same(one["step"]), at)}
        for one, at in zip(given, places, strict=True)
    ]


def as_proposed(
    steps: list[dict], text: list[dict], card: list[dict], sent: list[dict]
) -> list[dict]:
    """An approved plan's steps, each with the `after` and `who` of the step it was on the card
    (`card`: as proposed) - by that one's number in `sent`, the steps sent beside the plan, whose
    words are often others (seen of haiku and luna). `text`: the steps as the approved text numbers
    them, those left out too. Which of the card's one is, its words tell, else its place
    (`_in_place`) - but with none in the card's words it is another plan. One that is none of the
    card's gets no order: the Orchestrator says it. What waited for one that is gone waits for what
    that did.
    Only where `sent` are the card's (`_by_place`)."""
    numbered, at = _by_place(card, sent), _card_in(text, card)
    if not numbered or not at:
        return steps
    # (One nobody said it of comes after those before it, where it is said of an earlier one: so
    # it was drawn, `inOrder` there.)
    first = next((n for n, one in numbered.items() if "after" in one), None)
    said = {
        n: one if first is None else {"after": [*range(1, n)] if n > first else []} | one
        for n, one in numbered.items()
    }
    kept = {one["id"] for one in steps}
    # The number each step of the card has in the approved plan.
    now = {old: own for old, own in at.items() if own in kept}

    def waits(ids: list[int]) -> list[int]:
        found, left, seen = [], ids, set()
        while left:
            on, *left = left
            if on not in seen:
                seen.add(on)
                if on in now:
                    found.append(now[on])
                else:
                    left = [*said[on].get("after", ()), *left]
        return found

    more = {}
    for old, own in now.items():
        more[own] = {key: said[old][key] for key in ("after", "who") if key in said[old]}
        if "after" in more[own]:
            # (Not for one the user put after it.)
            later = {now[one] for one in now if one < old and now[one] > own}
            more[own]["after"] = [on for on in waits(more[own]["after"]) if on not in later]
    return [one | more.get(one["id"], {}) for one in steps]


def _fitted(steps: list[dict], approved: dict[int, str]) -> tuple[list[dict], str]:
    """A list with no more steps than fit, and what is said of the others: the last go, never one
    of the approved plan's."""
    if (over := len(steps) - PLAN_STEPS) <= 0:
        return steps, ""
    out = [at for at, one in enumerate(steps) if one.get("id") not in approved][-over:]
    which = " that are not of the approved plan" if approved else ""
    return [one for at, one in enumerate(steps) if at not in out], NOT_FIT.format(which=which)


def marked(own: list[dict], steps: list[dict]) -> list[dict]:
    """The list of an approved plan's steps with the statuses a CLI's own plan (`own`) gives those
    it has in their words; nothing else of that plan. One done or left out stays so while it is
    only pending there."""
    said = _numbered(own, {one["id"]: one for one in steps})
    found = []
    for one in steps:
        status = said.get(one["id"], one)["status"]
        if status != one["status"] and not (one["status"] in OVER and status == "pending"):
            one = {key: kept for key, kept in one.items() if key != "why"} | {"status": status}
        found.append(one)
    return found


def _listed(ids: list[int]) -> str:
    return ", ".join(map(str, ids))


def told(steps: list[dict], points: Iterable[dict] = ()) -> str:
    """A list as an answer that goes on with it reads it, all that was said of its steps in it, and
    under it when the request is done (`shown_points`)."""
    lines = []
    for one in steps:
        said = [one["status"]]
        if one.get("after"):
            said.append(f"after {_listed(one['after'])}")
        said += [f"{key}: {one[key]}" for key in ("who", "why") if key in one]
        head = f"{one['id']}." if "id" in one else "-"
        lines.append(f"{head} {one['step']} ({'; '.join(said)})")
    lines += ["It is done when (done_when):"] if points else []
    for one in points:
        shown = f"; shown_by: {one['shown_by']}" if "shown_by" in one else ""
        lines.append(f"- {one['point']} ({'met' if one['met'] else 'not met'}{shown})")
    return "\n".join(lines)
