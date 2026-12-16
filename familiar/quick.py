"""Quick answers: simple things said to the Familiar that it can answer by
itself, instantly and without a call to Claude ("are you there?", "what time
is it?", "thanks!").

Only a whole utterance counts. "Are you there?" is answered here, while
"are you there, I need help with my email" still goes to Claude.
"""
import datetime
import json
import os
import random
import re

from .config import DATA

STATS_PATH = os.path.join(DATA, "stats.json")

# Words that can come along without changing what's being asked.
_SOFT = r"(?:(?:hey|hi|hello|ok(?:ay)?|so|um|uh|claude|please|just|still)\s+)*"
_END = r"(?:\s+(?:claude|please|now|right now|today|then|there))*"

PATTERNS = {
    "presence": [
        r"(?:are|r) (?:you|u) (?:there|here|listening|awake|on|with me|still there|around)",
        r"(?:you|u) (?:there|here|listening|awake|around)",
        r"(?:can|do) (?:you|u) hear me(?: ok(?:ay)?| alright)?",
        r"is this (?:thing )?(?:on|working)",
        r"testing(?: testing)?(?: one two(?: three)?| 1 2(?: 3)?| 123)?",
        r"anyone (?:there|home)",
    ],
    "greeting": [
        r"(?:hello|hi|hey|howdy|hiya)(?: there| again| friend)?",
        r"good (?:morning|afternoon|evening)",
    ],
    "how_are_you": [
        r"how are (?:you|u)(?: doing| feeling)?",
        r"how(?:'s| is) it going",
        r"how are things",
        r"(?:are )?(?:you|u) (?:ok(?:ay)?|alright|doing ok(?:ay)?|doing alright)",
        r"how(?:'s| is) your day(?: going)?",
    ],
    "time": [
        r"what(?:'s| is) the time",
        r"what time is it",
        r"(?:do|can) (?:you|u) (?:tell me|know|have) (?:what time it is|the time)",
        r"time check",
        r"tell me the time",
    ],
    "date": [
        r"what(?:'s| is) (?:the date|today's date|the day|today)",
        r"what day is (?:it|today)",
        r"what(?:'s| is) the date today",
        r"what day of the week is it",
        r"(?:do|can) (?:you|u) (?:tell me|know) (?:the date|what day it is)",
    ],
}
_COMPILED = {k: [re.compile(rf"^{_SOFT}{p}{_END}$") for p in ps] for k, ps in PATTERNS.items()}

# Said by any Familiar whose identity.json has no "quick_replies" of its own.
DEFAULTS = {
    "presence": ["I'm here.", "Yes, I can hear you.", "I'm here. What do you need?"],
    "greeting": ["Hello.", "Hi there.", "Hello again."],
    "how_are_you": ["I'm well, thank you. How are you?", "Good, thanks. What's on your mind?"],
    "thanks": ["You're welcome.", "Any time.", "Glad I could help."],
    "goodbye": ["Bye for now.", "See you soon.", "Talk soon."],
    "goodnight": ["Good night.", "Good night. Sleep well."],
    "time": ["It's {time}."],
    "date": ["It's {date}.", "Today is {date}."],
}
KINDS = list(DEFAULTS)
SPOKEN_KINDS = [k for k in KINDS if k not in ("time", "date")]  # the ones a Familiar writes itself

_GOODNIGHT = re.compile(r"\bgood ?night\b|\bnight night\b|\bsleep well\b")
_GOODBYE = re.compile(r"\b(bye|goodbye|see (you|ya)|that'?s (all|it)|later|talk (to you )?(soon|later))\b")


def normalize(text):
    t = text.lower().replace("’", "'")
    t = re.sub(r"[^\w' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def match(text):
    """The kind of quick answer this whole utterance asks for, or None."""
    t = normalize(text)
    if not t or len(t.split()) > 9:
        return None
    for kind, patterns in _COMPILED.items():
        if any(p.match(t) for p in patterns):
            return kind
    return None


def closing_kind(text):
    """Which sign-off a closing remark is: goodnight, goodbye or thanks."""
    t = normalize(text)
    if _GOODNIGHT.search(t):
        return "goodnight"
    if _GOODBYE.search(t):
        return "goodbye"
    return "thanks"


def _ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def spoken_time(now):
    h = now.hour % 12 or 12
    period = "in the morning" if now.hour < 12 else "in the afternoon" if now.hour < 18 else "in the evening"
    if now.minute == 0:
        return f"{h} o'clock {period}"
    return f"{h}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}"


def spoken_date(now):
    return f"{now:%A}, {now:%B} {_ordinal(now.day)}"


def reply(kind, identity, now=None, last=None):
    """A line for this kind, in this Familiar's own words when it has them.
    Avoids repeating `last` when there's another to pick."""
    now = now or datetime.datetime.now()
    own = (getattr(identity, "data", {}) or {}).get("quick_replies", {})
    lines = [s for s in own.get(kind, []) if isinstance(s, str) and s.strip()] or DEFAULTS[kind]
    if len(lines) > 1 and last in lines:
        lines = [s for s in lines if s != last]
    line = random.choice(lines)
    return line.replace("{time}", spoken_time(now)).replace("{date}", spoken_date(now))


class Tally:
    """How many replies were answered on this computer instead of by Claude."""

    def __init__(self, path=STATS_PATH):
        self.path = path
        self.today, self.total, self.day = 0, 0, datetime.date.today().isoformat()
        try:
            with open(path, encoding="utf-8-sig") as f:
                d = json.load(f)
            self.total = int(d.get("local_total", 0))
            if d.get("day") == self.day:
                self.today = int(d.get("local_today", 0))
        except (OSError, ValueError, TypeError):
            pass

    def add(self):
        day = datetime.date.today().isoformat()
        if day != self.day:
            self.day, self.today = day, 0
        self.today += 1
        self.total += 1
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"day": self.day, "local_today": self.today, "local_total": self.total}, f)
        except OSError:
            pass

    def label(self):
        return f"Answered without Claude: {self.today} today, {self.total} in all"
