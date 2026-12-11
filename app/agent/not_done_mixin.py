"""The one-use allowances of a going-on turn the user opened from "Not done this turn"
(`app.nights.not_done`, 0.1.13): each the exact call the judge refused or a read not read - the
same line in the same folder running the same file, the same read of the same file - in that turn
alone, once, and only in place of that refusal (what asks at every level still asks). In memory:
a restart, or the turn's end, leaves none that can match (each is that turn's)."""

import os
from typing import TYPE_CHECKING

from app.agent.ctx import Ctx
from app.db.judge_models import JudgedRead
from app.db.models import Command

if TYPE_CHECKING:
    from app.agent import AgentRunner


def identity(path: str) -> str:
    """Which file a path holds now, by the disk's own number for it ("" where it is not there): a
    file swapped in under the same name - or a link made to elsewhere - is another."""
    try:
        found = os.stat(path)
    except OSError:
        return ""
    return f"{found.st_dev}:{found.st_ino}"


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

    def _allowed_once(self: "AgentRunner", ctx: Ctx, key: tuple) -> bool:
        """Whether `key` (("command", the line, its folder, its file's digest) or ("read", the
        tool, the path it really leads to, `identity`)) was allowed in this very turn and not spent
        yet - spent here, if so, and its line of the list said done."""
        line = self._allowances.get(ctx.run_id, {}).pop(key, None)
        if line is None:
            return False
        kind, record = line.split(":", 1)
        with self._factory() as session:
            if kind == "command" and (row := session.get(Command, record)) is not None:
                row.judged = {**(row.judged or {}), "done": True}
            elif kind == "read" and (read := session.get(JudgedRead, record)) is not None:
                read.said = "done"
            session.commit()
        return True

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
