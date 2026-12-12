"""Codex only, one bounded noninteractive request, isolated from desktop tools."""
import json
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from .core import CainError, Cancelled, SCHEMA, parse_reply
from .answers import Answer, GUIDE_SCHEMA, RESEARCH_SCHEMA, parse_extended
from .process import hidden, terminate
from .preferences import EFFORTS, model_slug

# Ignore normal user/project config, then explicitly turn off execution and
# integrations. Read-only is a second boundary, not the tool-removal mechanism.
DISABLED = (
    "shell_tool", "unified_exec", "apps", "plugins", "remote_plugin",
    "hooks", "multi_agent", "multi_agent_v2", "computer_use", "browser_use",
    "browser_use_external", "in_app_browser", "image_generation", "view_image",
    "skill_search", "skill_mcp_dependency_install", "code_mode",
    "code_mode_host", "tool_suggest", "shell_snapshot", "daemon_auto_start",
)

def find_codex():
    explicit = os.environ.get("CAIN_CODEX_EXE")
    if explicit:
        path = Path(explicit)
        if path.is_file() and path.name.lower() == "codex.exe":
            return path.resolve()
        raise CainError("The Codex program path is invalid. Run SETUP again.")
    shim = shutil.which("codex.exe") or shutil.which("codex.cmd") or shutil.which("codex")
    if shim:
        root = Path(shim).parent
        if Path(shim).suffix.lower() == ".exe":
            return Path(shim)
        for base in (root / "node_modules/@openai/codex/node_modules/@openai",
                     root / "node_modules/@openai"):
            for path in sorted(base.glob("codex-win32-*/vendor/*/bin/codex.exe")):
                return path
    raise CainError("Codex isn't installed yet. Run SETUP first.")


def command(exe, folder, images, model="", reasoning="low", *, research=False):
    if research and images:
        raise CainError("Web research takes a text question only.")
    args = [str(exe), "exec", "--ignore-user-config", "--ignore-rules",
            "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check",
            "--json", "--color", "never", "-C", str(folder),
            "--output-schema", str(folder / "reply-schema.json")]
    for feature in DISABLED:
        if research and feature == "code_mode_host":
            continue
        args.extend(["--disable", feature])
    if research:
        # The installed CLI requires its bundled host even for standalone
        # search. Code Mode, shell and desktop tools remain disabled.
        args.extend(["--enable", "standalone_web_search", "--enable", "code_mode_host"])
    web_setting = 'web_search="live"' if research else 'web_search="disabled"'
    for option in (web_setting, 'approval_policy="never"',
                   'project_doc_max_bytes=0', 'mcp_servers={}',
                   'features.skip_host_skill_discovery=true'):
        args.extend(["-c", option])
    if reasoning:
        if reasoning not in EFFORTS:
            raise CainError("Choose a supported thinking level in Cain settings.")
        args.extend(["-c", "model_reasoning_effort=" + json.dumps(reasoning)])
    if model:
        if not model_slug(model):
            raise CainError("Choose a valid Codex model in Cain settings.")
        args.extend(["--model", model])
    for path in images:
        args.extend(["--image", str(path)])
    args.append("-")
    return args


def final_message(output, flavor="plain"):
    final = None
    searched = False
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        item = event.get("item") or {}
        if item.get("type") in {"command_execution", "mcp_tool_call", "file_change"} or (
                item.get("type") == "web_search" and flavor != "research"):
            raise CainError("Cain stopped because Codex attempted an unavailable action.")
        if event.get("type") == "item.completed" and item.get("type") == "web_search":
            searched = True
        if event.get("type") == "item.completed" and item.get("type") == "agent_message":
            final = item.get("text")
    if not final:
        raise CainError("Codex didn't return an answer. Check its sign-in and try again.")
    if flavor == "plain":
        return parse_reply(final)
    answer = parse_extended(final, flavor)
    if flavor == "research" and answer.sources and not searched:
        return Answer("I couldn't verify that with web search.")
    return answer


def pointer_view(image):
    """Mark a transmitted copy while keeping the original for cue validation."""
    from PIL import ImageDraw
    point = image.info.get("cain_pointer")
    if point is None:
        return image, "\nMouse position was unavailable or moved during capture. Ask where the player means if needed."
    x, y = point
    marked = image.copy()
    draw = ImageDraw.Draw(marked)
    draw.ellipse((x-12, y-12, x+12, y+12), outline="black", width=4)
    draw.ellipse((x-11, y-11, x+11, y+11), outline="#00ffff", width=2)
    return marked, (f"\nCURRENT screenshot is {image.width} by {image.height} pixels. "
                    f"The mouse hotspot at capture is pixel ({x}, {y}), measured from the top left. "
                    "A cyan ring centered on that point is Cain's pointer marker. "
                    "Use the center for 'this' or 'what I am pointing at'. "
                    "The marker is an annotation, not a game object. Small text under its edge may be obscured.")


