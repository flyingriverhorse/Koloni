"""GitHub Copilot CLI run Native is checked by its own permission mode, never by KOLONİ's judge or a
card (0.2.1's `k-cli-mod-2`): `assisted`, its own model check of each step, at Full auto;
`allow-all`, no check and no sandbox, at Full access. KOLONİ's hook answers "ask" for each tool of
its own, so each step comes to KOLONİ with what that check said of it: KOLONİ's code limits first,
then its check's word, and both on record.

Measured on Copilot 1.0.129, protocol 4, Windows (22 Dec 2026): a new session is in `manual`;
`session.permissions.setMode` answers {success, mode}, in a running turn too (the next step comes in
the new mode); a resumed session keeps its mode; one `permission.requested` a step, which names the
mode it came in (`permissionMode`) and what the check said (`assistedApprovalAssessment`: completed,
approve or requireApproval, a rationale - `not-run`, "inactive" in any other mode); a step KOLONİ
rejects does not run, and Copilot is told why. A sub-agent's steps come in its session's mode, each
looked at. Its sandbox is kept by a resumed session too, and with `allowBypass: false` its shell has
no way out of it: no second request comes. With `true` a blocked command brings one (`shell`,
`requestSandboxBypass`), which its check does not judge ("excluded", "sandbox-bypass").
shortcut: the statuses `unavailable` and `failed` are its schema's, never seen; nothing here was
measured on Linux or macOS."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import NamedTuple

from app.judge.masking import masked
from app.levels import FULL_ACCESS, NOT_JUDGED
from app.llm import own_check
from app.llm.copilot_own_agents import APPROVE_ONCE, OnItem, OwnAgents
from app.llm.model_cli import _dict
from app.llm.model_client import OwnStop
from app.llm.model_session import CallTool

PROTOCOL = 4  # the one with hooks and permission modes
ASSISTED, ALLOW_ALL = "assisted", "allow-all"
CALLS = "session.permissions."
# What `getCapabilities` says a Copilot can do, by the mode that needs it.
NEEDS = {ASSISTED: "assistedApproval", ALLOW_ALL: "bypassPermissions"}
# How long its mode is waited for, in seconds: a step held meanwhile is no silence of its own.
MODE_SECONDS = 30.0
# Why its turn is stopped where it is not in the mode KOLONİ asked for.
NOT_IN_MODE = {
    ASSISTED: "Copilot's own check is not available here: run it as a session (KOLONİ's judge), or "
    "use Full access",
    ALLOW_ALL: "Copilot does not run at Full access here: run it as a session (KOLONİ's judge), or "
    "use Full auto",
}
TOO_OLD = (
    "This Copilot is too old to run Native: update it, or run it as a session (KOLONİ's judge) "
    "(it speaks protocol {protocol})"
)
# Who looked at a step of its, on the step's row: while it runs, and once it ended.
LEFT = "not judged by KOLONİ: left to Copilot's own check"
APPROVED = "not judged by KOLONİ: Copilot's own check approved it"
NOT_LOOKED = "not judged by KOLONİ: Copilot's own check did not look at it ({status})"
# What its check said no to: on its row (after "Not run: "), and as it is told.
REFUSED = "refused by Copilot's own check: {why}"
REFUSED_TOLD = (
    "not run: your own check refused this step ({why}). That is a decision, not an error: do not "
    "do it another way. Go on with the rest, and say in your answer what was not done"
)
# One that asks to leave its sandbox (its check judges none), and one asked again once refused.
BYPASS_TOLD = (
    "not run: this step asks to leave your sandbox, which your own check does not judge, and "
    "nobody is asked here. Do not do it another way: go on with the rest, and say in your answer "
    "what was not done"
)
BYPASS = "it asks to leave Copilot's sandbox, which Copilot's own check does not judge"
REFUSED_AGAIN = "not run: this step was refused already, and that stands. Go on with the rest"
# Its Full access over while it works: its sandbox cannot be put on in a session at work.
NO_SANDBOX = ". This session has no sandbox, and stays without one"
WHY_CHARS = 300  # (as `risk_judge.WHY_CHARS`)

# session.create's flat fields as protocol 4 groups them (Copilot 1.0.114's SDK, index.js); the
# rest (workingDirectory, model, enableConfigDiscovery) stay where they are.
GROUPED = {
    "requestPermission": ("permissions", "request"),
    "sandboxConfig": ("permissions", "sandbox"),
    "hooks": ("hooks", "hasHandlers"),
    "enableFileHooks": ("hooks", "enableRepositoryHooks"),
    "mcpServers": ("mcp", "servers"),
    "availableTools": ("tools", "availableTools"),
    "enableSkills": ("skills", "enabled"),
    "capi": ("github", "capi"),
    "enableHostGitOperations": ("git", "enableHostGitOperations"),
}

Ask = Callable[[str, dict], Awaitable[tuple[dict, str | None]]]


def grouped(flat: dict) -> dict:
    """session.create as protocol 4 takes it: its flat fields in their groups (GROUPED)."""
    grouped: dict = {}
    for name, value in flat.items():
        if name in GROUPED:
            group, field = GROUPED[name]
            grouped.setdefault(group, {})[field] = value
        else:
            grouped[name] = value
    return grouped


def mode_of(level: str | None) -> str:
    """The mode its session is put in at a permission level (the effective one)."""
    return ALLOW_ALL if level == FULL_ACCESS else ASSISTED


def _words(text: object) -> str:
    """A model's words for a row: secrets masked, cut, "" where it gave none."""
    return masked(" ".join(text.split()))[:WHY_CHARS] if isinstance(text, str) else ""


