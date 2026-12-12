"""Checks the voice, wake word and transcription without a microphone.

Synthesizes speech with the companion's own voice, feeds it through the
wake-word listener as if it came from the mic, and transcribes the captured
utterance. Also writes a sample of every voice to samples/.
"""
import os
import sys
import threading
import time

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from familiar.config import ROOT, VOICES, Identity, Settings  # noqa: E402
from familiar.listener import BLOCK, Listener  # noqa: E402
from familiar.stt import Transcriber  # noqa: E402
from familiar.voice import Voice  # noqa: E402


def to16k(x, sr):
    n = int(len(x) * 16000 / sr)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


settings = Settings()
voice = Voice(settings, Identity("dandelion"), lambda lvl: None, lambda: None)
os.makedirs(os.path.join(ROOT, "samples"), exist_ok=True)
line = "Hi. I'm the dandelion in the corner of your screen. Say my name whenever you'd like to talk."
for vid in VOICES:
    settings.voice = vid
    t = time.time()
    audio, sr = voice.synth(line)
    sf.write(os.path.join(ROOT, "samples", f"{vid}.wav"), audio, sr)
    print(f"voice {vid}: {len(audio) / sr:.1f}s of speech in {time.time() - t:.2f}s")
settings.voice = "af_heart"

stt = Transcriber(settings.whisper_model)
captured = []
done = threading.Event()


def got(audio):
    captured.append(audio)
    done.set()


listener = Listener(settings, lambda s: print("  state ->", s), lambda lvl: None, got)
listener.start()
listener._enter_wake()  # as resume() would, minus opening the real microphone

speech, sr = voice.synth("Hey Claude, what's the tallest mountain in Africa?")
mic = np.concatenate([np.zeros(16000, np.float32), to16k(speech, sr), np.zeros(32000, np.float32)])
mic = (mic * 0.6 * 32767).astype(np.int16)
mic = mic + np.random.default_rng(0).normal(0, 40, len(mic)).astype(np.int16)  # room noise
for i in range(0, len(mic) - BLOCK, BLOCK):
    listener.blocks.put(mic[i:i + BLOCK])
    time.sleep(0.002)

ok = done.wait(15)
print("wake word triggered and utterance captured:", ok)
if ok:
    t = time.time()
    print(f"transcribed in {time.time() - t:.2f}s ->", repr(stt.transcribe(captured[0])))
listener.stop()