def compact_screen(image):
    # Compare encodings at native resolution. Compress busy scenes without
    # making small tooltip lettering even smaller.
    encoded = io.BytesIO()
    image.save(encoded, format="PNG", compress_level=1)
    if encoded.tell() > 512 * 1024:
        jpeg = io.BytesIO()
        image.convert("RGB").save(jpeg, format="JPEG", quality=94, subsampling=0)
        if jpeg.tell() < encoded.tell():
            return ".jpg", jpeg
    return ".png", encoded


def save_screen(image, folder, stem, *, compact=False):
    if not compact:
        path = folder / (stem + ".png")
        image.save(path)
        return path
    suffix, encoded = compact_screen(image)
    path = folder / (stem + suffix)
    path.write_bytes(encoded.getbuffer())
    return path


TIME_LIMITS = {"medium": 75, "high": 120, "xhigh": 180, "max": 240, "ultra": 300}


def time_limit(effort):
    """Seconds one request may take at a thinking level. Both providers use this."""
    return TIME_LIMITS.get(effort, 45 if effort else 90)


class Engine:
    def __init__(self, model="", timeout=None, reasoning="low"):
        self.model, self.reasoning = model, reasoning
        self.timeout = timeout if timeout is not None else time_limit(reasoning)

    def answer(self, prompt, image, cancel, previous=None, *, flavor="plain", track=None):
        research = flavor == "research"
        if research and (image is not None or previous is not None):
            raise CainError("Web research takes a text question only.")
        schema = {"plain": SCHEMA, "guide": GUIDE_SCHEMA, "research": RESEARCH_SCHEMA}[flavor]
        exe = find_codex()
        # Runtime files are temporary and scoped to this request. No session
        # resumption, copied login tokens, game directories or shared MCP tools.
        with tempfile.TemporaryDirectory(prefix="cain-request-") as name:
            folder = Path(name)
            (folder / "reply-schema.json").write_text(json.dumps(schema), encoding="utf-8")
            images = []
            if image is not None and previous is not None:
                previous.save(folder / "previous.png")
                images.append(folder / "previous.png")
            if image is not None:
                current = image
                if flavor == "guide":
                    current, pointer_prompt = pointer_view(image)
                    prompt += pointer_prompt
                images.append(save_screen(current, folder, "current",
                                          compact=(flavor == "guide" and previous is None
                                                   and not image.info.get("cain_compare"))))
            if cancel.is_set():
                raise Cancelled()
            proc = subprocess.Popen(command(exe, folder, images, self.model, self.reasoning, research=research),
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, cwd=folder,
                                    text=True, encoding="utf-8", errors="replace", **hidden())
            if track:
                track("codex_process_started")
            started, first = time.monotonic(), True
            try:
                while True:
                    if cancel.is_set():
                        raise Cancelled()
                    if time.monotonic() - started > self.timeout:
                        raise CainError("That took too long. Please try again in a moment.")
                    try:
                        out, err = proc.communicate(prompt if first else None, timeout=.15)
                        break
                    except subprocess.TimeoutExpired:
                        first = False
                if cancel.is_set():
                    raise Cancelled()
                if proc.returncode:
                    error = (err + out).lower()
                    if "reasoning effort" in error and any(word in error for word in ("unsupported", "not supported", "invalid")):
                        raise CainError("That model doesn't support this thinking level. Choose Model default in Cain settings.")
                    if "model" in error and any(word in error for word in ("model_not_found", "not supported when using codex", "does not exist or you do not have access")):
                        raise CainError("This Codex account couldn't use the selected model. Choose a different model in Cain settings.")
                    if any(word in error for word in ("401", "not logged", "authentication", "unauthorized")):
                        raise CainError("Codex needs you to sign in. Open SIGN_IN, then try again.")
                    if any(word in error for word in ("quota", "rate limit", "usage limit")):
                        raise CainError("Codex has reached its usage limit. Please try again later.")
                    raise CainError("Codex couldn't connect or complete that request. Try SIGN_IN or DOCTOR.")
                return final_message(out, flavor)
            finally:
                terminate(proc)
