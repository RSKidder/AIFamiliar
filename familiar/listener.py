"""Microphone loop: wake word -> capture one utterance -> hand it off.

Everything here runs locally. Audio only leaves this module as a finished
utterance, and only after the wake word (or a click, or a follow-up window).

States
  wake      listening locally for "Claude" (Vosk, tiny grammar)
  command   recording what you say until you stop talking
  followup  after a reply: listening for more speech without the wake word
  busy      muted while Claude thinks/speaks (so it doesn't hear itself)
  paused    microphone closed entirely
"""
import collections
import json
import logging
import os
import queue
import threading
import time

import numpy as np
import sounddevice as sd
from vosk import KaldiRecognizer, Model, SetLogLevel

from .config import MODELS

log = logging.getLogger("listener")
SR = 16000
BLOCK = 480  # 30 ms
BLOCK_S = BLOCK / SR

# The small Vosk model doesn't know the word "Claude"; it hears "cloud" or
# "clawed". With only those in the grammar, any speech that is merely close gets
# forced onto them. Decoys give near-misses somewhere else to land.
DECOYS = [
    "loud", "crowd", "proud", "allowed", "cloudy", "clouds", "called", "cold", "code", "lord",
    "applaud", "fraud", "clock", "close", "clue", "cool", "claw", "clown", "call", "club",
    "load", "god", "good", "could", "would", "how", "now", "out", "all", "odd", "hello", "hi",
]
PREFIXES = ("hey", "okay")
SENSITIVITY = ("strict", "normal", "loose")
# "claude", "clawed" and "claud" sound the same. Listing all three splits Vosk's
# confidence three ways, so the grammar uses one spelling for the name.
NAME = "clawed"
HOMOPHONES = {"claude", "clawed", "claud"}
NEAR = "cloud"  # a real word: wakes only after "hey"/"okay"


def wake_grammar(wake_words):
    custom = [w for w in wake_words if w not in HOMOPHONES and w != NEAR]
    names = ([NAME] if HOMOPHONES & set(wake_words) else []) + custom
    words = names + [NEAR] + DECOYS
    return json.dumps(names + [f"{p} {w}" for p in PREFIXES for w in names + [NEAR]] + list(PREFIXES) + words + ["[unk]"])


def is_wake(words, i, wake, level):
    """Decide whether words[i] (a Vosk word result) is the wake word.
    Returns (decision, confidence, looked_like_the_name)."""
    w = words[i]
    word = w.get("word")
    is_name = word in wake and word != NEAR or (word in HOMOPHONES and HOMOPHONES & wake)
    is_near = word == NEAR and (NEAR in wake or HOMOPHONES & wake)
    if not (is_name or is_near):
        return False, 0.0, False
    prev = words[i - 1] if i > 0 else None
    prefixed = bool(prev and prev.get("word") in PREFIXES and w["start"] - prev["end"] < 0.6)
    conf = min(w.get("conf", 0), prev.get("conf", 0)) if prefixed else w.get("conf", 0)
    if level == "strict":
        ok = is_name and prefixed and conf >= 0.8
    elif level == "loose":
        ok = conf >= 0.5 and (is_name or prefixed)
    else:  # normal: "hey/okay Claude", or the name alone when clearly heard
        ok = (prefixed and conf >= 0.6) or (is_name and conf >= 0.9)
    return ok, conf, True


