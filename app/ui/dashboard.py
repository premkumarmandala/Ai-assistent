"""Main window: sidebar navigation and the five sections."""
import html
import logging
import platform
import re
import sys
import threading
import time
from pathlib import Path

from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import Qt, Signal, qVersion
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSlider,
                               QStackedWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from app.ai import providers
from app.audio import pipeline
from app.audio.capture import DEFAULT_DEVICE, LOOPBACK, MIC, NO_DEVICE, list_devices
from app.audio.transcriber import LANGUAGES, MODELS
from app.history.store import export, to_markdown
from app.kb.documents import SUPPORTED
from app.kb.store import MIN_SCORE
from app.settings import APP_VERSION, HISTORY_PATH, HOTKEY_LABELS, LOG_DIR, MODELS_DIR
from app.ui.overlay import AI_TEXT, AUDIO_TEXT, CAPTURE_TEXT, SIZES
from app.ui.theme import apply_theme, set_pill
from app.win.capture_selftest import PASS, run_selftest

log = logging.getLogger(__name__)

PAGES = ["Dashboard", "Live Assistant", "Knowledge Base", "Meeting History", "Settings"]
AI_PRIVACY_NOTICE = (
    "With a cloud provider (Gemini, OpenAI, custom), the recent meeting transcript, your context notes and the "
    "document passages that match a question are sent to that provider to generate answers; when a meeting ends, "
    "its whole transcript and your notes are sent to write the summary. Ollama runs on this "
    "computer and keeps everything local. "
    "API keys are stored in Windows Credential Manager, never in the settings file.")
KB_NOTICE = (
    "Documents are read and indexed on this computer by a local model (multilingual-e5-small, about 490 MB, "
    f"downloaded once to {MODELS_DIR}). When a question is answered, only the few passages that match it are sent "
    "to the AI service with the question. The knowledge base keeps the extracted text, not the files: removing a "
    "document here never deletes the file.")
HISTORY_NOTICE = (
    f"Meetings are saved on this computer in {HISTORY_PATH}, unencrypted: anyone who can sign in to your Windows "
    "account can read them. Writing a summary sends the whole transcript and your notes to the AI service set up "
    "in Settings (Ollama keeps them on this computer). Saving or transcribing a meeting may need the other "
    "participants' consent: follow your company's rules and local law.")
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


