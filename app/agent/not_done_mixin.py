"""What a read outside not read keeps on record (`JudgedRead.unread`, `identity`). The user's
one-use Allow of "Not done this turn" (0.1.13) is gone in 0.2.1, as in a Claude Code session: a
refused call is told to the agent, the answer says what was not done, and the user asks again in
words."""

import hashlib
import os
import stat
import uuid
from typing import TYPE_CHECKING

from app.agent.ctx import Ctx
from app.db.judge_models import JudgedRead
from app.workspace import MAX_READ_BYTES

if TYPE_CHECKING:
    from app.agent import AgentRunner


# What `identity` gives where no allowance may match: new at each call, never a digest.
NONE_PREFIX = "none:"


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
    """The part of `AgentRunner` that keeps a read not read on record."""

    # shortcut: `OutsideMixin._read_allowed` (another branch's file now) still asks these; nothing
    # gives an allowance since 0.2.1 - delete both with that call once that branch is in.
    @property
    def _allowances(self: "AgentRunner") -> dict[str, dict[tuple, str]]:
        """No allowance is ever given (0.2.1): always empty."""
        return {}

    def _allowed_once(self: "AgentRunner", ctx: Ctx, key: tuple) -> dict | bool:
        """No call is ever allowed once (0.2.1). (Its old type kept: its caller casts it.)"""
        del ctx, key
        return False

    def _not_read_kept(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, real: str, why: str
    ) -> None:
        """A read outside not read (why: `NOT_READ_WHY`'s key), on record, with which
        file it was (`identity`)."""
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
        """An allowed read, done: on record as the user's (its why "allowed by you"). Never reached
        since 0.2.1 (`_allowances` is empty); an old record's why still reads so."""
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
