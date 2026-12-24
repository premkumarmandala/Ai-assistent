"""Assistant window: chat box and size presets (rendered off-screen, nothing sent)."""
from app.settings import Settings
from app.ui.overlay import SIZES, Overlay


def test_chat_box_sends_typed_question_in_both_views(app, tmp_path):
    overlay = Overlay(Settings(tmp_path / "s.ini"))
    sent = []
    overlay.question_typed.connect(sent.append)
    for compact in (False, True):
        if overlay.compact != compact:
            overlay.toggle_compact()
        overlay.show()
        app.processEvents()
        assert overlay.chat_box.isVisible()
        overlay.chat_box.setText("  What is our SLA?  ")
        overlay.chat_box.returnPressed.emit()
        assert overlay.chat_box.text() == ""
    overlay.chat_box.setText("   ")
    overlay.chat_box.returnPressed.emit()  # blank: nothing sent
    assert sent == ["What is our SLA?", "What is our SLA?"]
    overlay.close()


def test_size_presets_keep_the_top_right_corner_on_screen(app, tmp_path):
    settings = Settings(tmp_path / "s.ini")
    overlay = Overlay(settings)
    overlay.show()
    app.processEvents()
    area = overlay.screen().availableGeometry()
    for name, (_, width, height) in SIZES.items():
        right, top = overlay.geometry().right(), overlay.geometry().top()
        overlay.set_size(name)
        geometry = overlay.geometry()
        assert (geometry.width(), geometry.height()) == (min(width, area.width()), min(height, area.height()))
        assert area.contains(geometry)
        if area.contains(right, top) and width <= right - area.left() + 1:
            assert geometry.right() == right
    assert settings.get("overlay/size") == "xlarge"
    overlay.close()
