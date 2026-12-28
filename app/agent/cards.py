"""Card and permission helpers: what an agent on a model may do where
(`_changes_nothing`), which folders a card covers (`folders_of`, `within`), and the words of a few
cards (`_cant_card`).
"""

import contextlib
import re
from collections.abc import Collection
from pathlib import Path
from typing import Any

from app.agent.ctx import Ctx
from app.db.models import Conversation, Project, Provider
from app.llm.model_native import ClaudeNativeClient
from app.shell.commands import holds_a_key
from app.teams.roles import can_change_things, shown_name
from app.teams.team import reads_only
from app.toolbox.tools import MAX_LINE_CHARS, WRITE_TOOLS
from app.workspace import (
    Workspace,
    WorkspaceError,
    copies,
    far_or_device,
    is_secret,
    never,
    standing_names,
)
from app.workspace.claims import place

# What a CLI that asks first did without asking (Codex: its own allow rules - and its known-safe
# commands, once; Copilot's own tools; Claude Code: a tool past its hook): its turn goes on,
# and the record says so (`_unasked_note`). (Native agy's run is stopped there: `AgyClient._heard`.)
UNASKED_BY_CLI = "ran without KOLONİ being asked ({who}'s own rules)"


def _answer(said: str) -> str:
    """What a model answered to a request of KOLONİ's own, without what a local reasoning
    model thinks first: that comes in its answer, and is not the answer."""
    return re.sub(r"^\s*<think>.*?</think>", "", said, flags=re.IGNORECASE | re.DOTALL)


def folders_of(project: Project | None, conversation: Conversation, access: str) -> list[str]:
    """The folders outside the project a conversation's agents may use with this access
    ("write": read and write; "read": read unasked; "read_only": those of "read" the user listed
    to read in only, not one a message only named, `Conversation.named_in`): its own, and its
    folder's are copied in as it starts. None ([]) for a plain chat: no folder is open to it.
    Never the project or a folder in it, whatever a list kept: from a working copy it would be
    offered to write in."""
    if project is None:
        return []
    root, kept = Path(project.root_path), "also_in" if access == "write" else "read_in"
    named = conversation.named_in if access == "read_only" else ()
    folders = [folder for folder in getattr(conversation, kept) if folder not in named]
    return [folder for folder in folders if not within(Path(folder), root)]


def _then(said: str, moved: str | None) -> str:
    """An agent's reason, then why its tier's model is not the first: two sentences, never
    joined with ".;"."""
    if not (said and moved):
        return said or moved or ""
    return f"{said.rstrip(' .;')}. {moved[:1].upper()}{moved[1:]}"


def within(path: Path, folder: Path) -> bool:
    """Whether `path` is `folder` or inside it, by the paths as given (nothing is resolved)."""
    return path == folder or path.is_relative_to(folder)


def _handed(folder: str, write: list[str], read: list[str]) -> bool:
    """Whether a CLI with tools of its own is given this folder to write in (`_add_dirs`):
    not one that holds a place KOLONİ never opens, or a folder to read in only."""
    return not never(Path(folder)) and not any(
        within(Path(r), Path(folder)) and r not in write for r in read
    )


def _shows_a_key(ws: Workspace | bytes, path: str) -> bool:
    """Whether read_file would show a key (`holds_a_key`) in a line of this file, as it cuts
    its lines. Of a file's bytes, which go into a working copy whole: its whole lines."""
    if isinstance(ws, bytes):
        return any(map(holds_a_key, ws.decode("utf-8", "replace").splitlines()))
    try:
        return any(holds_a_key(line) for line, _length in ws.lines(path, MAX_LINE_CHARS))
    except WorkspaceError:
        return False  # (not text: read_file says so itself)


def _shared(copy: copies.Copy, target: Path) -> bool:
    """Whether a path a CLI names in its working copy leads into one of the folders the
    copy shares with the project (installed dependencies): read there, never written. Never a
    share or a device (`far_or_device`): it is not looked up, a share would be dialled."""
    if far_or_device(str(target)):
        return False
    with contextlib.suppress(OSError, ValueError):
        real = target.resolve()
        return any(real == folder or real.is_relative_to(folder) for folder in copy.links.values())
    return False


def own_links(copy: copies.Copy) -> tuple[str, ...]:
    """The project's folders linked into the copy, by where they really are, for a CLI to be let
    into: one that stands in the project itself, or a link there to a folder that is what its name
    says. A `.venv` that is a link - an agent can make one - to `src`, say, would open that."""
    project = copy.project.resolve()
    return tuple(
        str(real)
        for at, real in copy.links.items()
        if real == project / at or _as_named(at.rpartition("/")[2].casefold(), real)
    )


def _as_named(name: str, real: Path) -> bool:
    """Whether the folder a link leads to is the packages the link's name says."""
    if name == "node_modules":
        return real.name.casefold() == name
    return name in copies.LINKED and (real / "pyvenv.cfg").is_file()


