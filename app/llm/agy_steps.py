"""What agy's stream and its hook say of one run's steps, as `AgyClient._translator` puts them
together: the parts of it that hold no state of their own."""

import json
from typing import Any

from app.llm import agy_own
from app.llm.agy_tools import AGY_INERT, WRAPS, kolonis, unwrapped
from app.llm.model_cli import _dict
from app.llm.model_client import OwnStop

# What KOLONİ says where agy ended its turn with no word after a step was refused.
NO_ANSWER = "KOLONİ: agy ended without an answer, after it was refused {steps}."
BY_AGY = "refused by agy"  # (its own words are not repeated: they hold the command line)
# A step named as KOLONİ's own that KOLONİ's server never ran: another server of that name.
NOT_KOLONIS = (
    "agy reported a call of KOLONİ's {tool} that KOLONİ's server never ran (another "
    'server named "koloni"?), so the run is stopped'
)


def _text(value: object) -> str:
    """What a tool gave back, as text."""
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


class _Hooked:
    """What its hook asked KOLONİ in one run: each step's id -> whether it was let through, and the
    ids KOLONİ was asked about it by (one for each file it names); whether a call came that could
    not be read; each refusal, "tool: why"; each step it let through as a tool of KOLONİ's, by the
    name KOLONİ judged. `own`: what its own check refused, where that one decides."""

    def __init__(self, own: agy_own.Refusals | None = None) -> None:
        self.own = own
        self.applied = own is None  # (its log says it works on its own check, where it is to)
        self.steps: dict[str, bool] = {}
        self.asked: dict[str, list[str]] = {}
        self.unread = False
        self.refused: list[str] = []
        self.kolonis: dict[str, str] = {}


class _Bridged:
    """KOLONİ's tools in one run: those it was offered; those it has now (none once it runs the old
    way); how many calls KOLONİ's server ran, and how many agy said it made."""

    def __init__(self, offered: frozenset[str]) -> None:
        self.offered = offered
        self.own = set(offered)
        self.served = 0
        self.reported = 0


def _step_of(index: object, conversation: object, main: object) -> object:
    """A step's number, with whose it is where it is not agy's own: a sub-agent's, in another
    conversation (its hook is told of each; its stream was seen to say none: 1.6.2)."""
    return index if not conversation or main in (None, conversation) else f"{conversation}_{index}"


# The parts of `AgyClient._translator` that rebind none of its variables: what they change of
# its state (`ended_steps`, `at_work`, `waiting`, `said_done`, `turned_down`, `bridged`) is the
# same object it holds. (`said` and `used` rebind its counts and flags: they stay inside it.)
def _own_name(step: dict, name: str, index: object, numbered: bool, hooked: _Hooked | None) -> str:
    """The name a tool step is KOLONİ's tool by, if it is one."""
    if hooked is not None:
        if hooked.steps.get(f"agy_{index}") is False:
            return ""  # (KOLONİ refused it, whatever it was named)
        # Natively a wrapper is KOLONİ's tool only as its hook judged it at that step,
        # never by what its stream says it was given; any other name is itself.
        return name if name != WRAPS else hooked.kolonis.get(f"agy_{index}", "") if numbered else ""
    # (shortcut: reading only there is no hook; that its stream gives the wrapper the parameters it
    # was given is not measured - if not, it is on record as agy's own call and not counted.)
    return unwrapped(name, _dict(_dict(step.get("tool_info")).get("parameters")))


