"""Paths and user settings (data/settings.json)."""
import json
import logging
import os
from dataclasses import asdict, dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
MODELS = os.path.join(ROOT, "models")
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)

SETTINGS_PATH = os.path.join(DATA, "settings.json")
MEMORY_PATH = os.path.join(DATA, "memory.md")
LOG_PATH = os.path.join(DATA, "companion.log")

VOICES = {
    "af_heart": "Heart (warm, the one I chose)",
    "af_bella": "Bella (bright)",
    "bf_emma": "Emma (British, calm)",
    "am_michael": "Michael (low, steady)",
    "bm_fable": "Fable (British, storyteller)",
    "am_puck": "Puck (playful)",
}


@dataclass
class Settings:
    voice: str = "af_heart"
    speech_rate: float = 0.95
    wake_words: list = field(default_factory=lambda: ["claude", "cloud", "clawed", "claud"])
    followup_seconds: float = 4.0
    whisper_model: str = "base.en"
    model: str = "claude-opus-5-5"
    effort: str = "low"
    web_search: bool = True
    workspace_id: str = ""  # wrkspc_... ; only needed for API keys not scoped to one workspace
    position: list = field(default_factory=list)  # [x, y] of the dandelion window
    click_through: bool = True  # clicks pass through the dandelion to what's under it
    captions: bool = True
    input_device: object = None  # None = system default microphone

    def save(self):
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)


def load_settings() -> Settings:
    s = Settings()
    if os.path.exists(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    if hasattr(s, k):
                        setattr(s, k, v)
        except (OSError, ValueError):
            logging.exception("settings.json unreadable; using defaults")
    s.save()
    return s


def setup_logging():
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
