"""The skills KOLONİ gives a native Claude Code as skills of its own, in a plugin of KOLONİ's
(`claude_plugin`), and the names of those the user's own setup or a project holds; and whether an
agent of theirs stands in for Claude Code's own `web-fetch` (`own_web_agent`)."""

import json
import logging
import os
import re
import shutil
from collections.abc import Iterable
from pathlib import Path

from app.extensions.skills import RUNS_AS_IT_LOADS, front
from app.llm.model_client import OwnStop

log = logging.getLogger(__name__)

# The plugin KOLONİ gives its skills in (`claude_plugin`): its skills are named `koloni:<name>`.
# shortcut: a plugin of the user's own named so, with a skill named as one KOLONİ gives,
# would pass `_control`'s look as KOLONİ's; none can load under KOLONİ's setting sources.
PLUGIN = "koloni"


def claude_plugin(folder: Path, given: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """The role's skills, from KOLONİ's store, as one plugin for `--plugin-dir`.
    It returns the names of those it holds, and why each other was left out. Each SKILL.md is
    written afresh with its name and description only (no `allowed-tools`, no `hooks`); a skill with
    a line that would run as it loads is left out, and so is one that cannot be copied - neither is
    given on that run, nor its text in the instructions (`run_native`).
    shortcut: the user's own document skills (their `anthropic-skills` plugin: docx, pptx, pdf,
    xlsx) are never copied or shipped; the user's chosen plugin could be passed by its folder, with
    their opt-in, as a second --plugin-dir."""
    held, left = [], {}
    for name, kept in given.items():
        target = folder / "skills" / name
        try:
            text = Path(kept, "SKILL.md").read_text(encoding="utf-8")
            if RUNS_AS_IT_LOADS in text:
                left[name] = "it runs a command when it loads"
                continue
            meta, body = front(text)
            shutil.copytree(
                kept,
                target,
                ignore=lambda at, _names, top=Path(kept): ["SKILL.md"] if Path(at) == top else [],
            )
            (target / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: {json.dumps(meta.get('description', ''))}"
                f"\n---\n\n{body}\n",
                encoding="utf-8",
            )
            held.append(name)
        except OSError as exc:  # (a name Windows takes for a device, say: con, nul)
            log.warning("the skill %s is not given to Claude Code as its own: %s", name, exc)
            left[name] = "it could not be copied"
            shutil.rmtree(target, ignore_errors=True)
    if held:
        (folder / ".claude-plugin").mkdir(parents=True)
        (folder / ".claude-plugin" / "plugin.json").write_text(
            json.dumps(
                {"name": PLUGIN, "description": "The skills KOLONİ gives this agent's role"}
            ),
            encoding="utf-8",
        )
    return held, left


def claude_names(folder: Path) -> set[str]:
    """The names of the skills and commands in a Claude Code folder (`.claude`): their
    folder and file names, never what is in them. Raises OSError."""
    names: set[str] = set()
    if (folder / "skills").is_dir():
        names |= {p.name for p in (folder / "skills").iterdir() if p.is_dir()}
    return names | {p.stem for p in (folder / "commands").rglob("*.md")}


def own_folder(env: dict[str, str]) -> Path:
    """The user's own Claude Code folder."""
    return Path(
        env.get("CLAUDE_CONFIG_DIR")
        or os.environ.get("CLAUDE_CONFIG_DIR")
        or Path.home() / ".claude"
    )


def own_names(env: dict[str, str]) -> set[str]:
    """The names of the user's own Claude Code skills and commands (`~/.claude`'s, or
    CLAUDE_CONFIG_DIR's).
    shortcut: one named as a built-in is taken for the user's (no list of built-ins is
    kept); rename it, or keep the list, if a user is stopped so."""
    try:
        return claude_names(own_folder(env))
    except OSError:
        raise OwnStop(
            "your own Claude Code skills and commands could not be listed, so "
            "KOLONİ cannot tell them from its own"
        ) from None


# The built-in sub-agent Claude Code opens a page with: its only tool is WebFetch, which its run no
# longer has itself (measured on 2.1.358, 26 Dec 2026).
WEB_AGENT = "web-fetch"
# What the frontmatter that takes that name holds: the name, or an escape YAML could spell it with.
TAKES_ITS_NAME = re.compile(rf"{WEB_AGENT}|\\(?:[xu]|\r?$)", re.IGNORECASE | re.MULTILINE)


def own_web_agent(projects: Iterable[Path], setup: bool = False) -> Path | None:
    """The first agent file, of a project's (its folder's or one above it) or the user's own
    (`setup`: it starts with theirs), that may be named `web-fetch`: Claude Code would start that
    one, with what its file gives it, for its own. One that cannot be read is taken for such."""
    folders = [above / ".claude" for one in projects for above in (one, *one.parents)]
    for folder in dict.fromkeys([*folders, *([own_folder({})] if setup else [])]):
        try:
            for file in sorted((folder / "agents").rglob("*.md")):
                said = file.read_text(encoding="utf-8", errors="replace")
                parts = re.split(r"^---\s*$", said, maxsplit=2, flags=re.MULTILINE)
                head = said if len(parts) < 3 else "\n".join(parts[:2])
                if TAKES_ITS_NAME.search(f"{file.name}\n{head}"):
                    return file
        except OSError:
            return folder / "agents"
    return None
