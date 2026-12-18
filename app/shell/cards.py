"""Why each command card was asked, kept on its record (`Command.asked_reason`).

Every word here is KOLONİ's: a card's reason is the gate's own family of it (`card_reason`, when
the card opens - never an agent's words)."""

import re

from app.shell.commands import (
    BUILT_TARGET,
    SEARCHES_FOLDER,
    SHARED_GIT,
    harms,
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
# Take in's check on a line not the user's, as old cards' reasons say it (none is made now).
CHECK_ON_CARD = "a test command that is not yours: below Full auto it runs on its card"
# The card of a test command the Orchestrator named, where it asked "Use it?" in place of
# Run once · Always run · Reject: Use it made it the user's, no rule (old cards' reason; Auto-edit
# made them, none is made now).
USE_IT = "use_it"
# take_in's `gh pr create` card (k-take-in-mesaj): KOLONİ's one line, then the pull request's title
# and body as they are sent - the page shows them quoted, apart from it (`CommandApproval`'s
# `PR_SAYS`): the card's reason in place of "what it sends is not seen", which is not so here.
PR_SHOWN_HEAD = "It reaches beyond this machine (gh) and opens this pull request, as it is sent:"

# The families of why a card was asked, in KOLONİ's words (a parked card's why: `parked`).
REASONS = {
    "delete": "Deletes or overwrites",
    "send": "Sends off this machine",
    "install": "Installs packages",
    "shell": "Runs a command through a shell",
    "secret": "A secret file",
    "standing": "A file that steers later work",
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


def card_reason(judged: str, why: str, *, searched: bool = False, web_off: bool = False) -> str:
    """Why a card was asked (a `REASONS` key), as the gate saw it the moment it opened: the family
    of the sentence its card shows (the harm of `judged`, the command with its folder as `with_cwd`
    gives it; else `why`, the reason KOLONİ gave its call, `ToolCall.why_asked`, never a CLI's own
    words: `CLI_ASKED`; else the folder search); else a secret file, web off, or another reason
    ("rule": the family old cards of no rule had)."""
    said = harms(judged, False) or why or (SEARCHES_FOLDER if searched else "")
    if said:
        return family(said)
    if names_secret(judged):
        return "secret"
    return "web" if web_off else "rule"
