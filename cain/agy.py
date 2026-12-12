"""Antigravity ACP transport for read-only Cain requests."""
import base64
from concurrent.futures import Future
from contextlib import ExitStack
import io
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from .answers import Answer, GUIDE_SCHEMA, RESEARCH_SCHEMA, parse_extended
from .core import CainError, Cancelled, SCHEMA, parse_reply
from .engine import compact_screen, pointer_view, time_limit
from .process import hidden, terminate


def agy_profile():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Cain" / "agy-profile"


def prepare_profile():
    settings = agy_profile() / "antigravity-cli" / "settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    configuration = {
        "agentMode": "plan", "toolPermission": "strict", "allowNonWorkspaceAccess": False,
        "useG1Credits": False,
        "permissions": {"deny": ["read_file(*)", "write_file(*)", "command(*)", "mcp(*)",
                                  "read_url(*)", "execute_url(*)", "download_url(*)"]},
    }
    text = json.dumps(configuration) + "\n"
    try:
        if settings.read_text(encoding="utf-8") == text:
            return
    except FileNotFoundError:
        pass
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=settings.parent,
                                     delete=False, newline="\n") as file:
        temporary = Path(file.name)
        file.write(text)
    try:
        temporary.replace(settings)
    finally:
        temporary.unlink(missing_ok=True)


def find_agy():
    path = Path(os.environ.get("CAIN_AGY_EXE") or
                Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "agy" / "bin" / "agy.exe")
    if path.name.lower() != "agy.exe" or not path.is_file():
        raise CainError("Antigravity isn't set up. Open Account in Cain settings.")
    return path.resolve()


class ACP:
    def __init__(self, cwd, cancel, timeout, research=False):
        prepare_profile()
        self.cancel, self.cwd, self.research = cancel, cwd, research
        self.deadline = time.monotonic() + timeout
        self.events = queue.Queue()
        self.content = []
        self.models = {}
        self.efforts = {}
        self.track = None
        self.searched = False
        self.request_id = 0
        self.proc = subprocess.Popen(
            [str(find_agy()), "acp", "--gemini-dir", str(agy_profile()), "--sandbox", "--disable-telemetry",
             "--include-default-customizations=false", "--log-file", os.devnull],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=cwd, encoding="utf-8", errors="replace", **hidden())
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        with self.proc.stdout:
            for line in self.proc.stdout:
                self.events.put(line)
        self.events.put("")

    def send(self, **message):
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.proc.stdin.flush()

    def call(self, method, params):
        if self.cancel.is_set():
            raise Cancelled()
        self.request_id += 1
        request_id = self.request_id
        self.send(id=request_id, method=method, params=params)
        if method == "session/prompt" and self.track:
            self.track("agy_prompt_written")
        while True:
            if self.cancel.is_set():
                raise Cancelled()
            if time.monotonic() > self.deadline:
                raise CainError("Antigravity took too long. Please try again.")
            try:
                line = self.events.get(timeout=.05)
            except queue.Empty:
                continue
            if not line:
                raise CainError("Antigravity stopped responding. Check Account in Cain settings.")
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("id") == request_id and "method" not in event:
                if "error" in event:
                    error = event["error"].get("message", "").lower()
                    if "auth" in error or "sign in" in error:
                        raise CainError("Sign in to Google from Account in Cain settings.")
                    raise CainError("Antigravity could not complete this request.")
                return event["result"]
            if event.get("method") == "session/request_permission":
                params = event["params"]
                tool = params.get("toolCall", {})
                option = next((item for item in params.get("options", [])
                               if item.get("kind") == "allow_once"), None)
                title = tool.get("title", "").casefold()
                if self.research and tool.get("kind") == "search" and "web" in title and option:
                    outcome = {"outcome": "selected", "optionId": option["optionId"]}
                else:
                    outcome = {"outcome": "cancelled"}
                self.send(id=event["id"], result={"outcome": outcome})
            elif "method" in event and "id" in event:
                self.send(id=event["id"], error={"code": -32601, "message": "Unavailable in Cain"})
            elif event.get("method") == "session/update":
                self.update(event["params"]["update"])

    def update(self, update):
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk" and update.get("content", {}).get("type") == "text":
            if not self.content and self.track:
                self.track("agy_first_text")
            self.content.append(update["content"]["text"])
        elif kind == "agent_thought_chunk" and self.track:
            self.track("agy_first_thought")
        elif kind == "tool_call":
            if not self.research or update.get("kind") not in ("search", "fetch"):
                raise CainError("Cain stopped an Antigravity request that tried to use an unavailable tool.")
            self.searched = True

    def session(self, needs_image=False, model="", effort=""):
        result = self.call("initialize", {"protocolVersion": 1, "clientCapabilities": {}})
        capabilities = result.get("agentCapabilities", {}).get("promptCapabilities", {})
        self.accepts_image = bool(capabilities.get("image"))
        if needs_image and not self.accepts_image:
            raise CainError("This Antigravity version cannot accept screenshots.")
        session = self.call("session/new", {"cwd": self.cwd, "mcpServers": []})
        self.options = session
        modes = session.get("modes") or {}
        session_id = session["sessionId"]
        mode_option = config_option(session, "mode")
        if mode_option and "plan" in select_values(mode_option):
            if mode_option["currentValue"] != "plan":
                self.set_option(session_id, mode_option["id"], "plan")
        elif any(mode.get("id") == "plan" for mode in modes.get("availableModes", [])):
            self.call("session/set_mode", {"sessionId": session_id, "modeId": "plan"})
        self.update_model_options()
        if model:
            self.select_model(session_id, model)
        thinking = config_option(self.options, "thought_level")
        if thinking and effort in self.efforts and effort != thinking.get("currentValue"):
            self.set_option(session_id, thinking["id"], effort)
        return session_id

    def update_model_options(self):
        option = config_option(self.options, "model")
        if option:
            self.models = select_values(option)
            self.current_model = option.get("currentValue")
        else:
            legacy = self.options.get("models") or {}
            self.models = {row["modelId"]: row.get("name") or row["modelId"]
                           for row in legacy.get("availableModels", []) if row.get("modelId")}
            self.current_model = legacy.get("currentModelId")
        self.efforts = select_values(config_option(self.options, "thought_level") or {})

    def select_model(self, session_id, model):
        if model not in self.models:
            raise CainError("Your selected AGY model is unavailable. Refresh the model list in Settings.")
        if model == self.current_model:
            return
        option = config_option(self.options, "model")
        if option:
            self.set_option(session_id, option["id"], model)
        else:
            self.call("session/set_model", {"sessionId": session_id, "modelId": model})

    def set_option(self, session_id, option_id, value):
        result = self.call("session/set_config_option",
                           {"sessionId": session_id, "configId": option_id, "type": "select", "value": value})
        options = (result or {}).get("configOptions") or []
        if not any(option.get("id") == option_id and option.get("currentValue") == value for option in options):
            raise CainError("Antigravity could not apply the selected setting.")
        self.options = {**self.options, "configOptions": options}
        self.update_model_options()

    def close(self):
        terminate(self.proc)
        try:
            self.proc.stdin.close()
        except OSError:
            pass


