import json
from pathlib import Path
import subprocess
import threading
import unittest
from unittest.mock import patch
from PIL import Image
from cain.core import CainError, Cancelled
from cain.engine import Engine


class FakeProcess:
    def __init__(self, cancel=None, completed=False):
        self.returncode = None
        self.killed = False
        self.cancel = cancel
        self.completed = completed

    def communicate(self, value=None, timeout=None):
        if self.cancel:
            self.cancel.set()
        if self.completed:
            self.returncode = 0
            message = {'type':'item.completed','item':{'type':'agent_message','text':json.dumps({'spoken':'old answer'})}}
            return json.dumps(message), ''
        raise subprocess.TimeoutExpired('codex', timeout)

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -1

    def wait(self, timeout=None):
        return self.returncode


class LifecycleTests(unittest.TestCase):
    def invoke(self, proc, cancel, engine=None):
        with patch('cain.engine.find_codex', return_value=Path('codex.exe')), patch('cain.engine.subprocess.Popen', return_value=proc):
            return (engine or Engine()).answer('read', Image.new('RGB',(20,20)), cancel)

    def test_stop_kills_inflight_request(self):
        cancel = threading.Event()
        proc = FakeProcess(cancel)
        with self.assertRaises(Cancelled):
            self.invoke(proc, cancel)
        self.assertTrue(proc.killed)

    def test_stop_discards_even_completed_answer(self):
        cancel = threading.Event()
        with self.assertRaises(Cancelled):
            self.invoke(FakeProcess(cancel, True), cancel)

    def test_deadline_kills_request_without_fallback_loop(self):
        proc = FakeProcess()
        with patch('cain.engine.time.monotonic', side_effect=[0,46]):
            with self.assertRaisesRegex(CainError, 'too long'):
                self.invoke(proc, threading.Event())
        self.assertTrue(proc.killed)


if __name__ == '__main__':
    unittest.main()
