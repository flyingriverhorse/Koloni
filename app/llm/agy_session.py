"""agy as one session per agent, with KOLONİ's tools only (0.2.1's `k-cli-mod-4`), as the other
CLIs' sessions are: KOLONİ's judge and levels hold for what it does, each of its tools being
KOLONİ's.

Its own tools cannot be taken off its list (its `init` names them all the same, and an agent of its
own without them did not start: 1.6.2, 22 Dec 2026), so KOLONİ's hook refuses each one, and only
what is KOLONİ's goes through: `call_mcp_tool` to KOLONİ's server, by a rule for each tool it is
offered. Measured so through KOLONİ (gemini-helium-low): it used KOLONİ's tools alone, and it obeys
a refusal by the hook and goes on. A tool of its own that runs unasked stops it
(`AgyClient._heard`).
shortcut: a long session is not measured; look at one before the "experimental" mark goes."""

import logging
import shutil
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path

from app.llm.agy_home import Talk
from app.llm.kept_sessions import NotResumed
from app.llm.model_agy import DEFINED_IN, AgyClient, _user_line
from app.llm.model_client import OwnStop
from app.llm.model_session import (
    SERVER,
    CallTool,
    OnLine,
    SessionResult,
    _unsaid,
    build_session_prompt,
)

log = logging.getLogger(__name__)

RULES = """You are an agent that another program, KOLONİ, runs. The input is a JSON
document with "instructions" (who you are and how to work) and "conversation" (everything so
far, oldest first). Carry on from the end of the conversation: do what the last user message
asks.

Your only tools are the ones of the "koloni" MCP server, which the instructions and the
conversation name; call them through call_mcp_tool.{definitions} For anything else your own tools -
to read, write, search, run commands, open pages or start agents - are switched off here: each is
refused, and that is expected. A tool result that says the user declined something is their
decision, not an error to work around.

The folder you are started in is a temporary one of KOLONİ's, not the project: the project
folder is the one the instructions name.

When the work is done, close as the instructions say."""


class AgySessionClient(AgyClient):
    """agy run for one agent's whole turn with KOLONİ's tools as its only tools."""

    native = False
    session = True
    sandboxed = True  # (nothing of its own writes)

    def __init__(self, executable=None, model=None, timeout: float = 900.0, **more):
        super().__init__(executable, model, timeout, reads=False, **more)
        self.asks = False

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None, effort=None):
        """Always raises OwnStop: a session client runs a whole session, not one step."""
        raise OwnStop(f"{self.label} runs as a session, not step by step")

    def _input(
        self,
        messages: list[dict],
        root: str | None,
        own: frozenset[str] = frozenset(),
        read_only: bool = False,
        home: Path | None = None,
        more: tuple[str, ...] = (),
    ) -> str:
        folder = home and home / ".gemini" / "antigravity-cli" / "mcp" / SERVER
        rules = RULES.format(definitions=DEFINED_IN.format(folder=folder) if folder and own else "")
        return _user_line(build_session_prompt(messages, "\n\n".join((rules, *more))))

    async def run_session(
        self,
        model_id: str,
        messages: list[dict],
        tools: list[dict] | None,
        call_tool: CallTool,
        on_text: Callable[[str], Awaitable[None]],
        on_message: Callable[[object], None] | None = None,
        effort: str | None = None,
        on_live: Callable[[dict], None] | None = None,
        on_line: OnLine = _unsaid,
        session: dict | None = None,
        keep: tuple[str, str] | None = None,
    ) -> SessionResult:
        """As `CliSessionClient.run_session`: `run_native`'s run, its hook refusing its own tools.
        Each tool call is a step of its own (`on_message` is not told), and nothing is said live."""

        async def on_item(phase: str, item: dict) -> None:
            # shortcut: a refusal is in the log and the raw stream, not on the agent's record (as
            # Codex's session); record it if it is missed there.
            if item.get("status") == "declined":
                log.info("agy as a session: refused its own %s", item.get("tool"))

        async def run(sent: list[dict], home: Path, talk: Talk) -> SessionResult:
            # (By its home's name: one kept is started in the same folder each time.)
            workdir = Path(tempfile.gettempdir(), f"koloni-cli-{home.name}")
            shutil.rmtree(workdir, ignore_errors=True)
            try:
                workdir.mkdir(mode=0o700)
            except FileExistsError:  # (a program still holds it: a new one has a folder of its own)
                raise NotResumed(f"its folder {workdir} could not be cleared") from None
            try:
                return await self._run_in(
                    sent,
                    home,
                    talk,
                    tools,
                    str(workdir),
                    call_tool,
                    on_text,
                    on_item,
                    effort=effort,
                )
            finally:
                shutil.rmtree(workdir, ignore_errors=True)

        # shortcut: a picture is told of, not shown (agy takes none: `IMAGE_CLIS`).
        under = None
        if keep is not None and self.resumes:
            root, level = keep
            under = self._under(model_id, root, (), (), (), level)
        return await self._kept_or_once(run, messages, session, under, on_line)
