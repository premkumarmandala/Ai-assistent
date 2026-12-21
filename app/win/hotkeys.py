"""System-wide hotkeys via Win32 RegisterHotKey, delivered through Qt's native event filter."""
import ctypes
import itertools
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QTimer

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY = 0x0312
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

_MODS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}
_NAMED_KEYS = {"space": 0x20, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
               "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "insert": 0x2D}

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL

_ids = itertools.count(1)  # ids are per thread, so share one counter across managers


def parse_hotkey(text: str) -> tuple[int, int]:
    """'Ctrl+Alt+H' -> (modifier mask, virtual-key code). Requires at least one modifier."""
    parts = [p.strip().lower() for p in text.split("+")]
    if len(parts) < 2 or not all(parts):
        raise ValueError(f"Invalid hotkey {text!r}: use a form like Ctrl+Alt+H")
    *mods, key = parts
    mask = 0
    for m in mods:
        if m not in _MODS:
            raise ValueError(f"Unknown modifier {m!r} in {text!r} (use Ctrl, Alt, Shift, Win)")
        mask |= _MODS[m]
    if len(key) == 1 and key.isascii() and key.isalnum():
        vk = ord(key.upper())
    elif key[0] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x6F + int(key[1:])
    elif key in _NAMED_KEYS:
        vk = _NAMED_KEYS[key]
    else:
        raise ValueError(f"Unknown key {key!r} in {text!r}")
    return mask, vk


class HotkeyManager(QAbstractNativeEventFilter):
    """Install with app.installNativeEventFilter(manager) and keep a reference to it."""

    def __init__(self):
        super().__init__()
        self._callbacks = {}

    def register(self, text: str, callback) -> str | None:
        """Returns None on success, otherwise a message to show the user."""
        try:
            mods, vk = parse_hotkey(text)
        except ValueError as e:
            return str(e)
        hk_id = next(_ids)
        # hwnd=NULL: WM_HOTKEY goes to the thread queue, so Qt recreating windows can't break it
        if not _user32.RegisterHotKey(None, hk_id, mods | MOD_NOREPEAT, vk):
            err = ctypes.get_last_error()
            if err == ERROR_HOTKEY_ALREADY_REGISTERED:
                return f"{text} is already in use (by another app or another shortcut here)"
            return f"{text}: RegisterHotKey error {err} ({ctypes.FormatError(err).strip()})"
        self._callbacks[hk_id] = callback
        return None

    def unregister_all(self) -> None:
        for hk_id in self._callbacks:
            _user32.UnregisterHotKey(None, hk_id)
        self._callbacks.clear()

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam in self._callbacks:
                QTimer.singleShot(0, self._callbacks[msg.wParam])  # don't run UI code inside the filter
                return True, 0
        return False, 0
