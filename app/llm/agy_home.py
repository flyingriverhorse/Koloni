"""The home of KOLONİ's an agy conversation is kept in, for its agent's next answer to go on in.

Measured on 1.6.2 and 1.6.4, 26 Dec 2026: `--conversation <id>` in a new process with the same home
remembers the one before (1.6.4: with what is left of it here, too); its usage was that run's own,
most of it from the cache. agy keeps a conversation in
`.gemini/antigravity-cli/conversations/<id>.db`: whole in that one file where agy left by itself,
part of it in a write-ahead file beside it where it was ended.

Between two runs a home holds agy's conversation and nothing else (`pruned`): each run is given its
hook, the door's key, its MCP server and its rules anew, so what an earlier run - or a command of
its - left or changed there never reaches the next one, and no log line of an earlier run is taken
for this one's.
shortcut: how agy fits a long conversation into its model's window is not measured (KOLONİ compacts
none that is kept); look at one that fills it."""

import asyncio
import contextlib
import os
import shutil
from pathlib import Path

from app import git
from app.llm.kept_sessions import Acted, NotResumed
from app.workspace import has_other_names
from app.workspace.project_view import _is_link

# What of `.gemini/antigravity-cli` it goes on with; it makes the rest anew in an empty home.
# (It went on with these alone, 1.6.4. name -> whether it is a folder)
KEPT = {
    "conversations": True,
    "conversation_summaries.db": False,
    "conversation_summaries.db-shm": False,
    "conversation_summaries.db-wal": False,
    "brain": True,
    "media_cas": True,
    "installation_id": False,
}
# How long agy is given to leave by itself once its answer is in and its stdin is closed.
LEAVES_SECONDS = 5.0


def _only(folder: Path, names: dict[str, bool]) -> None:
    """Remove all in `folder` but `names` (each a folder or a file: `KEPT`), and any of those that
    leads elsewhere."""
    for one in folder.iterdir() if folder.is_dir() else ():
        if _is_link(one):
            one.unlink()  # (the link, a junction too: never what it leads to)
        elif one.is_dir() is not names.get(one.name):
            shutil.rmtree(one) if one.is_dir() else one.unlink()


def pruned(home: Path) -> bool:
    """Bring a kept home back to agy's conversation alone. False where that cannot be done: it is
    then not gone on in, nor kept."""
    try:
        _only(home, {".gemini": True})
        _only(home / ".gemini", {"antigravity-cli": True})
        own = home / ".gemini" / "antigravity-cli"
        _only(own, KEPT)
        for folder, inside, files in os.walk(own):
            for name in (*inside, *files):
                # (a file with another name elsewhere is another's too: a hard link)
                if _is_link(one := Path(folder, name)) or has_other_names(one):
                    one.unlink()
    except OSError:
        return False
    return True


class Talk(Acted):
    """The conversation of one run. `asked`: the one it is to go on in; `id`: the one it is in, as
    its stream says; `kept`: it is kept for the next answer; `whole`: agy left by itself after its
    answer, so that all of it is in its file."""

    def __init__(self, asked: str | None = None, kept: bool = False) -> None:
        super().__init__()
        self.asked, self.kept = asked, kept
        self.id: str | None = None
        self.whole = False

    def heard(self, conversation: object) -> None:
        """What its stream says it is in. Another than asked is not gone on in."""
        if self.id is None and isinstance(conversation, str) and conversation:
            if self.asked not in (None, conversation):
                raise NotResumed("it answered in another conversation")
            self.id = conversation

    async def left(self, process: asyncio.subprocess.Process) -> None:
        """Let agy leave by itself, its answer in: one that had to be ended may not have all of
        the conversation in its file."""
        if process.stdin is not None:
            process.stdin.close()
        for _ in range(int(LEAVES_SECONDS / 0.05)):
            if process.returncode is not None:
                self.whole = True
                return
            await asyncio.sleep(0.05)


def git_identity(root: Path) -> dict[str, str]:
    """The user's name and e-mail for git in the project, each where only their own ~/.gitconfig
    says it: agy's commands have this home as theirs, and its sandbox opens no other. Those two
    alone: that file may hold a token, or name a program git would run."""
    given = {}
    with contextlib.suppress(git.Refused, OSError):
        program, _folder = git.repository(root)
        for key in ("name", "email"):
            asked = ("--get", f"user.{key}")
            if git._in(root, program, "config", "--local", *asked)[0] == 0:
                continue  # (the repository's own: agy's git reads it)
            value = git._in(root, program, "config", *asked)[1].decode("utf-8", "replace").strip()
            if value:
                given |= {f"GIT_{by}_{key.upper()}": value for by in ("AUTHOR", "COMMITTER")}
    return given
