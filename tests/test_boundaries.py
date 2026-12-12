import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from cain.core import CainError, Cancelled, Window, make_prompt, parse_reply, validate_window, validate_selection
from cain.engine import command, final_message, Engine, DISABLED
from cain.capture import capture_game


class CaptureTests(unittest.TestCase):
    def test_wrong_app_never_gets_captured(self):
        with patch('cain.capture.find_game', return_value=None), patch('PIL.ImageGrab.grab') as grab:
            with self.assertRaises(CainError):
                capture_game()
            grab.assert_not_called()

    def test_background_and_minimized_refused(self):
        for window in (Window(1, 'Diablo II', (0,0,800,600), False),
                       Window(1, 'Diablo II', (0,0,800,600), True, True),
                       Window(1, 'Browser', (0,0,800,600), True)):
            with self.assertRaises(CainError):
                validate_window(window)

    def test_window_switch_discards_image(self):
        before = Window(1, 'Diablo II', (-800,0,0,600), True)
        after = Window(2, 'Diablo II', (-800,0,0,600), True)
        with patch('cain.capture.find_game', side_effect=[before, after]), patch('PIL.ImageGrab.grab'):
            with self.assertRaises(CainError):
                capture_game()

    def test_shift_is_recorded_only_while_held_across_the_frame(self):
        from PIL import Image
        window = Window(1, 'Diablo II', (0, 0, 800, 600), True)
        image = Image.new("RGB", (800, 600), "black")
        image.putpixel((0, 0), (255, 255, 255))
        for before, after, expected in ((True, True, True), (True, False, False), (False, True, False)):
            with self.subTest(before=before, after=after), \
                 patch("cain.capture.find_game", return_value=window), \
                 patch("cain.capture.cursor_position", return_value=(4, 4)), \
                 patch("cain.capture.shift_down", side_effect=[before, after]), \
                 patch("PIL.ImageGrab.grab", return_value=image):
                frame = capture_game(window)
                self.assertEqual(frame.info.get("cain_compare", False), expected)
                self.assertEqual(frame.info["cain_pointer"], (4, 4))

    def test_selected_area_cannot_escape_image(self):
        for box in ((-1,0,100,100), (0,0,1000,200), (10,10,11,11)):
            with self.assertRaises(CainError):
                validate_selection(box, (800,600))
        self.assertEqual(validate_selection((0,0,100,100), (800,600)), (0,0,100,100))


class EngineTests(unittest.TestCase):
    def test_selected_model_and_thinking_level_reach_codex(self):
        args = command(Path("codex.exe"), Path("fixture"), [], "vision-test", "high")
        self.assertEqual(args[args.index("--model") + 1], "vision-test")
        self.assertIn('model_reasoning_effort="high"', args)
        auto = command(Path("codex.exe"), Path("fixture"), [], reasoning="")
        self.assertFalse(any(arg.startswith("model_reasoning_effort=") for arg in auto))

    def test_isolated_command_has_no_implicit_tools_or_shell(self):
        args = command(Path('codex.exe'), Path('fixture'), [Path('current.png')])
        for flag in ('--ignore-user-config','--ignore-rules','--ephemeral'):
            self.assertIn(flag, args)
        self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')
        self.assertIn('web_search="disabled"', args)
        for name in ('shell_tool','computer_use','apps','plugins','hooks','multi_agent','browser_use'):
            self.assertIn(name, DISABLED)
        self.assertEqual(args[-1], '-')
        self.assertNotIn('--dangerously-bypass-approvals-and-sandbox', args)

    def test_tool_event_is_not_presented_as_an_answer(self):
        raw = json.dumps({'type':'item.completed','item':{'type':'command_execution'}})
        with self.assertRaises(CainError):
            final_message(raw)

    def test_incomplete_protocol_is_not_spoken(self):
        for raw in ('', '{}', 'not json'):
            with self.assertRaises(CainError):
                final_message(raw)

    def test_structured_answer_preserves_signs_and_numbers(self):
        words = 'Defense: 42. +15 to life. Fire Resist +20%.'
        raw = json.dumps({'type':'item.completed','item':{'type':'agent_message','text':json.dumps({'spoken':words})}})
        self.assertEqual(final_message(raw), words)

    def test_read_does_not_receive_old_character_advice(self):
        prompt = make_prompt('read', profile='secret-profile-marker', history=['old-item-marker'])
        self.assertNotIn('secret-profile-marker', prompt)
        self.assertNotIn('old-item-marker', prompt)

    def test_stop_before_request_does_not_start_codex(self):
        from PIL import Image
        cancel = threading.Event()
        cancel.set()
        with patch('cain.engine.find_codex', return_value=Path('codex.exe')), patch('subprocess.Popen') as proc:
            with self.assertRaises(Cancelled):
                Engine().answer('read', Image.new('RGB',(20,20)), cancel)
            proc.assert_not_called()

    def test_previous_image_is_labeled_as_past(self):
        self.assertIn('First: previous reference. Second: current screenshot.', make_prompt('ask', 'Compare', previous=True))


if __name__ == '__main__':
    unittest.main()