def _named(mode: object) -> str:
    """A mode's name as Copilot says it, for the words of a stop."""
    return _words(str(mode))[:40]


class No(NamedTuple):
    """Why a step does not run: as Copilot is told it, and on its row."""

    told: str
    row: str


class Running:
    """The mode a run of it works in (`CopilotNativeClient._converse`): what its session was started
    in, or KOLONİ put it in since; `looked`: who looked at each step let by, by its call."""

    def __init__(self, mode: str, ask: Ask) -> None:
        self.mode = self.started = mode
        self._ask, self._turning = ask, asyncio.Lock()
        self.session: str | None = None
        self.looked: dict[str, str] = {}

    def speaks(self, protocol: object) -> None:
        """Stop a run on a protocol with no hook and no permission mode: none of its steps would be
        seen before it runs."""
        if protocol != PROTOCOL:
            raise OwnStop(TOO_OLD.format(protocol=protocol))

    async def start(self, session: str | None) -> None:
        """Put its session, made or gone on in, in the mode of its level before it is sent a word;
        stopped where it is not in it."""
        self.session = session
        try:
            async with asyncio.timeout(MODE_SECONDS):
                able, no = await self._ask(CALLS + "getCapabilities", {"sessionId": session})
        except TimeoutError:
            able, no = {}, "no answer"
        # (One that does not say what it can do is held to what setMode answers alone.)
        if no is None and able.get(NEEDS[self.mode]) is not True:
            why: str | None = f"it says it has no {NEEDS[self.mode]}"
        else:
            why = await self._put(self.mode)
        if why:
            raise OwnStop(f"{NOT_IN_MODE[self.mode]} ({why})")

    async def _put(self, mode: str) -> str | None:
        """Put its session in `mode`; why it is not in it (None: it says it is)."""
        try:
            async with asyncio.timeout(MODE_SECONDS):
                said, no = await self._ask(
                    CALLS + "setMode", {"sessionId": self.session, "mode": mode}
                )
        except TimeoutError:
            return "it did not say its mode in time"
        if no is None and (said.get("success") is not True or said.get("mode") != mode):
            no = f'it is in the mode "{_named(said.get("mode"))}"'
        return no

    async def _over(self) -> bool:
        """Its Full access is over: its own check turned on for all that comes from here on, the
        answer held till it says so. Whether it is on; where not, the next step tries again."""
        async with self._turning:
            if self.mode == ALLOW_ALL and await self._put(ASSISTED) is None:
                self.mode = ASSISTED
        return self.mode == ASSISTED

    async def judged(self, call: str, data: dict, was: str, over: bool) -> No | None:
        """What stands of a step KOLONİ's limits let by: why it does not run, or None. `data`: its
        request; `was`: the mode its session was in as KOLONİ read that; `over`: its Full access is
        over. One started on its own check that comes in another mode stops the run."""
        if self.mode == ALLOW_ALL and over and not await self._over():
            return No(own_check.FULL_ACCESS_OVER + NO_SANDBOX, own_check.NOT_TURNED_ON)
        if self.mode == ALLOW_ALL:
            self.looked[call] = NOT_JUDGED
            return None
        came = data.get("permissionMode")
        came = was if came is None else came
        look = _dict(data.get("assistedApprovalAssessment"))
        status, said = look.get("status"), look.get("recommendation")
        # (its check said to be off: no step it could not look at, but one in another mode)
        off = (status, look.get("reason")) == ("not-run", "inactive")
        if came != ASSISTED or off:
            if self.started == ASSISTED:
                how = "with its check off" if came == ASSISTED else f'in the mode "{_named(came)}"'
                raise OwnStop(f"{NOT_IN_MODE[ASSISTED]} (a step came {how})")
            again = was == ALLOW_ALL  # (asked for as its check was turned on - or after it)
            told = own_check.ASK_AGAIN if again else own_check.STILL_UNCHECKED
            row = own_check.TURNED_ON if again else own_check.UNCHECKED
            return No(told + NO_SANDBOX, row)
        if _dict(data.get("permissionRequest")).get("requestSandboxBypass"):
            return No(BYPASS_TOLD, BYPASS)
        why = _words(look.get("rationale"))
        if said == "requireApproval" or status == "completed" and said != "approve":
            if said != "requireApproval":  # (a word KOLONİ does not know is no yes)
                why = ": ".join(filter(None, (f'it said "{_named(said)}"', why)))
            why = why or "it gave no reason"
            return No(REFUSED_TOLD.format(why=why), REFUSED.format(why=why))
        if status == "completed" and said == "approve":
            self.looked[call] = APPROVED + (f": {why}" if why else "")
            return None
        shown = ", ".join(filter(None, map(_words, (status, look.get("reason")))))
        # (a second request of a call it looked at says nothing of it: its first word stands)
        self.looked.setdefault(call, NOT_LOOKED.format(status=shown or "it said nothing of it"))
        return None

    def told(self, event: dict) -> dict:
        """An event of its stream, read (`CopilotNativeClient._translator`), with who looked at the
        step that ended."""
        item = _dict(event.get("item"))
        looked = self.looked.pop(str(item.get("id")), None) if item.get("id") else None
        return {**event, "item": {**item, "looked": looked}} if looked else event


