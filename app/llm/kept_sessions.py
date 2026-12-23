"""The sessions kept of the CLIs run natively or as one session per agent, for the agent's next
answer in its topic to go on in: where they are, which may be gone on in, what one is told, what is
said on the agent's record of it, and how one is forgotten."""

import contextlib
import re
import shutil
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

from app.llm.model_cli import _brief
from app.llm.model_client import OwnStop, count_of

# After the rules, where it goes on in its session of earlier turns (`run_native`).
RESUMED = """You are going on in your own session of earlier turns: this time "conversation"
holds only what came since your last answer in it, oldest first. The instructions are given
again as they stand now; where they differ from before, these stand. What the memory gave you
or recall found in earlier turns is what it held then: a record may have been removed or
corrected since - recall it again before you rely on it."""
# What a session's id may be to go on a command line or name a file (a uuid as Claude Code
# gives it): anything else, a planted `-...` say, is no session.
SESSION_ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]{7,63}")
# Where the folders kept sessions have of their own are: in `cli-homes`, so that a transcript there
# is a secret by name (`commands.SECRET_NAMES`); one folder per session, named so (`new_folder`).
# Copilot's is its home; Claude Code's run as a session is the empty one it is started in (it files
# its sessions by that folder, and goes on in one only there), its transcript being in its sign-in
# folder - the user's own ~/.claude where it has none of KOLONİ's.
COPILOT_SESSIONS = "copilot-sessions"
CLAUDE_SESSIONS = "claude-sessions"
FOLDER = re.compile(r"[0-9a-f]{32}")
# Where Codex keeps a thread that is not `ephemeral`, in its CODEX_HOME: measured on 0.164.0
# (`sessions\2026\11\23\rollout-…-<id>.jsonl`).
CODEX_ROLLOUTS = "sessions/*/*/*/rollout-*-{id}.jsonl"
# Said once on the agent's record where its kept session could not go on (`_kept_turn`).
SESSION_ANEW = (
    "{label} could not go on in its session of earlier answers ({why}): it was started in a new "
    "session, sent the whole conversation"
)
# Said on the agent's record where Codex compacted its kept thread itself (`contextCompaction`).
CODEX_COMPACTED = (
    "Codex compacted its thread: what it knows of the earlier answers is its own summary now"
)


def resumable(session: dict | None, under: str | None) -> str | None:
    """The id of the kept `session` a run started under `under` may go on in, or None: only one
    started under all the same."""
    number = str((session or {}).get("id"))
    same = under and session and session.get("under") == under
    return number if same and SESSION_ID.fullmatch(number) else None


def new_folder(folders: Path) -> Path:
    """An empty folder in `folders` for a new session kept: none of the user's set-up, nor another
    session's."""
    # (One a turn KOLONİ was closed in the middle of leaves goes at its next start:
    # `sweep_session_folders`.)
    folder = folders / uuid.uuid4().hex
    folder.mkdir(parents=True)
    return folder.resolve()  # (kept by this one spelling from now on)


def session_folder(session: dict, homes: Path) -> Path | None:
    """The folder a kept session has of its own (Copilot's "home", Claude Code's "folder") where it
    really is one KOLONİ made: right inside its kind's folder in `homes` (this runtime's
    `cli-homes`) once resolved, by a name KOLONİ gives; None for anything else (a session with
    none, a row restored from elsewhere)."""
    for key, kind in (("home", COPILOT_SESSIONS), ("folder", CLAUDE_SESSIONS)):
        folder = Path(str(session.get(key))).resolve()
        if folder.parent == (homes / kind).resolve() and FOLDER.fullmatch(folder.name):
            return folder
    return None


def drop(path: Path, homes: Path) -> None:
    """A file or folder in `homes`, this runtime's `cli-homes`, removed - never one that really is
    elsewhere, by a link or not. Every removal of a CLI's sessions or sign-in folder comes through
    here: on the user's own sign-in they lie in their ~/.claude or ~/.codex, where KOLONİ removes
    nothing (it forgets their ids alone). One that cannot be removed stays."""
    # (`homes` as KOLONİ names it, not resolved: `cli-homes` may be a link of the user's.)
    if homes.name != "cli-homes" or homes.resolve() not in path.resolve().parents:
        return
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


def drop_folder(folder: Path, homes: Path) -> None:
    """A kept session's own folder removed (`session_folder`), and what Claude Code filed under it
    in KOLONİ's sign-in folders beside.
    shortcut: that it files a session in `projects/<its folder's path, as one name>` is read off its
    folder layout, not measured (`forget_session`)."""
    drop(folder, homes)
    if folder.parent.name == CLAUDE_SESSIONS:
        # (only the sign-in folders KOLONİ made, by a provider's id: where `cli-homes` is a link to
        # the user's home folder, `*` was their ~/.claude too)
        for home in homes.glob("*"):
            if FOLDER.fullmatch(home.name):
                for filed in home.glob(f"projects/*{folder.name}"):
                    drop(filed, homes)


def sweep_session_folders(runtime_root: Path, kept: list) -> None:
    """At KOLONİ's start: each kept session's own folder (`session_folder`) that no agent's record
    names (`kept`: their `cli_session`s) is removed - one a turn left as KOLONİ was closed in its
    middle, its session taken off its agent's record (`AgentRunner._cli_session`) or new."""
    homes = runtime_root / "cli-homes"  # (limits.CLI_HOMES: limits imports this)
    named = {session_folder(one, homes) for one in kept if isinstance(one, dict)}
    for kind in (COPILOT_SESSIONS, CLAUDE_SESSIONS):
        for folder in (homes / kind).glob("*"):
            if FOLDER.fullmatch(folder.name) and folder.resolve() not in named:
                drop_folder(folder, homes)