class Listener(threading.Thread):
    def __init__(self, settings, on_state, on_level, on_utterance):
        super().__init__(daemon=True, name="listener")
        self.settings = settings
        self.on_state = on_state  # (state:str) -> None
        self.on_level = on_level  # (0..1) -> None
        self.on_utterance = on_utterance  # (np.float32 audio) -> None
        SetLogLevel(-1)
        self.model = Model(os.path.join(MODELS, "vosk-model-small-en-us-0.15"))
        self.grammar = wake_grammar(settings.wake_words)
        self.rec = None
        self.blocks = queue.Queue(maxsize=400)
        self.ring = collections.deque(maxlen=int(12 / BLOCK_S))  # (sample_index, block)
        self.samples_seen = 0
        self.rec_origin = 0
        self.noise = 150.0
        self.state = "paused"
        self.last_source = "command"
        self.cmd = []
        self.speech_seen = False
        self.loud_run = 0
        self.quiet_run = 0
        self.state_since = time.monotonic()
        self.wait_limit = 6.0
        self.stream = None
        self.lock = threading.RLock()
        self.alive = True

    # ---------- control (called from the UI thread) ----------
    def resume(self):
        with self.lock:
            self._open_stream()
            self._enter_wake()

    def pause(self):
        with self.lock:
            self._set("paused")
            self._close_stream()

    def mute(self):
        with self.lock:
            if self.state != "paused":
                self._set("busy")

    def listen_now(self):
        """A click on the dandelion: skip the wake word."""
        with self.lock:
            self._open_stream()
            self._enter_command(prebuffer=[], limit=6.0, state="command")

    def start_followup(self):
        with self.lock:
            if self.state == "paused":
                return
            self._drain()
            self._enter_command(prebuffer=[], limit=self.settings.followup_seconds, state="followup")

    def back_to_wake(self):
        with self.lock:
            if self.state != "paused":
                self._enter_wake()

    def stop(self):
        self.alive = False
        self._close_stream()

    # ---------- internals ----------
    def _set(self, state):
        if state != self.state:
            self.state = state
            self.state_since = time.monotonic()
            self.on_state(state)

    def _open_stream(self):
        if self.stream is None:
            self.stream = sd.InputStream(
                samplerate=SR, channels=1, dtype="int16", blocksize=BLOCK,
                device=self.settings.input_device, callback=self._callback,
            )
            self.stream.start()
            log.info("microphone opened")

    def _close_stream(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            finally:
                self.stream = None
                log.info("microphone closed")
        self._drain()

    def _drain(self):
        while not self.blocks.empty():
            try:
                self.blocks.get_nowait()
            except queue.Empty:
                break

    def _callback(self, indata, frames, t, status):
        try:
            self.blocks.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def _enter_wake(self):
        self.rec = KaldiRecognizer(self.model, SR, self.grammar)
        self.rec.SetWords(True)
        self.rec_origin = self.samples_seen
        self.cmd = []
        self._set("wake")

    def _enter_command(self, prebuffer, limit, state):
        self.cmd = list(prebuffer)
        self.speech_seen = False
        self.loud_run = self.quiet_run = 0
        for b in self.cmd:  # the words right after "Claude" may already be in hand
            self._endpoint(b)
        self.wait_limit = limit
        self._set(state)

    def _threshold(self):
        return max(self.noise * 3.2, 320.0)

    def _endpoint(self, block):
        rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
        if rms > self._threshold():
            self.loud_run += 1
            self.quiet_run = 0
            if self.loud_run >= 3:
                self.speech_seen = True
        else:
            self.loud_run = 0
            self.quiet_run += 1
        return rms

    def run(self):
        while self.alive:
            try:
                block = self.blocks.get(timeout=0.2)
            except queue.Empty:
                self._check_timeout()
                continue
            with self.lock:
                idx = self.samples_seen
                self.samples_seen += len(block)
                self.ring.append((idx, block))
                st = self.state
                if st == "wake":
                    self._wake_step(block)
                elif st in ("command", "followup"):
                    self.cmd.append(block)
                    rms = self._endpoint(block)
                    self.on_level(min(1.0, rms / 4000.0))
                    if self.speech_seen and self.quiet_run * BLOCK_S >= 0.9:
                        self._finish()
                    elif len(self.cmd) * BLOCK_S > 30:
                        self._finish()
                    else:
                        self._check_timeout()

    def _check_timeout(self):
        with self.lock:
            if self.state in ("command", "followup") and not self.speech_seen:
                if time.monotonic() - self.state_since > self.wait_limit:
                    self._enter_wake()

    def _wake_step(self, block):
        rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
        if rms < self.noise * 2.5:
            self.noise = 0.98 * self.noise + 0.02 * max(rms, 30.0)
        if not self.rec.AcceptWaveform(block.tobytes()):
            return
        result = json.loads(self.rec.Result())
        wake = set(self.settings.wake_words)
        level = self.settings.wake_sensitivity if self.settings.wake_sensitivity in SENSITIVITY else "normal"
        words = result.get("result", [])
        for n, w in enumerate(words):
            ok, conf, close = is_wake(words, n, wake, level)
            if close and not ok:
                log.info("ignored a possible wake word (%s, confidence %.2f, %s)", result.get("text"), conf, level)
            if ok:
                end_sample = self.rec_origin + int(w["end"] * SR)
                tail = [b for i, b in self.ring if i + len(b) > end_sample]
                log.info("wake word heard (%s, confidence %.2f)", result.get("text"), conf)
                self._enter_command(prebuffer=tail, limit=6.0, state="command")
                if self.speech_seen and self.quiet_run * BLOCK_S >= 0.9:
                    self._finish()  # the whole request was already said
                return

    def _finish(self):
        audio = np.concatenate(self.cmd).astype(np.float32) / 32768.0
        self.cmd = []
        self.last_source = self.state  # "command" (named) or "followup" (no name)
        self._set("busy")
        log.info("utterance captured: %.1fs", len(audio) / SR)
        self.on_utterance(audio)