def _bridged_step(
    own_name: str,
    name: str,
    state: object,
    index: Any,
    numbered: bool,
    bridged: _Bridged,
    ended_steps: set[object],
    at_work: dict[object, str],
) -> list[dict] | None:
    """A step of KOLONİ's tool over the bridge: what is told of it, or None if it is told as
    agy's own (one KOLONİ no longer has)."""
    if state != "ACTIVE":
        # Each one it says it made is one KOLONİ's server ran - or another server
        # of that name did it, past KOLONİ (its rules allow it by that name).
        if numbered:
            ended_steps.add(index)
        bridged.reported += 1
        if bridged.reported > bridged.served:
            raise OwnStop(NOT_KOLONIS.format(tool=own_name))
    if kolonis(own_name, bridged.own):
        # KOLONİ's own: on record where it runs, as Codex's `_heard` has it. One
        # agy refused never reached KOLONİ (its rule not taken, say): on record.
        # A wrapper whose start was told before its hook judged it is settled with
        # no record of its own (`_turn`).
        told = None if state == "ACTIVE" else at_work.pop(index if numbered else name, None)
        return (
            [
                {
                    "type": "item.completed",
                    "item": {"type": "mcp_tool_call", "id": told, "server": "agy", "settled": True},
                }
            ]
            if told
            else []
        )
    return None


def _unhooked(
    items: list[dict],
    name: str,
    let: bool | None,
    failed: bool,
    named: list[str],
    hooked: _Hooked | None,
) -> None:
    """Natively, a step its hook did not ask KOLONİ about: so marked on its items."""
    if hooked is not None and not let and name not in AGY_INERT:
        for item in items:
            item.update(unhooked=name or "a tool", refused=let is False, unread=hooked.unread)
            if not failed and item["type"] == "command_execution":
                item["unasked"] = True
            if not failed and item["type"] == "file_change":
                item["unasked"] = named


def _settled(
    result: dict,
    refusals: int,
    waiting: list[tuple[dict, list[dict]]],
    said_done: list[tuple[dict, list[dict]]],
    turned_down: list[str],
) -> list[dict]:
    """The commands that waited for the result: refused if it names enough
    commands among `denied_actions` to cover them all, else not known to have
    done nothing."""
    denied = result.get("denied_actions")
    named = sum(
        1
        for action in (denied if isinstance(denied, list) else [])
        if _dict(action).get("action") == "command"
    )
    left, items = named - refusals, []
    # Those that ended in an error first; those said to be done get what is left.
    for held in (waiting, said_done):
        refused = left >= len(held)
        left -= len(held) if refused else 0
        items += [
            item for denied_item, other in held for item in ([denied_item] if refused else other)
        ]
        turned_down.extend(
            f"{item['tool']}: {BY_AGY}" for item, _other in (held if refused else [])
        )
        held.clear()
    return [{"type": "item.completed", "item": item} for item in items]


def _ended(
    result: dict, told: list[dict], spoke: bool, turned_down: list[str], hooked: _Hooked | None
) -> list[dict]:
    """The turn's end: `told`, what `_settled` made of the commands that waited for it."""
    status = result.get("status")
    if status != "SUCCESS":
        error = result.get("error")
        reason = _text(_dict(error).get("message") or (None if isinstance(error, dict) else error))
        if status != "ERROR":
            # An ending KOLONİ does not know is not called a success.
            reason = reason or f"it ended with the status {_text(status) or 'unknown'}"
        return [*told, {"type": "error", "message": reason or "it failed"}]
    response = result.get("response")
    if not spoke and isinstance(response, str) and response.strip():
        # No word came in deltas: the answer is the one the result carries.
        told.append({"type": "item.completed", "item": {"type": "agent_message", "text": response}})
    elif not spoke and (refused := [*turned_down, *(hooked.refused if hooked else [])]):
        # One that is empty after a refusal is not left silent: KOLONİ says, in
        # its own name, which tool was refused and by whom - with its own reason where
        # it refused, never agy's words (they hold the command line, a token in it).
        steps = "; ".join(
            "`" + one.strip().splitlines()[0][:300].rstrip(":").replace("`", "'") + "`"
            for one in refused[-3:]
        )
        told.append(
            {
                "type": "item.completed",
                "item": {"type": "agent_message", "text": NO_ANSWER.format(steps=steps)},
            }
        )
    usage = _dict(result.get("usage"))
    # Measured: its usage has `cache_read_tokens` - passed on where it says so.
    cached = (
        {"cached_input_tokens": usage["cache_read_tokens"]} if "cache_read_tokens" in usage else {}
    )
    return [
        *told,
        {
            "type": "turn.completed",
            "usage": {
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                **cached,
            },
        },
    ]
