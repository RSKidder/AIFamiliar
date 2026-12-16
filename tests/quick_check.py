"""Checks which things the Familiar answers by itself and which go to Claude.
No microphone, voice or API key needed."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from familiar import quick  # noqa: E402
from familiar.app import closing  # noqa: E402
from familiar.brain import fallback_args  # noqa: E402
from familiar.config import Identity  # noqa: E402

LOCAL = {
    "Are you there?": "presence", "Can you hear me?": "presence", "You there, Claude?": "presence",
    "Is this thing on?": "presence", "Testing, one two three.": "presence", "Hello.": "greeting",
    "Hi there!": "greeting", "Good morning.": "greeting", "How are you doing today?": "how_are_you",
    "How's it going?": "how_are_you", "What time is it?": "time", "What's the time right now?": "time",
    "Can you tell me the time?": "time", "What's the date?": "date", "What day is it today?": "date",
    "Okay, so what's today's date?": "date",
}
TO_CLAUDE = [
    "Are you there? I need help with my email.", "Can you hear me play this song?",
    "What time is it in Tokyo?", "What time is the game tonight?",
    "Hello, can you help me write a letter?", "How are you different from other assistants?",
    "What's the date of the next full moon?", "What day is Christmas on?", "Remind me what day it is.",
]
CLOSINGS = {"Thanks!": "thanks", "Thank you so much.": "thanks", "Okay, bye.": "goodbye",
            "Good night, Claude.": "goodnight", "Thanks, see you later.": "goodbye"}

failed = 0


def check(ok, label):
    global failed
    print("PASS" if ok else "FAIL", label)
    failed += not ok


for text, kind in LOCAL.items():
    check(quick.match(text) == kind, f"answered locally: {text}")
for text in TO_CLAUDE:
    check(quick.match(text) is None, f"goes to Claude: {text}")
for text, kind in CLOSINGS.items():
    check(closing(text) == "reply" and quick.closing_kind(text) == kind, f"sign-off ({kind}): {text}")

d = Identity("dandelion")
check(all(d.data["quick_replies"].get(k) for k in quick.SPOKEN_KINDS), "the dandelion has its own lines for every kind")
now = datetime.datetime(2026, 12, 16, 16, 5)
check(quick.reply("time", d, now) == "It's 4:05 PM.", "time is spoken")
check(quick.reply("date", d, now).endswith("Wednesday, December 16th."), "date is spoken")
check(all(quick.reply("presence", d, last="I'm here.") != "I'm here." for _ in range(30)), "doesn't repeat the last line")
check(quick.reply("thanks", type("NoLines", (), {"data": {}})()) in quick.DEFAULTS["thanks"], "falls back to default lines")
check(fallback_args("claude-haiku-5-5") == {} and fallback_args("claude-opus-5-5"), "no fallback request on Haiku")

print("ALL PASS" if not failed else f"{failed} FAILED")
sys.exit(1 if failed else 0)
