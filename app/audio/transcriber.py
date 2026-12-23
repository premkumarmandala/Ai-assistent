"""Speech recognition with Faster-Whisper: GPU when available, CPU otherwise. Runs fully offline after the
model is downloaded once."""
import logging
import os
import sys

import numpy as np

log = logging.getLogger(__name__)

AUTO_MODEL = "auto"  # large-v3-turbo on GPU, small on CPU
MODELS = {AUTO_MODEL: "Automatic", "small": "small (fast, CPU friendly)",
          "large-v3-turbo": "large-v3-turbo (GPU, good English)",
          "large-v3": "large-v3 (GPU, best for Telugu, slower)"}
LANGUAGES = {"auto": "Auto (English / Telugu)", "en": "English", "te": "Telugu"}
AUTO_CHOICES = ("en", "te")


def _put_cuda_libs_on_path():
    if getattr(sys, "frozen", False):  # the built app: PyInstaller's nvidia.cublas hook keeps the package layout
        bin_dir = os.path.join(sys._MEIPASS, "nvidia", "cublas", "bin")
    else:
        try:
            import nvidia.cublas
        except ImportError:
            return
        bin_dir = os.path.join(list(nvidia.cublas.__path__)[0], "bin")
    if os.path.isdir(bin_dir) and bin_dir not in os.environ["PATH"]:
        # ctranslate2 loads cuBLAS by file name, so os.add_dll_directory is not enough
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ["PATH"]


def _model_path(name: str, models_dir) -> str:
    """Local copy if present (no network at all), otherwise download it once."""
    from faster_whisper import download_model

    try:
        return download_model(name, cache_dir=str(models_dir), local_files_only=True)
    except Exception:
        log.info("Downloading speech model %s to %s", name, models_dir)
        return download_model(name, cache_dir=str(models_dir))


class Transcriber:
    """Loads a Whisper model (downloads it on first use). Slow: construct it off the UI thread."""

    def __init__(self, model_name: str, models_dir):
        import ctranslate2
        from faster_whisper import WhisperModel

        _put_cuda_libs_on_path()
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        self.model = None
        if ctranslate2.get_cuda_device_count() > 0:
            self.name = "large-v3-turbo" if model_name == AUTO_MODEL else model_name
            try:
                self.model = WhisperModel(_model_path(self.name, models_dir), device="cuda",
                                          compute_type="int8_float16")
                self._warm_up()  # CUDA libraries load lazily: fail here rather than mid-meeting
                self.device = "GPU"
            except Exception as e:
                log.warning("GPU transcription unavailable, falling back to CPU: %s", e)
                self.model = None
        if self.model is None:
            self.name = "small" if model_name == AUTO_MODEL else model_name
            self.model = WhisperModel(_model_path(self.name, models_dir), device="cpu", compute_type="int8",
                                      cpu_threads=max(2, (os.cpu_count() or 4) // 2))
            self.device = "CPU"
        log.info("Speech model ready: %s on %s", self.name, self.device)

    def _warm_up(self):
        list(self.model.transcribe(np.zeros(16000, np.float32), language="en")[0])

    def detect_language(self, audio: np.ndarray) -> str:
        """The likelier of English and Telugu (unrestricted detection often guesses Hindi or Tamil)."""
        _, _, probs = self.model.detect_language(audio)
        scores = dict(probs)
        return max(AUTO_CHOICES, key=lambda lang: scores.get(lang, 0.0))

    def transcribe(self, audio: np.ndarray, language: str, fast: bool = False) -> tuple[str, str]:
        """audio: 16 kHz mono float32. language: 'en', 'te' or 'auto'. Returns (text, language used)."""
        if language == "auto":
            language = self.detect_language(audio)
        segments, _ = self.model.transcribe(
            audio, language=language, beam_size=1 if fast else 5, without_timestamps=True,
            condition_on_previous_text=False, vad_filter=False)  # audio is already VAD-segmented
        # Whisper's own hallucination guard: likely-silence segments with low confidence
        text = " ".join(s.text.strip() for s in segments if not (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0))
        return text.strip(), language