def _row(*widgets):
    """Widgets side by side; the first one stretches."""
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    for i, widget in enumerate(widgets):
        lay.addWidget(widget, 1 if i == 0 else 0)
    return box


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
    _background_done = Signal(object, object)  # callback, result (or exception) from _in_background
    _kb_progress = Signal(str, int, int)  # message, done, total (0 = unknown) while indexing

    def __init__(self, settings, overlay, live, assistant, kb, recorder):
        super().__init__()
        self.settings, self.overlay, self.live, self.assistant, self.kb = settings, overlay, live, assistant, kb
        self.recorder = recorder
        self._background_done.connect(self._run_callback)  # bound methods: run on the UI thread
        self._kb_progress.connect(self._on_kb_progress)
        recorder.summary_status.connect(self._on_summary_status)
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
        self.sidebar.currentRowChanged.connect(
            lambda row: row == PAGES.index("Meeting History") and self._refresh_meetings())
        self.sidebar.setCurrentRow(0)

        panel = QFrame(objectName="sidebarPanel")
        panel.setFixedWidth(220)
        panel_lay = QVBoxLayout(panel)
        panel_lay.setContentsMargins(0, 0, 0, 8)
        panel_lay.addWidget(QLabel("AI Meeting Assistant", objectName="appTitle"))
        panel_lay.addWidget(self.sidebar)
        panel_lay.addWidget(_label(f"  Version {APP_VERSION}", muted=True))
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
        assistant.status.connect(self.on_ai_status)
        self.refresh()
        self.on_audio_status(pipeline.IDLE, "Not listening.")
        self.on_ai_status(assistant.state, "Waiting for a question")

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
        grid.addWidget(card, 2, 0)

        card, cl = _card("AI assistant")
        self.ai_pill = QLabel(objectName="pill")
        self.ai_label = _label(muted=True)
        cl.addWidget(self.ai_pill, alignment=Qt.AlignLeft)
        cl.addWidget(self.ai_label)
        grid.addWidget(card, 2, 1)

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
        page, lay = _page("Live Assistant", "Listen to the meeting and control the floating assistant. "
                                            "Detected questions are answered by the AI service set up in Settings.")

        card, cl = _card("Live transcription")
        row = QHBoxLayout()
        self.start_button = QPushButton("Start listening", objectName="primary")
        self.start_button.clicked.connect(self.start_listening)
        self.pause_button = QPushButton("Pause")
        self.pause_button.clicked.connect(self.toggle_listening)
        self.stop_button = QPushButton("Stop", toolTip="Stop listening and save the meeting to Meeting History")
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
                            "appear twice (as You). The meeting is saved to Meeting History as it happens; Stop "
                            "ends it (Pause doesn't) and the AI writes its summary.", muted=True))
        new_meeting = QPushButton("New meeting (save this one and start the next)")
        new_meeting.clicked.connect(self.end_meeting)
        cl.addWidget(new_meeting, alignment=Qt.AlignLeft)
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
        page, lay = _page("Knowledge Base", "Add your resume, project documents and slides. When a question is "
                                            "answered, the passages that match it are given to the AI, and the "
                                            "answer names the files it used.")
        card, cl = _card("Documents")
        self.kb_add = QPushButton("Add files...", objectName="primary")
        self.kb_add.clicked.connect(self._add_documents)
        self.kb_remove = QPushButton("Remove selected")
        self.kb_remove.clicked.connect(self._remove_documents)
        row = QHBoxLayout()
        row.addWidget(self.kb_add)
        row.addWidget(self.kb_remove)
        row.addStretch()
        cl.addLayout(row)
        self.kb_progress = QProgressBar(textVisible=False, maximumHeight=8, visible=False)
        self.kb_status = _label(muted=True)
        self.kb_status.setTextFormat(Qt.RichText)  # always escaped: file names may contain & or <
        cl.addWidget(self.kb_progress)
        cl.addWidget(self.kb_status)
        self.kb_list = QTreeWidget(rootIsDecorated=False, minimumHeight=180,
                                   selectionMode=QAbstractItemView.ExtendedSelection)
        self.kb_list.setHeaderLabels(["Name", "Type", "Pages / slides", "Passages", "Added"])
        cl.addWidget(self.kb_list)
        use = QCheckBox("Use these documents when answering questions",
                        checked=self.settings.get("kb/use_in_answers"))
        use.toggled.connect(lambda on: self.settings.set("kb/use_in_answers", on))
        cl.addWidget(use)
        cl.addWidget(_label(f"Supported: {', '.join(e[1:].upper() for e in SUPPORTED)}. Scanned PDFs (images of "
                            "text) and password-protected files can't be read. " + KB_NOTICE, muted=True))
        lay.addWidget(card)

        card, cl = _card("Try a search")
        self.kb_query = QLineEdit(placeholderText="Type a question, e.g. What does the Business plan cost?")
        self.kb_query.returnPressed.connect(self._search_documents)
        search = QPushButton("Search")
        search.clicked.connect(self._search_documents)
        cl.addWidget(_row(self.kb_query, search))
        self.kb_results = _label()
        self.kb_results.setTextFormat(Qt.RichText)
        cl.addWidget(self.kb_results)
        lay.addWidget(card)
        lay.addStretch()
        self._refresh_documents()
        return page

    def _history_page(self):
        page, lay = _page("Meeting History", "Every meeting is saved as it happens: transcript, AI answers and your "
                                             "notes. When it ends, the AI writes a summary with the decisions and "
                                             "action items.")
        card, cl = _card("Meetings")
        self.history_query = QLineEdit(placeholderText="Search titles, summaries, notes, transcripts and answers")
        self.history_query.returnPressed.connect(self._refresh_meetings)
        search = QPushButton("Search")
        search.clicked.connect(self._refresh_meetings)
        cl.addWidget(_row(self.history_query, search))
        self.history_list = QTreeWidget(rootIsDecorated=False, minimumHeight=170,
                                        selectionMode=QAbstractItemView.ExtendedSelection)
        self.history_list.setHeaderLabels(["Title", "Date", "Length", "Lines", "Answers"])
        self.history_list.itemSelectionChanged.connect(self._show_meeting)
        cl.addWidget(self.history_list)
        row = QHBoxLayout()
        for text, slot in (("Summarize", self._summarize_meetings), ("Export...", self._export_meeting),
                           ("Delete", self._delete_meetings)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch()
        cl.addLayout(row)
        self.history_status = _label(muted=True)
        self.history_status.setTextFormat(Qt.PlainText)  # titles come from the AI
        cl.addWidget(self.history_status)
        for key, text in (("history/save", "Save meetings to this computer"),
                          ("history/auto_summary", "Write a summary with the AI when a meeting ends")):
            box = QCheckBox(text, checked=self.settings.get(key))
            box.toggled.connect(lambda on, key=key: self.settings.set(key, on))
            cl.addWidget(box)
        cl.addWidget(_label(HISTORY_NOTICE, muted=True))
        lay.addWidget(card)

        card, cl = _card("Meeting")
        self.history_view = QTextBrowser(openExternalLinks=True, minimumHeight=440)
        cl.addWidget(self.history_view)
        lay.addWidget(card)
        self._refresh_meetings()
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
        form.addRow("Assistant size", _combo({name: f"{label} ({w} x {h})" for name, (label, w, h) in SIZES.items()},
                                             self.settings.get("overlay/size"), self.overlay.set_size))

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

        card, cl = _card("AI service")
        form = QFormLayout()
        form.setSpacing(10)
        self.ai_provider = _combo({name: p["label"] for name, p in providers.PRESETS.items()},
                                  self.settings.get("ai/provider"), self._select_provider)
        form.addRow("Provider", self.ai_provider)
        self.ai_base_url = QLineEdit(placeholderText="https://host/v1")
        self.ai_base_url.editingFinished.connect(
            lambda: self._save_provider_field("base_url", self.ai_base_url.text().strip()))
        form.addRow("Base URL", self.ai_base_url)
        self.ai_model = QComboBox(editable=True)
        self.ai_model.currentTextChanged.connect(lambda text: self._save_provider_field("model", text.strip()))
        load_models = QPushButton("Load models")
        load_models.clicked.connect(self._load_models)
        form.addRow("Model", _row(self.ai_model, load_models))
        self.ai_key = QLineEdit(echoMode=QLineEdit.Password, placeholderText="Paste the API key, then Save key")
        save_key, delete_key = QPushButton("Save key"), QPushButton("Delete key")
        save_key.clicked.connect(self._save_key)
        delete_key.clicked.connect(self._delete_key)
        form.addRow("API key", _row(self.ai_key, save_key, delete_key))
        self.ai_key_status = _label(muted=True)
        self.ai_key_status.setOpenExternalLinks(True)
        form.addRow("", self.ai_key_status)
        test = QPushButton("Test connection", objectName="primary")
        test.clicked.connect(self._test_ai)
        self.ai_result = _label()
        form.addRow("", _row(self.ai_result, test))
        context = QPlainTextEdit(self.settings.get("ai/context"), maximumHeight=90, placeholderText=(
            "Helps the AI answer as you. E.g.: I'm a backend engineer at Acme presenting our payment service "
            "to a client. I work with Python, Kafka and PostgreSQL."))
        context.textChanged.connect(lambda: self.settings.set("ai/context", context.toPlainText()))
        form.addRow("About me / meeting", context)
        auto = QCheckBox("Answer detected questions automatically", checked=self.settings.get("ai/auto_answer"))
        auto.toggled.connect(lambda on: self.settings.set("ai/auto_answer", on))
        form.addRow("", auto)
        form.addRow("Answer questions from", _combo({"both": "Meeting and me", "meeting": "Meeting only"},
                                                    self.settings.get("ai/answer_from"),
                                                    lambda value: self.settings.set("ai/answer_from", value)))
        form.addRow("Answer length", _combo({"short": "Short (2-4 points to say)", "detailed": "Detailed"},
                                            self.settings.get("ai/answer_length"),
                                            lambda value: self.settings.set("ai/answer_length", value)))
        cl.addLayout(form)
        cl.addWidget(_label(AI_PRIVACY_NOTICE, muted=True))
        lay.addWidget(card)
        self._select_provider(self.settings.get("ai/provider"))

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

    # ---------- knowledge base ----------
    def _refresh_documents(self):
        self.kb_list.clear()
        for doc in self.kb.documents():
            pages = str(doc["parts"]) if doc["kind"] in ("PDF", "PowerPoint") else "-"
            added = time.strftime("%Y-%m-%d %H:%M", time.localtime(doc["added"]))
            item = QTreeWidgetItem([doc["name"], doc["kind"], pages, str(doc["passages"]), added])
            item.setData(0, Qt.UserRole, doc["id"])
            item.setToolTip(0, doc["path"])
            self.kb_list.addTopLevelItem(item)
        self.kb_list.resizeColumnToContents(0)
        if not self.kb_list.topLevelItemCount():
            self.kb_status.setText("No documents yet. Click Add files... to add some.")

    def _add_documents(self):
        patterns = " ".join(f"*{ext}" for ext in SUPPORTED)
        paths, _ = QFileDialog.getOpenFileNames(self, "Add documents", "", f"Documents ({patterns})")
        if not paths:
            return
        self.kb_add.setEnabled(False)
        self.kb_remove.setEnabled(False)
        self._on_kb_progress("Starting...", 0, 0)
        self.kb_progress.setVisible(True)

        def work():
            results = []
            for n, path in enumerate(paths, 1):
                prefix, name = (f"({n}/{len(paths)}) " if len(paths) > 1 else ""), Path(path).name
                try:
                    doc = self.kb.add(path, lambda text, done, total: self._kb_progress.emit(prefix + text, done,
                                                                                             total))
                    results.append(f"\u2713 {name}: {doc['passages']} passages")
                except ValueError as e:
                    results.append(f"\u2717 {name}: {e}")
                except Exception as e:
                    log.exception("Could not add a document")
                    results.append(f"\u2717 {name}: {type(e).__name__}: {e}")
            return results

        self._in_background(work, self._documents_added)

    def _on_kb_progress(self, text, done, total):
        self.kb_status.setText(html.escape(text))
        self.kb_progress.setRange(0, total)  # 0..0 = busy animation
        self.kb_progress.setValue(done)

    def _documents_added(self, results):
        self.kb_add.setEnabled(True)
        self.kb_remove.setEnabled(True)
        self.kb_progress.setVisible(False)
        self._refresh_documents()
        lines = results if isinstance(results, list) else [f"\u2717 {results}"]
        self.kb_status.setText("<br>".join(html.escape(line) for line in lines))

    def _remove_documents(self):
        items = self.kb_list.selectedItems()
        if not items:
            self.kb_status.setText("Select one or more documents in the list first.")
            return
        for item in items:
            self.kb.remove(item.data(0, Qt.UserRole))
        self._refresh_documents()
        self.kb_status.setText(f"Removed {len(items)} document(s) from the knowledge base (the files are kept).")

    def _search_documents(self):
        query = self.kb_query.text().strip()
        if not query:
            return
        if not self.kb.documents():
            self.kb_results.setText("Add documents first.")
            return
        self.kb_results.setText("Searching... (the first search loads the model)")
        self._in_background(lambda: self.kb.search(query, k=5, min_score=0), self._show_search)

    def _show_search(self, hits):
        if isinstance(hits, Exception):
            self.kb_results.setText(f"Search failed: {html.escape(str(hits))}")
            return
        rows = []
        for hit in hits:
            used = "used in answers" if hit.score >= MIN_SCORE else "too weak: not given to the AI"
            rows.append(f"<b>{html.escape(hit.source)}</b> &nbsp;<span style='color:gray'>match {hit.score:.2f} "
                        f"({used})</span><br>{html.escape(hit.text[:300])}")
        self.kb_results.setText("<br><br>".join(rows))

    # ---------- meeting history ----------
    def _selected_meetings(self) -> list[int]:
        return [item.data(0, Qt.UserRole) for item in self.history_list.selectedItems()]

    def _refresh_meetings(self):
        selected = self._selected_meetings()
        self.history_list.blockSignals(True)  # one re-render at the end, not one per item
        self.history_list.clear()
        for meeting in self.recorder.store.meetings(self.history_query.text()):
            minutes = round((meeting["ended"] - meeting["started"]) / 60)
            started = time.strftime("%Y-%m-%d %H:%M", time.localtime(meeting["started"]))
            item = QTreeWidgetItem([meeting["title"], started, f"{minutes} min", str(meeting["line_count"]),
                                    str(meeting["answer_count"])])
            item.setData(0, Qt.UserRole, meeting["id"])
            self.history_list.addTopLevelItem(item)
            item.setSelected(meeting["id"] in selected)
        if self.history_list.topLevelItemCount() and not self.history_list.selectedItems():
            self.history_list.topLevelItem(0).setSelected(True)  # newest, or the best place to start a search
        for column in range(self.history_list.columnCount()):
            self.history_list.resizeColumnToContents(column)
        self.history_list.blockSignals(False)
        self._show_meeting()

    def _show_meeting(self):
        ids = self._selected_meetings()
        if len(ids) != 1:
            self.history_view.setMarkdown(f"_{len(ids)} meetings selected._" if ids else (
                "_No meetings match the search._" if self.history_query.text().strip() else
                "_No meetings yet. Start listening on the Live Assistant page: the meeting is saved here._"))
            return
        meeting = self.recorder.store.get(ids[0])
        self.history_view.setMarkdown(to_markdown(meeting) if meeting else "")
        query = self.history_query.text().strip()
        if query:
            self.history_view.find(query)  # highlight the first match and scroll to it

    def _summarize_meetings(self):
        ids = self._selected_meetings()
        if not ids:
            self.history_status.setText("Select a meeting first.")
        for meeting_id in ids:
            self.recorder.summarize(meeting_id)

    def _on_summary_status(self, meeting_id, message):
        meeting = self.recorder.store.get(meeting_id)
        self.history_status.setText(f"{meeting['title'] if meeting else 'Meeting'}: {message}")
        if self.stack.currentIndex() == PAGES.index("Meeting History"):
            self._refresh_meetings()

    def _export_meeting(self):
        ids = self._selected_meetings()
        if len(ids) != 1:
            self.history_status.setText("Select one meeting to export.")
            return
        meeting = self.recorder.store.get(ids[0])
        name = re.sub(r'[\\/:*?"<>|]+', " ", meeting["title"]).strip() or "meeting"
        path, _ = QFileDialog.getSaveFileName(self, "Export meeting", str(Path.home() / "Documents" / f"{name}.pdf"),
                                              "PDF (*.pdf);;Markdown (*.md)")
        if not path:
            return
        try:
            export(meeting, path)
        except Exception as e:
            log.exception("Export failed")
            self.history_status.setText(f"Export failed: {e}")
            return
        self.history_status.setText(f"Exported to {path}")

    def _delete_meetings(self):
        ids = self._selected_meetings()
        if not ids:
            self.history_status.setText("Select one or more meetings first.")
            return
        answer = QMessageBox.question(self, "Delete meetings", f"Delete {len(ids)} meeting(s) with their transcripts, "
                                      "answers, notes and summaries? This can't be undone.")
        if answer != QMessageBox.Yes:
            return
        self.recorder.delete(ids)
        self.history_list.clearSelection()
        self._refresh_meetings()
        self.history_status.setText(f"Deleted {len(ids)} meeting(s).")

    def end_meeting(self):
        """Save the meeting (its summary follows in the background) and clear the assistant for the next one."""
        meeting_id = self.recorder.end(self.overlay.notes.toPlainText())
        self.assistant.reset()
        self.overlay.clear_session()
        if meeting_id is None:
            return
        self.overlay.notes.clear()  # saved with the meeting
        summary = " The AI is writing its summary." if self.settings.get("history/auto_summary") else ""
        self.overlay.show_suggestion(f"**Meeting saved** to Meeting History in the dashboard.{summary}")
        self._refresh_meetings()

    # ---------- AI service ----------
    def _in_background(self, work, done):
        """Run work() off the UI thread (network calls), then done(result or exception) on the UI thread."""
        def run():
            try:
                result = work()
            except Exception as e:
                result = e
            self._background_done.emit(done, result)
        threading.Thread(target=run, daemon=True).start()

    def _run_callback(self, done, result):
        done(result)

    def _provider(self):
        return self.ai_provider.currentData()

    def _select_provider(self, provider):
        self.settings.set("ai/provider", provider)
        config = providers.provider_config(self.settings, provider)
        self.ai_base_url.setText(config["base_url"])
        self.ai_model.blockSignals(True)  # showing saved values must not re-save them
        self.ai_model.clear()
        self.ai_model.setEditText(config["model"])
        self.ai_model.blockSignals(False)
        self.ai_key.clear()
        self.ai_result.clear()
        self._show_key_status()

    def _save_provider_field(self, field, value):
        self.settings.set(f"ai/{self._provider()}/{field}", value)

    def _show_key_status(self):
        config = providers.provider_config(self.settings, self._provider())
        url = config["key_url"]
        link = f" <a href='{url}'>{url}</a>" if url else ""
        if config["key"]:
            text = f"Key saved in Windows Credential Manager (ends in ...{html.escape(config['key'][-4:])})"
        elif config["needs_key"]:
            text = "No key saved. Get one at" + link
        else:
            text = "No key needed." + (f" Install Ollama from{link} and pull a model." if url else "")
        self.ai_key_status.setText(text)

    def _save_key(self):
        key = self.ai_key.text().strip()
        if not key:
            self.ai_result.setText("Paste a key first.")
            return
        try:
            providers.set_key(self._provider(), key)
        except Exception as e:
            log.exception("Could not save API key")
            self.ai_result.setText(f"Could not save the key: {e}")
            return
        self.ai_key.clear()
        self.ai_result.setText("Key saved.")
        self._show_key_status()

    def _delete_key(self):
        providers.delete_key(self._provider())
        self.ai_result.setText("Key deleted.")
        self._show_key_status()

    def _current_ai_fields(self):
        key = self.ai_key.text().strip() or providers.get_key(self._provider())  # lets you test before saving
        return self.ai_base_url.text().strip(), key, self.ai_model.currentText().strip()

    def _load_models(self):
        base_url, key, _ = self._current_ai_fields()
        self.ai_result.setText("Loading models...")
        self._in_background(lambda: providers.list_models(base_url, key),
                            lambda result: self._models_loaded(result, base_url))

    def _models_loaded(self, result, base_url):
        if isinstance(result, Exception):
            self.ai_result.setText(providers.friendly_error(result, base_url))
            return
        current = self.ai_model.currentText()
        self.ai_model.blockSignals(True)
        self.ai_model.clear()
        self.ai_model.addItems(result)
        self.ai_model.setEditText(current)
        self.ai_model.blockSignals(False)
        self.ai_result.setText(f"{len(result)} models available: pick one from the Model list.")

    def _test_ai(self):
        base_url, key, model = self._current_ai_fields()
        self.ai_result.setText("Testing...")
        self._in_background(
            lambda: providers.test_connection(base_url, key, model),
            lambda result: self.ai_result.setText(providers.friendly_error(result, base_url)
                                                  if isinstance(result, Exception) else f"\u2713 {result}"))

    def on_ai_status(self, state, message):
        text, pill_state = AI_TEXT[state]
        set_pill(self.ai_pill, text.capitalize(), pill_state)
        self.ai_label.setText(message)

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
        if not running and self.recorder.meeting_id is not None:
            self.end_meeting()  # listening stopped: Stop, an error, or quitting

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
