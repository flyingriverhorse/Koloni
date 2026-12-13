"""What a push's commit and pull request say, and what a note calls origin: a task's line as a
commit's subject or a pull request's title (`titled`), a team's pull request's body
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


# A closing keyword before an issue's number (`Fixes #12`, `closes owner/repo#3`, `Fixes GH-9`,
# `fixes https://github.com/o/r/issues/8`), which GitHub acts on from a commit's message or a pull
# request's words - after no letter or digit (`_fixes #10`), its space perhaps gone (a tab dropped).
_CLOSES = re.compile(
    r"(?i)(?<![^\W_])((?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b[\s:]*"
    r"(?:(?:[\w.-]+/[\w.-]+)?#|gh-|https?://\S+?/issues/))(?=\d)"
)
# A team's pull request: its body (`AgentRunner._pull_request`). What an agent wrote - its task's
# name, the files' names, the check, its notes, the role's name - goes in fenced (`fenced`): no
# @mention, closing keyword or link of it is read by GitHub.
TEAM_PR_BODY = (
    "{task}\n\nMade by KOLONİ's agents ({name}) on the branch `{branch}`, pushed as one "
    "commit.\n\n### Changed files\n{files}\n\n### Check\n{check}\n\n"
    "### {name}'s notes\n{notes}\n"
)
TEAM_PR_NOTES = 4000


def fenced(text: str, inline: bool = False) -> str:
    """`text` as a code block whose fence is longer than any run of backticks in it - or, `inline`,
    as code on one line (in a sentence, a heading)."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    if inline:
        return f"{'`' * (longest + 1)} {' '.join(text.split())} {'`' * (longest + 1)}"
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


def team_pr_body(
    task: str, name: str, branch: str, files: dict, check: str, notes: str, secrets: list[str]
) -> str:
    """A team's pull request's body (`TEAM_PR_BODY`): `secrets` masked out of all it says - its
    notes before they are cut to `TEAM_PR_NOTES` -, what an agent wrote fenced, at most 200
    files listed."""
    listed = "\n".join(f"{path} ({letter})" for path, letter in list(files.items())[:200])
    task, name, branch, listed, check, notes = (
        raw.hide(one, secrets) for one in (task, name, branch, listed, check, notes)
    )
    return TEAM_PR_BODY.format(
        task=fenced(task),
        name=fenced(name, inline=True),
        branch=branch,
        files=fenced(listed),
        check=fenced(check),
        notes=fenced(notes[:TEAM_PR_NOTES] or "(none)"),
    )


# An address on github.com as git writes one - https, ssh, scp-like (`git@github.com:o/r`).
_GITHUB = re.compile(
    r"(?:(?:https?|ssh|git)://(?:[^/@]+@)?|[^/@:]+@)github\.com(?::\d+)?[:/]", re.I
)


def origin_name(project: Path) -> str:
    """What a note calls origin: "GitHub" where a push goes to github.com, else "origin" - a
    folder on this machine, another host."""
    return "GitHub" if _GITHUB.match(git.push_address(project)) else "origin"
