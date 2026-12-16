# Familiar

**An AI desktop companion that designs its own look and voice, powered by Anthropic's Claude.**

> Independent open-source project. Not affiliated with, or endorsed by, Anthropic.

> [!IMPORTANT]
> **Familiar needs an Anthropic API key with credits.** It talks to Claude
> through the Anthropic API, which is billed pay-as-you-go: roughly 1 to 3 cents
> per spoken exchange on the default model, and less on cheaper ones. A claude.ai
> subscription (Free, Pro or Max) doesn't cover it on its own. See
> [What it costs](#connect-it-to-claude). Windows 10 and 11 only, for now.

![The dandelion, the first Familiar](identities/dandelion/portrait.png)

Familiar puts a small animated character in the corner of your screen that you
can talk to. Say **"Hey Claude"**, ask anything, and it answers out loud. After a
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

On first run, each install asks Claude that same question and gets its own
Familiar: a form, colors, a voice, and Claude's reasons, drawn as layered
artwork that moves. Different installs get different answers. That's part of the point:
it isn't uncovering a fixed hidden self; it's Claude's own considered answer,
in that moment, for you.

## Status

Early, Windows-only, working.

- ✅ Wake word, follow-up listening, spoken replies, tray controls
- ✅ Transparent, click-through, always-on-top character window
- ✅ Identities as swappable packages (`identities/<name>/`)
- ✅ The identity interview: on first run (or from the tray) Claude designs a new Familiar
- ✅ Switch between your Familiars from the tray
- ✅ Free, instant answers to simple things; choose the Claude model from the tray
- 🚧 One-click installer (today it needs Python)
- 🔜 macOS and Linux

## Prerequisites

**You need**

| What | Why | Get it |
| --- | --- | --- |
| Windows 10 or 11 (64-bit) | macOS and Linux aren't supported yet | |
| Python 3.12 | runs Familiar | `winget install Python.Python.3.12` or [python.org](https://www.python.org/downloads/) |
| Git (or download the ZIP from GitHub) | to get the code | `winget install Git.Git` |
| A microphone and speakers | it listens and talks out loud | |
| An Anthropic Console account with API credits, and an API key | Claude's replies and the identity interview | [platform.claude.com](https://platform.claude.com) (see "Connect it to Claude") |
| About 1.5 GB of free disk space | speech models and Python packages | |
| An internet connection | setup downloads; every reply comes from Claude | |

A claude.ai subscription on its own isn't enough. Familiar runs on API credits
(see "What it costs" below).

**You don't need to install separately**

- **The voice and hearing.** Speech recognition (Whisper), the wake word (Vosk)
  and the voice (Kokoro) are open-source models that `setup_models.py`
  downloads into the project's `models/` folder. They run on your computer:
  your audio never leaves it, only the text you said is sent to Claude.
- **A graphics card.** Everything runs on the CPU.
- **Blender.** It was only used to draw the dandelion. Familiars made in the
  interview are drawn by Claude itself.

**Optional**

- **The Claude desktop app.** When you ask for real work (writing, coding, long
  research), Familiar offers to open it. Without it, that one feature does nothing.

## Install

```powershell
git clone https://github.com/RSKidder/AIFamiliar.git Familiar
cd Familiar
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python setup_models.py
powershell -ExecutionPolicy Bypass -File .\make_shortcut.ps1
```

Then start **Familiar** from the shortcut on your Desktop. The first time, it
opens **Meet your Familiar**, where Claude designs itself (you can skip it and
keep the dandelion). If you'd like, tell it what you think and choose **Refine
this one**: it's still Claude's self-portrait, so it decides what to change, and
says why. **Start over** asks for a different form altogether. Meet another any
time from the tray (**Familiar → Meet a new Familiar…**); new Familiars are
saved next to the old ones, never over them.

### Connect it to Claude

**What it costs.** Familiar uses Anthropic API credits, not your claude.ai
subscription's usage. Anthropic doesn't let third-party apps sign in with a
claude.ai account, so an API key is the supported route. If your plan includes
monthly API credits (Max, Ultra and Team do at the time of writing), claim them
for the Console organization your key belongs to and Familiar runs on those.
Rough costs with the default model (Claude Opus 5.5): 1 to 3 cents per spoken
exchange, and 30 cents to $1 per identity interview. To spend less, pick a
cheaper model from the tray under **Claude model**: Sonnet 5.5 costs about half
as much, and Haiku 5.5 about a fortieth, which is plenty for casual chat. The
identity interview always uses Opus, since a Familiar is designed only once.

Simple things are answered on your computer for free, instantly and even
offline: "are you there?", "can you hear me?", hello, "how are you?", the time
and date, thanks and goodbyes. Only a whole sentence counts, so "are you there,
I need help with my email" still goes to Claude. Claude is told about these
exchanges with your next real question. Each Familiar says them in its own
words, and the **Claude model** menu shows how many were answered this way. It
can be turned off there too.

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
| Say "Hey Claude, …" | Listens, answers out loud |
| Keep talking right after a reply | Carries on, no wake word needed (4 seconds) |
| "Thanks", "bye", "good night" | A short reply, then it rests |
| "Stop", "never mind" | Rests without replying |
| Left-click the tray icon | Talk now, without the wake word |
| Tray → Wake word | Strict, Normal or Loose. Pick Strict if it wakes up when you didn't call it |

Right-click the tray icon for: **Pause listening** (closes the microphone
completely), show/hide, **Familiar** (switch, or meet a new one), **Click-through** (turn off to drag the character or
click it; click = talk, click while it speaks = interrupt), captions, voice,
open the Claude app, open its memory file, exit.

For real work (writing, coding, anything with files) it offers to open the
Claude app and puts a summary of the task on your clipboard to paste in.

## Privacy

- The wake word and speech recognition run **entirely on your computer**
  (Vosk and Whisper). Audio is never uploaded.
- Only the **text** of what you say to it is sent to Claude: after the wake
  word, or in the few seconds after a reply. When it needs current
  information, Claude searches the web.
- The voice (Kokoro) runs locally.
- What it remembers about you is a plain text file you can read and edit:
  `data/memory.md`.

## Identities

An identity is a folder in `identities/`:

```
identities/<name>/
  identity.json   name, form, why, voice, glow colors per mood, animation
  art.svg         layered artwork (identities made by the interview), or
  frames/         pre-rendered PNG frames (the dandelion)
  portrait.png    a still portrait
```

Interview identities are layered SVG: each top-level layer gets a motion
(sway, bob, pulse, spin, twinkle or drift). Because Claude writes that SVG, it
is treated as untrusted: Familiar reduces it to plain shapes and gradients and
strips scripts, event handlers and anything that points outside the file
before drawing it.

Switch between them from the tray: **Familiar** lists every one you have. Familiars
you make stay on your computer (they're ignored by git). The dandelion was
modelled and rendered in Blender 5.3; to re-render it:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python identities\dandelion\render.py -- frames
```

## How it's built

| Part | Uses | File |
| --- | --- | --- |
| Window | Qt (PySide6): transparent, click-through, always on top | `familiar/ui.py` |
| Art | Frame loops or sanitized layered SVG, animated live | `familiar/art.py` |
| Identity interview | Claude designs its form, voice and colors (structured output) | `familiar/interview.py` |
| Ears | Vosk wake word, energy-based end-of-speech detection | `familiar/listener.py` |
| Understanding | faster-whisper `base.en` on CPU | `familiar/stt.py` |
| Mind | Claude Opus 5.5 via the Anthropic Python SDK, streamed, with web search, memory and a hand-off to the Claude app | `familiar/brain.py` |
| Voice | Kokoro TTS, spoken sentence by sentence as the reply streams in | `familiar/voice.py` |

Self-tests (no microphone or API needed): `.venv\Scripts\python tests\offline_check.py` and `tests\art_check.py`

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