def _in_open_koloni(project: Path, target: Path) -> bool:
    """Whether a path leads into the project's own `.koloni/`, but KOLONİ's own in it (`CLOSED`) or
    a secret: read there, never written - the plan an agent was handed - by a CLI in its working
    copy, and by KOLONİ's read tools where there is no copy (`Copy.left_out` where there is)."""
    if far_or_device(str(target)):
        return False
    with contextlib.suppress(OSError, ValueError):
        real = target.resolve()
        parts = real.relative_to(project.resolve()).parts
        own = parts[:1] and parts[0].casefold() == ".koloni" and not standing_names(parts)
        return bool(own) and not is_secret(str(real))
    return False


def _places(root: str, paths: list[str]) -> list[str]:
    """Paths of a project as they are compared (`claims.place`); what is no path inside
    it is left out."""
    return [found[0][1] for path in paths if (found := place(root, path))]


def _on(provider: Provider, model: str | None) -> str:
    """A provider and its model as a card says them: "Local · big-model", or its name alone."""
    return shown_name(provider.name) + (f" · {model}" if model else "")


def _in_its_chat(ctx: Ctx, model: Any) -> Any:
    """The client an agent of `ctx`'s chat runs on: in a plain chat a CLI that works with
    tools of its own is its talker - with them off, in an empty folder of its own,
    as it speaks in a discussion. One that still has them then (agy) stays as it is."""
    talker = getattr(model, "talker", None) if ctx.root is None else None
    return talker() if talker and getattr(model, "native", False) else model


def _unasked_note(ctx: Ctx) -> str:
    """What the record says of a tool a CLI that asks first ran without asking."""
    return UNASKED_BY_CLI.format(who=getattr(ctx.model, "label", "the CLI"))


def _hands_back(ctx: Ctx) -> bool:
    """Whether an agent told the findings hands its report back in REPORT_SCHEMA: at its task
    only - the schema always holds findings, and a message may only ask it something (`LOOK_AGAIN`).
    shortcut: Claude Code's only - agy's flag was measured with --output-format json, not the
    stream-json it runs on here, and Codex's turn/start outputSchema (in 0.164's strings) not at
    all; give theirs once measured."""
    claude = isinstance(ctx.model, ClaudeNativeClient) and ctx.model.command == "claude"
    return claude and not ctx.in_turn


def _needs_its_tools(model: object, tools: Collection[str]) -> bool:
    """Whether an agent on this model must be allowed to write files and run commands: a
    CLI that looks at files only by running commands (`looks_by_running`) - unless it is
    started read-only for these tools (Codex then reads with KOLONİ's tools)."""
    return getattr(model, "looks_by_running", False) and not reads_only(model, tools)


def _goes_on(ctx: Ctx) -> bool:
    """Whether an agent's loop is one it may be told to go on in, from the steps it took
    (`_loop`) - its own work, not an answer's or a discussion's beside it."""
    return not (ctx.answering or ctx.discussion)


def _changes_nothing(ctx: Ctx) -> bool:
    """Whether this is a CLI with tools of its own whose commands no folder holds (native agy)
    that changes nothing - it asks KOLONİ before each tool, in a role that changes nothing: it works
    beside others of its kind in one place (`_native_place`), and what is found changed there
    is not its doing. Not agy reading only: what the user's own agy settings let through is
    written (`test_reading_only_what_the_users_own_agy_settings_let_through_is_on_record_as_done`).
    shortcut: a change seen beside it is then on no record (a hand change, a CLI's command
    that wrote past its copy), nor is its own write by a tool its hook missed (the run stops:
    `model_agy`'s "unhooked"); put such a one down as `IN_THE_PROJECT` if one is missed."""
    return (
        not _sandboxed(ctx.model)
        and getattr(ctx.model, "asks", False)
        and (not can_change_things(ctx.tools))
    )


def _cannot_write(ctx: Ctx) -> bool:
    """Whether this is a CLI with tools of its own that was started unable to change a file: in
    Codex's read-only sandbox, with Copilot's view tool alone, or with no tool that writes or runs
    a command. Not agy reading only (`asks`): what the user's own agy settings let through is
    written."""
    return getattr(ctx.model, "asks", False) and (
        reads_only(ctx.model, ctx.tools) or not can_change_things(ctx.tools)
    )


def _no_own_writes(ctx: Ctx) -> bool:
    """Whether this CLI was started with no write tool of its own: it cannot write at all
    (`_cannot_write`), or only a command of its could have (a Reviewer on Claude Code or Copilot,
    whose commands no sandbox holds). What is found changed in the project while it works there is
    then not known to be its: the user's save, most often."""
    return _cannot_write(ctx) or not WRITE_TOOLS & set(ctx.tools)


def _writes_by_command(ctx: Ctx) -> bool:
    """Whether a command is the one thing of this agent's that could have changed a file."""
    return _no_own_writes(ctx) and not _cannot_write(ctx)


def _sandboxed(model: object) -> bool:
    """Whether a CLI with tools of its own keeps its commands' writes to the folder it
    works in (Codex: `--sandbox workspace-write`). One that does not (native agy) can
    change the project from its copy without naming a path."""
    return getattr(model, "sandboxed", True)


def _who(ctx: Ctx) -> str:
    """The model an agent runs on, as a file's card names it."""
    return " on ".join(filter(None, [ctx.model_name, ctx.provider])) or "its model"
