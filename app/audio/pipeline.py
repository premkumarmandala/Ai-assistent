"""Live transcription: capture -> VAD segmentation -> Whisper, on a worker thread.

Results reach the UI through Qt signals (delivered on the UI thread). Each source is a
separate stream: the microphone is labelled "You", meeting audio (loopback) "Meeting".
"""
import logging
import queue
import threading
import time

import numpy as np
from PySide6.QtCore import QObject, Signal

from app.audio.capture import LOOPBACK, MIC, NO_DEVICE, AudioSource
from app.audio.transcriber import Transcriber
from app.audio.vad import Segmenter, StreamingVad

log = logging.getLogger(__name__)

SPEAKERS = {MIC: "You", LOOPBACK: "Meeting"}
IDLE, LOADING, LISTENING, PAUSED = "idle", "loading", "listening", "paused"
DEVICE_ERROR = "device_error"  # still running: every source failed, retrying
ERROR = "error"  # stopped because of an error
RUNNING_STATES = (LOADING, LISTENING, PAUSED, DEVICE_ERROR)
MAX_BACKLOG = 300  # ~30 s of 100 ms chunks; past this, audio is dropped instead of growing memory
RETRY_SECONDS = 3


class LiveTranscriber(QObject):
    transcript = Signal(str, str, bool)  # speaker, text, is_final
    status = Signal(str, str)  # state, message
    level = Signal(str, float)  # source kind, loudness 0..1

    def __init__(self, models_dir, source_factory=AudioSource):
        super().__init__()
        self.models_dir, self._source_factory = models_dir, source_factory
        self.state = IDLE
        self._thread = None
        self._stop, self._paused = threading.Event(), threading.Event()

    # ---------- called from the UI thread ----------
    def start(self, devices: dict[str, str], language: str, model: str) -> None:
        """devices: {MIC: name, LOOPBACK: name}; "" = Windows default, "none" = off."""
        if self._thread and self._thread.is_alive():
            return
        self.state = LOADING  # set now so a quick second start/toggle sees it running
        self._stop.clear()
        self._paused.clear()
        self.language = language
        self._thread = threading.Thread(target=self._run, args=(devices, model), daemon=True, name="transcription")
        self._thread.start()

    def pause(self) -> None:
        self._paused.set()

    def resume(self) -> None:
        self._paused.clear()

    def toggle(self, devices, language, model) -> None:
        """One-key control: start if stopped, otherwise pause / resume."""
        if self.state not in RUNNING_STATES:
            self.start(devices, language, model)
        elif self._paused.is_set():
            self.resume()
        else:
            self.pause()

    def stop(self, wait: float = 0) -> None:
        self._stop.set()
        if wait and self._thread:
            self._thread.join(wait)

    # ---------- worker thread ----------
    def _set_status(self, state, message):
        if (state, message) != getattr(self, "_last_status", None):
            self._last_status = (state, message)
            self.state = state
            log.info("Audio %s: %s", state, message)
            self.status.emit(state, message)

    def _run(self, devices, model):
        try:
            kinds = [kind for kind in (MIC, LOOPBACK) if devices.get(kind, NO_DEVICE) != NO_DEVICE]
            if not kinds:
                raise RuntimeError("no audio source selected (Settings > Audio)")
            self._set_status(LOADING, "Loading speech model (first use downloads it)...")
            transcriber = Transcriber(model, self.models_dir)
            self._listen(transcriber, devices, kinds)
        except Exception as e:
            log.exception("Live transcription failed")
            self._set_status(ERROR, f"Stopped: {e}")
            return
        self._set_status(IDLE, "Stopped")  # transcriber goes out of scope here, freeing GPU memory

    def _listen(self, transcriber, devices, kinds):
        audio = queue.Queue(maxsize=MAX_BACKLOG)
        self._dropped = 0

        def on_audio(kind, samples):  # PortAudio thread: only enqueue
            try:
                audio.put_nowait((kind, samples))
            except queue.Full:
                self._dropped += 1

        sources = {kind: self._source_factory(kind, devices[kind], on_audio) for kind in kinds}
        vads = {kind: StreamingVad() for kind in kinds}
        segmenters = {kind: Segmenter() for kind in kinds}
        langs = {}  # last language detected per source, reused for quick partial results
        errors, is_open, next_retry = {}, False, 0.0

        def finish_utterances():
            for kind in kinds:
                for _, clip in segmenters[kind].flush():
                    self._transcribe(transcriber, kind, clip, langs, final=True)
                vads[kind].reset()

        while not self._stop.is_set():
            if self._paused.is_set():
                if is_open:
                    finish_utterances()
                    for source in sources.values():
                        source.close()
                    is_open = False
                    while not audio.empty():
                        audio.get_nowait()
                self._set_status(PAUSED, "Paused: microphone and meeting audio are not being captured")
                time.sleep(0.1)
                continue

            if not is_open or (errors and time.monotonic() >= next_retry):
                self._open_sources(sources, errors)
                is_open, next_retry = True, time.monotonic() + RETRY_SECONDS
                self._report(transcriber, sources, errors)

            try:
                kind, samples = audio.get(timeout=0.5)
            except queue.Empty:
                kind = None
            if kind is not None:
                self.level.emit(kind, _loudness(samples))
                windows, probs = vads[kind].process(samples)
                for event, clip in segmenters[kind].feed(windows, probs):
                    if event == "partial" and audio.qsize() > 3:
                        continue  # behind real time: skip previews, keep final results
                    self._transcribe(transcriber, kind, clip, langs, final=event == "final")

            for kind, source in sources.items():  # watchdog: device unplugged or stream died
                if kind not in errors and not source.is_active():
                    errors[kind] = "device disconnected or stopped"
                    source.close()
            self._report(transcriber, sources, errors)

        if is_open:
            finish_utterances()
        for source in sources.values():
            source.close()

    def _open_sources(self, sources, errors):
        for kind, source in sources.items():
            if source.is_active():
                continue
            source.close()
            try:
                source.open()
                errors.pop(kind, None)
            except Exception as e:
                errors[kind] = str(e)
                log.warning("Could not open %s: %s", kind, e)

    def _report(self, transcriber, sources, errors):
        parts = [f"{SPEAKERS[kind]}: {errors[kind]} (retrying)" if kind in errors else
                 f"{SPEAKERS[kind]}: {source.name}" for kind, source in sources.items()]
        if self._dropped:
            parts.append(f"falling behind, skipped {self._dropped / 10:.0f}s of audio (try a smaller model)")
        state = DEVICE_ERROR if len(errors) == len(sources) else LISTENING
        self._set_status(state, f"{transcriber.name} on {transcriber.device} | " + " | ".join(parts))

    def _transcribe(self, transcriber, kind, clip, langs, final):
        language = self.language
        if language == "auto" and not final:
            language = langs.get(kind, "auto")  # previews reuse the last detected language
        try:
            text, used = transcriber.transcribe(clip, language, fast=not final)
        except Exception:
            log.exception("Transcription of one utterance failed; continuing")
            return
        if final:
            langs[kind] = used
        if text or final:  # an empty final still clears the preview line
            self.transcript.emit(SPEAKERS[kind], text, final)


def _loudness(samples: np.ndarray) -> float:
    """0 at -60 dBFS or quieter, 1 at full scale."""
    rms = float(np.sqrt(np.mean(np.square(samples)))) if samples.size else 0.0
    return min(1.0, max(0.0, (20 * np.log10(rms + 1e-9) + 60) / 60))
