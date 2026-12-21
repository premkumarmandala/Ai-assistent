"""Main window: sidebar navigation and the five sections."""
import html
import logging
import platform
import sys

from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import Qt, Signal, qVersion
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QProgressBar,
                               QPushButton, QScrollArea, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from app.audio import pipeline
from app.audio.capture import DEFAULT_DEVICE, LOOPBACK, MIC, NO_DEVICE, list_devices
from app.audio.transcriber import LANGUAGES, MODELS
from app.settings import HOTKEY_LABELS, LOG_DIR, MODELS_DIR
from app.ui.overlay import AUDIO_TEXT, CAPTURE_TEXT
from app.ui.theme import apply_theme, set_pill
from app.win.capture_selftest import PASS, run_selftest

log = logging.getLogger(__name__)

PAGES = ["Dashboard", "Live Assistant", "Knowledge Base", "Meeting History", "Settings"]
CAPTURE_NOTICE = (
    "Capture exclusion asks Windows (WDA_EXCLUDEFROMCAPTURE) to leave the assistant window out of screen "
    "captures. It is not a security boundary and is not guaranteed: some capture methods, display drivers, "
    "remote-desktop tools, and any camera pointed at the screen can still show it. Always check with a test "
    "meeting viewed from a second device before relying on it.")


def _label(text="", muted=False):
    label = QLabel(text, wordWrap=True)
    if muted:
        label.setProperty("muted", True)
    return label


