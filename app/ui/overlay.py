"""Floating assistant window. Requests capture exclusion every time it is shown."""
import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QPlainTextEdit, QPushButton, QSizeGrip,
                               QTextEdit, QToolButton, QVBoxLayout, QWidget)

from app.ai import assistant
from app.audio import pipeline
from app.ui.theme import set_pill
from app.win.capture import ACTIVE, FAILED, OFF, UNSUPPORTED, set_capture_exclusion

log = logging.getLogger(__name__)

# state -> (short text, pill state); shared with the dashboard
CAPTURE_TEXT = {ACTIVE: ("Excluded", "ok"), OFF: ("Off - visible", "warn"),
                UNSUPPORTED: ("Unsupported", "bad"), FAILED: ("Failed", "bad")}
AUDIO_TEXT = {pipeline.IDLE: ("off", "idle"), pipeline.LOADING: ("loading model", "idle"),
              pipeline.LISTENING: ("listening", "ok"), pipeline.PAUSED: ("paused", "warn"),
              pipeline.DEVICE_ERROR: ("device error", "bad"), pipeline.ERROR: ("error", "bad")}
AI_TEXT = {assistant.IDLE: ("ready", "idle"), assistant.THINKING: ("thinking", "warn"),
           assistant.ANSWERING: ("answering", "ok"), assistant.NOT_SET_UP: ("not set up", "idle"),
           assistant.ERROR: ("error", "bad")}
MAX_TRANSCRIPT_LINES = 1000  # older lines are dropped to bound memory; full history arrives in Phase 5
MAX_QUESTIONS = 100
NORMAL_SIZE, COMPACT_SIZE = (400, 680), (400, 280)


