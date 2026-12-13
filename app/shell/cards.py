"""Why each command card was asked, kept on its record (`Command.asked_reason`).
Also, on a card asked as no rule covers its line, why a rule whose words begin the line does not
cover it (`kept_off`).

Every word here is KOLONİ's: a card's reason is the gate's own family of it (`card_reason`, when
the card opens - never an agent's words)."""

import re
from collections.abc import Iterable

from app.db.models import ToolCall
from app.shell.commands import (
    BUILT_TARGET,
    SEARCHES_FOLDER,
    SHARED_GIT,
    _past_the_rule,
    elsewhere,
    harms,
    matches,
    names_secret,
)

# Why a command is asked although a rule matches it - an agent wrote what it runs, or
# a file it may read or load: a setting, manifest, lock or hook (`x.npmrc` the line does not name -
# npm reads one it is pointed at), not its program. No rule is offered on its card: none would
# cover it while that write stands.
PLANTED = (
    "an agent wrote its program ({place}): no rule covers a program an agent wrote, so none is "
    "offered - run it once or reject it"
)
PLANTED_READ = (
    "an agent wrote a file this line may read or load ({place}): no rule covers the line while "
    "that write stands, so none is offered - run it once or reject it"
)
PLANTED_SAYS = (PLANTED.partition("(")[0], PLANTED_READ.partition("(")[0])
# Take in's check on a line not the user's, below Full auto - its card offers no rule.
CHECK_ON_CARD = "a test command that is not yours: below Full auto it runs on its card"
# The card of a test command the Orchestrator named, where it asks "Use it?" in place of
# Run once · Always run · Reject (`FoundMixin._may_use`): Use it makes it the user's, no rule.
USE_IT = "use_it"

# The families of why a card was asked, in KOLONİ's words (a parked card's why: `parked`).
REASONS = {
    "delete": "Deletes or overwrites",
    "send": "Sends off this machine",
    "install": "Installs packages",
    "shell": "Runs a command through a shell",
    "secret": "A secret file",
    "standing": "A file that steers later turns",
    "stop": "Stops programs by name",
    "outside": "Out of its working copy",
    "web": "The web, with web tools off",
    "server": "Starts a server",
    "rule": "No rule covers it",
    "judge": "Full auto's judge found it risky",
    USE_IT: "A test command the Orchestrator named",
    "shared_git": "Shared git: your own repository",
    "built": "A place built when it runs",
    "cli": "The CLI asked to leave its sandbox",
    "other": "Another reason",
}
# A reason's sentence (`harms`, `copy_reason`, `installs`, `runs_another`, `web_off_reason`, the
# disposable look's) by how it starts: case matters - "it names" a path out of the copy, "Names"
# a file that steers later turns.
_FAMILIES = (
    (
        "delete",
        r"(?:Deletes|Empties|Throws away|Overwrites or deletes|Prunes|it deletes|it rebuilds"
        r"|what it deletes changed)\b",
    ),
    ("send", r"It (?:reaches beyond|sends work off)\b"),
    ("install", r"It (?:installs|downloads a package)\b"),
    ("shell", r"It (?:runs another command|hands shells)\b"),
    ("stop", r"Stops programs\b"),
    ("secret", r"(?:Opens a secret file|It searches the whole folder)\b"),
    ("standing", r"(?:Names|Sets this project's git|Applies a patch)\b"),
    ("outside", r"(?:it names|it writes in|Climbs out|Makes a link|Opens a git worktree)\b"),
    ("web", r"web is off\b"),
    ("rule", r"your rule “"),  # (`KEPT_OFF`)
    ("judge", r"KOLONİ's judge: "),  # (Full auto's judge's card: `risk_judge.CARD`)
)
_FAMILY = [(name, re.compile(pattern)) for name, pattern in _FAMILIES]

