"""What of Windows itself the computer's module calls (`windows`, `glow_windows`): the DLLs, the
structures, and what each call takes and gives. Nothing here calls any of it."""

import ctypes
import sys
from ctypes import wintypes as w

assert sys.platform == "win32"  # (a type checker for another system reads no further)

user32 = ctypes.WinDLL("user32", use_last_error=True)  # pyrefly: ignore[missing-attribute]  # (Windows only)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)  # pyrefly: ignore[missing-attribute]  # (Windows only)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # pyrefly: ignore[missing-attribute]  # (Windows only)
dwmapi = ctypes.WinDLL("dwmapi")  # pyrefly: ignore[missing-attribute]  # (Windows only)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)  # pyrefly: ignore[missing-attribute]  # (Windows only)


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", w.LONG),
        ("dy", w.LONG),
        ("mouseData", w.DWORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KeyInput(ctypes.Structure):
    _fields_ = [
        ("wVk", w.WORD),
        ("wScan", w.WORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _Either(ctypes.Union):
    _fields_ = [("mi", MouseInput), ("ki", KeyInput)]


class Input(ctypes.Structure):
    """Windows' INPUT."""

    _anonymous_ = ("either",)
    _fields_ = [("type", w.DWORD), ("either", _Either)]


class LastInput(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]


class GuiThread(ctypes.Structure):
    """Windows' GUITHREADINFO."""

    _fields_ = [
        ("cbSize", w.DWORD),
        ("flags", w.DWORD),
        ("hwndActive", w.HWND),
        ("hwndFocus", w.HWND),
        ("hwndCapture", w.HWND),
        ("hwndMenuOwner", w.HWND),
        ("hwndMoveSize", w.HWND),
        ("hwndCaret", w.HWND),
        ("rcCaret", w.RECT),
    ]


class BitmapInfo(ctypes.Structure):
    """Windows' BITMAPINFOHEADER, with room for the colours it may be followed by."""

    _fields_ = [
        ("biSize", w.DWORD),
        ("biWidth", w.LONG),
        ("biHeight", w.LONG),
        ("biPlanes", w.WORD),
        ("biBitCount", w.WORD),
        ("biCompression", w.DWORD),
        ("biSizeImage", w.DWORD),
        ("biXPelsPerMeter", w.LONG),
        ("biYPelsPerMeter", w.LONG),
        ("biClrUsed", w.DWORD),
        ("biClrImportant", w.DWORD),
        ("colours", w.DWORD * 3),
    ]


class ProcessEntry(ctypes.Structure):
    """Windows' PROCESSENTRY32W."""

    _fields_ = [
        ("dwSize", w.DWORD),
        ("cntUsage", w.DWORD),
        ("th32ProcessID", w.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", w.DWORD),
        ("cntThreads", w.DWORD),
        ("th32ParentProcessID", w.DWORD),
        ("pcPriClassBase", w.LONG),
        ("dwFlags", w.DWORD),
        ("szExeFile", w.WCHAR * 260),
    ]


class ShellExecute(ctypes.Structure):
    """Windows' SHELLEXECUTEINFOW."""

    _fields_ = [
        ("cbSize", w.DWORD),
        ("fMask", w.ULONG),
        ("hwnd", w.HWND),
        ("lpVerb", w.LPCWSTR),
        ("lpFile", w.LPCWSTR),
        ("lpParameters", w.LPCWSTR),
        ("lpDirectory", w.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", w.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", w.LPCWSTR),
        ("hkeyClass", w.HKEY),
        ("dwHotKey", w.DWORD),
        ("hIcon", w.HANDLE),
        ("hProcess", w.HANDLE),
    ]


EACH_WINDOW = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)  # pyrefly: ignore[missing-attribute]  # (Windows only)
_RECT = ctypes.POINTER(w.RECT)
_INT = ctypes.c_int

# Every call that takes or gives a handle is told so: ctypes would cut one to 32 bits.
for _dll, _name, _gives, _takes in (
    (user32, "EnumWindows", w.BOOL, (EACH_WINDOW, w.LPARAM)),
    (user32, "FindWindowExW", w.HWND, (w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR)),
    (user32, "IsWindow", w.BOOL, (w.HWND,)),
    (user32, "IsWindowVisible", w.BOOL, (w.HWND,)),
    (user32, "IsIconic", w.BOOL, (w.HWND,)),
    (user32, "IsZoomed", w.BOOL, (w.HWND,)),
    (user32, "IsHungAppWindow", w.BOOL, (w.HWND,)),
    (user32, "GetWindowTextW", _INT, (w.HWND, w.LPWSTR, _INT)),
    (user32, "GetClassNameW", _INT, (w.HWND, w.LPWSTR, _INT)),
    (user32, "GetWindowLongW", w.LONG, (w.HWND, _INT)),
    (user32, "GetWindowRect", w.BOOL, (w.HWND, _RECT)),
    (user32, "GetWindowThreadProcessId", w.DWORD, (w.HWND, ctypes.POINTER(w.DWORD))),
    (user32, "GetGUIThreadInfo", w.BOOL, (w.DWORD, ctypes.POINTER(GuiThread))),
    (user32, "GetForegroundWindow", w.HWND, ()),
    (user32, "SetForegroundWindow", w.BOOL, (w.HWND,)),
    (user32, "BringWindowToTop", w.BOOL, (w.HWND,)),
    (user32, "AttachThreadInput", w.BOOL, (w.DWORD, w.DWORD, w.BOOL)),
    (user32, "ShowWindow", w.BOOL, (w.HWND, _INT)),
    (user32, "PostMessageW", w.BOOL, (w.HWND, w.UINT, w.WPARAM, w.LPARAM)),
    (user32, "MoveWindow", w.BOOL, (w.HWND, _INT, _INT, _INT, _INT, w.BOOL)),
    (user32, "GetAncestor", w.HWND, (w.HWND, w.UINT)),
    (user32, "WindowFromPoint", w.HWND, (w.POINT,)),
    (user32, "GetCursorPos", w.BOOL, (ctypes.POINTER(w.POINT),)),
    (user32, "SetCursorPos", w.BOOL, (_INT, _INT)),
    (user32, "GetSystemMetrics", _INT, (_INT,)),
    (user32, "GetDC", w.HDC, (w.HWND,)),
    (user32, "ReleaseDC", _INT, (w.HWND, w.HDC)),
    (user32, "PrintWindow", w.BOOL, (w.HWND, w.HDC, w.UINT)),
    (user32, "SendInput", w.UINT, (w.UINT, ctypes.POINTER(Input), _INT)),
    (user32, "MapVirtualKeyW", w.UINT, (w.UINT, w.UINT)),
    (user32, "VkKeyScanW", ctypes.c_short, (w.WCHAR,)),
    (user32, "GetAsyncKeyState", ctypes.c_short, (_INT,)),
    (user32, "GetLastInputInfo", w.BOOL, (ctypes.POINTER(LastInput),)),
    (user32, "SetProcessDpiAwarenessContext", w.BOOL, (ctypes.c_void_p,)),
    (gdi32, "CreateCompatibleDC", w.HDC, (w.HDC,)),
    (gdi32, "CreateCompatibleBitmap", w.HBITMAP, (w.HDC, _INT, _INT)),
    (gdi32, "SelectObject", w.HGDIOBJ, (w.HDC, w.HGDIOBJ)),
    (gdi32, "DeleteObject", w.BOOL, (w.HGDIOBJ,)),
    (gdi32, "DeleteDC", w.BOOL, (w.HDC,)),
    (gdi32, "BitBlt", w.BOOL, (w.HDC, _INT, _INT, _INT, _INT, w.HDC, _INT, _INT, w.DWORD)),
    (
        gdi32,
        "StretchBlt",
        w.BOOL,
        (w.HDC, _INT, _INT, _INT, _INT, w.HDC, _INT, _INT, _INT, _INT, w.DWORD),
    ),
    (gdi32, "SetStretchBltMode", _INT, (w.HDC, _INT)),
    (
        gdi32,
        "GetDIBits",
        _INT,
        (w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.POINTER(BitmapInfo), w.UINT),
    ),
    (gdi32, "CreateRectRgn", w.HRGN, (_INT, _INT, _INT, _INT)),
    (gdi32, "CombineRgn", _INT, (w.HRGN, w.HRGN, w.HRGN, _INT)),
    (gdi32, "FillRgn", w.BOOL, (w.HDC, w.HRGN, w.HBRUSH)),
    (gdi32, "GetStockObject", w.HGDIOBJ, (_INT,)),
    (dwmapi, "DwmGetWindowAttribute", w.LONG, (w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD)),
    (kernel32, "OpenProcess", w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)),
    (kernel32, "CloseHandle", w.BOOL, (w.HANDLE,)),
    (
        *(kernel32, "GetApplicationUserModelId", w.LONG),
        (w.HANDLE, ctypes.POINTER(w.UINT), w.LPWSTR),
    ),
    (
        kernel32,
        "QueryFullProcessImageNameW",
        w.BOOL,
        (w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)),
    ),
    (kernel32, "GetProcessTimes", w.BOOL, (w.HANDLE, *[ctypes.POINTER(w.FILETIME)] * 4)),
    (kernel32, "GetProcessId", w.DWORD, (w.HANDLE,)),
    (kernel32, "WaitForSingleObject", w.DWORD, (w.HANDLE, w.DWORD)),
    (kernel32, "GetTickCount", w.DWORD, ()),
    (kernel32, "GetCurrentThreadId", w.DWORD, ()),
    (kernel32, "GetCurrentProcessId", w.DWORD, ()),
    (kernel32, "CreateToolhelp32Snapshot", w.HANDLE, (w.DWORD, w.DWORD)),
    (kernel32, "Process32FirstW", w.BOOL, (w.HANDLE, ctypes.POINTER(ProcessEntry))),
    (kernel32, "Process32NextW", w.BOOL, (w.HANDLE, ctypes.POINTER(ProcessEntry))),
    (shell32, "ShellExecuteExW", w.BOOL, (ctypes.POINTER(ShellExecute),)),
):
    _call = getattr(_dll, _name)
    _call.restype, _call.argtypes = _gives, _takes
