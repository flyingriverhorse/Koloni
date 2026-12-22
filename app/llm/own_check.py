"""Claude Code run Native is checked by its own permission mode, never by KOLONİ's judge or a card
(0.2.1's `k-cli-mod-1`): `auto`, its own model check, at Full auto; `bypassPermissions`, no check,
at Full access. KOLONİ's PreToolUse hook records each tool and says "deny" for what KOLONİ's code
limits keep, else nothing - an "allow" would skip its own check (measured on 2.1.353)."""

import contextlib
from collections.abc import Awaitable, Callable

from app.levels import FULL_ACCESS

OWN_CHECK, NO_CHECK = "auto", "bypassPermissions"
# The modes no wider than its own check: a hook that names any other, below Full access, names one
# in which its tool would run with no look (`acceptEdits`, `bypassPermissions`, one not known).
NO_WIDER = (OWN_CHECK, "default", "plan", "dontAsk")
# ...and those that are wider: any other is one KOLONİ does not know (a newer Claude Code's).
WIDER = (NO_CHECK, "acceptEdits")
# Where to go when a CLI's own check is not there (the page's names): a new provider is Native,
# so whoever reads this never chose it.
AS_SESSION = (
    'on the Models page open this provider, Connection, set "How it runs" to "One session per '
    "agent, with KOLONİ's tools\" and save"
)
# ...and at Full auto, who looks there (a session at Full access has no judge).
JUDGED = f"{AS_SESSION} (KOLONİ's judge looks then)"
NOT_KNOWN = (
    'Claude Code runs in the mode "{mode}", which KOLONİ does not know: '
    f"{JUDGED}; or use Full access in this chat"
)
# Why its turn is stopped where its init says it runs in another mode than asked.
NOT_IN_MODE = {
    OWN_CHECK: f"Claude Code's own check is not available here: {JUDGED}; or use Full access "
    "in this chat",
    NO_CHECK: f"Claude Code does not run at Full access here: {AS_SESSION}; or use Full auto in "
    "this chat",
}
# What it is told of a tool refused as its Full access is over and its own check did not turn on...
FULL_ACCESS_OVER = (
    "not run: the answer you were started in at Full access is over, and your own check could not "
    "be turned on. Do no more here: say what is done and what is left"
)
# ...of one that came as its own check was being turned on (it may not look at that one)...
ASK_AGAIN = (
    "not run: the answer you were started in at Full access is over, and your own check was turned "
    "on just now. Ask for this step once more: your check decides on it then"
)
# ...of one that comes with no check though it was turned on (a sub-agent of its started before)...
STILL_UNCHECKED = (
    "not run: the answer you were started in at Full access is over, and this step came in the "
    "mode with no check, though your own check is on now. Do not do it here: go on without it, "
    "and say in your answer what was not done"
)
# ...and of one its own check would ask a person about (`can_use_tool`).
ASKED_NOBODY = (
    "not run: your own check asks a person about this step, and nobody is asked here. Do not do "
    "it another way: go on with the rest, and say in your answer what was not done"
)
# What it is told of the folders outside the project it also works in, and of those the user opened
# to read (as `context_mixin.ALSO_PROMPT`, `READ_PROMPT`: no judge of KOLONİ's is there).
FOLDERS = (
    "You also work in these folders outside the project, as you do in it: {folders}. Give "
    "a path there in full (absolute).",
    "You may also read in these folders outside the project: {folders}. Give a path there "
    "in full (absolute). The user opened them for reading only: change nothing there.",
)
# Why a row was not run (after "Not run: ").
REFUSED = "refused by Claude Code's own check: {why}"
NOT_TURNED_ON = "its Full access was over, and its own check could not be turned on"
TURNED_ON = "its Full access was over: its own check was turned on, and it was told to ask again"
UNCHECKED = "its Full access was over, and it came in the mode with no check"


def mode_of(level: str | None) -> str:
    """The `--permission-mode` it is started in at a permission level (the effective one)."""
    return NO_CHECK if level == FULL_ACCESS else OWN_CHECK


def says(decision: str, why: str = "") -> dict:
    """The hook's answer with a decision ("allow", KOLONİ's own tools alone, or "deny")."""
    reason = {"permissionDecisionReason": why} if why else {}
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            **reason,
        }
    }


def refused(use_id: object, tool: object, given: object, *whys: object, said: str = "") -> dict:
    """A tool not run as its own check refused it, with the first reason it gave - or as `said` -,
    as the record is told it (`AgentRunner._observe_refused`)."""
    why = next((str(one) for one in whys if one), "it gave no reason")
    return {
        "type": "own_refusal",
        "id": str(use_id or ""),
        "tool": str(tool or ""),
        "arguments": given if isinstance(given, dict) else {},
        "why": said or REFUSED.format(why=why),
    }


class Running:
    """The mode a run of it works in (`ClaudeNativeClient._control`): what it was started in, or
    KOLONİ turned on since; `other`: it says it works in another, and is stopped - why ("": no)."""

    def __init__(self, argv: list[str]) -> None:
        self.mode = self.started = argv[argv.index("--permission-mode") + 1]
        self.said = False  # its init said so
        self.other = ""

    def heard(self, line: dict) -> bool:
        """Whether a line of its may be read on: not an init that names another mode, nor a
        request of its own before its init."""
        init = line.get("subtype") == "init"
        if init:
            self.said = line.get("permissionMode") == self.mode
        if not self.said and (init or line.get("type") == "control_request"):
            self.other = self._not_in(line.get("permissionMode") if init else None)
        return not self.other

    def _not_in(self, says: object) -> str:
        """Why it is stopped where it says it works in the mode `says` (None: it names none)."""
        known = says is None or says in (*NO_WIDER, *WIDER) or self.mode != OWN_CHECK
        return NOT_IN_MODE[self.mode] if known else NOT_KNOWN.format(mode=says)

    async def refuses(
        self, ask: Callable[[dict], Awaitable[dict]], was: str, says: object
    ) -> tuple[str, str] | None:
        """Why a tool KOLONİ's limits let by does not run below Full access - what it is told, what
        its row says -, None where its own check looks at it. `was`: the mode as its hook came;
        `says`: the mode the hook itself names. Started at Full access and that is over (its answer
        ended, the chat lowered), its check is turned on (`ask`); one that names a wider mode with
        no such turn is stopped (`other`), as one whose init does. Measured on 2.1.354: it takes
        `set_permission_mode` at once, a hook already sent still says the mode before, the next one
        the new; where it does not take it, each of its tools is refused.
        shortcut: whether its check looks at the tool that waited is not measured: it is told to
        ask again; let it by once that is."""
        if self.mode != OWN_CHECK:
            turned = {"subtype": "set_permission_mode", "mode": OWN_CHECK}
            with contextlib.suppress(Exception):
                if (await ask(turned)).get("subtype") == "success":
                    self.mode = OWN_CHECK
        if self.mode != OWN_CHECK:
            return FULL_ACCESS_OVER, NOT_TURNED_ON
        if says is None or says in NO_WIDER:
            return None
        if self.started != OWN_CHECK:  # (asked for as it was turned on - or after it)
            return (ASK_AGAIN, TURNED_ON) if was != OWN_CHECK else (STILL_UNCHECKED, UNCHECKED)
        self.other = self._not_in(says)
        return self.other, self.other
