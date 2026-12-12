"""A warm speech helper with one microphone request per process."""
import json
import queue
import subprocess
import sys
import threading
import time

from .core import CainError, Cancelled
from .preferences import DEFAULT_MIC_PAUSE
from .process import hidden, terminate


def start_helper():
    return subprocess.Popen([sys.executable, "-u", "-m", "cain.hearing", "--listen"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", **hidden())


class Listener:
    def __init__(self):
        self._lock = threading.Lock()
        self._ready = None
        self._active = None
        self._closed = False

    def warm(self):
        with self._lock:
            if not self._closed and (self._ready is None or self._ready.poll() is not None):
                try:
                    self._ready = start_helper()
                except OSError:
                    self._ready = None

    def close(self):
        with self._lock:
            self._closed = True
            terminate(self._ready)
            terminate(self._active)
            self._ready = self._active = None

    def hear(self, cancel, status, microphone="", *, pause=DEFAULT_MIC_PAUSE):
        with self._lock:
            if self._closed or cancel.is_set():
                raise Cancelled()
            terminate(self._active)
            self._active = None
            proc, self._ready = self._ready, None
            if proc is None or proc.poll() is not None:
                proc = start_helper()
            self._active = proc

        messages = queue.Queue()

        def reader():
            with proc.stdout:
                for line in proc.stdout:
                    try:
                        messages.put(json.loads(line))
                    except ValueError:
                        pass
            messages.put({"ended": True})

        threading.Thread(target=reader, daemon=True).start()
        try:
            proc.stdin.write(json.dumps({"microphone": microphone, "pause": pause}) + "\n")
            proc.stdin.flush()
            started = time.monotonic()
            while time.monotonic() - started < 65:
                if cancel.is_set():
                    raise Cancelled()
                try:
                    message = messages.get(timeout=.02)
                except queue.Empty:
                    continue
                if "error" in message:
                    raise CainError(message["error"])
                if "status" in message:
                    status(message["status"])
                if "text" in message:
                    return message["text"]
                if message.get("ended"):
                    break
            raise CainError("The microphone stopped responding. Click my mic to try again.")
        finally:
            with self._lock:
                if self._active is proc:
                    terminate(proc)
                    self._active = None
            try:
                proc.stdin.close()
            except OSError:
                pass
            self.warm()
