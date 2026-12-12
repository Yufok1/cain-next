import base64
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from cain.agy import ACP, AgyEngine, account, prepare_profile
from cain.core import CainError
from cain.preferences import Preferences


class AgyTests(unittest.TestCase):
    def test_default_provider_and_dedicated_profile_permissions(self):
        self.assertEqual(Preferences().provider, "agy")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch("cain.agy.agy_profile", return_value=root):
                prepare_profile()
            rules = json.loads((root / "antigravity-cli" / "settings.json").read_text())
            self.assertEqual(rules["toolPermission"], "strict")
            self.assertIn("command(*)", rules["permissions"]["deny"])
            self.assertIn("mcp(*)", rules["permissions"]["deny"])
            self.assertIn("read_url(*)", rules["permissions"]["deny"])
            self.assertFalse(rules["useG1Credits"])

    def test_passes_a_screenshot_inline(self):
        image = Image.new("RGB", (20, 20))
        with patch("cain.agy.ACP") as transport:
            client = transport.return_value
            client.session.return_value = "fixture"
            client.call.return_value = {"stopReason": "end_turn"}
            client.content = ['{"spoken":"Fixture","mark":null,"comparison":[],"lookup":null}']
            answer = AgyEngine("test-model").answer("Read the item", image, threading.Event(), flavor="guide")
            client.session.assert_called_once_with(needs_image=True, model="test-model", effort="low")
            args = client.call.call_args.args
            self.assertEqual(args[0], "session/prompt")
            self.assertEqual(args[1]["prompt"][1]["mimeType"], "image/png")
            self.assertTrue(base64.b64decode(args[1]["prompt"][1]["data"]).startswith(b"\x89PNG"))
            client.close.assert_called_once()
        self.assertEqual(answer.spoken, "Fixture")

    def test_rejects_tools_in_screenshot_requests(self):
        client = ACP.__new__(ACP)
        client.research = False
        with self.assertRaises(CainError):
            client.update({"sessionUpdate": "tool_call", "kind": "execute"})

    def test_selects_advertised_agy_model_and_does_not_silently_fall_back(self):
        client = ACP.__new__(ACP)
        client.cwd = "fixture"
        option = {"id": "provider-model", "category": "model", "type": "select",
                  "currentValue": "first", "options": [{"value": "first", "name": "Default"},
                       {"group": "Google", "name": "Google", "options": [{"value": "fast", "name": "Fast"}]}]}
        session = {"sessionId": "fixture", "configOptions": [option]}
        changed = {"configOptions": [{**option, "currentValue": "fast"}]}
        client.call = Mock(side_effect=[{}, session, changed])
        self.assertEqual(client.session(model="fast"), "fixture")
        self.assertEqual(client.models, {"first": "Default", "fast": "Fast"})
        client.call.assert_called_with("session/set_config_option",
                                       {"sessionId": "fixture", "configId": "provider-model",
                                        "type": "select", "value": "fast"})
        client.call = Mock(side_effect=[{}, session])
        with self.assertRaisesRegex(CainError, "selected AGY model is unavailable"):
            client.session(model="missing")
        self.assertEqual(client.call.call_count, 2)

    def test_reuses_session_prepared_during_recording(self):
        cancel = threading.Event()
        engine = AgyEngine()
        with patch("cain.agy.ACP") as transport:
            client = transport.return_value
            client.session.return_value = "fixture"
            client.call.return_value = {"stopReason": "end_turn"}
            client.content = ['{"spoken":"Fixture"}']
            engine.warm(cancel, None)
            self.assertEqual(engine.answer("A question", None, cancel), "Fixture")
            self.assertIs(client.cancel, cancel)
            transport.assert_called_once()
            client.close.assert_called_once()

    def test_time_limit_follows_the_thinking_level(self):
        for effort, seconds in (("low", 45), ("high", 120), ("", 90)):
            with self.subTest(effort=effort), patch("cain.agy.ACP") as transport:
                client = transport.return_value
                client.session.return_value = "fixture"
                client.call.return_value = {"stopReason": "end_turn"}
                client.content = ['{"spoken":"Fixture"}']
                engine = AgyEngine(effort=effort)
                engine.answer("A question", None, threading.Event())
                self.assertEqual(transport.call_args.args[2], seconds)
                cancel = threading.Event()
                engine.warm(cancel, None)
                engine.answer("A question", None, cancel)
                self.assertGreater(client.deadline - time.monotonic(), seconds - 5)

    def test_sign_out_removes_saved_data_and_keeps_restrictions(self):
        with tempfile.TemporaryDirectory() as folder:
            profile = Path(folder) / "agy-profile"
            (profile / "history").mkdir(parents=True)
            (profile / "history" / "conversation.json").write_text("{}")
            with patch("cain.agy.agy_profile", return_value=profile), patch("cain.agy.ACP") as transport:
                client = transport.return_value
                client.call.side_effect = [{"agentCapabilities": {"auth": {"logout": {}}}}, {}]
                account(logout=True)
            client.call.assert_called_with("logout", {})
            client.close.assert_called_once()
            self.assertFalse((profile / "history").exists())
            rules = json.loads((profile / "antigravity-cli" / "settings.json").read_text())
            self.assertIn("read_file(*)", rules["permissions"]["deny"])

    def test_refused_sign_out_leaves_the_profile_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            profile = Path(folder) / "agy-profile"
            profile.mkdir()
            (profile / "conversation.json").write_text("{}")
            with patch("cain.agy.agy_profile", return_value=profile), patch("cain.agy.ACP") as transport:
                transport.return_value.call.return_value = {"agentCapabilities": {}}
                with self.assertRaisesRegex(CainError, "does not support sign-out"):
                    account(logout=True)
            self.assertTrue((profile / "conversation.json").exists())

    def test_low_effort_is_applied_to_the_agy_session(self):
        client = ACP.__new__(ACP)
        client.cwd = "fixture"
        thinking = {"id": "thought_level", "category": "thought_level", "type": "select",
                    "currentValue": "high", "options": [{"value": "low", "name": "Low"},
                                                        {"value": "high", "name": "High"}]}
        session = {"sessionId": "fixture", "configOptions": [thinking]}
        client.call = Mock(side_effect=[{}, session, {"configOptions": [{**thinking, "currentValue": "low"}]}])
        client.session(effort="low")
        client.call.assert_called_with("session/set_config_option",
                                       {"sessionId": "fixture", "configId": "thought_level",
                                        "type": "select", "value": "low"})

    def test_discards_prepared_session_when_no_answer_is_requested(self):
        cancel = threading.Event()
        engine = AgyEngine()
        closed = threading.Event()
        with patch("cain.agy.ACP") as transport:
            client = transport.return_value
            client.session.return_value = "fixture"
            client.close.side_effect = closed.set
            engine.warm(cancel, None)
            engine.discard(cancel)
            self.assertTrue(closed.wait(2))

    def test_does_not_write_a_cancelled_call_to_agy(self):
        from cain.core import Cancelled
        client = ACP.__new__(ACP)
        client.cancel = threading.Event()
        client.cancel.set()
        client.send = Mock()
        with self.assertRaises(Cancelled):
            client.call("session/prompt", {})
        client.send.assert_not_called()