class Step:
    """One permission request of its, answered: KOLONİ's own answer, then its check's."""

    def __init__(self, running: Running, data: dict, use_id: str, call_tool: CallTool) -> None:
        self._running, self._data, self._use_id = running, data, use_id
        self._call_tool, self._was = call_tool, running.mode
        self._asked: list[dict] = []  # (what KOLONİ was asked of it: one, or a patch's files)
        self._over = False

    async def ask(self, name: str, arguments: str) -> tuple[bool, str]:
        """`call_tool`, as it is asked of this step: with no check of its own named where its mode
        has none (the row says so), and whether it still goes at Full access."""
        asked = _dict(json.loads(arguments))
        if self._running.mode == ALLOW_ALL:
            asked["permission_mode"] = own_check.NO_CHECK
        self._asked.append(asked)
        done, said = await self._call_tool(name, json.dumps(asked))
        self._over |= not _dict(json.loads(said)).get("full_access")
        return done, said

    async def answer(self, on_item: OnItem, own: OwnAgents) -> dict:
        """The answer to one KOLONİ's limits let by; a refusal is on each row of it."""
        request = _dict(self._data.get("permissionRequest"))
        stop: OwnStop | None = None
        try:
            no = await self._running.judged(self._use_id, self._data, self._was, self._over)
        except OwnStop as exc:  # (its row says why, then the run ends)
            stop, no = exc, No(str(exc), str(exc))
        if no is None:
            return APPROVE_ONCE
        name = request.get("toolName") or request.get("kind")
        whole = {"tool_use_id": self._use_id, "tool_name": name, "input": request.get("toolArgs")}
        for one in self._asked or [whole]:
            row = own_check.refused(one["tool_use_id"], one["tool_name"], one["input"], said=no.row)
            await on_item("completed", row)
        own.tasks.pop(self._use_id, None)  # (a task call `gate` let by: it opens nothing)
        own.refused.add(self._use_id)  # (its failed end is no second row)
        if stop:
            raise stop
        return {"kind": "reject", "feedback": no.told}
