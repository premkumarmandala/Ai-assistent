"""Microphone and meeting-audio capture via WASAPI (PyAudioWPatch).

Meeting audio is captured with WASAPI loopback: whatever plays on the chosen
speaker/headphone device. Only use it where you are allowed to record the meeting.
"""
import logging

import av
import numpy as np
import pyaudiowpatch as pa

log = logging.getLogger(__name__)

TARGET_RATE = 16000  # what Silero VAD and Whisper expect
MIC, LOOPBACK = "mic", "loopback"
DEFAULT_DEVICE, NO_DEVICE = "", "none"  # setting values: follow Windows default / source disabled


def _wasapi_devices(p):
    wasapi = p.get_host_api_info_by_type(pa.paWASAPI)
    devices = [p.get_device_info_by_index(i) for i in range(p.get_device_count())]
    return wasapi, [d for d in devices if d["hostApi"] == wasapi["index"] and d["maxInputChannels"] > 0]


def list_devices() -> dict[str, list[str]]:
    """Names of capture devices: {MIC: [...], LOOPBACK: [...]}."""
    p = pa.PyAudio()
    try:
        _, devices = _wasapi_devices(p)
        return {MIC: [d["name"] for d in devices if not d.get("isLoopbackDevice")],
                LOOPBACK: [d["name"] for d in devices if d.get("isLoopbackDevice")]}
    finally:
        p.terminate()


def _find_device(p, kind: str, name: str) -> dict:
    wasapi, devices = _wasapi_devices(p)
    if name == DEFAULT_DEVICE:
        if kind == LOOPBACK:
            try:
                return p.get_default_wasapi_loopback()
            except LookupError:
                raise OSError("No speaker/headphone device to capture meeting audio from") from None
        if wasapi["defaultInputDevice"] < 0:
            raise OSError("No microphone found")
        return p.get_device_info_by_index(wasapi["defaultInputDevice"])
    for d in devices:
        if d["name"] == name and bool(d.get("isLoopbackDevice")) == (kind == LOOPBACK):
            return d
    raise OSError(f"Audio device not found (unplugged?): {name}")


class Converter:
    """Interleaved float32 audio at any rate / channel count -> 16 kHz mono float32. Streaming (keeps filter state)."""

    def __init__(self, rate: int, channels: int):
        self.rate, self.channels = rate, channels
        self._resampler = av.AudioResampler(format="flt", layout="mono", rate=TARGET_RATE)

    def __call__(self, interleaved: np.ndarray) -> np.ndarray:
        mono = interleaved.reshape(-1, self.channels).mean(axis=1, dtype=np.float32)
        frame = av.AudioFrame.from_ndarray(mono[None, :], format="flt", layout="mono")
        frame.sample_rate = self.rate
        out = [f.to_ndarray().reshape(-1) for f in self._resampler.resample(frame)]
        return np.concatenate(out) if out else np.zeros(0, np.float32)


class AudioSource:
    """One capture stream. Calls on_audio(kind, samples) with 16 kHz mono float32 from PortAudio's thread."""

    def __init__(self, kind: str, device_name: str, on_audio):
        self.kind, self.device_name, self.on_audio = kind, device_name, on_audio
        self.name = ""  # resolved device name, for display
        self._p = self._stream = None

    def open(self) -> None:
        self._p = pa.PyAudio()  # fresh instance so newly plugged-in devices are seen
        try:
            dev = _find_device(self._p, self.kind, self.device_name)
            rate, channels = int(dev["defaultSampleRate"]), dev["maxInputChannels"]
            self._convert = Converter(rate, channels)
            self._stream = self._p.open(format=pa.paFloat32, channels=channels, rate=rate,
                                        input=True, input_device_index=dev["index"],
                                        frames_per_buffer=rate // 10, stream_callback=self._callback)
            self.name = dev["name"]
        except Exception as e:
            self.close()
            if self.kind == MIC and "Errno" in str(e):  # PortAudio host error; privacy settings are a common cause
                raise OSError(f"{e}. Check Windows Settings > Privacy & security > Microphone > "
                              "'Let desktop apps access your microphone'.") from e
            raise

    def _callback(self, data, frame_count, time_info, status):
        try:
            samples = self._convert(np.frombuffer(data, np.float32))
            if samples.size:
                self.on_audio(self.kind, samples)
            return None, pa.paContinue
        except Exception:
            log.exception("Audio callback failed (%s); stopping stream", self.kind)
            return None, pa.paAbort  # the pipeline's watchdog sees the dead stream and reopens it

    def is_active(self) -> bool:
        return self._stream is not None and self._stream.is_active()

    def close(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except OSError:
                pass  # device already gone
        if self._p is not None:
            self._p.terminate()
        self._stream = self._p = None