class Overlay(QWidget):
    changed = Signal()  # visibility, mode or capture state changed
    question_clicked = Signal(str)

    def __init__(self, settings):
        super().__init__(None, self._flags(settings.get("overlay/always_on_top")))
        self.settings = settings
        self.capture_state, self.capture_detail = OFF, "Not applied yet"
        self.selftest_passed = False
        self.compact = settings.get("overlay/compact")
        self.setWindowTitle("Assistant")
        self.setAttribute(Qt.WA_ShowWithoutActivating)  # showing it must not steal focus from the meeting app
        self.setMinimumSize(260, 150)
        self.setWindowOpacity(settings.get("overlay/opacity") / 100)
        self._build()
        self.show_audio_status(pipeline.IDLE, "Not listening. Press Ctrl+Alt+L or use Live Assistant.")
        self.show_ai_status(assistant.IDLE, "Waiting for a question")
        self._apply_mode()
        self._restore_geometry()

    @staticmethod
    def _flags(on_top: bool):
        flags = Qt.Tool | Qt.FramelessWindowHint  # Tool: no taskbar button
        return flags | Qt.WindowStaysOnTopHint if on_top else flags

    # ---------- layout ----------
    def _build(self):
        frame = QFrame(objectName="overlayFrame")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(12, 8, 12, 4)
        lay.setSpacing(6)

        header = QHBoxLayout()
        header.addWidget(QLabel("AI Assistant", objectName="overlayTitle"))
        header.addStretch()
        self.compact_button = self._tool_button("", self.toggle_compact)
        header.addWidget(self.compact_button)
        header.addWidget(self._tool_button("\u2715", self.hide, "Hide (keeps running in the tray)"))
        lay.addLayout(header)

        pills = QHBoxLayout()
        pills.setSpacing(4)
        self.assistant_pill, self.audio_pill, self.capture_pill = (QLabel(objectName="pill") for _ in range(3))
        for pill in (self.assistant_pill, self.audio_pill, self.capture_pill):
            pills.addWidget(pill)
        pills.addStretch()
        lay.addLayout(pills)

        self.transcript = QPlainTextEdit(readOnly=True, placeholderText="Live transcription appears here "
                                                                        "once you start listening.")
        self.transcript.setMaximumBlockCount(MAX_TRANSCRIPT_LINES)
        self.partial = QLabel(wordWrap=True)
        self.partial.setProperty("muted", True)
        self.questions = QListWidget(objectName="questionList", wordWrap=True, toolTip="Click a question to answer it",
                                     horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        self.questions.itemClicked.connect(lambda item: self.question_clicked.emit(item.text()))
        self.suggestions = QTextEdit(readOnly=True, placeholderText="Answers appear here when someone asks a "
                                                                    "question (set up an AI service in Settings).")
        self.notes = QPlainTextEdit(placeholderText="Your notes (kept in memory only until Phase 5).")
        actions = QWidget()
        actions_lay = QHBoxLayout(actions)
        actions_lay.setContentsMargins(0, 0, 0, 0)
        self.more_button, self.points_button, self.stop_ai_button = (
            QPushButton(text, objectName="small") for text in ("More detail", "Talking points", "Stop"))
        for button in (self.more_button, self.points_button, self.stop_ai_button):
            actions_lay.addWidget(button)
        actions_lay.addStretch()
        self._full_only = [
            self._section(lay, "LIVE TRANSCRIPTION", self.transcript, 3, footer=self.partial),
            self._section(lay, "DETECTED QUESTIONS", self.questions, 2),
        ]
        self._section(lay, "AI SUGGESTIONS", self.suggestions, 6, footer=actions)  # the most important part
        self._full_only.append(self._section(lay, "IMPORTANT NOTES", self.notes, 1))

        grip_row = QHBoxLayout()
        grip_row.addStretch()
        grip_row.addWidget(QSizeGrip(self))
        lay.addLayout(grip_row)

    def _tool_button(self, text, slot, tip=""):
        button = QToolButton(text=text, objectName="overlayButton", toolTip=tip)
        button.clicked.connect(slot)
        return button

    @staticmethod
    def _section(lay, title, widget, stretch, footer=None):
        box = QWidget()
        box_lay = QVBoxLayout(box)
        box_lay.setContentsMargins(0, 2, 0, 0)
        box_lay.setSpacing(3)
        box_lay.addWidget(QLabel(title, objectName="sectionTitle"))
        box_lay.addWidget(widget)
        if footer is not None:
            box_lay.addWidget(footer)
        lay.addWidget(box, stretch)
        return box

    # ---------- window behaviour ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:  # drag from any non-interactive area (header, labels)
            self.windowHandle().startSystemMove()

    def showEvent(self, event):
        super().showEvent(event)
        self.apply_capture_exclusion()  # Qt recreates the HWND on flag changes; the new one has no affinity
        self.changed.emit()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.save_geometry()
        self.changed.emit()

    def toggle_visible(self):
        self.setVisible(not self.isVisible())

    def set_always_on_top(self, on: bool):
        self.settings.set("overlay/always_on_top", on)
        visible = self.isVisible()
        self.setWindowFlags(self._flags(on))  # hides the window; show() below re-applies exclusion
        if visible:
            self.show()
        self.changed.emit()

    def set_opacity(self, percent: int):
        self.settings.set("overlay/opacity", percent)
        self.setWindowOpacity(percent / 100)

    # ---------- compact mode & geometry ----------
    def toggle_compact(self):
        self.save_geometry()
        self.compact = not self.compact
        self.settings.set("overlay/compact", self.compact)
        self._apply_mode()
        self._restore_geometry()
        self.changed.emit()

    def _apply_mode(self):
        for box in self._full_only:
            box.setVisible(not self.compact)
        self.compact_button.setText("+" if self.compact else "\u2013")
        self.compact_button.setToolTip("Full view" if self.compact else "Compact presentation mode")

    def _geometry_key(self):
        return "overlay/compact_geometry" if self.compact else "overlay/geometry"

    def save_geometry(self):
        self.settings.set(self._geometry_key(), self.saveGeometry())

    def _restore_geometry(self):
        blob = self.settings.get(self._geometry_key())
        if not (blob and self.restoreGeometry(blob)):  # restoreGeometry keeps it on a connected screen
            self.reset_position()

    def reset_position(self):
        area = QGuiApplication.primaryScreen().availableGeometry()
        w, h = COMPACT_SIZE if self.compact else NORMAL_SIZE
        self.setGeometry(area.right() - w - 24, area.top() + 24, w, h)

    # ---------- live transcription ----------
    def show_transcript(self, speaker: str, text: str, final: bool):
        if not final:
            self.partial.setText(f"{speaker}: {text} ...")
            return
        self.partial.clear()
        if text:
            self.transcript.appendPlainText(f"{speaker}: {text}")

    def show_audio_status(self, state: str, message: str):
        text, pill_state = AUDIO_TEXT[state]
        set_pill(self.audio_pill, f"Audio: {text}", pill_state)
        self.audio_pill.setToolTip(message)
        if state != pipeline.LISTENING:
            self.partial.clear()

    # ---------- AI assistant ----------
    def add_question(self, text: str):
        self.questions.addItem(text)
        while self.questions.count() > MAX_QUESTIONS:
            self.questions.takeItem(0)
        self.questions.scrollToBottom()

    def show_suggestion(self, markdown: str, _done: bool = True):
        self.suggestions.setMarkdown(markdown)

    def show_ai_status(self, state: str, message: str):
        text, pill_state = AI_TEXT[state]
        set_pill(self.assistant_pill, f"AI: {text}", pill_state)
        self.assistant_pill.setToolTip(message)

    def clear_session(self):
        for widget in (self.transcript, self.partial, self.questions, self.suggestions):
            widget.clear()

    # ---------- capture exclusion ----------
    def apply_capture_exclusion(self):
        on = self.settings.get("overlay/capture_exclusion")
        self.capture_state, self.capture_detail = set_capture_exclusion(int(self.winId()), on)
        log.info("Capture exclusion (%s): %s", "requested" if on else "disabled", self.capture_detail)
        self.refresh_capture_pill()
        self.changed.emit()

    def toggle_capture_exclusion(self):
        self.settings.set("overlay/capture_exclusion", not self.settings.get("overlay/capture_exclusion"))
        self.apply_capture_exclusion()

    def refresh_capture_pill(self):
        text, state = CAPTURE_TEXT[self.capture_state]
        if self.capture_state == ACTIVE and self.selftest_passed:
            text += " \u2713 self-test"
        set_pill(self.capture_pill, f"Capture: {text}", state)
        self.capture_pill.setToolTip(f"{self.capture_detail}\nA request to Windows, not a guarantee: "
                                     "verify in your meeting app.")
