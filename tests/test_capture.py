"""Needs a real, unlocked Windows desktop session (not headless CI)."""
import pytest
from PySide6.QtWidgets import QWidget

from app.win.capture import ACTIVE, FAILED, OFF, WDA_EXCLUDEFROMCAPTURE, get_affinity, set_capture_exclusion
from app.settings import Settings
from app.ui.overlay import Overlay
from app.win.capture_selftest import PASS, run_selftest


def test_affinity_round_trip(app):
    w = QWidget()
    w.show()
    app.processEvents()
    hwnd = int(w.winId())
    assert set_capture_exclusion(hwnd, True)[0] == ACTIVE
    assert get_affinity(hwnd) == WDA_EXCLUDEFROMCAPTURE
    assert set_capture_exclusion(hwnd, False)[0] == OFF
    assert get_affinity(hwnd) == 0
    w.close()


def test_invalid_window_reports_failure(app):
    state, detail = set_capture_exclusion(0, True)
    assert state == FAILED and "error" in detail


@pytest.mark.parametrize("opacity", [1.0, 0.85])  # 0.85 makes it a layered window
def test_probe_absent_from_screen_capture(app, opacity):
    result, detail = run_selftest(opacity)
    assert result == PASS, detail


def test_overlay_keeps_exclusion_across_flag_change_and_toggle(app, tmp_path):
    overlay = Overlay(Settings(tmp_path / "settings.ini"))
    overlay.show()
    app.processEvents()
    assert overlay.capture_state == ACTIVE
    assert get_affinity(int(overlay.winId())) == WDA_EXCLUDEFROMCAPTURE

    overlay.set_always_on_top(False)  # may recreate the native window
    app.processEvents()
    assert get_affinity(int(overlay.winId())) == WDA_EXCLUDEFROMCAPTURE

    overlay.toggle_compact()
    overlay.toggle_capture_exclusion()
    assert overlay.capture_state == OFF and get_affinity(int(overlay.winId())) == 0
    overlay.toggle_capture_exclusion()
    assert overlay.capture_state == ACTIVE and get_affinity(int(overlay.winId())) == WDA_EXCLUDEFROMCAPTURE
    overlay.close()
