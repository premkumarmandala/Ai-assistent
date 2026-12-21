import ctypes
import time

import pytest

from app.win.hotkeys import MOD_ALT, MOD_CONTROL, MOD_SHIFT, HotkeyManager, parse_hotkey

# Unusual combos so the tests don't collide with real shortcuts
TEST_COMBO, TEST_COMBO_VKS = "Ctrl+Alt+Shift+F13", (0x11, 0x12, 0x10, 0x7C)
KEYEVENTF_KEYUP = 0x2


def test_parse_valid():
    assert parse_hotkey("Ctrl+Alt+H") == (MOD_CONTROL | MOD_ALT, ord("H"))
    assert parse_hotkey(" ctrl + shift + 5 ") == (MOD_CONTROL | MOD_SHIFT, ord("5"))
    assert parse_hotkey("Alt+F13") == (MOD_ALT, 0x7C)
    assert parse_hotkey("Ctrl+F") == (MOD_CONTROL, ord("F"))


@pytest.mark.parametrize("bad", ["", "H", "Ctrl+", "Ctrl+Alt", "Hyper+H", "Ctrl+F25", "Ctrl+é", "Ctrl++H"])
def test_parse_invalid(bad):
    with pytest.raises(ValueError):
        parse_hotkey(bad)


def test_registered_hotkey_fires(app):
    mgr = HotkeyManager()
    app.installNativeEventFilter(mgr)
    fired = []
    try:
        assert mgr.register(TEST_COMBO, lambda: fired.append(True)) is None
        for vk in TEST_COMBO_VKS:
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        for vk in reversed(TEST_COMBO_VKS):
            ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        deadline = time.monotonic() + 2
        while not fired and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert fired, "WM_HOTKEY never reached the callback"
    finally:
        mgr.unregister_all()
        app.removeNativeEventFilter(mgr)


def test_conflict_is_reported(app):
    first, second = HotkeyManager(), HotkeyManager()
    try:
        assert first.register("Ctrl+Alt+Shift+F14", lambda: None) is None
        error = second.register("Ctrl+Alt+Shift+F14", lambda: None)
        assert error and "already in use" in error
    finally:
        first.unregister_all()


def test_invalid_text_is_reported_not_raised(app):
    assert "Invalid hotkey" in HotkeyManager().register("H", lambda: None)
