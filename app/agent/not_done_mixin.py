"""The one-use allowances of a going-on turn the user opened from "Not done this turn"
(`app.nights.not_done`, 0.1.13): each the exact call the judge refused or a read not read - the
same line in the same folder running the same file, the same read of the same file - in that turn
alone, once, and only in place of that refusal (what asks at every level still asks). In memory:
a restart, or the turn's end, leaves none that can match (each is that turn's)."""

import contextvars
import hashlib
import os
import stat
import uuid
from typing import TYPE_CHECKING

from app.agent.ctx import Ctx
from app.db.judge_models import JudgedRead
from app.db.models import Command
from app.workspace import MAX_READ_BYTES

if TYPE_CHECKING:
    from app.agent import AgentRunner


# What `identity` gives where no allowance may match: new at each call, never a digest.
NONE_PREFIX = "none:"
# A call of KOLONİ's own tools made inside one of a CLI's own sub-agents (`Watch.koloni_under`),
# run under its Lead's ctx (depth 0): it never spends the Lead's allowance (`_allowed_once`).
UNDER_A_CLIS_OWN: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "under_a_clis_own", default=False
)


def identity(path: str) -> str:
    """What a path holds now, by its content: a folder "folder"; a file the digest of its bytes,
    read in pieces, where the read tool would take it (`MAX_READ_BYTES` at most) - else, or where
    it cannot be read, a word new at each call (`NONE_PREFIX`): no allowance can match it. A file
    rewritten in place, or another put under its name (a disk's own number for it may be reused),
    is another; a link made to elsewhere leads elsewhere (the key holds the real path too). Not
    a plain file (a pipe, a device, a link) is never opened - opening a pipe would wait for a
    writer. Blocking: run it off the event loop."""
    try:
        found = os.lstat(path)  # (never opened before it is known to be a plain file)
        if stat.S_ISDIR(found.st_mode):
            return "folder"
        if not stat.S_ISREG(found.st_mode) or found.st_size > MAX_READ_BYTES:
            return NONE_PREFIX + uuid.uuid4().hex  # (a pipe, a device, a link, too large)
        digest = hashlib.sha256()
        with open(path, "rb") as file:
            digest.update(file.read(MAX_READ_BYTES + 1))  # (bounded: one grown meanwhile too)
    except OSError:
        return NONE_PREFIX + uuid.uuid4().hex
    return digest.hexdigest()


class NotDoneMixin:
    """The part of `AgentRunner` that keeps and spends the user's one-use allowances."""

    @property
    def _allowances(self: "AgentRunner") -> dict[str, dict[tuple, str]]:
        """By the going-on turn's run id: what the user allowed in it and not spent yet - each its
        key (`not_done.Line.key`) and the line of the list it came from."""
        return vars(self).setdefault("_not_done_allowed", {})

    def allow_once(self: "AgentRunner", run_id: str, allowed: dict[tuple, str]) -> None:
        """The user allowed these for turn `run_id`, once each."""
        self._allowances.setdefault(run_id, {}).update(allowed)

    def _allowed_once(self: "AgentRunner", ctx: Ctx, key: tuple) -> dict | bool:
        """Whether `key` (("command", the line, its folder, its file's digest) or ("read", the
        tool, the path it really leads to, `identity`)) was allowed in this very turn and not spent
        yet - spent here, if so, and its line of the list said done. Only by the going-on turn's
        Lead (the agent given KOLONİ's "the user allows these now"): never by a sub-agent - one of
        KOLONİ's (`depth`) or a CLI's own calling KOLONİ's tools (`UNDER_A_CLIS_OWN`). A command's:
        its refused record (what the judge saw - a harm's pin, `on_disk`), True where none is."""
        if ctx.depth or UNDER_A_CLIS_OWN.get():
            return False
        line = self._allowances.get(ctx.run_id, {}).pop(key, None)
        if line is None:
            return False
        kind, record = line.split(":", 1)
        judged: dict | bool = True
        with self._factory() as session:
            if kind == "command" and (row := session.get(Command, record)) is not None:
                row.judged = judged = {**(row.judged or {}), "done": True}
            elif kind == "read" and (read := session.get(JudgedRead, record)) is not None:
                read.said = "done"
            session.commit()
        return judged

    def _not_read_kept(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, real: str, why: str
    ) -> None:
        """A read outside not read (why: `NOT_READ_WHY`'s key), on record for the turn's list, with
        which file it was (`identity`)."""
        with self._factory() as session:
            session.add(
                JudgedRead(
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    tool_call_id=call_id,
                    action=name,
                    path=real,
                    why="",
                    model="",
                    unread=why,
                    target=identity(real),
                )
            )
            session.commit()

    def _read_allowed_kept(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, real: str
    ) -> None:
        """An allowed read, done: on record as the user's (its why "allowed by you")."""
        with self._factory() as session:
            session.add(
                JudgedRead(
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    tool_call_id=call_id,
                    action=name,
                    path=real,
                    why="allowed by you",
                    model="",
                )
            )
            session.commit()
