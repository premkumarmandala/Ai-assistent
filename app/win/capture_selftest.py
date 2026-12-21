"""Pixel-level check that capture exclusion actually works on this machine.

Shows a magenta probe window, grabs the screen (GDI) before and after applying
WDA_EXCLUDEFROMCAPTURE, and checks the probe disappears from the capture.
Covers GDI capture only; Zoom/Meet/Teams must still be checked by hand.
"""
from PySide6.QtCore import QEventLoop, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QWidget

from app.win.capture import ACTIVE, set_capture_exclusion

PASS, FAIL, INCONCLUSIVE = "pass", "fail", "inconclusive"
SIZE = 120
SETTLE_MS = 400  # DWM needs a few frames to compose a change


def _wait(ms: int) -> None:
    loop = QEventLoop()  # keeps the UI responsive while waiting
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _probe_visible(screen, rect: QRect) -> bool:
    origin = screen.geometry().topLeft()
    img = screen.grabWindow(0, rect.x() - origin.x(), rect.y() - origin.y(),
                            rect.width(), rect.height()).toImage()
    w, h = img.width(), img.height()
    points = [(int(w * fx), int(h * fy)) for fx in (0.25, 0.5, 0.75) for fy in (0.25, 0.5, 0.75)]
    # thresholds tolerate window opacity down to ~0.8 blended over any background
    hits = sum(c.red() > 200 and c.blue() > 200 and c.green() < 60
               for c in (img.pixelColor(x, y) for x, y in points))
    return hits >= 7


def run_selftest(opacity: float = 1.0) -> tuple[str, str]:
    screen = QGuiApplication.primaryScreen()
    centre = screen.availableGeometry().center()
    rect = QRect(centre.x() - SIZE // 2, centre.y() - SIZE // 2, SIZE, SIZE)
    if _probe_visible(screen, rect):
        return INCONCLUSIVE, "Inconclusive: screen is already magenta where the probe goes"

    probe = QWidget(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint
                    | Qt.WindowDoesNotAcceptFocus)
    probe.setAttribute(Qt.WA_ShowWithoutActivating)
    pal = probe.palette()
    pal.setColor(QPalette.Window, QColor(255, 0, 255))
    probe.setPalette(pal)
    probe.setAutoFillBackground(True)
    probe.setGeometry(rect)
    probe.setWindowOpacity(opacity)
    try:
        probe.show()
        _wait(SETTLE_MS)
        if not _probe_visible(screen, rect):
            return INCONCLUSIVE, "Inconclusive: probe not seen in baseline capture (covered by another window?)"

        state, detail = set_capture_exclusion(int(probe.winId()), True)
        if state != ACTIVE:
            return FAIL, detail
        _wait(SETTLE_MS)
        if _probe_visible(screen, rect):
            return FAIL, "Failed: API accepted exclusion but the probe still appears in a GDI screen capture"
        return PASS, "Self-test passed (GDI): probe visible before exclusion, absent after"
    finally:
        probe.close()
        probe.deleteLater()
