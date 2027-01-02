"""While an answer or an agent is at work, or work waits for its plan to be back, this computer does
not fall asleep by itself: asked of the system's own means, only meanwhile, the screen left alone
and no power setting changed.
What holds it ends with KOLONİ, however that ends: Windows forgets a thread's request with the
thread, `caffeinate` watches our pid, and the child of `systemd-inhibit` reads a pipe that closes
with us.
"""

import asyncio
import ctypes
import logging
import os
import subprocess
import sys
from collections.abc import Callable
from shutil import which

log = logging.getLogger(__name__)

FLAG = "keep_awake"  # a `Flag`: "0" where the user turned it off; on until then
USUAL = True
EVERY = 1.0  # seconds between two looks at whether anything is at work
CONTINUOUS, SYSTEM_REQUIRED = 0x80000000, 0x00000001  # (ES_*: never ES_DISPLAY_REQUIRED)


def _tell_windows(state: int) -> int:
    """SetThreadExecutionState: what stood before, 0 where it is refused. It is the calling
    thread's own: always called on the event loop's."""
    if sys.platform != "win32":
        return 0
    return ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(state))  # pyrefly: ignore[missing-attribute]  # (Windows only)


_start = subprocess.Popen  # (tests stand this and `_tell_windows` in)


def command(platform: str) -> list[str]:
    """What holds a system awake for as long as it runs, where it is not Windows.
    shortcut: `sleep` is there for desktops that suspend an idle computer themselves, and may also
    refuse the user's own Suspend meanwhile; not measured on a Linux desktop - leave `idle` alone
    there if that is seen."""
    if platform == "darwin":
        return ["caffeinate", "-i", "-w", str(os.getpid())]
    why = "--why=Agents are at work"
    return ["systemd-inhibit", "--what=idle:sleep", "--who=KOLONİ", why, "cat"]


class Awake:
    """Holds this computer awake while `at_work` says so and the switch is `on`. `can`: whether
    this system lets it; once refused, not asked again until KOLONİ starts anew."""

    def __init__(self, at_work: Callable[[], bool], on: bool, platform: str = sys.platform):
        self.at_work, self.on, self.platform = at_work, on, platform
        self.can = platform == "win32" or which(command(platform)[0]) is not None
        self.holds = False
        self._child: subprocess.Popen | None = None

    def look(self) -> None:
        """Hold or let go, as it stands now."""
        if self._child is not None and self._child.poll() is not None:
            self.can = False  # (it ended by itself: refused, as with no logind)
        wanted = self.can and self.on and self.at_work()
        if wanted != self.holds:
            self._hold(wanted)

    def _hold(self, on: bool) -> None:
        if self.platform == "win32":
            told = _tell_windows(CONTINUOUS | SYSTEM_REQUIRED if on else CONTINUOUS)
            self.can = self.can and bool(told)
        elif on:
            quiet = subprocess.DEVNULL
            try:
                self._child = _start(
                    command(self.platform), stdin=subprocess.PIPE, stdout=quiet, stderr=quiet
                )
            except OSError:
                self.can = False
        elif self._child is not None:
            with self._child as child:  # (its pipe closed, and waited for)
                child.terminate()
            self._child = None
        self.holds = on and self.can

    async def keep(self) -> None:
        """Look again and again until cancelled, and let go then."""
        try:
            while True:
                try:
                    self.look()
                except Exception:
                    log.exception("keeping this computer awake failed")
                await asyncio.sleep(EVERY)
        finally:
            if self.holds:
                self._hold(False)
