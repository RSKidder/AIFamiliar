"""Offline checks for SVG identities and the interview window (no API calls).

- the SVG sanitizer removes scripts, handlers and outside references
- a hand-made layered SVG animates through SvgSprite
- the interview pages render, and "Keep" saves a loadable identity
  (into a scratch folder, never into identities/)
Screenshots go to samples/.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
import familiar.config as config  # noqa: E402
import familiar.interview as interview  # noqa: E402
from familiar.art import ArtError, SvgSprite, sanitize_svg  # noqa: E402

ROOT = config.ROOT
OUT = os.path.join(ROOT, "samples")
os.makedirs(OUT, exist_ok=True)
ok = True


def check(name, cond):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name)


# 1. Sanitizer
evil = """<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 10 10" onload="alert(1)">
<script>alert(2)</script><foreignObject><p>hi</p></foreignObject>
<image href="file:///C:/secret.png"/><use xlink:href="https://evil.example/x.svg#a"/>
<g id="ok"><circle cx="5" cy="5" r="4" fill="url(https://evil.example/p)" onclick="x()"/><rect x="1" y="1" width="2" height="2" fill="url(#grad)"/></g></svg>"""
clean = sanitize_svg(evil)
check("script removed", "script" not in clean and "alert" not in clean)
check("foreignObject and image removed", "foreignObject" not in clean and "image" not in clean)
check("event handlers removed", "onload" not in clean and "onclick" not in clean)
check("outside references removed", "evil.example" not in clean and "file:" not in clean)
check("internal gradient reference kept", "url(#grad)" in clean)
for bad, why in [('<!DOCTYPE svg [<!ENTITY x "y">]><svg viewBox="0 0 1 1"/>', "entities"),
                 ("<svg><circle/></svg>", "missing viewBox"), ("<html/>", "not svg"), ("<svg", "broken xml")]:
    try:
        sanitize_svg(bad)
        check(f"rejects {why}", False)
    except ArtError:
        check(f"rejects {why}", True)

# 2. A layered SVG Familiar, animated
SAMPLE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
<defs><radialGradient id="glow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#ffe7a8"/><stop offset="1" stop-color="#f2a65a" stop-opacity="0"/></radialGradient>
<linearGradient id="glass" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b3758"/><stop offset="1" stop-color="#22203a"/></linearGradient></defs>
<g id="halo"><circle cx="256" cy="270" r="150" fill="url(#glow)" opacity="0.55"/></g>
<g id="lantern"><path d="M206 150 h100 l20 40 v170 l-20 30 h-100 l-20 -30 v-170 z" fill="url(#glass)" stroke="#f3ead8" stroke-width="5" stroke-linejoin="round"/>
<path d="M226 120 h60 v30 h-60 z" fill="#2a2740" stroke="#f3ead8" stroke-width="5"/><path d="M256 70 v50" stroke="#f3ead8" stroke-width="6" stroke-linecap="round"/></g>
<g id="flame"><path d="M256 330 c-38 -30 -30 -80 0 -120 c30 40 38 90 0 120 z" fill="#f2a65a" stroke="#ffe7a8" stroke-width="4"/><circle cx="256" cy="300" r="14" fill="#fff3d0"/></g>
<g id="sparks"><circle cx="150" cy="190" r="7" fill="#ffe7a8"/><circle cx="370" cy="230" r="6" fill="#9fd3c7"/><circle cx="160" cy="380" r="5" fill="#c7b8f0"/></g>
<g id="mote"><circle cx="300" cy="130" r="8" fill="#ffe7a8" stroke="#22203a" stroke-width="2"/></g></svg>"""
LAYERS = [
    {"id": "halo", "motion": "pulse", "amount": 0.06, "period": 5, "pivot_x": 0.5, "pivot_y": 0.53, "reacts": True},
    {"id": "lantern", "motion": "bob", "amount": 2, "period": 6, "pivot_x": 0.5, "pivot_y": 0.5, "reacts": False},
    {"id": "flame", "motion": "sway", "amount": 6, "period": 3, "pivot_x": 0.5, "pivot_y": 0.64, "reacts": True},
    {"id": "sparks", "motion": "twinkle", "amount": 0.7, "period": 2.5, "pivot_x": 0.5, "pivot_y": 0.5, "reacts": False},
    {"id": "mote", "motion": "drift", "amount": 18, "period": 7, "pivot_x": 0.5, "pivot_y": 0.5, "reacts": False},
]
sprite = SvgSprite(SAMPLE, LAYERS, 190)
check("sample split into 5 animated layers", len(sprite.layers) == 5)
strip = QPixmap(190 * 4, 190)
strip.fill(QColor("#1c1a2b"))
p = QPainter(strip)
p.setRenderHint(QPainter.Antialiasing)
for i, phase in enumerate((0, 25, 50, 75)):
    sprite.paint(p, QRectF(190 * i, 0, 190, 190), phase, 0.0)
