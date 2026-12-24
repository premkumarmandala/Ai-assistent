"""Entry point: python -m app.main"""
import ctypes
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QLockFile, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from app.ai.assistant import Assistant
from app.audio.pipeline import LOADING, LiveTranscriber
from app.history.recorder import MeetingRecorder
from app.history.store import MeetingStore
from app.kb.embedder import Embedder
from app.kb.store import KnowledgeBase
from app.settings import APP_NAME, HISTORY_PATH, KB_PATH, LOG_DIR, MODELS_DIR, Settings
from app.ui.dashboard import Dashboard
from app.ui.overlay import Overlay
from app.ui.theme import apply_theme
from app.win.hotkeys import HotkeyManager

log = logging.getLogger("app")


def setup_logging():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    handlers = [RotatingFileHandler(LOG_DIR / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")]
    if sys.stderr:  # None under pythonw.exe and in the built app
        handlers.append(logging.StreamHandler())
    else:  # no console: libraries that print (download progress bars, warnings) would crash on the missing stream
        sys.stdout = sys.stdout or open(os.devnull, "w", encoding="utf-8")
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.excepthook = lambda *exc: logging.getLogger("crash").error("Unhandled exception", exc_info=exc)


def make_icon(size=64):
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#4f8cff"))
    painter.drawEllipse(QRectF(size / 32, size / 32, size * 15 / 16, size * 15 / 16))
    painter.setPen(QColor("white"))
    font = QFont("Segoe UI", weight=QFont.Bold)
    font.setPixelSize(round(size * 0.42))
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "AI")
    painter.end()
    return QIcon(pixmap)


def main():
    setup_logging()
    if "--self-check" in sys.argv:  # used by the build script; no windows, no lock, nothing sent
        from app.selfcheck import main as self_check
        sys.exit(self_check(sys.argv))
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # keeps running in the tray
    lock = QLockFile(str(LOG_DIR / "app.lock"))  # a second copy would lose the hotkeys and audio devices
    if not lock.tryLock(100):
        log.info("Another instance is already running; exiting")
        QMessageBox.information(None, "AI Meeting Assistant", "AI Meeting Assistant is already running.\n"
                                "Look for its icon in the system tray, near the clock.")
        return
    # Never closed, so it lives as long as the app: the installer finds it (AppMutex) and asks you to quit first
    ctypes.WinDLL("kernel32").CreateMutexW(None, False, "AIMeetingAssistantRunning")
    icon = make_icon()
    app.setWindowIcon(icon)
    settings = Settings()
    apply_theme(app, settings.get("theme"))

    overlay = Overlay(settings)
    live = LiveTranscriber(MODELS_DIR)
    live.transcript.connect(overlay.show_transcript)
    live.status.connect(overlay.show_audio_status)
    kb = KnowledgeBase(KB_PATH, lambda: Embedder(MODELS_DIR))
    live.status.connect(lambda state, _: state == LOADING and kb.preload())  # ready before the first question
    assistant = Assistant(settings, kb)
    live.transcript.connect(assistant.on_transcript)
    assistant.question_detected.connect(overlay.add_question)
    assistant.suggestion.connect(overlay.show_suggestion)
    assistant.status.connect(overlay.show_ai_status)
    overlay.question_clicked.connect(assistant.answer)
    overlay.more_button.clicked.connect(assistant.more_detail)
    overlay.points_button.clicked.connect(assistant.talking_points)
    overlay.stop_ai_button.clicked.connect(assistant.stop)
    overlay.question_typed.connect(assistant.ask)
    recorder = MeetingRecorder(MeetingStore(HISTORY_PATH), settings)
    live.transcript.connect(recorder.on_transcript)
    assistant.answered.connect(recorder.on_answer)
    dashboard = Dashboard(settings, overlay, live, assistant, kb, recorder)

    hotkeys = HotkeyManager()
    app.installNativeEventFilter(hotkeys)
    actions = {
        "hotkeys/toggle_overlay": overlay.toggle_visible,
        "hotkeys/toggle_compact": overlay.toggle_compact,
        "hotkeys/show_dashboard": dashboard.bring_to_front,
        "hotkeys/toggle_capture": overlay.toggle_capture_exclusion,
        "hotkeys/toggle_listening": dashboard.toggle_listening,
        "hotkeys/answer_last": assistant.answer_last,
        "hotkeys/more_detail": assistant.more_detail,
        "hotkeys/talking_points": assistant.talking_points,
        "hotkeys/focus_chat": overlay.focus_chat,
    }

    def register_hotkeys():
        hotkeys.unregister_all()
        results = {key: hotkeys.register(settings.get(key), callback) for key, callback in actions.items()}
        for key, error in results.items():
            if error:
                log.warning("Hotkey %s not registered: %s", key, error)
        dashboard.show_hotkey_results(results)

    dashboard.hotkeys_changed.connect(register_hotkeys)
    register_hotkeys()

    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = QSystemTrayIcon(icon, app, toolTip="AI Meeting Assistant")
        menu = QMenu()
        menu.addAction("Show dashboard", dashboard.bring_to_front)
        menu.addAction("Show / hide assistant", overlay.toggle_visible)
        menu.addAction("End meeting (save it and write the summary)", dashboard.end_meeting)
        menu.addSeparator()
        menu.addAction("Quit", app.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: reason == QSystemTrayIcon.Trigger and dashboard.bring_to_front())
        tray.show()
        dashboard.tray = tray

    def shutdown():
        live.stop(wait=5)  # releases the audio devices
        recorder.end(overlay.notes.toPlainText(), summarize=False)  # no time to wait: Summarize later in History
        overlay.save_geometry()
        hotkeys.unregister_all()
        log.info("Shut down")

    app.aboutToQuit.connect(shutdown)
    dashboard.show()
    overlay.show()
    log.info("Started. Capture: %s", overlay.capture_detail)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
