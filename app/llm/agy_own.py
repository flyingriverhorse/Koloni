"""agy run Native is checked by its own permission mode, never by KOLONİ's judge or a card (0.2.1's
`k-cli-mod-4`): at Full auto `--mode auto` - its commands run in its terminal sandbox, and its own
reviewer, a model, looks at one that asks to leave it -, at Full access
`--dangerously-skip-permissions`, no check. KOLONİ's hook puts each tool on record before it runs
and refuses what KOLONİ's code limits keep, nothing else: its "allow" does not pass agy's own check,
its "deny" is obeyed and agy goes on (measured on 1.6.2, 22 Dec 2026).

What its own check refuses ends its turn there, with nothing said ("a tool required the "command"
permission that headless mode cannot prompt for"). While its stdin is open one more user line starts
its next turn in the same conversation, so KOLONİ tells it to go on (`Refusals`, measured)."""

import json
import re

from app.levels import FULL_ACCESS
from app.llm import own_check

SKIP_PERMISSIONS = "--dangerously-skip-permissions"
# Its log, where it says which mode it works in: its `init` says "request-review" in this mode and
# with none alike, and an agy without it says so on stderr and in its log, then works in its default
# mode (1.5.18: "--mode auto is unavailable (rollout flag off)").
APPLIED = "applying agent mode auto"
NOT_THERE = re.compile(r"--mode auto is (?:unavailable|not available)")
NOT_HERE = (
    f"agy's own check is not available here: {own_check.JUDGED}; or use Full access in this chat"
)
# shortcut: how an agy that knows no --mode refuses it is not measured: one that loads no hook in
# time is told it may be that (`AgyClient.run_native`).
# How long the first tool it asks about waits for its log to say so.
# shortcut: that line comes before its task is sent on (all runs measured), but every one was given
# its task at once, so whether it comes before agy has read it is not known: no tool runs before it,
# its first words may. Wait for it before the task is given once that is measured.
APPLIED_SECONDS = 20.0

# What it is told in its next turn of the steps its own check refused in the last one.
GO_ON = (
    "KOLONİ: your own permission check refused {steps}, and nobody can be asked here. It did not "
    "run. Leave it, and do not do it another way: go on with the rest of the task, and say in your "
    "answer what was not done."
)
# What the row of a command its own check decides on says (as `approvals_mixin.LEFT_TO_ITS_CHECK`).
LEFT = "not judged by KOLONİ: left to agy's own check"
REFUSED = "refused by agy's own check, which can ask nobody here"
# Why a step is refused once Full access is over while it works, on its row and as it is told.
# shortcut: a run at work is not put into another mode (no way to is known); its hook refuses each
# tool from then on.
OVER = "its Full access was over: KOLONİ refuses each step it still asks about"
OVER_TOLD = (
    "not run: the answer you were started in at Full access is over, and KOLONİ refuses each step "
    "you ask about from here on. Do no more here: say what is done and what is left"
)
# On the rows of the other files of a step that did not run as KOLONİ refused one of them.
WITH_IT = "KOLONİ refused another part of the same step"


def flags(level: str | None) -> tuple[str, ...]:
    """What it is started with at a permission level (the effective one)."""
    return (SKIP_PERMISSIONS,) if level == FULL_ACCESS else ("--mode", "auto")


class Refusals:
    """What its own check refused in one run at Full auto, and whether it is told to go on: once for
    each step refused for the first time - a turn that brings nothing new to leave is the last."""

    def __init__(self) -> None:
        self.known: set[str] = set()
        self.new: list[str] = []

    def heard(self, use_id: str, tool: str, given: dict) -> dict:
        """A step it says its own check refused, as the record is told it."""
        # (Its own words for the step - toolSummary, toolAction - make it no other step.)
        what = {key: value for key, value in given.items() if not key.startswith("tool")}
        step = json.dumps([tool, what], sort_keys=True)
        if step not in self.known:
            self.known.add(step)
            line = given.get("CommandLine")
            # (On one line, cut: agy knows the whole, and this is a line of the user's to it.)
            named = isinstance(line, str) and line
            self.new.append(json.dumps(line[:200]) if named else f"your {tool}")
        return own_check.refused(use_id, tool, given, said=REFUSED)

    def go_on(self) -> str | None:
        """What it is told as its turn ends at a refused step; None: nothing new was refused."""
        steps, self.new = "; ".join(self.new), []
        return GO_ON.format(steps=steps) if steps else None
