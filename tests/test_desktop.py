"""Exercise desktop and game routing, including title/focus changes before a grab."""
import threading
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from cain.capture import capture_target, screen_target, remember_pointer
from PIL import Image
from cain.engine import pointer_view, save_screen
from cain.knowledge import needs_previous_frame
from cain.core import CainError, Window, make_prompt
from cain.engine import Engine
from cain.microphone import recording_inputs
from test_lifecycle import FakeProcess


class DesktopTests(unittest.TestCase):
    def test_screen_questions_keep_the_needed_reference(self):
        desktop = make_prompt("ask", "What was going on?", source="desktop")
        game = make_prompt("ask", "What was going on?", source="game")
        self.assertNotIn("Halls of the Dead", desktop)
        self.assertIn("Halls of the Dead", game)
        self.assertNotIn("Jah then Ith then Ber", game)
        self.assertIn("Jah then Ith then Ber", make_prompt("ask", "How do I make Enigma?", source="desktop"))
        self.assertTrue(needs_previous_frame("How about this one?"))
        self.assertFalse(needs_previous_frame("What's going on?"))

    def test_small_screen_and_exact_read_keep_original_pixels(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            image = Image.new("RGB", (300, 200), (45, 91, 217))
            for compact in (False, True):
                path = save_screen(image, folder, "current", compact=compact)
                with Image.open(path) as saved:
                    self.assertEqual(saved.tobytes(), image.tobytes())

    def test_pointer_is_relative_to_selected_monitor_and_original_stays_clean(self):
        image = Image.new("RGB", (1600, 900), "white")
        before = image.tobytes()
        with patch("cain.capture.cursor_position", return_value=(-700, 300)):
            remember_pointer(image, (-1600, 0, 0, 900), (-700, 300))
        self.assertEqual(image.info["cain_pointer"], (900, 300))
        marked, prompt = pointer_view(image)
        self.assertIn("pixel (900, 300)", prompt)
        self.assertEqual(image.tobytes(), before)
        self.assertNotEqual(marked.tobytes(), before)

    def test_moving_or_outside_pointer_is_never_invented(self):
        for before, after in (((100, 100), (200, 100)), ((-20, 50), (-20, 50)), (None, None)):
            image = Image.new("RGB", (800, 600))
            image.info["cain_pointer"] = (15, 15)
            with patch("cain.capture.cursor_position", return_value=after):
                remember_pointer(image, (0, 0, 800, 600), before)
            self.assertNotIn("cain_pointer", image.info)

    def test_game_only_preference_does_not_resolve_desktop_monitor(self):
        with patch("cain.capture.find_game", return_value=None), patch("cain.capture.monitor_rect") as monitor:
            with self.assertRaises(CainError):
                screen_target((50, 50), desktop=False)
            monitor.assert_not_called()

    def test_ask_and_read_use_only_the_selected_monitor_without_diablo(self):
        rect = (-1600, 0, 0, 900)
        point = (-700, 300)
        with patch("cain.capture.find_game", return_value=None), \
             patch("cain.capture.monitor_rect", return_value=rect), patch("PIL.ImageGrab.grab") as grab:
            target = screen_target(point)
            self.assertEqual(target, ("desktop", (point, rect)))
            capture_target(target)
            grab.assert_called_once_with(bbox=rect, all_screens=True)

    def test_game_target_never_widens_to_desktop(self):
        game = Window(1, "Diablo II", (10, 10, 810, 610), True)
        with patch("cain.capture.find_game", side_effect=[game, None]), patch("PIL.ImageGrab.grab") as grab:
            with self.assertRaises(CainError):
                capture_target(screen_target((50, 50)))
            grab.assert_not_called()

    def test_disconnected_monitor_does_not_switch_to_another(self):
        with patch("cain.capture.monitor_rect", return_value=(0,0,1024,768)), patch("PIL.ImageGrab.grab") as grab:
            with self.assertRaises(CainError):
                capture_target(("desktop", ((50,50), (0,0,800,600))))
            grab.assert_not_called()

    def test_ask_without_an_image_uses_reference_and_sends_no_image(self):
        prompt = make_prompt("ask", "Where is the cube?", source="none")
        self.assertIn("Halls of the Dead", prompt)
        self.assertIn("No image attached", prompt)
        with patch("cain.engine.find_codex", return_value="codex.exe"), \
             patch("cain.engine.subprocess.Popen", return_value=FakeProcess(completed=True)) as proc:
            Engine().answer(prompt, None, threading.Event(), previous=object())
            self.assertNotIn("--image", proc.call_args.args[0])
        self.assertNotIn("Halls of the Dead", make_prompt("read", source="desktop"))

    def test_default_and_selected_microphones_have_priority(self):
        sd = Mock()
        sd.default.device = (1, 2)
        sd.query_hostapis.return_value = [{"name": "WASAPI"}]
        sd.query_devices.return_value = [
            {"name": n, "hostapi": 0, "max_input_channels": 1, "default_samplerate": 48000}
            for n in ("Headset", "Laptop mic", "Stereo Mix")]
        self.assertEqual([x[0] for x in recording_inputs(sd, "")], [1, 0])
        self.assertEqual([x[0] for x in recording_inputs(sd, "Headset (WASAPI)")], [0, 1])
