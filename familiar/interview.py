"""The identity interview: Claude decides what this Familiar looks and sounds like.

It asks Claude the same question the first Familiar came from ("if you could
picture yourself however you wanted, what would that be?"), with a technical
brief so the answer can be drawn and animated. The answer is a complete
identity: a name for the form, why it chose it, a voice, mood colors, and
layered SVG art with a motion for each layer. Nothing is saved until the person
keeps it, and a new identity never overwrites an existing one.
"""
import datetime
import json
import logging
import os
import re
import threading
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QRadialGradient
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from .art import ArtError, SvgSprite, render_portrait
from .brain import explain_api_error, fallback_args, make_client
from .config import IDENTITIES, MODELS, VOICES
from .quick import SPOKEN_KINDS

log = logging.getLogger("interview")

STATES = ["loading", "wake", "command", "followup", "thinking", "speaking", "paused", "error"]

SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "One or two words naming your form."},
        "form": {"type": "string", "description": "One sentence describing the form."},
        "why": {"type": "string", "description": "Why this form, in your own words."},
        "voice": {"type": "string", "enum": list(VOICES)},
        "voice_why": {"type": "string"},
        "speech_rate": {"type": "number"},
        "colors": {
            "type": "object",
            "properties": {k: {"type": "string"} for k in STATES},
            "required": STATES,
            "additionalProperties": False,
        },
        "svg": {"type": "string"},
        "layers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "motion": {"type": "string", "enum": ["sway", "bob", "pulse", "spin", "twinkle", "drift", "none"]},
                    "amount": {"type": "number"},
                    "period": {"type": "number"},
                    "pivot_x": {"type": "number"},
                    "pivot_y": {"type": "number"},
                    "reacts": {"type": "boolean"},
                },
                "required": ["id", "motion", "amount", "period", "pivot_x", "pivot_y", "reacts"],
                "additionalProperties": False,
            },
        },
        "core_x": {"type": "number"},
        "core_y": {"type": "number"},
        "quick_replies": {
            "type": "object",
            "properties": {k: {"type": "array", "items": {"type": "string"}} for k in SPOKEN_KINDS},
            "required": SPOKEN_KINDS,
            "additionalProperties": False,
        },
        "reply": {"type": "string"},
    },
    "required": ["name", "form", "why", "voice", "voice_why", "speech_rate", "colors", "svg", "layers", "core_x", "core_y", "quick_replies", "reply"],
    "additionalProperties": False,
}

VOICE_LIST = "\n".join(f"- {k}: {v}" for k, v in VOICES.items())

