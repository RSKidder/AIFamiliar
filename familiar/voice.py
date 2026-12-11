"""Claude's speaking voice: local Kokoro TTS, streamed sentence by sentence."""
import logging
import os
import queue
import re
import threading

import numpy as np
import sounddevice as sd
from kokoro_onnx import Kokoro

from .config import MODELS

log = logging.getLogger("voice")
END = object()


def speakable(text: str) -> str:
    """Strip markup that would sound silly read aloud."""
    text = re.sub(r"```.*?```", " (I've left the code out of what I say aloud.) ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # [label](url) -> label
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[*_#`>|]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Voice:
    def __init__(self, settings, identity, on_level, on_done):
        self.settings = settings
        self.identity = identity
        self.on_level = on_level  # (0..1) while audio plays
        self.on_done = on_done  # () when a reply has finished playing
        self.tts = Kokoro(
            os.path.join(MODELS, "kokoro-v1.0.int8.onnx"),
            os.path.join(MODELS, "voices-v1.0.bin"),
        )
        self.gen = 0
        self.texts = queue.Queue()
        self.audio = queue.Queue()
        threading.Thread(target=self._synth_loop, daemon=True, name="tts").start()
        threading.Thread(target=self._play_loop, daemon=True, name="play").start()

    def synth(self, text):
        samples, sr = self.tts.create(
            text,
            voice=self.settings.voice or self.identity.voice,
            speed=float(self.settings.speech_rate or self.identity.speech_rate),
            lang="en-us",
        )
        return np.asarray(samples, dtype=np.float32), sr

    # Called from any thread.
    def say(self, sentence: str):
        s = speakable(sentence)
        if s:
            self.texts.put((self.gen, s))

    def finish(self):
        self.texts.put((self.gen, END))

    def stop(self):
        self.gen += 1  # everything queued under the old generation is dropped
        self.texts.put((self.gen, END))

    def _synth_loop(self):
        while True:
            gen, item = self.texts.get()
            if gen != self.gen:
                continue
            if item is END:
                self.audio.put((gen, END, 0))
                continue
            try:
                samples, sr = self.synth(item)
                self.audio.put((gen, samples, sr))
            except Exception:  # noqa: BLE001
                log.exception("speech synthesis failed for %r", item)

    def _play_loop(self):
        stream, stream_sr = None, None
        while True:
            gen, samples, sr = self.audio.get()
            if samples is END:
                if stream is not None:
                    stream.stop()
                    stream.close()
                    stream = None
                self.on_level(0.0)
                if gen == self.gen:
                    self.on_done()
                continue
            if gen != self.gen:
                continue
            if stream is None or stream_sr != sr:
                stream = sd.OutputStream(samplerate=sr, channels=1, dtype="float32")
                stream.start()
                stream_sr = sr
            chunk = 1024
            for i in range(0, len(samples), chunk):
                if gen != self.gen:
                    break
                part = samples[i:i + chunk]
                self.on_level(min(1.0, float(np.sqrt(np.mean(part ** 2))) * 6))
                stream.write(part.reshape(-1, 1))
            stream.write(np.zeros((int(sr * 0.12), 1), dtype=np.float32))  # breath between sentences
