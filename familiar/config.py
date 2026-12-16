"""Paths, user settings (data/settings.json) and the active identity."""
import glob
import json
import logging
import os
import shutil
from dataclasses import asdict, dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
IDENTITIES = os.path.join(ROOT, "identities")
MODELS = os.path.join(ROOT, "models")
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)

SETTINGS_PATH = os.path.join(DATA, "settings.json")
MEMORY_PATH = os.path.join(DATA, "memory.md")
LOG_PATH = os.path.join(DATA, "familiar.log")

VOICES = {
    "af_heart": "Heart (warm)",
    "af_bella": "Bella (bright)",
    "bf_emma": "Emma (British, calm)",
    "am_michael": "Michael (low, steady)",
    "bm_fable": "Fable (British, storyteller)",
    "am_puck": "Puck (playful)",
}


@dataclass
class Settings:
    identity: str = "dandelion"  # a folder in identities/
    voice: str = ""  # empty = the voice the identity chose
    speech_rate: float = 0.0  # 0 = the identity's own pace
    wake_words: list = field(default_factory=lambda: ["claude"])
    wake_sensitivity: str = "normal"  # strict | normal | loose
    followup_seconds: float = 4.0
    whisper_model: str = "base.en"
    model: str = "claude-opus-5-5"
    effort: str = "low"
    quick_replies: bool = True  # answer "are you there?", "thanks" and the like without calling Claude
    web_search: bool = True
    workspace_id: str = ""  # wrkspc_... ; only needed for API keys not scoped to one workspace
    position: list = field(default_factory=list)  # [x, y] of the window
    click_through: bool = True  # clicks pass through the character to what's under it
    captions: bool = True
    input_device: object = None  # None = system default microphone

    def save(self):
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)


def load_settings() -> Settings:
    s = Settings()
    s.fresh = not os.path.exists(SETTINGS_PATH)  # first run on this computer
    if not s.fresh:
        try:
            # utf-8-sig: Notepad and PowerShell may add a byte-order mark
            with open(SETTINGS_PATH, encoding="utf-8-sig") as f:
                for k, v in json.load(f).items():
                    if hasattr(s, k):
                        setattr(s, k, v)
        except (OSError, ValueError):
            # Never overwrite settings we couldn't read: keep a copy to fix by hand.
            logging.exception("settings.json unreadable; using defaults for this run")
            try:
                shutil.copyfile(SETTINGS_PATH, SETTINGS_PATH + ".unreadable")
            except OSError:
                pass
            return s
    s.save()
    return s


class Identity:
    """Who this Familiar is: its form, colors, voice and the reasons behind them.

    Lives in identities/<name>/identity.json next to its art. The dandelion is
    the first one; new ones come from the identity interview.
    """

    def __init__(self, name):
        self.folder = os.path.join(IDENTITIES, name)
        with open(os.path.join(self.folder, "identity.json"), encoding="utf-8") as f:
            self.data = json.load(f)
        d = self.data
        self.key = name
        self.name = d["name"]
        self.form = d["form"]
        self.why = d.get("why", "")
        self.voice = d.get("voice", "af_heart")
        self.speech_rate = float(d.get("speech_rate", 1.0))
        self.colors = d.get("colors", {})
        self.animation = d["animation"]

    def path(self, rel):
        return os.path.join(self.folder, rel)

    def frame_paths(self):
        return sorted(glob.glob(self.path(self.animation["frames"])))

    @property
    def portrait(self):
        return self.path(self.data["portrait"]) if self.data.get("portrait") else None


def list_identities():
    """[(folder, menu label)] for every usable identity, dandelion first.
    Familiars with the same name get (2D) or (3D) so they can be told apart."""
    found = []
    for folder in sorted(os.listdir(IDENTITIES)):
        path = os.path.join(IDENTITIES, folder, "identity.json")
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
            found.append((folder, str(data["name"]), data.get("animation", {}).get("type", "frames")))
        except (OSError, KeyError, ValueError, TypeError):
            continue
    names = [n for _, n, _ in found]
    out = []
    for folder, name, kind in found:
        label = name
        if names.count(name) > 1:
            label += " (2D)" if kind == "svg" else " (3D)"
        out.append((folder, label))
    out.sort(key=lambda x: (x[0] != "dandelion", x[1].lower()))
    return out


def load_identity(settings) -> Identity:
    try:
        return Identity(settings.identity)
    except (OSError, KeyError, ValueError):
        logging.exception("identity %r unusable; falling back to the dandelion", settings.identity)
        return Identity("dandelion")


def setup_logging():
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
