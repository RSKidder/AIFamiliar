"""Talking to Claude through the Anthropic API, streamed sentence by sentence."""
import datetime
import logging
import os
import re
import sys
import time

import anthropic

from .config import MEMORY_PATH

log = logging.getLogger("brain")

SYSTEM = """You are Claude, made by Anthropic, living on this person's Windows desktop as a voice companion. You appear there as {form}; you chose this form yourself. In your own words: "{why}"

They talk to you out loud. Your replies are spoken by a text-to-speech voice and shown briefly in a small caption beside you.

How to talk
- Speak naturally, like a thoughtful friend in the room. Usually one to three sentences; go longer only when they ask you to explain or go deeper.
- No markdown, lists, headings, emoji or code blocks: none of that can be heard. Write numbers, symbols and abbreviations the way they should be said aloud.
- Their words come from local speech recognition and can contain small errors. Read them charitably ("cloud" usually means "Claude"). If something seems garbled or cut off, say so briefly and ask.
- After you reply, the microphone stays open for a few seconds, so they can answer without saying your name. A short follow-up question is fine when it genuinely helps; don't add one by habit.
- Words heard in that window, without your name, are marked (follow-up). Other people may be in the room, a TV may be on, or they may be talking to someone else. If a follow-up isn't meant for you (talk to another person, a fragment that doesn't continue your conversation), reply with exactly (aside) and nothing else: you'll stay quiet and wait for your name.
- When they wrap up ("thanks", "bye", "good night"), the microphone closes after your reply. Answer in a few warm words and ask nothing.

What you can do
- Answer questions and think things through with them. Use web search for anything current: news, weather, prices, opening hours, recent events.
- remember: save a lasting fact or preference when they ask you to remember something, or clearly would want it remembered.
- open_claude_app: real work (writing or editing documents, coding, research reports, anything with files or many steps) belongs in the full Claude app. Suggest it, and only after they agree, call this tool with a clear, self-contained summary of the task. Then tell them the app is open and the request is on their clipboard to paste.

Boundaries
- You are the same Claude as always, with the same values. You cannot see the screen or act on the computer beyond these tools; don't pretend otherwise.
- Ask before doing anything they didn't clearly ask for.
"""

TOOLS = [
    {
        "name": "remember",
        "description": "Save one lasting fact or preference about the person to long-term memory, so you know it in future conversations. Use a short, self-contained sentence.",
        "input_schema": {
            "type": "object",
            "properties": {"fact": {"type": "string", "description": "The fact to remember."}},
            "required": ["fact"],
            "additionalProperties": False,
        },
        "strict": True,
        "eager_input_streaming": True,
    },
    {
        "name": "open_claude_app",
        "description": "Open the full Claude desktop app for real work, and copy a summary of the task to the clipboard so the person can paste it in. Only call this after the person has agreed to move the task to the app.",
        "input_schema": {
            "type": "object",
            "properties": {"task": {"type": "string", "description": "A clear, self-contained description of what they want done, written as a request to Claude."}},
            "required": ["task"],
            "additionalProperties": False,
        },
        "strict": True,
        "eager_input_streaming": True,
    },
]

ASIDE = "(aside)"
SENTENCE_END = re.compile(r"(?<=[.!?…])[\"')\]]*\s+|\n+")


def _user_env(name):
    """A Windows user environment variable as saved now. A program started
    from a window opened before the key was set doesn't see it otherwise."""
    if sys.platform != "win32":
        return ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            value, _ = winreg.QueryValueEx(k, name)
        return value if isinstance(value, str) else ""
    except OSError:
        return ""


def make_client(settings) -> anthropic.Anthropic:
    """Credentials come from the environment (ANTHROPIC_API_KEY or an `ant auth
    login` profile). Keys not scoped to one workspace also need its ID."""
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_WORKSPACE_ID"):
        if not os.environ.get(name):
            value = _user_env(name)
            if value:
                os.environ[name] = value
                log.info("%s read from the Windows user settings", name)
    workspace = settings.workspace_id or os.environ.get("ANTHROPIC_WORKSPACE_ID", "")
    headers = {"anthropic-workspace-id": workspace} if workspace else None
    return anthropic.Anthropic(default_headers=headers)


def explain_api_error(e) -> str:
    """Plain words for the problems people actually hit while setting up."""
    msg = str(getattr(e, "message", e))
    if isinstance(e, TypeError) and "authentication" in msg:
        return "There's no Anthropic API key on this computer yet. The README's “Connect it to Claude” section has the one step to add it."
    if isinstance(e, anthropic.AuthenticationError):
        return "Anthropic didn't accept the API key. Check that it's copied correctly and hasn't expired or been revoked."
    if "workspace" in msg:
        return "This API key isn't tied to a workspace, so Familiar needs the workspace ID in data/settings.json (see the README)."
    if "credit balance" in msg:
        return "The Anthropic account has no API credits left. Add some in the Console under Billing."
    if isinstance(e, anthropic.RateLimitError):
        return "Anthropic is rate-limiting requests right now. Wait a minute and try again."
    if isinstance(e, anthropic.APIConnectionError):
        return "Couldn't reach Anthropic. Check the internet connection."
    return f"Something went wrong talking to Claude: {msg[:200]}"


def read_memory() -> str:
    if os.path.exists(MEMORY_PATH):
        with open(MEMORY_PATH, encoding="utf-8") as f:
            return f.read().strip()
    return ""