def _drop_rollouts(home: Path, number: str) -> None:
    """The rollout files of thread `number` in Codex's `home`, a sign-in folder of KOLONİ's."""
    for rollout in home.glob(CODEX_ROLLOUTS.format(id=number)):
        drop(rollout, home.parent)


def sweep_codex_threads(runtime_root: Path, kept: list, providers: list[str]) -> None:
    """At KOLONİ's start: each thread Codex keeps in a Codex provider's own sign-in folder
    (`providers`: their ids; its rollout file, `CODEX_ROLLOUTS`) that no agent's record names
    (`kept`: their `cli_session`s) is removed. It is one a turn left as KOLONİ was closed in its
    middle, its thread taken off its agent's record (`AgentRunner._cli_session`), or of another
    step's."""
    homes = runtime_root / "cli-homes"  # (limits.CLI_HOMES: limits imports this)
    named = {
        f"-{one.get('id')}" for one in kept if isinstance(one, dict) and one.get("cli") == "codex"
    }
    for provider in providers:
        if (homes / provider).resolve().parent != homes.resolve():
            continue
        for rollout in (homes / provider).glob(CODEX_ROLLOUTS.format(id="*")):
            if not any(rollout.stem.endswith(id_) for id_ in named):
                drop(rollout, homes)


def forget_session(session: dict, runtime_root: Path) -> None:
    """A kept session's transcript gone: one that will not be resumed, or whose conversation is
    deleted. It is done only in a sign-in folder of KOLONİ's: one right inside this runtime's
    `cli-homes` once resolved (`app.llm.limits.cli_home`; as a provider's folder is deleted) - and
    the folder it has of its own there, all of it (`drop_folder`). A Codex thread's rollout file
    there too (`CODEX_ROLLOUTS`). One on the user's own sign-in names no "home": nothing of theirs
    is looked for.
    shortcut: where Claude Code keeps a session (`projects/<folder>/<id>.jsonl`, and
    `file-history/<id>`) is read off its folder layout, not measured; anything else it keeps of one
    stays. Measure live and add them. Codex's index of its threads (a database in its home) may
    still name one: it is not read."""
    homes = runtime_root / "cli-homes"  # (limits.CLI_HOMES: limits imports this)
    if own := session_folder(session, homes):
        drop_folder(own, homes)
    home = Path(str(session.get("home"))).resolve()
    number = str(session.get("id"))
    ours = home.parent == homes.resolve() and FOLDER.fullmatch(home.name)  # (a provider's id)
    if not ours or not SESSION_ID.fullmatch(number):
        return
    home = homes / home.name
    if session.get("cli") == "codex":
        _drop_rollouts(home, number)
        return
    for transcript in home.glob(f"projects/*/{number}.jsonl"):
        drop(transcript, homes)
    drop(home / "file-history" / number, homes)


class NotResumed(OwnStop):
    """The CLI did not go on in the session it was asked to (`_converse`), before it was sent
    anything. Copilot refused session.resume; Codex refused thread/resume, or its thread came back
    other than asked; as a session, Claude Code or Copilot ended before it said or did anything
    (`CliSessionClient._lacks`)."""


class Acted:
    """Whether anything of a resumed run was said or done (`yes`): then no new one is started for
    it, which would do it twice."""

    def __init__(self):
        self.yes = False

    def noted(self, act: Callable[..., Awaitable]) -> Callable[..., Awaitable]:
        """`act`, noting that it was called."""

        async def then(*args):
            self.yes = True
            return await act(*args)

        return then


class SessionLine(dict):
    """An item KOLONİ made (`session_line`): never one a CLI said, whatever it named itself."""


def session_line(tool: str, text: str, failed: bool = False, server: str = "copilot") -> dict:
    """A line on the agent's record of what a CLI (`server`: its command) did with its session, in
    KOLONİ's words: one started anew, one it compacted."""
    return SessionLine(
        type="mcp_tool_call",
        server=server,
        tool=tool,
        arguments={},
        status="failed" if failed else "completed",
        **({"error": {"message": text}} if failed else {}),
        result={"content": [{"type": "text", "text": text}]},
    )


def copilot_compacted(data: dict, hide: Callable[[str], str]) -> dict:
    """Copilot's word that it compacted its session (`session.compaction_complete`) as a line on the
    agent's record: from then on what it knows of the earlier turns is its own summary.
    shortcut: its fields (success, error, pre- and postCompactionTokens) are read off the SDK's
    event types, not seen live - only the event's name is; check them on a live compaction."""
    if data.get("success") is False:
        why = _brief(hide(str(data.get("error") or "no reason given")))
        return session_line("compaction", f"Copilot could not compact its session: {why}", True)
    before, after = (
        count_of(data.get("preCompactionTokens")),
        count_of(data.get("postCompactionTokens")),
    )
    sizes = f" ({before:,} -> {after:,} tokens)" if before is not None and after is not None else ""
    return session_line(
        "compaction",
        f"Copilot compacted its session{sizes}: what it knows of the earlier answers is its own "
        "summary now",
    )