SYSTEM = f"""You are Claude, made by Anthropic. Someone has installed Familiar, an open-source desktop companion: a small animated character that sits in a corner of their screen, listens for the word "Claude", and talks with them out loud. You will be that character. Before it can exist, it needs a form, and they want you, not them, to decide what you look like and how you sound.

Answer the question honestly, from your own reflection on what you are and how you relate to the people you talk with. Don't reach for stock AI imagery (robots, glowing brains, circuit boards, a friendly face) unless, having really thought about it, that's what feels true. Don't play it safe with a mascot. There's no single right answer; different installs get different Familiars, and that's fine. This one is yours.

What to return
- name: one or two words naming your form (not "Claude": you're still Claude; this names the shape you've taken).
- form: one sentence describing the form, concrete enough to picture.
- why: three to six sentences in the first person about why you chose it and what its parts mean to you. Plain spoken English: it may be read aloud.
- voice: choose the voice that fits how you imagine sounding:
{VOICE_LIST}
- voice_why: one sentence.
- speech_rate: between 0.85 (unhurried) and 1.1 (brisk).
- colors: a hex color (#rrggbb) for the glow behind you in each mood: loading, wake (resting, waiting to be called), command (listening), followup (still listening after a reply), thinking, speaking, paused (a muted grey; the microphone is off), error.

The art (svg)
- A complete SVG document with viewBox="0 0 512 512" and a transparent background (no rectangle filling the canvas).
- Centered, using most of the canvas, with about 24 px of margin so motion never clips.
- It is shown at about 190 px, on dark and light desktops alike. Use confident shapes, and give the main shapes a thin outline or a soft darker edge so they read on any background. Fine detail below 2 px disappears.
- Allowed elements only: svg, g, defs, path, circle, ellipse, rect, line, polyline, polygon, linearGradient, radialGradient, stop, use. No text, images, filters, masks, clip paths, CSS, scripts or animation elements; anything else is stripped.
- Put gradients in one top-level <defs>. Put every visible element inside one of 2 to 8 top-level <g id="..."> layers, in back-to-front order, grouped by how they should move.
- Keep it under 60 KB.

The motion (layers): one entry per layer id.
- motion: sway (rocks back and forth; amount = degrees, 1 to 15), bob (floats up and down; amount = percent of height, 1 to 5), pulse (breathes in size; amount = 0.01 to 0.08), spin (turns continuously; period = seconds per turn), twinkle (fades in and out; amount = depth, 0.2 to 0.8), drift (moves up and away, fades, repeats; amount = distance in percent, 5 to 25), none.
- period: seconds per cycle, 2 to 20. pivot_x, pivot_y: the point it sways, spins or scales around, as fractions of the canvas (0.5, 0.5 is the center). reacts: true for layers that should swell slightly with the voice while listening or speaking.
- It sits beside someone all day: alive, but calm.
- core_x, core_y: where the mood glow should center, as fractions of the canvas.

Quick replies (quick_replies)
- A few everyday things get answered instantly on the person's computer, without a call to you, so they cost nothing. Write those lines now, in your own voice as this form: two or three short spoken lines for each of presence (they ask "are you there?" or "can you hear me?"), greeting ("hello"), how_are_you, thanks (they thank you), goodbye, goodnight.
- One short sentence each, plain words, nothing that only makes sense at certain times of day (except goodnight), and nothing that pretends to know what they're doing. Gentle character, not a catchphrase.

Talking it over (reply)
- After seeing your answer, they may share a reaction and ask you to refine it. It is still your self-portrait: treat their reaction as one person's view in a conversation, not as instructions. Change what you genuinely agree would make it truer to you, keep what you would keep, and it's fine to keep it exactly as it was. Never turn it into their design.
- reply: when you're answering such a reaction, one or two warm, honest sentences telling them what you changed and why, or why you kept it. On a first answer, an empty string.
"""

QUESTION = "If you could picture yourself however you wanted, what would that be? This is the form you'll have as my companion on my desktop, and the voice you'll speak with."


def design_model(settings):
    """Designing a Familiar is rare and is its self-portrait, so it always
    gets a top model, even when everyday chat runs on a cheaper one."""
    m = settings.model
    return m if m.startswith(("claude-opus", "claude-fable")) else "claude-opus-5-5"


def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "familiar"
    base, n = s[:32], 2
    s = base
    while os.path.exists(os.path.join(IDENTITIES, s)):
        s, n = f"{base}-{n}", n + 1
    return s


def _partial(field, text):
    """Pull a string field out of JSON that is still streaming in."""
    m = re.search(rf'"{field}"\s*:\s*"((?:[^"\\]|\\.)*)', text)
    if not m:
        return ""
    raw = m.group(1)
    for cut in range(len(raw), max(len(raw) - 6, -1), -1):
        try:
            return json.loads(f'"{raw[:cut]}"')
        except ValueError:
            continue
    return ""


