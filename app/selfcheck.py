"""`AIMeetingAssistant.exe --self-check [report.txt]`: loads every part of the app (libraries, DLLs, bundled model
files, Windows APIs) without showing windows, opening microphones or sending anything, and writes a report.

The build script runs it on the built app, where a missing DLL or data file would otherwise only show up
mid-meeting. Exit code 0 = everything loaded.
"""
import logging
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from app.settings import APP_VERSION, LOG_DIR, MODELS_DIR


def _qt():
    from app.history.store import export
    meeting = {"title": "Self-check", "started": 0, "ended": 60, "summary": "## Summary\nతెలుగు", "notes": "",
               "answers": [], "lines": [{"time": 0, "speaker": "You", "text": "Hello"}]}
    with tempfile.TemporaryDirectory() as folder:
        export(meeting, Path(folder) / "check.pdf")  # Qt's PDF writer + fonts
        size = (Path(folder) / "check.pdf").stat().st_size
    return f"PDF export {size} bytes"


def _capture():
    from PySide6.QtWidgets import QWidget

    from app.win.capture import set_capture_exclusion
    window = QWidget()  # never shown: a native handle is enough for the API call
    _, detail = set_capture_exclusion(int(window.winId()), True)
    window.deleteLater()
    if "confirmed" not in detail:
        raise RuntimeError(detail)
    return detail


def _audio():
    from app.audio.capture import LOOPBACK, MIC, list_devices
    devices = list_devices()
    return f"{len(devices[MIC])} microphones, {len(devices[LOOPBACK])} meeting-audio outputs"


def _vad():
    import numpy as np

    from app.audio.vad import StreamingVad
    _, probs = StreamingVad().process(np.zeros(16000, np.float32))
    return f"{len(probs)} windows of silence scored"


def _speech():
    import ctranslate2

    from app.audio.transcriber import _put_cuda_libs_on_path
    gpus = ctranslate2.get_cuda_device_count()
    if not gpus:
        return f"CTranslate2 {ctranslate2.__version__}, no NVIDIA GPU: transcription uses the CPU"
    _put_cuda_libs_on_path()
    import ctypes
    for dll in ("cublas64_12.dll", "cublasLt64_12.dll"):  # what CTranslate2 loads by name, searching PATH
        ctypes.WinDLL(dll, winmode=0)
    return f"CTranslate2 {ctranslate2.__version__}, {gpus} NVIDIA GPU(s), cuBLAS found"


def _speech_model():
    """Load the speech model and transcribe a second of silence, if it was downloaded already."""
    import ctranslate2
    import numpy as np
    from faster_whisper import download_model

    from app.audio.transcriber import Transcriber
    gpu = ctranslate2.get_cuda_device_count() > 0
    name = "large-v3-turbo" if gpu else "small"  # what Automatic picks
    try:
        download_model(name, cache_dir=str(MODELS_DIR), local_files_only=True)
    except Exception:
        return f"{name} not downloaded yet: skipped (it downloads when you first start listening)"
    transcriber = Transcriber(name, MODELS_DIR)  # the same name on both devices: a GPU failure can't download
    transcriber.transcribe(np.zeros(16000, np.float32), "en")
    if gpu and transcriber.device != "GPU":
        raise RuntimeError("the GPU is there but transcription fell back to the CPU (see app.log)")
    return f"{transcriber.name} transcribed on the {transcriber.device}"


def _search_model():
    """Embed a sentence with the document-search model, if it was downloaded already."""
    from huggingface_hub import try_to_load_from_cache

    from app.kb.embedder import MODEL_FILE, REPO, TOKENIZER_FILE, Embedder
    if not all(isinstance(try_to_load_from_cache(REPO, f, cache_dir=str(MODELS_DIR)), str)
               for f in (MODEL_FILE, TOKENIZER_FILE)):
        return "multilingual-e5-small not downloaded yet: skipped (it downloads when you first add a document)"
    vectors = Embedder(MODELS_DIR).embed(["Is the data encrypted?"], query=True)
    return f"multilingual-e5-small embedded a question ({vectors.shape[1]} numbers)"


def _models():
    found = sorted(p.name.removeprefix("models--") for p in MODELS_DIR.glob("models--*"))
    return f"{MODELS_DIR}: " + (", ".join(found) if found else "none yet (downloaded on first use)")


def _documents():
    import onnxruntime
    import pypdf
    import tokenizers
    return f"onnxruntime {onnxruntime.__version__}, tokenizers {tokenizers.__version__}, pypdf {pypdf.__version__}"


def _ai_client():
    from app.ai.providers import make_client
    make_client("http://localhost:9/v1", "")  # built, never used: nothing is sent
    import openai
    return f"openai {openai.__version__}"


def _https():
    import httpx2
    import huggingface_hub
    httpx2.create_ssl_context()  # the Windows certificate store (truststore), as model downloads and AI requests use
    return f"certificates from Windows; huggingface_hub {huggingface_hub.__version__} (model downloads)"


def _keyring():
    import keyring
    backend = type(keyring.get_keyring()).__module__
    if "Windows" not in backend:
        raise RuntimeError(f"API keys would not go to Windows Credential Manager (backend {backend})")
    return "Windows Credential Manager"


def _sqlite():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t (x)")
    return f"SQLite {sqlite3.sqlite_version}"


CHECKS = [("Qt, fonts and PDF export", _qt), ("Capture exclusion API", _capture),
          ("Audio devices (WASAPI)", _audio), ("Voice detection (Silero VAD)", _vad),
          ("Speech recognition (CTranslate2)", _speech), ("Document search and reading", _documents),
          ("AI client", _ai_client), ("HTTPS and model downloader", _https), ("API key storage", _keyring),
          ("Database", _sqlite), ("Downloaded models", _models), ("Speech model", _speech_model),
          ("Document search model", _search_model)]


def run(report_path=None) -> bool:
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv[:1])
    lines, ok = [f"AI Meeting Assistant {APP_VERSION} self-check, {time.strftime('%Y-%m-%d %H:%M:%S')}",
                 f"Program: {sys.executable} ({'built app' if getattr(sys, 'frozen', False) else 'source'})"], True
    for name, check in CHECKS:
        start = time.perf_counter()
        try:
            detail, passed = check(), True
        except Exception as e:
            detail, passed = f"{type(e).__name__}: {e}", False
            logging.getLogger(__name__).exception("Self-check failed: %s", name)
        ok &= passed
        lines.append(f"{'PASS' if passed else 'FAIL'}  {name} ({time.perf_counter() - start:.1f} s): {detail}")
    lines.append("All checks passed." if ok else "Some checks FAILED.")
    app.processEvents()
    path = Path(report_path or LOG_DIR / "self-check.txt")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ok


def main(argv) -> int:
    i = argv.index("--self-check")
    report = argv[i + 1] if len(argv) > i + 1 else None
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    return 0 if run(report) else 1