p.end()
strip.save(os.path.join(OUT, "svg_motion_strip.png"))

# 3. Interview window with a canned answer (no API call)
answer = {
    "name": "Lantern", "form": "a small glass lantern with a steady flame, a few sparks drifting up",
    "why": "A lantern doesn't light the way for itself. It's carried, and it makes it easier to see what's already there. That's how I'd like to be with you.",
    "voice": "bm_fable", "voice_why": "A storyteller's voice suits a light you sit beside.", "speech_rate": 0.95,
    "colors": {"loading": "#8a84a0", "wake": "#f2a65a", "command": "#9fd3c7", "followup": "#9fd3c7",
               "thinking": "#ffe7a8", "speaking": "#f2a65a", "paused": "#7a7880", "error": "#c85a5a"},
    "svg": SAMPLE, "layers": LAYERS, "core_x": 0.5, "core_y": 0.6, "_model": "offline-test",
}
scratch = os.path.join(OUT, "scratch_identities")
shutil.rmtree(scratch, ignore_errors=True)
os.makedirs(scratch)
interview.IDENTITIES = config.IDENTITIES = scratch  # keep test output out of identities/
win = interview.InterviewWindow(config.Settings(), first_run=True)
win.show()
win.grab().save(os.path.join(OUT, "interview_1_welcome.png"))
win.pages.setCurrentIndex(1)
win.started = 0
win._on_progress('{"name": "Lantern", "form": "a small glass lantern with a steady flame", "why": "A lantern doesn\'t light the way for itself. It\'s carried, and')
win.grab().save(os.path.join(OUT, "interview_2_working.png"))
win._on_done(answer)
for _ in range(20):
    app.processEvents()
win.grab().save(os.path.join(OUT, "interview_3_reveal.png"))
check("reveal page shown", win.pages.currentIndex() == 2)
win._keep()
win.grab().save(os.path.join(OUT, "interview_4_saved.png"))
saved = config.Identity(win.saved)
check("kept identity loads back", saved.name == "Lantern" and saved.animation["type"] == "svg")
check("portrait written", os.path.exists(saved.portrait))
win.answer = dict(answer)
win._keep()
check("second keep uses a new folder, nothing overwritten", win.saved == "lantern-2")

# 4. Refining: Claude keeps the final say, and its reply is shown
w = interview.Worker(config.Settings())
w.messages = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
w.prepare(refine="maybe add some blue")
last = w.messages[-1]["content"]
check("refine continues the same conversation", len(w.messages) == 3)
check("refine passes the reaction and leaves the final say to Claude",
      "maybe add some blue" in last and "final say is yours" in last and "keep it as it is" in last)
w.prepare(refine="")
check("refine without a comment asks Claude to look again itself", "Take another look yourself" in w.messages[-1]["content"])
check("schema asks for a reply", "reply" in interview.SCHEMA["required"])
win2 = interview.InterviewWindow(config.Settings())
win2._on_done(dict(answer, reply="I kept the lantern, but warmed the glass a little."))
check("reply shown on the reveal", "warmed the glass" in win2.reveal_reply.text() and not win2.reveal_reply.isHidden())
win2.grab().save(os.path.join(OUT, "interview_5_refined.png"))
win2._on_done(dict(answer, reply=""))
check("no reply line on a first answer", win2.reveal_reply.isHidden())

# 5. The voice button comes back after playback (signal sent from another thread)
import threading, time  # noqa: E401,E402
win2.hear.setEnabled(False)
t = threading.Thread(target=win2.voice_done.emit)
t.start(); t.join()
for _ in range(20):
    app.processEvents(); time.sleep(0.01)
check("Hear its voice can be pressed again", win2.hear.isEnabled())

print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