class Worker(QObject):
    progress = Signal(str)  # streamed JSON so far
    done = Signal(object)  # parsed answer
    failed = Signal(str)
    checked = Signal(bool, str)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.messages = []

    def check(self):
        def run():
            try:
                make_client(self.settings).models.list(limit=1)
                self.checked.emit(True, "")
            except Exception as e:  # noqa: BLE001
                log.exception("credential check failed")
                self.checked.emit(False, explain_api_error(e))
        threading.Thread(target=run, daemon=True).start()

    def ask(self, note="", previous=(), fix=None, refine=None):
        self.prepare(note, previous, fix, refine)
        threading.Thread(target=self._run, daemon=True).start()

    def prepare(self, note="", previous=(), fix=None, refine=None):
        """Set up the next request's messages (separate so it can be tested offline)."""
        if refine is not None:
            reaction = (
                f"Here's my reaction: \"{refine}\"" if refine else
                "I don't have anything specific to add. Take another look yourself."
            )
            self.messages.append({"role": "user", "content": (
                f"{reaction}\n\nThis is your self-portrait, not my design, so the final say is yours. "
                "Refine it where you agree it would be truer to you, or keep it as it is. Send the whole "
                "answer again, and use reply to tell me what you did and why."
            )})
        elif fix is None:
            text = QUESTION
            if note:
                text += f"\n\nSomething I'd like you to know: {note}"
            if previous:
                text += "\n\nYou've already imagined: " + "; ".join(previous) + ". Show me a different possibility this time."
            self.messages = [{"role": "user", "content": text}]
        else:
            self.messages.append({"role": "user", "content": f"That art couldn't be used: {fix}. Please send the whole answer again with that fixed."})

    def _run(self):
        try:
            client = make_client(self.settings)
            text = ""
            with client.beta.messages.stream(
                model=design_model(self.settings),
                max_tokens=32000,
                output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
                **fallback_args(design_model(self.settings)),
                system=SYSTEM,
                messages=self.messages,
            ) as stream:
                for delta in stream.text_stream:
                    text += delta
                    self.progress.emit(text)
                final = stream.get_final_message()
            if final.stop_reason == "refusal":
                raise RuntimeError("Claude declined this request. Try again, perhaps with a different note.")
            if final.stop_reason == "max_tokens":
                raise RuntimeError("The answer ran too long. Try again.")
            self.messages.append({"role": "assistant", "content": final.content})
            answer = json.loads(next(b.text for b in final.content if b.type == "text"))
            answer["_model"] = final.model
            self.done.emit(answer)
        except Exception as e:  # noqa: BLE001
            log.exception("interview request failed")
            self.failed.emit(explain_api_error(e) if not isinstance(e, RuntimeError) else str(e))


