"""Downloads the local speech models into ./models (run once)."""
import io
import os
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(ROOT, "models")

FILES = {
    "kokoro-v1.0.int8.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
VOSK = ("vosk-model-small-en-us-0.15", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip")


def fetch(url):
    print("Downloading", url)
    with urllib.request.urlopen(url) as r:
        return r.read()


def main():
    os.makedirs(MODELS, exist_ok=True)
    for name, url in FILES.items():
        path = os.path.join(MODELS, name)
        if not os.path.exists(path):
            data = fetch(url)
            with open(path, "wb") as f:
                f.write(data)
    name, url = VOSK
    if not os.path.isdir(os.path.join(MODELS, name)):
        zipfile.ZipFile(io.BytesIO(fetch(url))).extractall(MODELS)
    print("Preparing the Whisper speech-to-text model (first run downloads it)...")
    from faster_whisper import WhisperModel

    WhisperModel("base.en", device="cpu", compute_type="int8", download_root=os.path.join(MODELS, "whisper"))
    print("All models ready.")


if __name__ == "__main__":
    sys.exit(main())