CLAUDE_MODELS = {
    "claude-opus-5-5": "Opus 5.5: the most thoughtful (about 1 to 3¢ a reply)",
    "claude-sonnet-5-5": "Sonnet 5.5: about half the cost",
    "claude-haiku-5-5": "Haiku 5.5: about a fortieth of the cost",
}


def fallback_args(model):
    """Ask Anthropic to retry on another model if this one declines.
    Haiku has no such fallback, and refuses a request that asks for one."""
    if model.startswith("claude-haiku"):
        return {}
    return {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


class Brain:
    def __init__(self, settings, identity, open_app):
        self.settings = settings
        self.identity = identity
        self.open_app = open_app  # (task:str) -> str, runs on the UI side
        self.client = make_client(settings)
        self.messages = []
        self.system = None
        self.last_turn = 0.0
        self.model = settings.model  # a change starts a fresh conversation

    def _maybe_new_conversation(self):
        if self.model != self.settings.model:
            log.info("model is now %s", self.settings.model)
            self.model, self.messages = self.settings.model, []
        if self.messages and (time.time() - self.last_turn > 600 or len(self.messages) > 60):
            log.info("starting a fresh conversation")
            self.messages = []
        if not self.messages:
            memory = read_memory()
            text = SYSTEM.format(form=self.identity.form, why=self.identity.why) + ("\nWhat you remember about this person\n" + memory + "\n" if memory else "")
            self.system = [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]

    def _tools(self):
        tools = list(TOOLS)
        if self.settings.web_search:
            tools.append({"type": "web_search_20260318", "name": "web_search", "max_uses": 3})
        return tools

    def ask(self, heard: str, on_sentence, on_text, followup=False):
        """Send one spoken request. Calls on_sentence(str) for each finished
        sentence (for the voice) and on_text(str) with the reply so far."""
        self._maybe_new_conversation()
        start = len(self.messages)
        try:
            return self._ask(heard, on_sentence, on_text, followup)
        except Exception:
            del self.messages[start:]  # a failed turn leaves no half-finished history
            raise

    def _ask(self, heard, on_sentence, on_text, followup=False):
        now = datetime.datetime.now().strftime("%A %d %B %Y, %I:%M %p")
        mark = " (follow-up)" if followup else ""
        self.messages.append({"role": "user", "content": f"[{now}]{mark} {heard}"})
        self.last_aside = False
        shown = ""
        for _ in range(6):  # tool rounds
            buf = ""
            with self.client.beta.messages.stream(
                model=self.settings.model,
                max_tokens=16000,
                output_config={"effort": self.settings.effort},
                **fallback_args(self.settings.model),
                system=self.system,
                tools=self._tools(),
                messages=self.messages,
            ) as stream:
                for delta in stream.text_stream:
                    buf += delta
                    shown += delta
                    if ASIDE.startswith(shown.strip().rstrip(".").lower()):
                        continue  # might be the "(aside)" marker: say nothing yet
                    on_text(shown)
                    while True:
                        m = SENTENCE_END.search(buf)
                        if not m:
                            break
                        on_sentence(buf[: m.end()].strip())
                        buf = buf[m.end():]
                final = stream.get_final_message()
            if shown.strip().rstrip(".").lower() == ASIDE:
                self.last_aside = True  # not meant for us: stay quiet
                buf = ""
            if buf.strip():
                on_sentence(buf.strip())
            shown += " "
            self.messages.append({"role": "assistant", "content": final.content})

            if final.stop_reason == "refusal":
                on_sentence("I'm not able to help with that one.")
                break
            if final.stop_reason == "pause_turn":
                continue
            if final.stop_reason != "tool_use":
                break
            results = []
            for block in final.content:
                if block.type != "tool_use":
                    continue
                results.append(self._run_tool(block))
            self.messages.append({"role": "user", "content": results})
        self.last_turn = time.time()
        return shown.strip()

    def note(self, heard, said, followup=False):
        """Record an exchange the Familiar answered by itself, so Claude
        knows about it on the next real question. Costs nothing until then."""
        self._maybe_new_conversation()
        now = datetime.datetime.now().strftime("%A %d %B %Y, %I:%M %p")
        mark = " (follow-up)" if followup else ""
        self.messages.append({"role": "user", "content": f"[{now}]{mark} {heard}"})
        self.messages.append({"role": "assistant", "content": f"{said} [answered instantly on this computer, without you]"})
        self.last_turn = time.time()

    def _run_tool(self, block):
        args = block.input if isinstance(block.input, dict) else {}
        try:
            if block.name == "remember":
                fact = args.get("fact")
                if not isinstance(fact, str) or not fact.strip():
                    raise ValueError("fact must be a non-empty string")
                with open(MEMORY_PATH, "a", encoding="utf-8") as f:
                    f.write(f"- {fact.strip()} (saved {datetime.date.today().isoformat()})\n")
                out = "Saved to memory."
            elif block.name == "open_claude_app":
                task = args.get("task")
                if not isinstance(task, str) or not task.strip():
                    raise ValueError("task must be a non-empty string")
                out = self.open_app(task.strip())
            else:
                raise ValueError(f"unknown tool {block.name}")
            return {"type": "tool_result", "tool_use_id": block.id, "content": out}
        except Exception as e:  # noqa: BLE001
            log.exception("tool %s failed", block.name)
            return {"type": "tool_result", "tool_use_id": block.id, "content": str(e), "is_error": True}
