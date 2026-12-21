"""Dark / light themes: Fusion style + palette + a small stylesheet."""
from string import Template

from PySide6.QtGui import QColor, QPalette

COLORS = {
    "dark": dict(window="#1d1f24", base="#25272d", alt="#2e3138", text="#e8e9ec", muted="#9aa0aa",
                 accent="#4f8cff", border="#383b44", sidebar="#16171b"),
    "light": dict(window="#f5f6f8", base="#ffffff", alt="#eceef2", text="#1f2328", muted="#5d636e",
                  accent="#2563eb", border="#d5d8de", sidebar="#e8eaee"),
}

_QSS = Template("""
QFrame#sidebarPanel { background: $sidebar; border: none; border-right: 1px solid $border; }
#sidebar { background: transparent; border: none; font-size: 14px; outline: 0; }
#sidebar::item { padding: 10px 14px; margin: 2px 8px; border-radius: 6px; color: $text; }
#sidebar::item:selected { background: $accent; color: white; }
#sidebar::item:hover:!selected { background: $alt; }
QLabel#appTitle { font-size: 15px; font-weight: 600; padding: 18px 16px 10px 16px; }
QLabel#pageTitle { font-size: 22px; font-weight: 600; }
QLabel[muted="true"] { color: $muted; }
QFrame#card { background: $base; border: 1px solid $border; border-radius: 10px; }
QLabel#cardTitle { font-size: 12px; font-weight: 600; color: $muted; }
QFrame#overlayFrame { background: $window; border: 1px solid $border; }
QLabel#overlayTitle { font-size: 13px; font-weight: 600; }
QLabel#sectionTitle { font-size: 11px; font-weight: 600; color: $muted; }
QLabel#pill { border-radius: 9px; padding: 2px 8px; font-size: 11px; background: $alt; color: $muted; }
QLabel#pill[state="ok"] { background: #1f7a4a; color: white; }
QLabel#pill[state="warn"] { background: #946c0f; color: white; }
QLabel#pill[state="bad"] { background: #a33030; color: white; }
QPlainTextEdit, QTextEdit, QLineEdit, QComboBox { background: $base; border: 1px solid $border;
    border-radius: 6px; padding: 4px 6px; selection-background-color: $accent; }
QLineEdit:focus, QPlainTextEdit:focus { border-color: $accent; }
QPushButton { background: $alt; border: 1px solid $border; border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { border-color: $accent; }
QPushButton:disabled { color: $muted; }
QPushButton#primary { background: $accent; color: white; border: none; }
QPushButton#primary:disabled { background: $alt; color: $muted; border: 1px solid $border; }
QProgressBar { background: $alt; border: none; border-radius: 4px; }
QProgressBar::chunk { background: $accent; border-radius: 4px; }
QPushButton#small { padding: 3px 9px; font-size: 11px; }
QListWidget#questionList { background: $base; border: 1px solid $border; border-radius: 6px; padding: 2px;
    outline: 0; }
QListWidget#questionList::item { padding: 4px; border-bottom: 1px solid $border; }
QListWidget#questionList::item:hover { background: $alt; }
QListWidget#questionList::item:selected { background: $accent; color: white; }
QTreeWidget { background: $base; border: 1px solid $border; border-radius: 6px; outline: 0; }
QTreeWidget::item { padding: 4px 2px; }
QTreeWidget::item:selected { background: $accent; color: white; }
QHeaderView::section { background: $alt; color: $muted; border: none; border-bottom: 1px solid $border;
    padding: 4px 6px; }
QToolButton#overlayButton { border: none; padding: 2px 7px; font-size: 13px; }
QToolButton#overlayButton:hover { background: $alt; border-radius: 4px; }
""")


def apply_theme(app, name: str) -> None:
    c = COLORS.get(name, COLORS["dark"])
    app.setStyle("Fusion")
    pal = QPalette()
    for role, key in [(QPalette.Window, "window"), (QPalette.WindowText, "text"), (QPalette.Base, "base"),
                      (QPalette.AlternateBase, "alt"), (QPalette.Text, "text"), (QPalette.Button, "alt"),
                      (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                      (QPalette.ToolTipBase, "base"), (QPalette.ToolTipText, "text"),
                      (QPalette.PlaceholderText, "muted")]:
        pal.setColor(role, QColor(c[key]))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(c["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(_QSS.substitute(c))


def set_pill(label, text: str, state: str) -> None:
    """state: ok | warn | bad | idle. Re-polish so the [state=...] selector takes effect."""
    label.setText(text)
    label.setProperty("state", state)
    label.style().unpolish(label)
    label.style().polish(label)
