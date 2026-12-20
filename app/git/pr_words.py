"""What a push's commit and pull request say, and what a note calls origin: a task's line as a
commit's subject or a pull request's title (`titled`), an agent's branch's pull request's body
(`team_pr_body`, what an agent wrote `fenced`) and "GitHub" or "origin" (`origin_name`). Every word
here is KOLONİ's."""

import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path

from app import git
from app.llm import raw
from app.shell import secret_set
from app.shell.commands import _TOKENS

# An @ that would mention someone on GitHub (`@octocat`, `@org/team`).
_MENTION = re.compile(r"@(?=[\w-])")


def titled(text: str, secrets: Iterable[str] = ()) -> str:
    """A To-do task's line - which an agent may have written (the Scout) - as a commit's subject
    or a pull request's title says it: no control or format character (a line break, a bidi
    override), each of `secrets` masked, and any secret by its shape alone (`secret_set.parts`: a
    `ghp_…` token, an address's password) - before the joiner could split one - and a zero-width
    joiner after each `@` that would mention someone and before each issue's number a closing
    keyword would close (`Fixes #12`, `Fixes GH-9`, an issue's link). The rest as written: a
    link's or code's marks there are only text."""
    shown = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf"))
    # (`_TOKENS` has no group: `findall` gives each whole token. One pass: two that overlap
    # leave nothing of either)
    shown = raw.hide(shown, [*secrets, *secret_set.parts(shown), *_TOKENS.findall(shown)])
    return _MENTION.sub("@\u200d", _CLOSES.sub("\\1\u200d", shown))


def within(line: str, most: int) -> str:
    """`line` in at most `most` characters, cut at a space - mid-word only where its first word is
    longer -, no space at its end (a title cut at 72 once ended mid-word, or with a space)."""
    if len(line) <= most:
        return line.rstrip()
    words = line[: most + 1].split(" ")
    return (" ".join(words[:-1]) if len(words) > 1 else line[:most]).rstrip()


# A closing keyword before an issue's number (`Fixes #12`, `closes owner/repo#3`, `Fixes GH-9`,
# `fixes https://github.com/o/r/issues/8`), which GitHub acts on from a commit's message or a pull
# request's words - after no letter or digit (`_fixes #10`), its space perhaps gone (a tab dropped).
_CLOSES = re.compile(
    r"(?i)(?<![^\W_])((?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b[\s:]*"
    r"(?:(?:[\w.-]+/[\w.-]+)?#|gh-|https?://\S+?/issues/))(?=\d)"
)
# An agent's branch's pull request: its body (`AgentRunner._pull_request`). What an agent wrote -
# its task's name, the files' names, its notes, the role's name - goes in fenced (`fenced`): no
# @mention, closing keyword or link of it is read by GitHub.
TEAM_PR_BODY = "{task}\n\n{facts}\n### {name}'s notes\n{notes}\n"
# ...the facts only KOLONİ knows, above the Orchestrator's own words too (take_in's `message`).
PR_FACTS = (
    "Made by KOLONİ's agents ({name}) on the branch `{branch}`, pushed as one commit.\n\n"
    "### Changed files\n{files}\n"
)
TEAM_PR_NOTES = 4000


def fenced(text: str, inline: bool = False) -> str:
    """`text` as a code block whose fence is longer than any run of backticks in it - or, `inline`,
    as code on one line (in a sentence, a heading)."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    if inline:  # (a space inside its ticks only where a tick ends it: else it shows)
        words, ticks = " ".join(text.split()), "`" * (longest + 1)
        if not words:  # (no name: no bare ticks)
            return ""
        pad = " " if words[:1] == "`" or words[-1:] == "`" else ""
        return f"{ticks}{pad}{words}{pad}{ticks}"
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


def team_pr_body(
    task: str,
    name: str,
    branch: str,
    files: dict,
    notes: str,
    secrets: list[str],
    told: str | None = None,
) -> str:
    """An agent's branch's pull request's body (`TEAM_PR_BODY`): `secrets`, every secret KOLONİ
    knows and any by its shape masked out of all it says (`masked`: the card that shows it shows
    what is sent) - its notes before they are cut to `TEAM_PR_NOTES` -, what an agent wrote fenced,
    at most 200 files listed. `told`: the Orchestrator's own words for it (take_in's `message`,
    `masked` already) in place of the task and the notes - under KOLONİ's facts (`PR_FACTS`)."""
    listed = "\n".join(f"{path} ({letter})" for path, letter in list(files.items())[:200])
    task, name, branch, listed, notes = (
        masked(one, secrets) for one in (task, name, branch, listed, notes)
    )
    facts = PR_FACTS.format(name=fenced(name, inline=True), branch=branch, files=fenced(listed))
    if told is not None:  # (facts first: an open `<!--` or fence in the words swallows none)
        return f"{facts}\n{told}\n" if told else facts
    return TEAM_PR_BODY.format(
        task=fenced(task),
        facts=facts,
        name=fenced(name, inline=True),
        notes=fenced(notes[:TEAM_PR_NOTES] or "(none)"),
    )


def masked(text: str, secrets: Iterable[str] = ()) -> str:
    """The Orchestrator's own words for a commit or a pull request (take_in's `message`): each of
    `secrets`, each secret KOLONİ knows now (`raw.hidden`, as the git tool's pull request's words
    are) and any by its shape alone (as `titled`) masked; the rest as it was written."""
    return raw.hidden(text, [*secrets, *secret_set.parts(text), *_TOKENS.findall(text)])


# An address on github.com as git writes one - https, ssh, scp-like (`git@github.com:o/r`).
_GITHUB = re.compile(
    r"(?:(?:https?|ssh|git)://(?:[^/@]+@)?|[^/@:]+@)github\.com(?::\d+)?[:/]", re.I
)


def origin_name(project: Path) -> str:
    """What a note calls origin: "GitHub" where a push goes to github.com, else "origin" - a
    folder on this machine, another host."""
    return "GitHub" if _GITHUB.match(git.push_address(project)) else "origin"
