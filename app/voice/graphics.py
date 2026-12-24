"""Whisper on the graphics card: KOLONİ's own library around whisper.cpp (`app/voice/card`), called
in the speech models' process, and whether this computer has a card that goes without asking."""

import contextlib
import ctypes
import itertools
import os
import sys
from array import array
from collections.abc import Callable
from functools import cache
from pathlib import Path

from app.voice.ear import RATE

MODEL = "ggml-large-v3-turbo-q5_0.bin"
LIBRARY = {"win32": "koloni-card.dll", "darwin": "libkoloni-card.dylib"}
# Windows' list of display adapters, in its registry.
_DISPLAYS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
# LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32: what the library needs is looked
# for beside it and in Windows' own folder, never on PATH.
_WHERE = 0x100 | 0x800


@cache
def nvidia() -> bool:
    """Whether Windows knows an NVIDIA card. Read once from its registry: no program is run."""
    # shortcut: a card taken out may still be listed; then the library takes the best one there is
    if sys.platform != "win32":
        return False
    import winreg

    with (
        contextlib.suppress(OSError),  # (the end of the list)
        winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAYS) as displays,  # pyrefly: ignore[missing-attribute]  # (Windows only)
    ):
        for at in itertools.count():
            name = winreg.EnumKey(displays, at)  # pyrefly: ignore[missing-attribute]  # (Windows only)
            with contextlib.suppress(OSError), winreg.OpenKey(displays, name) as one:  # pyrefly: ignore[missing-attribute]  # (Windows only)
                if "ven_10de" in str(winreg.QueryValueEx(one, "MatchingDeviceId")[0]).lower():  # pyrefly: ignore[missing-attribute]  # (Windows only)
                    return True
    return False


def automatic(system: str = sys.platform) -> bool:
    """Whether Automatic takes the card: on Windows an NVIDIA one, on a Mac its own."""
    return system == "darwin" or nvidia()


class Card:
    """The library and the model in `folder`, on the card called `name`. Raises OSError where they
    cannot be used."""

    def __init__(
        self, folder: Path, system: str = sys.platform, load: Callable = ctypes.CDLL
    ) -> None:
        wide = system == "win32"
        library = load(str(folder / LIBRARY[system]), winmode=_WHERE)
        opens, self._hears = library.koloni_open, library.koloni_hear
        opens.restype = ctypes.c_void_p
        opens.argtypes = [
            ctypes.c_wchar_p if wide else ctypes.c_char_p,
            ctypes.c_char_p,
            ctypes.c_int,
        ]
        self._hears.restype = ctypes.c_int
        self._hears.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int,
            *(ctypes.c_char_p, ctypes.c_char_p),
            *(ctypes.c_char_p, ctypes.c_int),
            *(ctypes.c_char_p, ctypes.c_int),
        ]
        model, told = folder / MODEL, ctypes.create_string_buffer(256)
        self._ear = opens(str(model) if wide else os.fsencode(model), told, len(told))
        self.name = told.value.decode("utf-8", "replace").strip()
        if not self._ear:
            raise OSError(self.name)
        # A second of silence: the first time, a card needs some seconds to get ready.
        self.hear(array("f", bytes(4 * RATE)), "tr")

    def hear(self, sound, language: str, prompt: str = "") -> tuple[str, str]:
        """What `sound` (32-bit floats, one after the other) says, and its language; `language`
        "" is found out. `prompt`: words that may be in it."""
        found, text = ctypes.create_string_buffer(16), ctypes.create_string_buffer(16 * 1024)
        failed = self._hears(
            self._ear,
            (ctypes.c_float * len(sound)).from_buffer_copy(sound),
            len(sound),
            language.encode(),
            prompt.encode(),
            found,
            len(found),
            text,
            len(text),
        )
        said = text.value.decode("utf-8", "replace").strip()
        if failed:
            raise OSError(said)
        return said, found.value.decode("utf-8", "replace")
