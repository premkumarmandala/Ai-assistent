"""The --self-check the build script runs on the built app also passes from source."""
from app.selfcheck import CHECKS, run


def test_self_check_passes_and_writes_a_report(app, tmp_path):
    report = tmp_path / "report.txt"
    assert run(report), report.read_text(encoding="utf-8")
    lines = report.read_text(encoding="utf-8").splitlines()
    assert sum(line.startswith("PASS") for line in lines) == len(CHECKS)
    assert lines[-1] == "All checks passed."


def test_self_check_reports_a_failure(app, tmp_path, monkeypatch):
    def broken():
        raise OSError("cublas64_12.dll not found")

    monkeypatch.setattr("app.selfcheck.CHECKS", [("Speech recognition", broken)])
    report = tmp_path / "report.txt"
    assert not run(report)
    text = report.read_text(encoding="utf-8")
    assert "FAIL  Speech recognition" in text and "OSError: cublas64_12.dll not found" in text
    assert text.splitlines()[-1] == "Some checks FAILED."


def test_no_console_does_not_crash_printing_libraries(monkeypatch, tmp_path):
    """The built app and pythonw have no stdout / stderr; download progress bars write to them."""
    import sys

    from tqdm import tqdm

    from app import main
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    main.setup_logging()
    for _ in tqdm(range(3)):  # what huggingface_hub does while downloading a model
        pass
    print("no console here")
