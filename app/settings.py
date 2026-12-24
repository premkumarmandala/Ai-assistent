"""User settings, stored as INI at %APPDATA%\\AIMeetingAssistant\\settings.ini."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings

APP_NAME = "AIMeetingAssistant"
APP_VERSION = "1.0.0"
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
LOG_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
KB_PATH = LOG_DIR / "knowledge.db"  # extracted text + embeddings of the user's documents
HISTORY_PATH = LOG_DIR / "meetings.db"  # transcripts, answers, notes and summaries of past meetings
# Models (2-5 GB) live next to the program, not in AppData: the installer lets you pick a drive with room for them.
# The installed app is per-user, so this folder is writable.
APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
MODELS_DIR = APP_DIR / "models"

HOTKEY_LABELS = {
    "hotkeys/toggle_overlay": "Show / hide assistant",
    "hotkeys/toggle_compact": "Compact presentation mode",
    "hotkeys/show_dashboard": "Show dashboard",
    "hotkeys/toggle_capture": "Toggle capture exclusion",
    "hotkeys/toggle_listening": "Start / pause listening",
    "hotkeys/answer_last": "Answer the last thing said",
    "hotkeys/more_detail": "More detail on the last answer",
    "hotkeys/talking_points": "Talking points for the current topic",
    "hotkeys/focus_chat": "Type a question",
}

DEFAULTS = {
    "theme": "dark",
    "overlay/opacity": 95,
    "overlay/always_on_top": True,
    "overlay/capture_exclusion": True,
    "overlay/compact": False,
    "overlay/size": "medium",
    "hotkeys/toggle_overlay": "Ctrl+Alt+H",
    "hotkeys/toggle_compact": "Ctrl+Alt+P",  # Ctrl+Alt+M was taken by another app on the dev machine
    "hotkeys/show_dashboard": "Ctrl+Alt+D",
    "hotkeys/toggle_capture": "Ctrl+Alt+X",
    "hotkeys/toggle_listening": "Ctrl+Alt+L",
    "audio/mic_device": "",  # "" = Windows default, "none" = off
    "audio/loopback_device": "",
    "audio/language": "auto",
    "audio/model": "auto",
    "hotkeys/answer_last": "Ctrl+Alt+A",
    "hotkeys/more_detail": "Ctrl+Alt+E",
    "hotkeys/talking_points": "Ctrl+Alt+T",
    "hotkeys/focus_chat": "Ctrl+Alt+Q",
    "ai/provider": "gemini",  # per-provider base_url / model live under ai/<provider>/...; keys in Credential Manager
    "ai/context": "",
    "ai/auto_answer": True,
    "ai/answer_from": "both",  # or "meeting": only the other participants' questions
    "ai/answer_length": "short",
    "kb/use_in_answers": True,
    "history/save": True,
    "history/auto_summary": True,
}


class Settings:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path or CONFIG_DIR / "settings.ini")
        self._q = QSettings(str(self.path), QSettings.IniFormat)

    def get(self, key: str):
        default = DEFAULTS.get(key)
        if default is None:  # e.g. window geometry blobs
            return self._q.value(key)
        return self._q.value(key, default, type=type(default))  # INI stores strings; coerce back

    def set(self, key: str, value) -> None:
        self._q.setValue(key, value)
