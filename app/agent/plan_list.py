"""The Orchestrator's list of steps (update_plan), as KOLONİ keeps and shows it: a call's own steps
read (`shown_steps`), set beside the list as it stood (`brought_up`), and told again to an answer
that goes on with it (`told`). What the model says of its steps is its word: nothing here holds an
agent to an order.

Plain functions: they read and write no record."""

from app.judge import masking
from app.llm.model_native import PLAN_STATUSES, PLAN_STEPS, PLAN_WORDS

LEFT_OUT = "left_out"
OVER = ("completed", LEFT_OUT)  # nothing more is done in such a step
# What update_plan's result says besides, where the approved plan's steps were not kept as they are.
NO_WHY = " Left out with no reason given: {ids}. Send why, or their status if they are still to do."
AS_THEY_WERE = (
    " Your list has no ids, so these steps of the approved plan stand as they were: {ids}. Send "
    "each step with its id."
)
WORDS_KEPT = (
    " Approved steps keep their words: {ids}. Work the plan does not have is a step with a new id."
)


def number(said: object) -> int | None:
    """A step's number as a model may write it (3, "3"); None for anything else."""
    if isinstance(said, str) and said.strip().isdecimal() and len(said.strip()) < 4:
        said = int(said)
    return said if type(said) is int and 0 < said < 1000 else None


def _words(said: object) -> str:
    """A model's words on one line, masked, what nobody sees taken out, cut."""
    return masking.masked(said)[:PLAN_WORDS] if isinstance(said, str) else ""


def _rows(said: object) -> list[dict]:
    # shortcut: a list's first 30 (`PLAN_STEPS`): with that many approved and more added, those past
    # them read as dropped; raise it if such a plan is seen.
    return [one for one in said[:PLAN_STEPS] if isinstance(one, dict)] if type(said) is list else []


def shown_steps(said: object) -> list[dict]:
    """The steps of a call as they are shown and kept: `step` and `status`, and `id`, `after`, `who`
    and `why` only where they were written."""
    steps = []
    for one in _rows(said):
        status, after = one.get("status"), one.get("after")
        step: dict = {
            "step": _words(str(one.get("step") or "")),
            "status": status if status in (*PLAN_STATUSES, LEFT_OUT) else "pending",
        }
        if own := number(one.get("id")):
            step["id"] = own
        if isinstance(after, list):
            step["after"] = [at for each in after if (at := number(each))]
        step |= {key: words for key in ("who", "why") if (words := _words(one.get(key)))}
        steps.append(step)
    return steps


def shown_points(said: object) -> list[dict]:
    """The points of `done_when` as they are kept: met only with what showed it."""
    points = []
    for one in _rows(said):
        if point := _words(one.get("point")):
            shown_by = _words(one.get("shown_by"))
            met = one.get("met") is True and bool(shown_by)
            points.append({"point": point, "met": met, "shown_by": shown_by})
    return points


def _same(words: str) -> str:
    return " ".join(words.casefold().split()).rstrip(".")


def _numbered(steps: list[dict], was: dict[int, dict]) -> dict[int, dict]:
    """The steps by their numbers, in their order: the one given (the first to give it), else that
    of the step with the same words before, else the next."""
    ids = [one.get("id") for one in steps]
    ids = [own if own not in ids[:at] else None for at, own in enumerate(ids)]
    known = {_same(one["step"]): own for own, one in was.items()}
    for at, one in enumerate(steps):
        if ids[at] is None and (own := known.get(_same(one["step"]))) and own not in ids:
            ids[at] = own
    last = max([0, *was, *(own for own in ids if own)])
    found = {}
    for own, one in zip(ids, steps, strict=True):
        last += own is None
        found[own or last] = one
    return found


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


def brought_up(
    given: list[dict], before: list[dict], approved: dict[int, str]
) -> tuple[list[dict], str]:
    """The request's list as a call leaves it, and what its result says besides. `before`: the list
    as it stood; `approved`: the words of the approved plan's steps, by number ({}: no such plan).

    A list nobody numbered stays as it was sent. In a numbered one a step keeps its number, and what
    a call leaves unsaid of it (`after`, `who`; `why` while its status is the same) stands. A step
    of an approved plan is never lost: it keeps its words, and one the call dropped is left out -
    done, it stays done; where the call gave no ids at all, it stands as it was, as nobody can tell
    which are dropped. One the plan did not have is `added`."""
    if not approved and not any("id" in one or "after" in one for one in (*given, *before)):
        return given, ""
    was = {one["id"]: one for one in before if "id" in one}
    unsaid = not any("id" in one for one in given)
    steps, reworded = [], []
    for own, one in _numbered(given, was).items():
        old = was.get(own, {})
        stands = ("after", "who", "why") if old.get("status") == one["status"] else ("after", "who")
        words = approved.get(own) or one["step"] or old.get("step", "")
        if own in approved and one["step"] and _same(one["step"]) != _same(words):
            reworded.append(own)
        steps.append(
            {key: old[key] for key in stands if key in old}
            | one
            | {"id": own, "step": words}
            | ({"added": True} if approved and own not in approved else {})
        )
    dropped = []
    for own in sorted(approved.keys() - {one["id"] for one in steps}):
        one = was[own]
        if one["status"] not in OVER:
            dropped.append(own)
            if not unsaid:
                one = {key: said for key, said in one.items() if key != "why"}
                one["status"] = LEFT_OUT
        at = next((n for n, each in enumerate(steps, 1) if each["id"] == own - 1), 0)
        steps.insert(at, one)
    _ordered(steps)
    told = AS_THEY_WERE.format(ids=_listed(dropped)) if dropped and unsaid else ""
    if unexplained := [
        one["id"]
        for one in steps
        if one["status"] == LEFT_OUT
        and "why" not in one
        and was.get(one["id"], {}).get("status") != LEFT_OUT
    ]:
        told += NO_WHY.format(ids=_listed(unexplained))
    return steps, told + (WORDS_KEPT.format(ids=_listed(reworded)) if reworded else "")


def _listed(ids: list[int]) -> str:
    return ", ".join(map(str, ids))


def told(steps: list[dict], points: list[dict]) -> str:
    """A list as an answer that goes on with it reads it, all that was said of its steps in it."""
    lines = []
    for one in steps:
        said = [one["status"]]
        if one.get("after"):
            said.append(f"after {_listed(one['after'])}")
        said += [f"{key}: {one[key]}" for key in ("who", "why") if key in one]
        head = f"{one['id']}." if "id" in one else "-"
        lines.append(f"{head} {one['step']} ({'; '.join(said)})")
    if points:
        lines.append("Done when (done_when):")
    for one in points:
        met = f"met, shown by: {one['shown_by']}" if one["met"] else "not met yet"
        lines.append(f"- {one['point']} ({met})")
    return "\n".join(lines)
