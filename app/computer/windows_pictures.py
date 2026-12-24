"""Pictures of a window or of the screen on Windows: taken, made smaller, written as a PNG."""

import contextlib
import ctypes
import struct
import sys
import zlib
from collections.abc import Callable, Generator
from ctypes import wintypes as w
from dataclasses import dataclass

from app.computer.base import ComputerError, Picture

assert sys.platform == "win32"  # (a type checker for another system reads no further)

from app.computer.windows_calls import BitmapInfo, gdi32, user32  # noqa: E402

MOST_EDGE = 1400  # a picture's longer side


@dataclass
class Frame:
    """Where on the screen a picture is of, and how many of its pixels one of the picture's is."""

    left: int
    top: int
    width: int
    height: int
    scale_x: float = 1.0
    scale_y: float = 1.0

    def point(self, x: float, y: float) -> tuple[int, int]:
        """A pixel of the picture as a point of the screen (its middle)."""
        if not (0 <= x < self.width / self.scale_x and 0 <= y < self.height / self.scale_y):
            raise ComputerError("that point is outside the last picture")
        return (
            self.left + int((x + 0.5) * self.scale_x),
            self.top + int((y + 0.5) * self.scale_y),
        )


def fitted(width: int, height: int) -> tuple[int, int]:
    """A picture's size with its longer side at most MOST_EDGE."""
    most = max(width, height)
    if most <= MOST_EDGE:
        return width, height
    return max(1, width * MOST_EDGE // most), max(1, height * MOST_EDGE // most)


def png(width: int, height: int, pixels: bytes) -> bytes:
    """Windows' pixels (blue, green, red, one unused; rows from the top) as a PNG."""
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]
    row = width * 3
    rows = b"".join(b"\0" + rgb[at : at + row] for at in range(0, len(rgb), row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(rows, 6))
        + chunk(b"IEND", b"")
    )


@contextlib.contextmanager
def _canvas(width: int, height: int) -> Generator[tuple[int, int, int]]:
    """A bitmap of that size to paint on: its device context, the bitmap, and what that context
    held before it (Windows reads a bitmap's pixels only once it is out of every context)."""
    screen = user32.GetDC(None)
    if not screen:
        raise ComputerError("the screen cannot be read now: is it locked?")
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, width, height)
    user32.ReleaseDC(None, screen)
    before = gdi32.SelectObject(memory, bitmap)
    try:
        yield memory, bitmap, before
    finally:
        gdi32.SelectObject(memory, before)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)


def _pixels(memory: int, bitmap: int, width: int, height: int) -> bytes:
    about = BitmapInfo(biSize=40, biWidth=width, biHeight=-height, biPlanes=1, biBitCount=32)
    data = ctypes.create_string_buffer(width * height * 4)
    if not gdi32.GetDIBits(memory, bitmap, 0, height, data, ctypes.byref(about), 0):
        raise ComputerError("the picture could not be read")
    return data.raw


def _screen() -> tuple[int, int, int, int]:
    """All the screens as one: left, top, width, height."""
    left, top, width, height = (user32.GetSystemMetrics(one) for one in (76, 77, 78, 79))
    return left, top, width, height


COPY = 0x00CC0020  # SRCCOPY


NOT_DRAWN = (
    "it is one colour from end to end: the window is empty, or does not draw itself for a picture "
    "while it is behind others. Bring it to the front (computer_window) and look again"
)


def _taken(frame: Frame, paint: Callable[[int], None]) -> tuple[Picture, bool]:
    """What `paint` paints of `frame`, made to fit; and whether it is one colour from end to end."""
    width, height = fitted(frame.width, frame.height)
    with (
        _canvas(frame.width, frame.height) as (full, _, _),
        _canvas(width, height) as (out, bitmap, before),
    ):
        paint(full)
        gdi32.SetStretchBltMode(out, 4)  # HALFTONE
        gdi32.StretchBlt(out, 0, 0, width, height, full, 0, 0, frame.width, frame.height, COPY)
        gdi32.SelectObject(out, before)
        pixels = _pixels(out, bitmap, width, height)
    plain = pixels == pixels[:4] * (width * height)
    return Picture(png(width, height, pixels), width, height), plain


def _paint_window(dc: int, window: int, frame: Frame) -> None:
    """The window's own picture of itself, covered or not."""
    rect = w.RECT()
    user32.GetWindowRect(window, ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return
    with _canvas(width, height) as (whole, _, _):
        user32.PrintWindow(window, whole, 2)  # PW_RENDERFULLCONTENT: what the card draws too
        gdi32.BitBlt(
            *(dc, 0, 0, frame.width, frame.height),
            *(whole, frame.left - rect.left, frame.top - rect.top, COPY),
        )


def _black(dc: int, area: tuple[int, ...], over: list[tuple[int, ...]]) -> None:
    """An area painted black, but where a window in front of it (`over`) shows."""
    left = gdi32.CreateRectRgn(*area)
    for one in over:
        cut = gdi32.CreateRectRgn(*one)
        gdi32.CombineRgn(left, left, cut, 4)  # RGN_DIFF
        gdi32.DeleteObject(cut)
    gdi32.FillRgn(dc, left, gdi32.GetStockObject(4))  # BLACK_BRUSH
    gdi32.DeleteObject(left)