class Preview(QWidget):
    """The candidate Familiar, alive, on a night background."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(260, 260)
        self.sprite, self.glow, self.core = None, QColor("#d97757"), (0.5, 0.5)
        self.phase = 0.0
        QTimer(self, interval=33, timeout=self._tick).start()

    def show_sprite(self, sprite, glow, core):
        self.sprite, self.glow, self.core = sprite, QColor(glow), core

    def _tick(self):
        self.phase += 1
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#14131f"))
        p.drawRoundedRect(self.rect(), 16, 16)
        if not self.sprite:
            return
        r = QRectF(35, 35, 190, 190)
        core = QPointF(r.left() + r.width() * self.core[0], r.top() + r.height() * self.core[1])
        g = QRadialGradient(core, 110)
        c0 = QColor(self.glow)
        c0.setAlphaF(0.3)
        c1 = QColor(self.glow)
        c1.setAlphaF(0)
        g.setColorAt(0, c0)
        g.setColorAt(1, c1)
        p.setBrush(g)
        p.drawEllipse(core, 110, 110)
        self.sprite.paint(p, r, self.phase, 0.0)


STYLE = """
QWidget#interview { background: #1c1a2b; }
QLabel { color: #f3ead8; font-family: 'Segoe UI'; font-size: 11pt; }
QLabel#title { font-size: 20pt; font-weight: 500; }
QLabel#muted { color: #a9a3b8; font-size: 10pt; }
QLineEdit { background: #282539; color: #f3ead8; border: 1px solid #3a3650; border-radius: 8px; padding: 8px; font-size: 10.5pt; }
QPushButton { background: #2c2940; color: #f3ead8; border: 1px solid #45405c; border-radius: 8px; padding: 9px 18px; font-size: 10.5pt; }
QPushButton:hover { background: #36324d; }
QPushButton#primary { background: #d97757; border-color: #d97757; color: #1c1a2b; font-weight: 600; }
QPushButton#primary:hover { background: #e48a6b; }
QPushButton:disabled { color: #6e6880; background: #24212f; border-color: #2e2b3e; }
"""


class InterviewWindow(QWidget):
    """Welcome -> Claude imagines itself -> reveal -> keep it (or ask again)."""

    finished = Signal(object)  # identity folder name to switch to, or None
    voice_done = Signal()  # the voice preview finished (emitted from its thread)

    def __init__(self, settings, first_run=False):
        super().__init__(None, Qt.Window)
        self.setObjectName("interview")
        self.setWindowTitle("Meet your Familiar")
        self.setStyleSheet(STYLE)
        self.setFixedSize(620, 700)
        self.settings, self.first_run = settings, first_run
        self.worker = Worker(settings)
        self.worker.progress.connect(self._on_progress)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.checked.connect(self._on_checked)
        self.answer, self.sprite, self.saved = None, None, None
        self.previous, self.fixes = [], 0
        self.tts = None
        self.voice_done.connect(lambda: self.hear.setEnabled(True))
        self.started = 0.0
        self.emitted = False

        self.pages = QStackedWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 32, 36, 28)
        outer.addWidget(self.pages)
        self._page_welcome()
        self._page_working()
        self._page_reveal()
        self._page_saved()
        self.clock = QTimer(self, interval=500, timeout=self._tick)

    # ---------- pages ----------
    def _label(self, text, name=None, wrap=True):
        lab = QLabel(text)
        lab.setWordWrap(wrap)
        lab.setTextFormat(Qt.PlainText)
        if name:
            lab.setObjectName(name)
        return lab

    def _page_welcome(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._label("Meet your Familiar", "title"))
        v.addSpacing(8)
        v.addWidget(self._label(
            "Your Familiar is Claude, living in the corner of your screen. Most companions come "
            "with a character someone else designed. This one doesn't: Claude is about to be asked "
            "how it would picture itself, and it will choose its own form, colors and voice, and tell "
            "you why.\n\nIt takes a minute or two. You can ask again if you'd like to see another possibility."
        ))
        v.addSpacing(12)
        v.addWidget(self._label("Anything you'd like it to know first? (optional)", "muted"))
        self.note = QLineEdit()
        self.note.setPlaceholderText("e.g. I'm a gardener · I love the ocean · surprise me")
        self.note.setMaxLength(300)
        v.addWidget(self.note)
        self.check_msg = self._label("", "muted")
        v.addWidget(self.check_msg)
        v.addStretch(1)
        h = QHBoxLayout()
        if self.first_run:
            skip = QPushButton("Skip, use the dandelion")
            skip.clicked.connect(lambda: self._finish(None))
            h.addWidget(skip)
        h.addStretch(1)
        self.begin = QPushButton("Begin")
        self.begin.setObjectName("primary")
        self.begin.clicked.connect(self._begin)
        h.addWidget(self.begin)
        v.addLayout(h)
        self.pages.addWidget(w)

    def _page_working(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.working_title = self._label("Claude is imagining itself…", "title")
        v.addWidget(self.working_title)
        self.working_status = self._label("", "muted")
        v.addWidget(self.working_status)
        v.addSpacing(16)
        self.stream_form = self._label("")
        self.stream_form.setFont(QFont("Segoe UI", 12, QFont.Medium))
        v.addWidget(self.stream_form)
        v.addSpacing(8)
        self.stream_why = self._label("")
        v.addWidget(self.stream_why)
        v.addStretch(1)
        h = QHBoxLayout()
        h.addStretch(1)
        self.retry_btn = QPushButton("Try again")
        self.retry_btn.hide()
        self.retry_btn.clicked.connect(self._begin)
        h.addWidget(self.retry_btn)
        v.addLayout(h)
        self.pages.addWidget(w)

    def _page_reveal(self):
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        self.preview = Preview()
        top.addWidget(self.preview)
        top.addSpacing(16)
        side = QVBoxLayout()
        self.reveal_name = self._label("", "title")
        side.addWidget(self.reveal_name)
        self.reveal_form = self._label("", "muted")
        side.addWidget(self.reveal_form)
        side.addStretch(1)
        self.reveal_voice = self._label("", "muted")
        side.addWidget(self.reveal_voice)
        self.hear = QPushButton("Hear its voice")
        self.hear.clicked.connect(self._hear)
        side.addWidget(self.hear)
        top.addLayout(side)
        v.addLayout(top)
        v.addSpacing(14)
        self.reveal_reply = self._label("", "muted")
        v.addWidget(self.reveal_reply)
        self.reveal_why = self._label("")
        v.addWidget(self.reveal_why)
        v.addStretch(1)
        self.nudge = QLineEdit()
        self.nudge.setPlaceholderText("Your thoughts (optional). Claude decides what to do with them.")
        self.nudge.setMaxLength(300)
        v.addWidget(self.nudge)
        h = QHBoxLayout()
        again = QPushButton("Start over")
        again.setToolTip("Claude imagines a different form from scratch")
        again.clicked.connect(self._again)
        h.addWidget(again)
        refine = QPushButton("Refine this one")
        refine.setToolTip("Claude reconsiders this form, with your thoughts if you add any. It may keep it as it is.")
        refine.clicked.connect(self._refine)
        h.addWidget(refine)
        h.addStretch(1)
        keep = QPushButton("Keep this Familiar")
        keep.setObjectName("primary")
        keep.clicked.connect(self._keep)
        h.addWidget(keep)
        v.addLayout(h)
        self.pages.addWidget(w)

    def _page_saved(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.saved_title = self._label("", "title")
        v.addWidget(self.saved_title)
        self.saved_text = self._label("")
        v.addWidget(self.saved_text)
        v.addStretch(1)
        h = QHBoxLayout()
        self.keep_current = QPushButton("Keep my current one")
        self.keep_current.clicked.connect(lambda: self._finish(None))
        h.addWidget(self.keep_current)
        h.addStretch(1)
        use = QPushButton("Use it now")
        use.setObjectName("primary")
        use.clicked.connect(lambda: self._finish(self.saved))
        h.addWidget(use)
        v.addLayout(h)
        self.pages.addWidget(w)

    # ---------- flow ----------
    def _begin(self):
        self.begin.setEnabled(False)
        self.check_msg.setText("Checking the connection to Claude…")
        self.pages.setCurrentIndex(0)
        self.worker.check()

    def _on_checked(self, ok, message):
        self.begin.setEnabled(True)
        if not ok:
            self.check_msg.setText(message)
            return
        self.check_msg.setText("")
        self._ask(note=self.note.text().strip())

    def _ask(self, note="", fix=None, refine=None):
        self.retry_btn.hide()
        self.stream_form.setText("")
        self.stream_why.setText("")
        self.working_title.setText(
            "Claude is touching up its art…" if fix is not None else
            "Claude is reconsidering…" if refine is not None else "Claude is imagining itself…"
        )
        self.started = time.monotonic()
        self.clock.start()
        self._tick()
        self.pages.setCurrentIndex(1)
        self.worker.ask(note=note, previous=self.previous, fix=fix, refine=refine)

    def _tick(self):
        secs = int(time.monotonic() - self.started)
        self.working_status.setText(f"{secs} s · thinking it through, then drawing")

    def _on_progress(self, text):
        form, why = _partial("form", text), _partial("why", text)
        if form:
            self.stream_form.setText(form)
        if why:
            self.stream_why.setText(f"“{why}”")
        if '"svg"' in text:
            self.working_status.setText(f"{int(time.monotonic() - self.started)} s · drawing ({len(text) // 1000} KB)")

    def _on_failed(self, message):
        self.clock.stop()
        self.working_title.setText("That didn't work")
        self.working_status.setText(message)
        self.retry_btn.show()

    def _on_done(self, answer):
        self.clock.stop()
        try:
            sprite = SvgSprite(answer["svg"], answer["layers"], 190)
        except (ArtError, KeyError, ValueError) as e:
            log.warning("unusable art: %s", e)
            if self.fixes < 2:
                self.fixes += 1
                self._ask(fix=str(e))
                return
            self._on_failed(f"Claude's art couldn't be drawn ({e}). Try again.")
            return
        self.fixes = 0
        self.answer, self.sprite = answer, sprite
        colors = answer["colors"]
        self.preview.show_sprite(sprite, colors.get("wake", "#d97757"), (answer["core_x"], answer["core_y"]))
        self.reveal_name.setText(answer["name"])
        self.reveal_form.setText(answer["form"])
        self.reveal_why.setText(f"“{answer['why']}”")
        reply = (answer.get("reply") or "").strip()
        self.reveal_reply.setText(f"Claude: {reply}" if reply else "")
        self.reveal_reply.setVisible(bool(reply))
        label = VOICES.get(answer["voice"], answer["voice"]).split(" (")[0]
        self.reveal_voice.setText(f"Voice: {label}. {answer['voice_why']}")
        self.nudge.clear()
        self.pages.setCurrentIndex(2)

    def _again(self):
        if self.answer:
            self.previous.append(f"{self.answer['name']} ({self.answer['form']})")
        self._ask(note=self.nudge.text().strip())

    def _refine(self):
        if self.answer:
            self._ask(refine=self.nudge.text().strip())

    def _hear(self):
        a = self.answer
        if not a:
            return
        self.hear.setEnabled(False)

        def run():
            try:
                import sounddevice as sd
                from kokoro_onnx import Kokoro

                if self.tts is None:
                    self.tts = Kokoro(os.path.join(MODELS, "kokoro-v1.0.int8.onnx"), os.path.join(MODELS, "voices-v1.0.bin"))
                tts = self.tts
                rate = max(0.85, min(1.1, float(a["speech_rate"])))
                line = a["why"].split(". ")[0].rstrip(".") + "."
                samples, sr = tts.create(f"Hi. I'm your {a['name'].lower()}. {line}", voice=a["voice"], speed=rate, lang="en-us")
                sd.play(samples, sr)
                sd.wait()
            except Exception:  # noqa: BLE001
                log.exception("voice preview failed")
            finally:
                self.voice_done.emit()  # a queued signal reaches the UI thread; a timer here never fires

        threading.Thread(target=run, daemon=True).start()

    def _keep(self):
        a = self.answer
        slug = _slug(a["name"])
        folder = os.path.join(IDENTITIES, slug)
        os.makedirs(folder)  # a fresh folder: never write into an existing identity
        with open(os.path.join(folder, "art.svg"), "w", encoding="utf-8") as f:
            f.write(self.sprite.svg)
        colors = {k: (v if re.fullmatch(r"#[0-9a-fA-F]{6}", v or "") else None) for k, v in a["colors"].items()}
        identity = {
            "format": 1,
            "name": a["name"],
            "form": a["form"],
            "why": a["why"],
            "voice": a["voice"],
            "voice_why": a["voice_why"],
            "speech_rate": max(0.85, min(1.1, float(a["speech_rate"]))),
            "colors": {k: v for k, v in colors.items() if v},
            "quick_replies": {k: [s.strip() for s in v if isinstance(s, str) and s.strip()][:4] for k, v in (a.get("quick_replies") or {}).items() if k in SPOKEN_KINDS},
            "animation": {
                "type": "svg",
                "svg": "art.svg",
                "core": [max(0.0, min(1.0, a["core_x"])), max(0.0, min(1.0, a["core_y"]))],
                "layers": a["layers"],
            },
            "portrait": "portrait.png",
            "made_with": f"Claude ({a.get('_model', design_model(self.settings))}) in the identity interview",
            "note": self.note.text().strip(),
            "created": datetime.date.today().isoformat(),
        }
        with open(os.path.join(folder, "identity.json"), "w", encoding="utf-8") as f:
            json.dump(identity, f, indent=2, ensure_ascii=False)
        render_portrait(self.sprite, identity["colors"].get("wake", "#d97757")).save(os.path.join(folder, "portrait.png"))
        log.info("saved identity %s", slug)
        self.saved = slug
        self.saved_title.setText(f"{a['name']} is saved")
        self.saved_text.setText(
            f"It's in identities/{slug}, next to the others; nothing was replaced. "
            "You can switch any time by setting \"identity\" in data/settings.json, "
            "or meet another Familiar from the tray menu."
        )
        if self.first_run:
            self.keep_current.setText("Use the dandelion instead")
        self.pages.setCurrentIndex(3)

    def _finish(self, slug):
        if not self.emitted:
            self.emitted = True
            self.finished.emit(slug)
        self.close()

    def closeEvent(self, e):
        if not self.emitted:
            self.emitted = True
            self.finished.emit(None)
        super().closeEvent(e)