def image_block(image, compact=False):
    if compact:
        suffix, encoded = compact_screen(image)
    else:
        suffix, encoded = ".png", io.BytesIO()
        image.save(encoded, "PNG", compress_level=1)
    return {"type": "image", "mimeType": "image/jpeg" if suffix == ".jpg" else "image/png",
            "data": base64.b64encode(encoded.getbuffer()).decode("ascii")}


def config_option(session, category):
    return next((option for option in session.get("configOptions") or ()
                 if option.get("type") == "select" and
                 (option.get("category") or option.get("id")) == category), None)


def select_values(option):
    result = {}
    for item in option.get("options") or ():
        for entry in item.get("options") or (item,):
            if entry.get("value"):
                result[entry["value"]] = entry.get("name") or entry["value"]
    return result


def agy_catalog(cancel, model=""):
    with tempfile.TemporaryDirectory(prefix="cain-agy-models-") as folder:
        client = ACP(folder, cancel, 12)
        try:
            session = client.session()
            if model in client.models:
                client.select_model(session, model)
            return client.models, client.efforts
        finally:
            client.close()


class AgyEngine:
    def __init__(self, model="", effort="low"):
        self.model = model
        self.effort = effort
        self.timeout = time_limit(effort)
        self.lock = threading.Lock()
        self.preparation = None

    def open_session(self, cancel, research, needs_image, track):
        with ExitStack() as resources:
            folder = resources.enter_context(tempfile.TemporaryDirectory(prefix="cain-agy-"))
            client = ACP(folder, cancel, self.timeout, research)
            resources.callback(client.close)
            client.track = track
            if track:
                track("agy_process_started")
            session = client.session(needs_image=needs_image, model=self.model, effort=self.effort)
            if track:
                track("agy_session_ready")
            return resources.pop_all(), client, session

    def warm(self, cancel, track):
        ready = Future()
        stop = threading.Event()
        with self.lock:
            previous = self.preparation
            self.preparation = (cancel, ready, stop)
        if previous:
            self.release_preparation(previous)

        def prepare():
            try:
                ready.set_result(self.open_session(stop, False, False, track))
            except Exception as exc:
                ready.set_exception(exc)

        threading.Thread(target=prepare).start()

    def take_preparation(self, cancel):
        with self.lock:
            pending = self.preparation
            if pending is not None and pending[0] is cancel:
                self.preparation = None
                return pending
        return None

    @staticmethod
    def release_preparation(pending):
        _, ready, stop = pending
        stop.set()

        def dispose(future):
            if future.exception() is None:
                resources, _, _ = future.result()
                resources.close()

        ready.add_done_callback(dispose)

    def discard(self, cancel):
        pending = self.take_preparation(cancel)
        if pending:
            self.release_preparation(pending)

    def session_for_answer(self, cancel, research, needs_image, track):
        pending = None if research else self.take_preparation(cancel)
        if pending is None:
            return self.open_session(cancel, research, needs_image, track)
        _, ready, _ = pending
        while not ready.done():
            if cancel.wait(.025):
                self.release_preparation(pending)
                raise Cancelled()
        resources, client, session = ready.result()
        if needs_image and not client.accepts_image:
            resources.close()
            raise CainError("This Antigravity version cannot accept screenshots.")
        client.cancel = cancel
        client.deadline = time.monotonic() + self.timeout
        return resources, client, session

    def answer(self, prompt, image, cancel, previous=None, *, flavor="plain", track=None):
        research = flavor == "research"
        if research and (image is not None or previous is not None):
            raise CainError("Web research takes a text question only.")
        if cancel.is_set():
            raise Cancelled()
        schema = {"plain": SCHEMA, "guide": GUIDE_SCHEMA, "research": RESEARCH_SCHEMA}[flavor]
        if image is not None and flavor == "guide":
            image, pointer_prompt = pointer_view(image)
            prompt += pointer_prompt
        policy = ("Only public web search is permitted for this text request." if research else
                  "Answer using only the prompt and attached images. Do not use tools or browse.")
        prompt += "\n" + policy + "\nReturn only one JSON object matching this schema:\n" + json.dumps(schema)
        blocks = [{"type": "text", "text": prompt}]
        if image is not None:
            if previous is not None:
                blocks.append(image_block(previous))
            blocks.append(image_block(image, compact=(flavor == "guide" and previous is None
                                                     and not image.info.get("cain_compare"))))
        resources, client, session = self.session_for_answer(cancel, research, image is not None, track)
        with resources:
            if cancel.is_set():
                raise Cancelled()
            client.track = track
            if track:
                track("agy_prompt_sent")
            result = client.call("session/prompt", {"sessionId": session, "prompt": blocks})
            if cancel.is_set():
                raise Cancelled()
            if result.get("stopReason") != "end_turn":
                raise CainError("Antigravity did not finish its answer.")
            raw = "".join(client.content).strip()
            if raw.startswith("```") and raw.endswith("```"):
                raw = raw.split("\n", 1)[-1][:-3].strip()
            if flavor == "plain":
                return parse_reply(raw)
            answer = parse_extended(raw, flavor)
            if research and answer.sources and not client.searched:
                return Answer("I couldn't verify that with web search.")
            return answer


def account(logout=False):
    with tempfile.TemporaryDirectory(prefix="cain-agy-auth-") as folder:
        client = ACP(folder, threading.Event(), 10)
        try:
            if logout:
                result = client.call("initialize", {"protocolVersion": 1, "clientCapabilities": {}})
                if result.get("agentCapabilities", {}).get("auth", {}).get("logout") is None:
                    raise CainError("This Antigravity version does not support sign-out.")
                client.call("logout", {})
            else:
                client.session()
        finally:
            client.close()
    if logout:
        clear_profile()


def clear_profile():
    """After sign-out, remove what Antigravity kept in Cain's profile.

    The next person starts with Cain's restricted settings and nothing else.
    """
    profile = agy_profile()
    for _ in range(10):
        shutil.rmtree(profile, ignore_errors=True)
        if not profile.exists():
            prepare_profile()
            return
        time.sleep(.3)
    raise CainError("Cain signed out, but couldn't remove Antigravity's saved data. "
                    "Close Cain and sign out again.")


if __name__ == "__main__":
    try:
        account(logout="--logout" in sys.argv)
    except (CainError, OSError):
        sys.exit(1)