def _card(title):
    frame = QFrame(objectName="card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(8)
    lay.addWidget(QLabel(title.upper(), objectName="cardTitle"))
    return frame, lay


def _combo(items: dict, current, on_change):
    """Combo box of {value: label}; calls on_change(value) when the user picks another item."""
    combo = QComboBox()
    for value, label in items.items():
        combo.addItem(label, value)
    combo.setCurrentIndex(max(0, combo.findData(current)))
    combo.currentIndexChanged.connect(lambda: on_change(combo.currentData()))
    return combo


def _page(title, subtitle):
    page = QWidget()
    lay = QVBoxLayout(page)
    lay.setContentsMargins(28, 24, 28, 24)
    lay.setSpacing(16)
    lay.addWidget(QLabel(title, objectName="pageTitle"))
    lay.addWidget(_label(subtitle, muted=True))
    return page, lay


class Dashboard(QMainWindow):
    hotkeys_changed = Signal()  # user edited shortcuts; main re-registers them

    def __init__(self, settings, overlay, live):
        super().__init__()
        self.settings, self.overlay, self.live = settings, overlay, live
        self.tray = None  # set by main when a system tray exists
        self._tray_hint_shown = False
        self._overlay_buttons, self._audio_pills, self._audio_labels = [], [], []
        self.setWindowTitle("AI Meeting Assistant")
        self.resize(1040, 700)
        self.setMinimumSize(840, 580)

        self.sidebar = QListWidget(objectName="sidebar")
        self.sidebar.addItems(PAGES)
        self.stack = QStackedWidget()
        for build in (self._dashboard_page, self._live_page, self._knowledge_page, self._history_page,
                      self._settings_page):
            scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.NoFrame)
            scroll.setWidget(build())
            self.stack.addWidget(scroll)
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.setCurrentRow(0)

        panel = QFrame(objectName="sidebarPanel")
        panel.setFixedWidth(220)
        panel_lay = QVBoxLayout(panel)
        panel_lay.setContentsMargins(0, 0, 0, 8)
        panel_lay.addWidget(QLabel("AI Meeting Assistant", objectName="appTitle"))
        panel_lay.addWidget(self.sidebar)
        panel_lay.addWidget(_label("  Phase 2 preview", muted=True))
        root = QWidget()
        root_lay = QHBoxLayout(root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)
        root_lay.addWidget(panel)
        root_lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        overlay.changed.connect(self.refresh)
        live.status.connect(self.on_audio_status)
        live.level.connect(self.on_level)
        self.refresh()
        self.on_audio_status(pipeline.IDLE, "Not listening.")

    # ---------- pages ----------
    def _overlay_button(self):
        button = QPushButton(objectName="primary")
        button.clicked.connect(self.overlay.toggle_visible)
        self._overlay_buttons.append(button)
        return button

    def _dashboard_page(self):
        page, lay = _page("Dashboard", "Status of the assistant window, capture exclusion and shortcuts.")
        grid = QGridLayout()
        grid.setSpacing(16)

        card, cl = _card("Capture exclusion")
        self.capture_pill = QLabel(objectName="pill")
        self.capture_detail = _label(muted=True)
        self.selftest_label = _label("Self-test not run yet.", muted=True)
        self.selftest_button = QPushButton("Run self-test", objectName="primary")
        self.selftest_button.clicked.connect(self.run_selftest)
        reapply = QPushButton("Re-apply")
        reapply.clicked.connect(self.overlay.apply_capture_exclusion)
        buttons = QHBoxLayout()
        buttons.addWidget(self.selftest_button)
        buttons.addWidget(reapply)
        buttons.addStretch()
        cl.addWidget(self.capture_pill, alignment=Qt.AlignLeft)
        cl.addWidget(self.capture_detail)
        cl.addWidget(self.selftest_label)
        cl.addLayout(buttons)
        grid.addWidget(card, 0, 0)

        card, cl = _card("Global shortcuts")
        self.hotkeys_summary = _label()
        cl.addWidget(self.hotkeys_summary)
        cl.addStretch()
        grid.addWidget(card, 0, 1)

        card, cl = _card("Assistant window")
        self.overlay_summary = _label(muted=True)
        cl.addWidget(self.overlay_summary)
        cl.addWidget(self._overlay_button(), alignment=Qt.AlignLeft)
        cl.addStretch()
        grid.addWidget(card, 1, 0)

        card, cl = _card("Environment")
        cl.addWidget(_label(f"Windows build {sys.getwindowsversion().build}<br>Python {platform.python_version()}"
                            f"<br>Qt {qVersion()} / PySide6 {PYSIDE_VERSION}"
                            f"<br>Screens: {len(QApplication.screens())}", muted=True))
        cl.addStretch()
        grid.addWidget(card, 1, 1)

        card, cl = _card("Live transcription")
        cl.addWidget(self._audio_pill(), alignment=Qt.AlignLeft)
        cl.addWidget(self._audio_label())
        grid.addWidget(card, 2, 0, 1, 2)

        card, cl = _card("About capture exclusion")
        cl.addWidget(_label(CAPTURE_NOTICE, muted=True))
        grid.addWidget(card, 3, 0, 1, 2)

        lay.addLayout(grid)
        lay.addStretch()
        return page

    def _audio_pill(self):
        pill = QLabel(objectName="pill")
        self._audio_pills.append(pill)
        return pill

    def _audio_label(self):
        label = _label(muted=True)
        self._audio_labels.append(label)
        return label

    def _live_page(self):
        page, lay = _page("Live Assistant",
                          "Listen to the meeting and control the floating assistant. AI answers arrive in Phase 3.")

        card, cl = _card("Live transcription")
        row = QHBoxLayout()
        self.start_button = QPushButton("Start listening", objectName="primary")
        self.start_button.clicked.connect(self.start_listening)
        self.pause_button = QPushButton("Pause")
        self.pause_button.clicked.connect(self.toggle_listening)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self.live.stop)
        for button in (self.start_button, self.pause_button, self.stop_button):
            row.addWidget(button)
        row.addWidget(self._audio_pill())
        row.addStretch()
        cl.addLayout(row)
        cl.addWidget(self._audio_label())
        levels = QFormLayout()
        self.level_bars = {}
        for kind, label in ((MIC, "You (microphone)"), (LOOPBACK, "Meeting audio")):
            self.level_bars[kind] = QProgressBar(maximum=100, textVisible=False, maximumHeight=8)
            levels.addRow(label, self.level_bars[kind])
        cl.addLayout(levels)
        cl.addWidget(_label("Use headphones: with speakers, the microphone also hears the meeting and its words "
                            "appear twice (as You). Transcripts are kept in memory only until Phase 5.", muted=True))
        lay.addWidget(card)
        card, cl = _card("Assistant window")
        row = QHBoxLayout()
        row.addWidget(self._overlay_button())
        for text, slot in (("Compact / full view", self.overlay.toggle_compact),
                           ("Reset position", self.overlay.reset_position)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch()
        cl.addLayout(row)
        cl.addWidget(_label("Drag the assistant by its header and resize it from the bottom-right corner.",
                            muted=True))
        lay.addWidget(card)
        lay.addStretch()
        return page

    def _knowledge_page(self):
        page, lay = _page("Knowledge Base", "Upload PDF, DOCX and PPTX files and search them during meetings. "
                                            "Arrives in Phase 4.")
        lay.addStretch()
        return page

    def _history_page(self):
        page, lay = _page("Meeting History", "Summaries, decisions, action items and Q&A history of past "
                                             "meetings. Arrives in Phase 5.")
        lay.addStretch()
        return page

    def _settings_page(self):
        page, lay = _page("Settings", f"Saved automatically to {self.settings.path}")

        card, cl = _card("Appearance and assistant window")
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Theme", _combo({"dark": "Dark", "light": "Light"}, self.settings.get("theme"), self._set_theme))

        opacity = QSlider(Qt.Horizontal, minimum=50, maximum=100, value=self.settings.get("overlay/opacity"))
        self.opacity_value = QLabel(f"{opacity.value()}%")
        opacity.valueChanged.connect(self._set_opacity)
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(opacity)
        opacity_row.addWidget(self.opacity_value)
        form.addRow("Assistant opacity", opacity_row)

        on_top = QCheckBox("Keep the assistant above other windows",
                           checked=self.settings.get("overlay/always_on_top"))
        on_top.toggled.connect(self.overlay.set_always_on_top)
        form.addRow("", on_top)
        self.capture_checkbox = QCheckBox("Request exclusion from screen capture")
        self.capture_checkbox.toggled.connect(self._set_capture)
        form.addRow("", self.capture_checkbox)
        cl.addLayout(form)
        lay.addWidget(card)

        card, cl = _card("Audio and transcription")
        form = QFormLayout()
        form.setSpacing(10)
        self.device_combos = {}
        for kind, key, label in ((MIC, "audio/mic_device", "Microphone (You)"),
                                 (LOOPBACK, "audio/loopback_device", "Meeting audio (speaker)")):
            self.device_combos[kind] = combo = QComboBox()
            combo.currentIndexChanged.connect(lambda _, k=key, c=combo: self.settings.set(k, c.currentData()))
            form.addRow(label, combo)
        self._fill_device_combos()
        form.addRow("Language", _combo(LANGUAGES, self.settings.get("audio/language"),
                                       lambda v: self.settings.set("audio/language", v)))
        form.addRow("Speech model", _combo(MODELS, self.settings.get("audio/model"),
                                           lambda v: self.settings.set("audio/model", v)))
        refresh = QPushButton("Refresh devices")
        refresh.clicked.connect(self._fill_device_combos)
        form.addRow("", refresh)
        cl.addLayout(form)
        cl.addWidget(_label(f"Changes apply the next time you start listening. Speech models are stored in "
                            f"{MODELS_DIR}; the first start with a new model downloads it (large-v3-turbo about "
                            f"1.6 GB, large-v3 about 3 GB). After that everything runs offline.", muted=True))
        lay.addWidget(card)

        card, cl = _card("Global keyboard shortcuts")
        grid = QGridLayout()
        self.hotkey_edits, self.hotkey_status = {}, {}
        for row, (key, label) in enumerate(HOTKEY_LABELS.items()):
            self.hotkey_edits[key] = QLineEdit(self.settings.get(key))
            self.hotkey_status[key] = QLabel(objectName="pill")
            grid.addWidget(QLabel(label), row, 0)
            grid.addWidget(self.hotkey_edits[key], row, 1)
            grid.addWidget(self.hotkey_status[key], row, 2, alignment=Qt.AlignLeft | Qt.AlignVCenter)
        cl.addLayout(grid)
        cl.addWidget(_label("Format: Ctrl / Alt / Shift / Win + key, e.g. Ctrl+Alt+H. "
                            "Keys: A-Z, 0-9, F1-F24, arrows, Space, Home, End, PageUp, PageDown, Insert.",
                            muted=True))
        apply = QPushButton("Apply shortcuts", objectName="primary")
        apply.clicked.connect(self._apply_hotkeys)
        cl.addWidget(apply, alignment=Qt.AlignLeft)
        lay.addWidget(card)

        lay.addWidget(_label(f"Log file: {LOG_DIR / 'app.log'}", muted=True))
        lay.addStretch()
        return page

    def _fill_device_combos(self):
        try:
            devices = list_devices()
        except Exception:
            log.exception("Could not list audio devices")
            devices = {MIC: [], LOOPBACK: []}
        for kind, key in ((MIC, "audio/mic_device"), (LOOPBACK, "audio/loopback_device")):
            combo, saved = self.device_combos[kind], self.settings.get(key)
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("Windows default", DEFAULT_DEVICE)
            for name in devices[kind]:
                combo.addItem(name, name)
            combo.addItem("Off", NO_DEVICE)
            if combo.findData(saved) < 0:
                combo.addItem(f"{saved} (not connected)", saved)
            combo.setCurrentIndex(combo.findData(saved))
            combo.blockSignals(False)

    # ---------- listening ----------
    def _audio_args(self):
        devices = {MIC: self.settings.get("audio/mic_device"), LOOPBACK: self.settings.get("audio/loopback_device")}
        return devices, self.settings.get("audio/language"), self.settings.get("audio/model")

    def start_listening(self):
        self.live.start(*self._audio_args())

    def toggle_listening(self):
        self.live.toggle(*self._audio_args())

    def on_audio_status(self, state, message):
        text, pill_state = AUDIO_TEXT[state]
        for pill in self._audio_pills:
            set_pill(pill, text.capitalize(), pill_state)
        for label in self._audio_labels:
            label.setText(message)
        running = state in pipeline.RUNNING_STATES
        self.start_button.setEnabled(not running)
        self.pause_button.setEnabled(running and state != pipeline.LOADING)
        self.pause_button.setText("Resume" if state == pipeline.PAUSED else "Pause")
        self.stop_button.setEnabled(running)
        if state != pipeline.LISTENING:
            for bar in self.level_bars.values():
                bar.setValue(0)

    def on_level(self, kind, value):
        self.level_bars[kind].setValue(int(value * 100))

    # ---------- actions ----------
    def _set_theme(self, name):
        self.settings.set("theme", name)
        apply_theme(QApplication.instance(), name)

    def _set_opacity(self, percent):
        self.overlay.set_opacity(percent)
        self.opacity_value.setText(f"{percent}%")
        self.refresh()

    def _set_capture(self, on):
        self.settings.set("overlay/capture_exclusion", on)
        self.overlay.apply_capture_exclusion()

    def _apply_hotkeys(self):
        for key, edit in self.hotkey_edits.items():
            self.settings.set(key, edit.text().strip())
        self.hotkeys_changed.emit()

    def run_selftest(self):
        self.selftest_button.setEnabled(False)
        self.selftest_label.setText("Running... a magenta square flashes in the middle of the screen.")
        try:
            result, detail = run_selftest()
        except Exception as e:  # keep the UI usable and report it
            log.exception("Capture self-test crashed")
            result, detail = "error", f"Self-test error: {e}"
        finally:
            self.selftest_button.setEnabled(True)
        log.info("Capture self-test: %s - %s", result, detail)
        self.selftest_label.setText(detail)
        self.overlay.selftest_passed = result == PASS
        self.overlay.refresh_capture_pill()

    def show_hotkey_results(self, results):
        lines = []
        for key, error in results.items():
            status = self.hotkey_status[key]
            set_pill(status, "Active" if error is None else "Not active", "ok" if error is None else "bad")
            status.setToolTip(error or "")
            line = f"<b>{html.escape(self.settings.get(key))}</b> &nbsp;{HOTKEY_LABELS[key]}"
            if error:
                line += f"<br><span style='color:#e05252'>{html.escape(error)}</span>"
            lines.append(line)
        self.hotkeys_summary.setText("<br>".join(lines))

    def refresh(self):
        overlay = self.overlay
        text, state = CAPTURE_TEXT[overlay.capture_state]
        set_pill(self.capture_pill, text, state)
        self.capture_detail.setText(overlay.capture_detail)
        self.capture_checkbox.blockSignals(True)  # sync without re-triggering _set_capture
        self.capture_checkbox.setChecked(self.settings.get("overlay/capture_exclusion"))
        self.capture_checkbox.blockSignals(False)
        visible = overlay.isVisible()
        self.overlay_summary.setText(
            f"{'Visible' if visible else 'Hidden'} - {'compact' if overlay.compact else 'full'} view - "
            f"{'always on top' if self.settings.get('overlay/always_on_top') else 'normal stacking'} - "
            f"opacity {self.settings.get('overlay/opacity')}%")
        for button in self._overlay_buttons:
            button.setText("Hide assistant" if visible else "Show assistant")

    # ---------- window ----------
    def bring_to_front(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.tray is None:  # no tray to live in: closing quits
            QApplication.instance().quit()
            return
        event.ignore()
        self.hide()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.showMessage("AI Meeting Assistant", "Still running in the tray. Right-click the icon to quit.")
