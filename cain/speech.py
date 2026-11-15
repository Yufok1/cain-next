"""Local Windows speech, cancellable and replayable, with no cloud voice API.

Uses Windows System.Speech. Text is passed directly on stdin.
"""
from pathlib import Path
import subprocess
import threading
from .process import hidden, terminate


class Speaker:
    def __init__(self):
        self._lock = threading.Lock()
        self._proc = None

    def stop(self):
        with self._lock:
            terminate(self._proc)

    def speak(self, text, cancel, rate=0, progress=None):
        helper = Path(__file__).with_name("WindowsSpeech.exe")
        with self._lock:
            if cancel.is_set():
                return
            proc = subprocess.Popen(
                [str(helper)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                **hidden())
            self._proc = proc
        try:
            rate = max(-5, min(5, int(rate)))
            payload = f"{rate}\n{int(progress is not None)}\n{text}".encode("utf-8")
            try:
                proc.stdin.write(payload)
                proc.stdin.close()
            except OSError:
                if not cancel.is_set():
                    raise RuntimeError("Windows voice is unavailable.")
            encoded = text.encode("utf-16-le")
            for line in proc.stdout:
                if cancel.is_set():
                    break
                if progress is None:
                    continue
                try:
                    start, length = map(int, line.split(b","))
                    word = encoded[start * 2:(start + length) * 2].decode("utf-16-le", errors="replace")
                except (ValueError, TypeError):
                    continue
                if isinstance(word, str) and word.strip():
                    progress(word)
            if proc.wait() and not cancel.is_set():
                raise RuntimeError("Windows voice is unavailable.")
        finally:
            terminate(proc)
            proc.stdout.close()
            with self._lock:
                if self._proc is proc:
                    self._proc = None
