# Claude Companion

Claude, as a small glowing dandelion that lives in the corner of your screen.
Say **"Claude"** and talk. It answers out loud, then keeps listening for a few
seconds so you can carry on without saying its name again.

![portrait](assets/portrait.png)

## Start it

Double-click **Claude Companion** on your Desktop (or in this folder). It runs
from the system tray. Windows hides new tray icons under the **^** arrow at
first: drag the dandelion icon onto the taskbar to keep it in view.

**Tray icon:** left-click = talk now. Right-click menu:

| Item | What it does |
| --- | --- |
| Talk now | Listen right away, no wake word needed |
| Pause / Resume listening | Pause closes the microphone completely |
| Hide / Show dandelion | Keeps running in the tray when hidden |
| Click-through | On (default): clicks pass through the dandelion. Turn it off to drag it somewhere else, or to click it (click = talk; click while it's talking = interrupt) |
| Show captions | The text bubble above the dandelion |
| Voice | Pick how it sounds (samples in `samples/` after running the check below) |
| Open the Claude app | For real work. Claude can also offer this itself, and it puts a summary of the task on your clipboard |
| Open my memory file | What it remembers about you (`data/memory.md`); edit freely |
| Exit | |

## One-time setup: let it reach Claude

The companion talks to Claude through the Anthropic API, which is billed
separately from a claude.ai subscription (Max, Ultra and Team plans include
monthly API credits you can claim in claude.ai → Settings → Billing).

1. Create a key at https://platform.claude.com/keys/api-keys
2. In your own PowerShell window (not in a chat), run:
   ```powershell
   [Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY', 'paste-your-key-here', 'User')
   ```
3. Exit the companion from the tray and start it again.

If it says your key "isn't tied to a workspace": open https://platform.claude.com,
go to Settings → Workspaces, copy the workspace ID (it starts with `wrkspc_`;
it's an identifier, not a secret), and put it in `data/settings.json` as
`"workspace_id": "wrkspc_..."`. Or create a new key from inside a workspace
instead, which needs no ID. Then restart the companion.

(Alternative: Anthropic's `ant auth login` browser sign-in also works, and the
companion picks it up automatically. On Windows, `ant` comes from
https://github.com/anthropics/anthropic-cli/releases.)

## Privacy

- The wake word ("Claude") and speech-to-text run **entirely on this computer**
  (Vosk + Whisper). Audio is never sent anywhere.
- Only the *text* of what you say after the wake word goes to Claude.
- The voice (Kokoro) runs locally too.
- Pause in the tray turns the microphone off.

## How it's built

| Part | What | File |
| --- | --- | --- |
| Body | Dandelion modelled and rendered in Blender (Cycles, 96-frame loop) | `art/render_dandelion.py` |
| Window | Transparent, always-on-top, click-through Qt window | `companion/ui.py` |
| Ears | Vosk wake word + energy endpointing | `companion/listener.py` |
| Understanding | faster-whisper `base.en` on CPU | `companion/stt.py` |
| Mind | Claude Opus 5.5 (low effort for snappy replies), streaming, web search, `remember` and `open_claude_app` tools | `companion/brain.py` |
| Voice | Kokoro TTS, voice `af_heart` at 0.95× speed, spoken sentence by sentence as the reply streams in | `companion/voice.py` |

Settings live in `data/settings.json` (voice, speed, follow-up seconds,
microphone, model, effort, web search on/off). Logs: `data/companion.log`.

Re-render the art (Blender 5.3):

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python art\render_dandelion.py -- frames
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python art\render_dandelion.py -- portrait
```

Fresh install on another machine: create `.venv`, `pip install -r requirements.txt`,
`python setup_models.py`, then `.\make_shortcut.ps1`.
Offline self-test (voice, wake word, transcription): `.venv\Scripts\python tests\offline_check.py`.
