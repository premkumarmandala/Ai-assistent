"""Windows capture exclusion via SetWindowDisplayAffinity.

This is a *request* to the Desktop Window Manager, not a security boundary.
It hides a window from capture APIs that honour it (GDI, DXGI duplication,
Windows.Graphics.Capture); cameras, capture cards and some drivers ignore it.
"""
import ctypes
import sys
from ctypes import wintypes

WDA_NONE = 0x00
WDA_EXCLUDEFROMCAPTURE = 0x11
MIN_BUILD = 19041  # Windows 10 2004: first build that supports WDA_EXCLUDEFROMCAPTURE

# Capture states shown in the UI
ACTIVE, OFF, UNSUPPORTED, FAILED = "active", "off", "unsupported", "failed"

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
_user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowDisplayAffinity.restype = wintypes.BOOL


def get_affinity(hwnd: int) -> int | None:
    value = wintypes.DWORD()
    if not _user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(value)):
        return None
    return value.value


def set_capture_exclusion(hwnd: int, on: bool) -> tuple[str, str]:
    """Apply or clear exclusion, then read it back. Returns (state, human-readable detail)."""
    build = sys.getwindowsversion().build
    if on and build < MIN_BUILD:
        return UNSUPPORTED, f"Unsupported: needs Windows build {MIN_BUILD}+, this is {build}"

    wanted = WDA_EXCLUDEFROMCAPTURE if on else WDA_NONE
    if not _user32.SetWindowDisplayAffinity(hwnd, wanted):
        err = ctypes.get_last_error()
        return FAILED, f"Failed: SetWindowDisplayAffinity error {err} ({ctypes.FormatError(err).strip()})"

    actual = get_affinity(hwnd)
    if actual != wanted:
        return FAILED, f"Failed: affinity reads back {actual!r}, expected {wanted:#x}"
    if not on:
        return OFF, "Off: window is visible to screen capture"
    return ACTIVE, "Excluded (API confirmed)"
