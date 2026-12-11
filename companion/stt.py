"""Local speech-to-text with faster-whisper (nothing leaves the machine)."""
import logging
import os

from faster_whisper import WhisperModel

from .config import MODELS

log = logging.getLogger("stt")


class Transcriber:
    def __init__(self, model_name="base.en"):
        opts = dict(
            device="cpu", compute_type="int8", cpu_threads=min(8, os.cpu_count() or 4),
            download_root=os.path.join(MODELS, "whisper"),
        )
        try:  # use the downloaded copy without asking the internet first
            self.model = WhisperModel(model_name, local_files_only=True, **opts)
        except Exception:  # noqa: BLE001  (a new model name: fetch it once)
            self.model = WhisperModel(model_name, **opts)

    def transcribe(self, audio) -> str:
        segments, _ = self.model.transcribe(
            audio, language="en", beam_size=1, condition_on_previous_text=False,
            initial_prompt="Claude is my assistant.",
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        log.info("heard: %r", text)
        return text
