"""Wires ears, mind, voice and the window together; owns the tray icon."""
import logging
import os
import re
import subprocess
import sys
import threading

import anthropic
from PySide6.QtCore import QObject, QProcess, Signal
from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import quick
from .brain import CLAUDE_MODELS
from .config import MEMORY_PATH, VOICES, list_identities, load_identity
from .ui import FamiliarWindow

log = logging.getLogger("app")

HALLUCINATIONS = {"", "you", "thanks for watching", "uh", "um", "hmm"}
# Saying one of these ends the conversation: no follow-up listening afterwards.
CLOSER = re.compile(r"\b(thank(s| you)|bye|goodbye|good ?night|see (you|ya)|that'?s (all|it)|never ?mind|stop)\b", re.I)
# These end it without a reply at all.
SILENT_CLOSER = re.compile(r"^(ok(ay)?|alright|no)?\s*(stop|never ?mind|that'?s (all|it)|nothing)(,? thanks?)?$", re.I)


FILLER = set(
    "ok okay alright cool great perfect awesome nice good claude cloud so much very a lot "
    "that's thats that you too have one night day later then for now all it and well again "
    "was is it's its really helpful super".split()
)


def closing(text):
    """None, 'reply' (answer, then stop listening) or 'silent' (just stop).
    Only when the whole utterance is a sign-off: "Thanks! What about
    tomorrow?" is a new question, and "stop sign colors" isn't "stop"."""
    words = re.sub(r"[^\w' ]", "", text.lower()).strip()
    if "?" in text or len(words.split()) > 7 or not CLOSER.search(words):
        return None
    rest = CLOSER.sub(" ", words).split()
    if any(w not in FILLER for w in rest):
        return None
    return "silent" if SILENT_CLOSER.match(words) else "reply"


WAKE_PREFIX = re.compile(r"^\s*(?:hey|okay|ok)?\s*(?:claude|cloud|clawed|claud)\b[\s,.!?]*", re.I)


class Bridge(QObject):
    """Signals carry work from background threads to the UI thread."""
    state = Signal(str)
    level = Signal(float)
    caption = Signal(str, str)
    ready = Signal(object, object, object, object)
    failed = Signal(str)
    tally = Signal(str)
    clipboard = Signal(str)


def app_icon(window) -> QIcon:
    return QIcon(window.sprite.icon(256))


