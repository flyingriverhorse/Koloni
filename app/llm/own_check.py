"""Claude Code run Native is checked by its own permission mode, never by KOLONİ's judge or a card
(0.2.1's `k-cli-mod-1`): `auto`, its own model check, at Full auto; `bypassPermissions`, no check,
at Full access. KOLONİ's PreToolUse hook records each tool and says "deny" for what KOLONİ's code
limits keep, else nothing - an "allow" would skip its own check (measured on 2.1.353)."""

from app.levels import FULL_ACCESS

OWN_CHECK, NO_CHECK = "auto", "bypassPermissions"
# Why its turn is stopped where its init says it runs in another mode than asked.
NOT_IN_MODE = {
    OWN_CHECK: "Claude Code's own check is not available here: run it as a session (KOLONİ's "
    "judge), or use Full access",
    NO_CHECK: "Claude Code does not run at Full access here: run it as a session (KOLONİ's "
    "judge), or use Full auto",
}
# What it is told of a tool refused as its Full access is over and its own check did not turn on...
FULL_ACCESS_OVER = (
    "not run: the answer you were started in at Full access is over, and your own check could not "
    "be turned on. Do no more here: say what is done and what is left"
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
