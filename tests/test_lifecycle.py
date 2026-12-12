import io
import json
from pathlib import Path
import subprocess
import threading
import unittest
from unittest.mock import Mock, patch
from PIL import Image
from cain.core import CainError, Cancelled
from cain.engine import Engine
from cain.listener import Listener
from cain.timing import RequestTiming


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
    def test_timing_reports_each_provider_call_without_logging_its_contents(self):
        logger = Mock()
        timing = RequestTiming(logger, "ask", 2, "agy")
        engine = Mock()

        def answer(prompt, image, cancel, previous, *, flavor, track):
            track("agy_prompt_written")
            track("agy_first_text")
            return "fixture answer"

        engine.answer.side_effect = answer
        cancel = threading.Event()
        self.assertEqual(timing.answer(engine, "fixture question", Image.new("RGB", (20, 10)),
                                       cancel, flavor="guide"), "fixture answer")
        timing.answer(engine, "fixture follow-up", None, cancel, flavor="research")
        timing.finish("answered")
        record = logger.info.call_args.args[1]
        calls = json.loads(record)["provider_requests"]
        self.assertEqual([(call["kind"], call["image_sizes"]) for call in calls],
                         [("guide", [[20, 10]]), ("research", [])])
        self.assertTrue(all("agy_prompt_written" in call["stages_ms"] for call in calls))
        self.assertNotIn("fixture", record)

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


    def test_warm_listener_waits_for_click_and_stop_kills_active_helper(self):
        proc = FakeProcess()
        proc.stdin = Mock()
        proc.stdout = io.StringIO('{"status":"listening"}\n')
        cancel = threading.Event()
        listener = Listener()
        with patch("cain.listener.start_helper", return_value=proc):
            listener.warm()
            proc.stdin.write.assert_not_called()
            with self.assertRaises(Cancelled):
                listener.hear(cancel, lambda _: cancel.set())
        self.assertTrue(proc.killed)
        request = json.loads(proc.stdin.write.call_args.args[0])
        self.assertEqual(request, {"microphone": "", "pause": 2})


if __name__ == '__main__':
    unittest.main()