# The family of a card a CLI asked for with a reason of its own (Codex: to leave its sandbox) where
# KOLONİ's gate gave none: the CLI's words are on the card, never read for its family (a reason
# that started "Deletes" once made any command a delete card).
CLI_ASKED = "The CLI asked for it in words of its own"
# KOLONİ's own reasons whose kind is the reason itself, never its first words (F605: these three
# were "Another reason").
_KINDS = {SHARED_GIT: "shared_git", BUILT_TARGET: "built", CLI_ASKED: "cli"}


def family(sentence: str) -> str:
    """A reason's sentence as a `REASONS` key: one of KOLONİ's own reasons by itself (`_KINDS`),
    else by how it starts; "other" for one none of them starts so."""
    return _KINDS.get(sentence) or next(
        (name for name, start in _FAMILY if start.match(sentence)), "other"
    )


def card_reason(
    judged: str,
    instructions: bool,
    why: str,
    *,
    searched: bool = False,
    web_off: bool = False,
    keep_running: bool = False,
    use_it: bool = False,
) -> str:
    """Why a card was asked (a `REASONS` key), as the gate saw it the moment it opened: the family
    of the sentence its card shows (the harm of `judged`, the command with its folder as `with_cwd`
    gives it; else `why`, the reason KOLONİ gave its call, `ToolCall.why_asked`, never a CLI's own
    words: `CLI_ASKED`; else the folder search); else a secret file, web off, a server, or no rule
    covered it at the chat's level - where that is a named test line's card that may ask "Use
    it?" (`use_it`), `USE_IT`: nothing else asks it."""
    said = harms(judged, instructions) or why or (SEARCHES_FOLDER if searched else "")
    if said:
        return family(said)
    if names_secret(judged):
        return "secret"
    return "web" if web_off else "server" if keep_running else USE_IT if use_it else "rule"


# Why a rule whose words begin a line does not cover it, on its card - KOLONİ's words, never
# the line's (an option is named only where it is one of `_SETTINGS`).
KEPT_OFF = "your rule “{rule}” does not cover this line: {why} - run it once or reject it"
ELSEWHERE_WHY = "it runs another package's or folder's own program"
OPTION_WHY = "an option past the rule's words can run another program, fetch code or write outside"
SETTINGS_WHY = "{option} has it read a settings file, which can load code"
# npm's settings files by option (`--globalconfig=x`'s `node-options` can load an agent's code).
_SETTINGS = ("--globalconfig", "--userconfig")


def kept_off(command: str, rules: Iterable[str]) -> str:
    """Why a rule whose words begin `command` does not cover it (`matches`): it runs in
    another package or folder (`elsewhere`), or an option past the rule's words (up to `--`) is one
    no rule covers (`_past_the_rule`) - a settings file's named; "" for none such (any other reason
    is its card's own: a delete's, a shell's)."""
    normal = " ".join(command.split())
    for rule in rules:
        if not rule or not (normal + " ").startswith(rule + " ") or matches(command, rule):
            continue
        extra = normal[len(rule) :].split()
        if elsewhere(command):
            return KEPT_OFF.format(rule=rule, why=ELSEWHERE_WHY)
        if _past_the_rule(normal.split(), extra):
            own = extra[: extra.index("--")] if "--" in extra else extra
            named = next(
                (one for word in own for one in _SETTINGS if word.split("=")[0] == one), ""
            )
            why = SETTINGS_WHY.format(option=named) if named else OPTION_WHY
            return KEPT_OFF.format(rule=rule, why=why)
    return ""


def rule_kept_off(session, row, rules: list[str], below_full_auto: bool) -> None:
    """Put on the card of a command `row` asked only as no rule covers it (`card_reason`'s
    "rule"), below Full auto, why a rule whose words begin it does not (`kept_off`): in its call's
    `why_asked`, where a card's reason is said (as for a program an agent wrote), if it has none."""
    call = session.get(ToolCall, row.tool_call_id) if row.tool_call_id else None
    if call is not None and row.asked_reason == "rule" and below_full_auto and not call.why_asked:
        call.why_asked = kept_off(row.command, rules) or None