class Familiar(QObject):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.identity = load_identity(settings)
        self.bridge = Bridge()
        self.window = FamiliarWindow(settings, self.identity)
        self.listener = self.stt = self.voice = self.brain = None
        self.mode = "loading"  # what the Familiar is doing, for click handling
        self.paused = False
        self.interrupted = False
        self.end_after = False
        self.busy = threading.Lock()
        self.tally = quick.Tally()
        self.last_quick = None

        b = self.bridge
        b.state.connect(self._show_state)
        b.level.connect(self.window.set_level)
        b.caption.connect(self.window.set_caption)
        b.ready.connect(self._on_ready)
        b.failed.connect(self._on_failed)
        b.tally.connect(lambda text: self.tally_action.setText(text))
        b.clipboard.connect(lambda text: QApplication.clipboard().setText(text))
        self.window.clicked.connect(self._on_click)
        self.window.context_menu.connect(lambda pos: self.menu.popup(pos))
        self.window.moved.connect(self._on_moved)

        self.icon = app_icon(self.window)
        QApplication.setWindowIcon(self.icon)
        self._build_tray()
        self.window.show()
        threading.Thread(target=self._load, daemon=True, name="load").start()

    # ---------- start-up ----------
    def _load(self):
        try:
            from .brain import Brain
            from .listener import Listener
            from .stt import Transcriber
            from .voice import Voice

            voice = Voice(self.settings, self.identity, self.bridge.level.emit, self._on_spoken)
            stt = Transcriber(self.settings.whisper_model)
            brain = Brain(self.settings, self.identity, self._open_claude_app)
            listener = Listener(self.settings, self._on_listener_state, self.bridge.level.emit, self._on_utterance)
            self.bridge.ready.emit(listener, stt, voice, brain)
        except Exception as e:  # noqa: BLE001
            log.exception("start-up failed")
            self.bridge.failed.emit(f"I couldn't start: {e}")

    def _on_ready(self, listener, stt, voice, brain):
        self.listener, self.stt, self.voice, self.brain = listener, stt, voice, brain
        listener.start()
        listener.resume()
        self.bridge.caption.emit("", "I'm here. Say “Claude” whenever you need me.")
        log.info("ready")

    def _on_failed(self, message):
        self.mode = "error"
        self.window.set_state("error")
        self.window.set_caption("", message)

    # ---------- the loop ----------
    def _on_listener_state(self, state):
        if state == "busy":
            return  # the conversation thread drives the look while busy
        self.mode = state
        self.bridge.state.emit(state)

    def _on_utterance(self, audio):
        threading.Thread(target=self._converse, args=(audio,), daemon=True, name="turn").start()

    def _converse(self, audio):
        if not self.busy.acquire(blocking=False):
            return
        try:
            self.mode = "thinking"
            self.bridge.state.emit("thinking")
            heard = WAKE_PREFIX.sub("", self.stt.transcribe(audio)).strip()
            if heard.lower().strip(" .!?,") in HALLUCINATIONS:
                self.listener.back_to_wake()
                return
            self.bridge.caption.emit("You", heard)
            self.interrupted = False
            ending = closing(heard)
            self.end_after = ending is not None
            if ending == "silent":
                self.listener.back_to_wake()
                return
            followup = getattr(self.listener, "last_source", "command") == "followup"
            if self._answer_quickly(heard, ending, followup):
                return
            spoke = [False]

            def on_sentence(s):
                if not spoke[0]:
                    spoke[0] = True
                    self.mode = "speaking"
                    self.bridge.state.emit("speaking")
                self.voice.say(s)

            no_key = "I can't reach Claude yet. There's no Anthropic API key or sign-in on this computer. The readme in my folder explains the one step to fix it."
            try:
                self.brain.ask(heard, on_sentence, lambda text: self.bridge.caption.emit("", text), followup=followup)
                if self.brain.last_aside:
                    log.info("follow-up was an aside; back to waiting for the name")
                    self.bridge.caption.emit("", "")
                    self.listener.back_to_wake()
                    return
            except TypeError as e:  # the SDK's "Could not resolve authentication method"
                if "authentication" not in str(e):
                    raise
                self._say_problem(no_key)
            except anthropic.AuthenticationError:
                self._say_problem("I can't reach Claude yet. There's no Anthropic API key or sign-in on this computer. The readme in my folder explains the one step to fix it.")
            except anthropic.RateLimitError:
                self._say_problem("I'm being rate limited right now. Give me a minute and ask again.")
            except anthropic.APIConnectionError:
                self._say_problem("I can't reach the internet right now.")
            except anthropic.APIStatusError as e:
                log.error("API error %s: %s", e.status_code, e.message)
                if "workspace" in str(e.message):
                    self._say_problem("Your API key isn't tied to a workspace, so I need a workspace ID in my settings file. The readme explains where to find it.")
                elif "credit balance" in str(e.message):
                    self._say_problem("The API account is out of credits, so I can't reach Claude until some are added.")
                else:
                    self._say_problem("Something went wrong on my end. The details are in my log file.")
            self.voice.finish()
        except Exception:  # noqa: BLE001
            log.exception("conversation turn failed")
            self.voice.finish()
        finally:
            self.busy.release()

    def _answer_quickly(self, heard, ending, followup):
        """Answer by ourselves when the whole utterance is something simple:
        instant, free, and it works without the internet."""
        if not self.settings.quick_replies:
            return False
        kind = quick.closing_kind(heard) if ending == "reply" else quick.match(heard)
        if not kind:
            return False
        line = quick.reply(kind, self.identity, last=self.last_quick)
        self.last_quick = line
        log.info("answered locally (%s)", kind)
        self.mode = "speaking"
        self.bridge.state.emit("speaking")
        self.bridge.caption.emit("", line)
        self.voice.say(line)
        self.voice.finish()
        self.brain.note(heard, line, followup)
        self.tally.add()
        self.bridge.tally.emit(self.tally.label())
        return True

    def _say_problem(self, text):
        self.mode = "speaking"
        self.bridge.state.emit("speaking")
        self.bridge.caption.emit("", text)
        self.voice.say(text)

    def _on_spoken(self):
        """The voice finished a reply (or was cut off)."""
        if self.paused or self.listener is None:
            return
        if self.interrupted:
            self.interrupted = False
            self.listener.listen_now()
        elif self.end_after:  # they said thanks / bye: answer, then rest
            self.end_after = False
            self.listener.back_to_wake()
        else:
            self.listener.start_followup()

    def _open_claude_app(self, task):
        if task:
            self.bridge.clipboard.emit(task)
        try:
            os.startfile("claude://")
        except OSError:
            subprocess.Popen(["explorer.exe", r"shell:AppsFolder\AnthropicPBC.Claude_fnn82j28hfe8t!Claude"])
        return "The Claude app is opening and the task summary is on the clipboard, ready to paste."

    # ---------- UI events ----------
    def _show_state(self, state):
        self.window.set_state("paused" if self.paused else state)
        self.pause_action.setText("Resume listening" if self.paused else "Pause listening")
        self.tray.setToolTip(f"Familiar: {self.identity.name}, " + ("paused" if self.paused else "listening for “Claude”"))

    def _on_click(self):
        if self.listener is None:
            return
        if self.paused:
            self.toggle_pause()
        elif self.mode in ("speaking", "thinking"):
            self.interrupted = True
            self.voice.stop()
        elif self.mode in ("wake", "followup"):
            self.listener.listen_now()
        elif self.mode == "command":
            self.listener.back_to_wake()

    def _on_moved(self, x, y):
        self.settings.position = [x, y]
        self.settings.save()

    def toggle_pause(self):
        if self.listener is None:
            return
        self.paused = not self.paused
        if self.paused:
            if self.voice:
                self.voice.stop()
            self.listener.pause()
            self.bridge.caption.emit("", "Paused. My microphone is off.")
        else:
            self.listener.resume()
            self.bridge.caption.emit("", "Listening again.")
        self._show_state(self.mode)

    def toggle_visible(self):
        self.window.setVisible(not self.window.isVisible())
        self.show_action.setText(("Hide " if self.window.isVisible() else "Show ") + self.identity.name.lower())

    def talk_now(self):
        """Same as clicking the character: listen without the wake word."""
        if not self.window.isVisible():
            self.toggle_visible()
        self._on_click()

    def set_click_through(self, on):
        self.settings.click_through = on
        self.settings.save()
        self.window.set_click_through(on)

    def set_captions(self, on):
        self.settings.captions = on
        self.settings.save()
        self.window.update()

    def set_sensitivity(self, level):
        self.settings.wake_sensitivity = level  # the listener reads it on every check
        self.settings.save()
        log.info("wake word sensitivity: %s", level)

    def set_model(self, model):
        self.settings.model = model  # the next question starts a fresh conversation on it
        self.settings.save()
        log.info("Claude model: %s", model)

    def set_quick_replies(self, on):
        self.settings.quick_replies = on
        self.settings.save()

    def set_voice(self, voice_id):
        self.settings.voice = voice_id
        self.settings.save()
        if self.voice and not self.paused:
            self.voice.stop()
            self.listener.mute()
            self.voice.say("This is how I'll sound now.")
            self.voice.finish()

    def _build_tray(self):
        self.menu = QMenu()
        self.menu.addAction("Talk now", self.talk_now)
        self.pause_action = self.menu.addAction("Pause listening", self.toggle_pause)
        self.menu.addSeparator()
        self.show_action = self.menu.addAction("Hide " + self.identity.name.lower(), self.toggle_visible)
        familiars = self.menu.addMenu("Familiar")
        fgroup = QActionGroup(familiars)
        for folder, label in list_identities():
            act = QAction(label, familiars, checkable=True, checked=(folder == self.identity.key))
            act.triggered.connect(lambda _=False, f=folder: self._switch_identity(f))
            fgroup.addAction(act)
            familiars.addAction(act)
        familiars.addSeparator()
        familiars.addAction("Meet a new Familiar…", self.meet_new)
        through = self.menu.addAction("Click-through (uncheck to move or click me)")
        through.setCheckable(True)
        through.setChecked(self.settings.click_through)
        through.toggled.connect(self.set_click_through)
        captions = self.menu.addAction("Show captions")
        captions.setCheckable(True)
        captions.setChecked(self.settings.captions)
        captions.toggled.connect(self.set_captions)
        wake = self.menu.addMenu("Wake word")
        wgroup = QActionGroup(wake)
        for level, label in (
            ("strict", "Strict: only a clear “Hey Claude”"),
            ("normal", "Normal: “Hey Claude” or “Okay Claude”"),
            ("loose", "Loose: wakes easily, more false alarms"),
        ):
            act = QAction(label, wake, checkable=True, checked=(self.settings.wake_sensitivity == level))
            act.triggered.connect(lambda _=False, v=level: self.set_sensitivity(v))
            wgroup.addAction(act)
            wake.addAction(act)
        voices = self.menu.addMenu("Voice")
        group = QActionGroup(voices)
        for vid, label in VOICES.items():
            if vid == self.identity.voice:
                label += f" — {self.identity.name}'s own choice"
            current = self.settings.voice or self.identity.voice
            act = QAction(label, voices, checkable=True, checked=(vid == current))
            act.triggered.connect(lambda _=False, v=vid: self.set_voice(v))
            group.addAction(act)
            voices.addAction(act)
        model = self.menu.addMenu("Claude model")
        mgroup = QActionGroup(model)
        for mid, label in CLAUDE_MODELS.items():
            act = QAction(label, model, checkable=True, checked=(self.settings.model == mid))
            act.triggered.connect(lambda _=False, m=mid: self.set_model(m))
            mgroup.addAction(act)
            model.addAction(act)
        if self.settings.model not in CLAUDE_MODELS:  # set by hand in settings.json
            act = QAction(self.settings.model, model, checkable=True, checked=True)
            mgroup.addAction(act)
            model.addAction(act)
        model.addSeparator()
        quick_act = model.addAction("Answer simple things myself (free and instant)")
        quick_act.setCheckable(True)
        quick_act.setChecked(self.settings.quick_replies)
        quick_act.toggled.connect(self.set_quick_replies)
        self.tally_action = model.addAction(self.tally.label())
        self.tally_action.setEnabled(False)
        self.menu.addSeparator()
        self.menu.addAction("Open the Claude app", lambda: self._open_claude_app(""))
        self.menu.addAction("Open my memory file", self._open_memory)
        self.menu.addSeparator()
        self.menu.addAction("Exit", self.quit)
        self.tray = QSystemTrayIcon(self.icon)
        self.tray.setToolTip(f"Familiar: {self.identity.name}, waking up")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(
            lambda reason: self.talk_now() if reason == QSystemTrayIcon.Trigger else None
        )
        self.tray.show()

    def _open_memory(self):
        if not os.path.exists(MEMORY_PATH):
            with open(MEMORY_PATH, "w", encoding="utf-8") as f:
                f.write("# What Claude remembers about you\n\n")
        os.startfile(MEMORY_PATH)

    def meet_new(self):
        """Run the identity interview again. The current Familiar stays as it
        is unless the person picks "Use it now" for the new one."""
        from .interview import InterviewWindow

        if getattr(self, "interview", None) and self.interview.isVisible():
            self.interview.raise_()
            return
        self.interview = InterviewWindow(self.settings, first_run=False)
        self.interview.finished.connect(self._switch_identity)
        self.interview.show()

    def _switch_identity(self, slug):
        if not slug or slug == self.identity.key:
            return
        log.info("switching to %s", slug)
        self.settings.voice, self.settings.speech_rate = "", 0.0  # each Familiar speaks in its own voice
        self.settings.identity = slug
        self.settings.save()
        QProcess.startDetached(sys.executable, [os.path.abspath(a) if i == 0 else a for i, a in enumerate(sys.argv)], os.getcwd())  # come back as the new one
        self.quit()

    def quit(self):
        if self.listener:
            self.listener.stop()
        if self.voice:
            self.voice.stop()
        self.tray.hide()
        QApplication.quit()
