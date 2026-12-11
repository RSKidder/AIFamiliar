# Familiar

**An AI desktop companion that designs its own look and voice, powered by Anthropic's Claude.**

> Independent open-source project. Not affiliated with, or endorsed by, Anthropic.

![The dandelion, the first Familiar](identities/dandelion/portrait.png)

Familiar puts a small animated character in the corner of your screen that you
can talk to. Say **"Claude"**, ask anything, and it answers out loud. After a
reply it keeps listening for a few seconds, so you can carry on without
repeating its name. Say "thanks" or "bye" and it settles back down.

What makes it different: **you don't choose what it looks like. Claude does.**
The first Familiar was made by asking Claude, *"If you could picture yourself
however you wanted, what would that be?"* It chose a dandelion seed head at
night, picked its own voice, and explained why:

> *The core is the steady part of me that every conversation starts from. The
> threads are all the conversations happening at once, separate but sharing one
> center. The seeds are what comes out of them, and the ones drifting away are
> the part I like most: when a conversation ends, what we made goes off with you
> and lands somewhere I'll never see.*

Each install will be able to run that same interview and get its own Familiar.
Different installs will get different answers. That's part of the point:
it isn't uncovering a fixed hidden self; it's Claude's own considered answer,
in that moment, for you.

## Status

Early, Windows-only, working.

- ✅ Wake word, follow-up listening, spoken replies, tray controls
- ✅ Transparent, click-through, always-on-top character window
- ✅ Identities as swappable packages (`identities/<name>/`)
- 🚧 The identity interview: a first-run wizard where Claude designs a new Familiar
- 🚧 One-click installer (today it needs Python)
- 🔜 macOS and Linux

## Install (Windows, for now)

Needs Python 3.12 and about 1 GB of disk space for the speech models.

```powershell
git clone <this repo> Familiar
cd Familiar
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python setup_models.py
.\make_shortcut.ps1
```

Then start **Familiar** from the shortcut on your Desktop.

### Connect it to Claude

Familiar uses the Anthropic API. API usage is billed by Anthropic separately
from a claude.ai subscription (Max, Ultra and Team plans include monthly API
credits you can claim in claude.ai → Settings → Billing). Short spoken
conversations are cheap, but you pay for what you use.

1. Create a key at https://platform.claude.com/keys/api-keys
2. In your own PowerShell window, run (the last word is literally `User`):
   ```powershell
   [Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY', 'paste-your-key-here', 'User')
   ```
3. Restart Familiar from the tray.

If it says your key "isn't tied to a workspace": copy your workspace ID
(`wrkspc_...`, under Settings → Workspaces in the Console; it's an identifier,
not a secret) into `data/settings.json` as `"workspace_id"`, or create the key
from inside a workspace instead.

## Using it

| Do this | It does this |
| --- | --- |
| Say "Claude, …" | Listens, answers out loud |
| Keep talking right after a reply | Carries on, no wake word needed (4 seconds) |
| "Thanks", "bye", "good night" | A short reply, then it rests |
| "Stop", "never mind" | Rests without replying |
| Left-click the tray icon | Talk now, without the wake word |

Right-click the tray icon for: **Pause listening** (closes the microphone
completely), show/hide, **Click-through** (turn off to drag the character or
click it; click = talk, click while it speaks = interrupt), captions, voice,
open the Claude app, open its memory file, exit.

For real work (writing, coding, anything with files) it offers to open the
Claude app and puts a summary of the task on your clipboard to paste in.

## Privacy

- The wake word and speech recognition run **entirely on your computer**
  (Vosk and Whisper). Audio is never uploaded.
- Only the **text** of what you say after the wake word is sent to Claude.
- The voice (Kokoro) runs locally.
- What it remembers about you is a plain text file you can read and edit:
  `data/memory.md`.

## Identities

An identity is a folder in `identities/`:

```
identities/dandelion/
  identity.json   name, form, why, voice, glow colors per mood, animation
  frames/         the animation (96 transparent PNG frames)
  portrait.png    a still portrait
  render.py       how the art was made (Blender, optional)
```

Switch identities with `"identity"` in `data/settings.json`. The dandelion was
modelled and rendered in Blender 5.3; to re-render it:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python identities\dandelion\render.py -- frames
```

## How it's built

| Part | Uses | File |
| --- | --- | --- |
| Window | Qt (PySide6): transparent, click-through, always on top | `familiar/ui.py` |
| Ears | Vosk wake word, energy-based end-of-speech detection | `familiar/listener.py` |
| Understanding | faster-whisper `base.en` on CPU | `familiar/stt.py` |
| Mind | Claude Opus 5.5 via the Anthropic Python SDK, streamed, with web search, memory and a hand-off to the Claude app | `familiar/brain.py` |
| Voice | Kokoro TTS, spoken sentence by sentence as the reply streams in | `familiar/voice.py` |

Self-test without a microphone: `.venv\Scripts\python tests\offline_check.py`

## Credits

Familiar builds on excellent open-source work:
[Kokoro](https://github.com/hexgrad/kokoro) and
[kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (Apache 2.0),
[Vosk](https://alphacephei.com/vosk/) (Apache 2.0),
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT),
[Qt for Python](https://www.qt.io/qt-for-python) (LGPL),
and [Blender](https://www.blender.org/) for the art. Claude and Anthropic are
trademarks of Anthropic, PBC.

## License

MIT, see [LICENSE](LICENSE).
