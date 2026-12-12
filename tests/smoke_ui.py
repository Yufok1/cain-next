"""Windows UI regression check. Uses fixture text and does not capture the desktop."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cain.app import App


def setUpModule():
    # A throwaway LOCALAPPDATA: the checks never read or change real Cain settings.
    folder = tempfile.TemporaryDirectory(prefix="cain-smoke-")
    unittest.addModuleCleanup(folder.cleanup)
    environment = patch.dict(os.environ, {"LOCALAPPDATA": folder.name})
    environment.start()
    unittest.addModuleCleanup(environment.stop)


class PlayLayout(unittest.TestCase):
    def test_visible_guide_is_click_through_and_clears_on_change(self):
        from PIL import Image
        from cain.answers import Mark
        from cain.visual_guide import CORAL

        app = App(demo=True)
        self.addCleanup(app.close)
        image = Image.new("RGB", (360, 230), "#202327")
        focus = ctypes.windll.user32.GetForegroundWindow()
        mark = Mark("circle", (300, 300, 500, 500))
        rect = (280, 260, 640, 490)
        target = ("desktop", ((300, 300), rect))
        with patch("cain.visual_guide.target_rect", return_value=rect), \
             patch("cain.visual_guide.ImageGrab.grab", side_effect=lambda bbox, **_: Image.new(
                 "RGB", (bbox[2]-bbox[0], bbox[3]-bbox[1]), "#202327")) as grab:
            self.assertTrue(app.guide.show(mark, image, target, focus))
            window = app.guide.window
            app.root.update()
            user = ctypes.windll.user32
            hwnd = user.GetAncestor(window.winfo_id(), 2)
            self.assertEqual((window.winfo_rootx(), window.winfo_rooty()), rect[:2])
            flags = user.GetWindowLongW(hwnd, -20)
            self.assertTrue(flags & 0x08000000 and flags & 0x20)
            user.WindowFromPoint.argtypes = [wintypes.POINT]
            user.WindowFromPoint.restype = wintypes.HWND
            app.root.after(300, app.root.quit)
            app.root.mainloop()
            canvas = window.winfo_children()[0]
            stroke = next(i for i in canvas.find_all() if canvas.itemcget(i, "fill") == CORAL)
            self.assertEqual(canvas.itemcget(stroke, "arrow"), "last")
            x, y = canvas.coords(stroke)[8:10]
            point = wintypes.POINT(rect[0] + round(x), rect[1] + round(y))
            self.assertNotEqual(user.GetAncestor(user.WindowFromPoint(point), 2), hwnd)
            self.assertEqual(user.GetForegroundWindow(), focus)
            grab.side_effect = lambda bbox, **_: Image.new("RGB", (bbox[2]-bbox[0], bbox[3]-bbox[1]), "white")
            app.root.after(250, app.root.quit)
            app.root.mainloop()
            self.assertIsNone(app.guide.window)

    def test_natural_question_and_followup_use_the_same_telestrator(self):
        from PIL import Image
        from cain.answers import Answer, Mark

        app = App(demo=True)
        self.addCleanup(app.close)
        frame = Image.new("RGB", (500, 300), "#2e3641")
        mark = Mark("circle", (700, 100, 810, 250), "Options")
        frame.paste("white", mark.pixels(frame.size))
        anchor = (("desktop", ((3, 8), (0, 0, 500, 300))), 42)
        with patch.object(app.engine, "answer", return_value=Answer("Open Options at the upper right.", mark)) as engine, \
             patch.object(app.guide, "show", return_value=True) as show, patch.object(app, "speak_answer") as speak:
            for question, kind in (("What should I click?", "circle"), ("Which one?", "circle"),
                                   ("I still can't see it.", "zoom")):
                app.launch(app.generation, "ask", question, frame, "desktop", anchor=anchor)
                app.root.after(250, app.root.quit)
                app.root.mainloop()
                self.assertEqual(app.history[-1]["visual_target"], "Options")
                self.assertEqual(show.call_args.args[0].kind, kind)
                self.assertEqual(show.call_args.args[0].bounds, mark.bounds)
            engine.assert_called_once()
            self.assertEqual(speak.call_count, 3)
            self.assertIn("upper right", speak.call_args.args[1])

    def test_guide_tracks_live_fixture_without_capturing_its_own_marks(self):
        from PIL import ImageGrab
        from cain.answers import Mark

        app = App(demo=True)
        self.addCleanup(app.close)
        app.root.withdraw()
        fixture = tk.Toplevel(app.root)
        fixture.geometry("420x250+280+260")
        fixture.attributes("-topmost", True)
        fixture.configure(bg="#212328")
        target_label = tk.Label(fixture, text="Example target", bg="#d8e2fb", fg="#141823")
        target_label.place(x=124, y=97, width=155, height=47)
        app.root.update()
        app.root.after(700, app.root.quit)
        app.root.mainloop()
        x, y = fixture.winfo_rootx(), fixture.winfo_rooty()
        w, h = fixture.winfo_width(), fixture.winfo_height()
        rect = (x, y, x+w, y+h)
        image = ImageGrab.grab(bbox=rect, all_screens=True)
        red, _, blue = image.getpixel((129, 102))[:3]
        self.assertGreater(blue - red, 20)
        with patch("cain.visual_guide.target_rect", return_value=rect):
            self.assertTrue(app.guide.show(Mark("zoom", (292, 378, 675, 583)),
                                           image, ("desktop", ((x+20, y+20), rect)), 1))
            self.assertGreater(app.guide.photo.width(), 155)
            app.root.after(400, app.root.quit)
            app.root.mainloop()
            self.assertIsNotNone(app.guide.window)
            target_label.configure(bg="#f5aa6f")
            app.root.after(400, app.root.quit)
            app.root.mainloop()
            self.assertIsNone(app.guide.window)

    def test_click_waits_for_speech_to_end_and_confirms_capture(self):
        app = App(demo=True)
        self.addCleanup(app.close)
        app.demo = False
        target = ("desktop", ((10, 10), (0, 0, 800, 600)))
        with patch("cain.app.screen_target", return_value=target), patch("cain.app.foreground", return_value=72), \
             patch("cain.app.capture_target") as capture, patch.object(app, "launch") as launch:
            app.ask()
            generation, mode, question, image, source = launch.call_args.args
            capture.assert_not_called()
            self.assertFalse(app.overlay.canvas.find_withtag("capture_ok"))
            app.post(generation, "capture")
            app.post(generation, "status", "Transcribing…")
            app.drain()
            self.assertTrue(app.overlay.hidden)
            app.root.after(220, app.root.quit)
            app.root.mainloop()
            capture.assert_called_once_with(target)
            self.assertTrue(app.overlay.canvas.find_withtag("capture_ok"))
            self.assertTrue(app.overlay.canvas.find_withtag("spinner"))
            self.assertEqual((generation, mode, question, image, source),
                             (app.generation, "ask", None, None, "none"))
            self.assertEqual(launch.call_args.kwargs["pending"].get_nowait(),
                             (capture.return_value, "desktop", (target, 72)))
        app.stop()

    def test_click_stop_cancels_pending_capture(self):
        app = App(demo=True)
        self.addCleanup(app.close)
        app.demo = False
        target = ("desktop", ((10, 10), (0, 0, 800, 600)))
        with patch("cain.app.screen_target", return_value=target), \
             patch("cain.app.capture_target") as capture, patch.object(app, "launch"):
            app.ask()
            cancel = app.cancel
            self.assertIsNotNone(app.pending_capture)
            app.capture_after_speech()
            app.stop()
            self.assertTrue(cancel.is_set())
            app.root.after(220, app.root.quit)
            app.root.mainloop()
            capture.assert_not_called()
            self.assertFalse(app.overlay.canvas.find_withtag("capture_ok"))

    def test_item_question_without_frame_asks_to_retry(self):
        app = App(demo=True)
        self.addCleanup(app.close)
        app.busy = True
        with patch.object(app.engine, "answer") as answer, patch.object(app.speaker, "speak") as speak:
            app.launch(app.generation, "ask", "What stats does this item have?", None, "none")
            app.root.after(220, app.root.quit)
            app.root.mainloop()
            answer.assert_not_called()
            self.assertIn("I missed the screen", speak.call_args.args[0])

    def test_shift_comparison_prefers_current_frame(self):
        from PIL import Image
        from cain.answers import Answer
        app = App(demo=True)
        self.addCleanup(app.close)
        app.busy = True
        app.previous = Image.new("RGB", (16, 16), "white")
        frame = Image.new("RGB", (16, 16), "black")
        frame.info["cain_compare"] = True
        with patch.object(app.engine, "answer", return_value=Answer("Fixture")) as answer, \
             patch.object(app.speaker, "speak"):
            app.launch(app.generation, "ask", "Which one should I equip?", frame, "game")
            app.root.after(220, app.root.quit)
            app.root.mainloop()
            self.assertIs(answer.call_args.args[1], frame)
            self.assertIsNone(answer.call_args.args[3])
            self.assertIn("Shift was held", answer.call_args.args[0])

    def test_settings_filters_levels_and_applies_next_request(self):
        from dataclasses import replace
        app = App(demo=True)
        self.addCleanup(app.close)
        app.preferences = replace(app.preferences, provider="codex")
        app.history = [{"question": "example", "answer": "answer"}]
        with patch("cain.settings.codex_catalog", return_value={"vision-test": ("low", "high")}):
            app.settings()
        window = app.settings_window
        app.settings()
        self.assertIs(app.settings_window, window)
        frame = window.winfo_children()[0]
        notebook = frame.winfo_children()[0]
        self.assertEqual([notebook.tab(tab, "text") for tab in notebook.tabs()], ["Answers", "Voice", "Controls"])
        answers = notebook.nametowidget(notebook.tabs()[0])
        codex = answers.children["codex_settings"]
        codex.children["codex_model"].set("vision-test")
        answers.children["provider"].set("Codex")
        thinking = codex.children["thinking"]
        self.assertEqual(tuple(thinking["values"]), ("Model default", "Low", "High"))
        thinking.set("High")
        footer = next(widget for widget in frame.winfo_children() if "save" in widget.children)
        footer.children["save"].invoke()
        self.assertEqual((app.engine.model, app.engine.reasoning), ("vision-test", "high"))
        self.assertTrue(app.history)

    def test_agy_model_choices_hide_codex_controls_and_reach_the_engine(self):
        from dataclasses import replace
        app = App(demo=True)
        self.addCleanup(app.close)
        app.preferences = replace(app.preferences, provider="agy", agy_model="", agy_effort="low",
                                  codex_model="saved-codex-model")
        with patch("cain.settings.agy_catalog", return_value=({"agy-fast": "Fast model"},
                                                             {"low": "Low", "high": "High"})):
            app.demo = False
            try:
                app.settings()
                app.root.after(160, app.root.quit)
                app.root.mainloop()
            finally:
                app.demo = True
        window = app.settings_window
        frame = window.winfo_children()[0]
        notebook = frame.winfo_children()[0]
        answers = notebook.nametowidget(notebook.tabs()[0])
        agy = answers.children["agy_settings"]
        codex = answers.children["codex_settings"]
        self.assertTrue(agy.winfo_ismapped())
        self.assertFalse(codex.winfo_ismapped())
        models = agy.children["agy_model"]
        self.assertEqual(tuple(models["values"]), ("Antigravity default", "Fast model"))
        models.set("Fast model")
        thinking = agy.children["agy_thinking"]
        self.assertEqual(tuple(thinking["values"]), ("Provider default", "Low", "High"))
        self.assertEqual(thinking.get(), "Low")
        thinking.set("High")
        answers.children["provider"].set("Codex")
        window.update_idletasks()
        self.assertFalse(agy.winfo_ismapped())
        self.assertTrue(codex.winfo_ismapped())
        answers.children["provider"].set("Antigravity (AGY)")
        self.assertEqual(models.get(), "Fast model")
        footer = next(widget for widget in frame.winfo_children() if "save" in widget.children)
        footer.children["save"].invoke()
        self.assertEqual(app.engine.model, "agy-fast")
        self.assertEqual(app.engine.effort, "high")
        self.assertEqual(app.preferences.agy_model, "agy-fast")
        self.assertEqual(app.preferences.codex_model, "saved-codex-model")

    def test_voice_error_stays_in_the_overlay(self):
        from cain.core import CainError

        app = App(demo=True)
        self.addCleanup(app.close)
        app.busy = True
        with patch.object(app.listener, "hear", side_effect=CainError("Mic test error")), \
             patch.object(app.speaker, "speak") as speak:
            app.launch(app.generation, "ask", None, None, "none")
            app.root.after(220, app.root.quit)
            app.root.mainloop()
            speak.assert_called_once()
            self.assertEqual(speak.call_args.args[0], "Mic test error")
            self.assertEqual(" ".join(app.overlay.lines), "Mic test error")
            self.assertEqual(app.last_error, "Mic test error")
            self.assertFalse(any(isinstance(w, tk.Toplevel) for w in app.root.winfo_children()))
            self.assertFalse(app.busy)

    def test_click_while_a_cain_window_is_open_says_why(self):
        app = App(demo=True)
        self.addCleanup(app.close)
        dialog = tk.Toplevel(app.root)
        self.addCleanup(dialog.destroy)
        app.root.update()
        with patch.object(app, "launch") as launch:
            app.ask()
        launch.assert_not_called()
        self.assertFalse(app.busy)
        self.assertEqual(" ".join(app.overlay.lines), "Close the open Cain window first.")

    def test_research_identifies_visible_subject_before_text_only_search(self):
        from PIL import Image
        from cain.answers import Answer
        app = App(demo=True)
        self.addCleanup(app.close)
        app.busy = True
        picture = Image.new("RGB", (800, 600), "white")
        with patch.object(app.engine, "answer", side_effect=["Spirit sword, 35% faster cast rate",
             Answer("A researched answer.", sources=("https://example.com/item",))]) as answer, \
             patch.object(app.speaker, "speak"):
            app.launch(app.generation, "ask", "What is this worth?", picture, "game")
            app.root.after(300, app.root.quit)
            app.root.mainloop()
            self.assertEqual(answer.call_count, 2)
            self.assertIsNotNone(answer.call_args_list[0].args[1])
            self.assertIsNone(answer.call_args_list[1].args[1])
            self.assertIn("Spirit sword", answer.call_args_list[1].args[0])
            self.assertEqual(app.last, "A researched answer.")

    def test_compact_controls_and_state_changes(self):
        app = App(demo=True)
        self.addCleanup(app.close)
        root, panel = app.root, app.overlay
        root.update()
        self.assertTrue(root.overrideredirect())
        self.assertEqual(str(root.attributes("-transparentcolor")), "#010203")
        self.assertEqual((root.winfo_width(), root.winfo_height()), (520, 124))
        user = ctypes.windll.user32
        hwnd = user.GetAncestor(root.winfo_id(), 2)
        self.assertTrue(user.GetWindowLongW(hwnd, -20) & 0x08000000, "overlay can take focus")
        user.WindowFromPoint.argtypes = [wintypes.POINT]
        user.WindowFromPoint.restype = wintypes.HWND

        def hit_window(x, y):
            point = wintypes.POINT(root.winfo_rootx() + x, root.winfo_rooty() + y)
            return user.GetAncestor(user.WindowFromPoint(point), 2)

        self.assertEqual(hit_window(84, 44), hwnd, "record button must receive clicks")
        self.assertNotEqual(hit_window(240, 60), hwnd, "empty space must pass clicks through")
        c = panel.canvas
        self.assertTrue(c.find_withtag("mic"))
        self.assertFalse(c.find_withtag("replay"))
        self.assertLess(c.bbox("all")[2], 145)
        c.event_generate("<Motion>", x=84, y=44)
        c.event_generate("<ButtonPress-1>", x=84, y=44)
        c.event_generate("<ButtonRelease-1>", x=84, y=44)
        self.assertEqual(panel.status, "Preview")
        app.busy = True
        app.post(app.generation, "recording", True)
        app.post(app.generation, "status", "I hear you")
        app.drain()
        self.assertTrue(c.find_withtag("stop"))
        app.post(app.generation, "recording", False)
        app.post(app.generation, "status", "Thinking…")
        app.drain()
        self.assertTrue(c.find_withtag("spinner"))
        initial_angle = c.itemcget("spinner", "start")
        root.after(150, root.quit)
        root.mainloop()
        self.assertNotEqual(c.itemcget("spinner", "start"), initial_angle)
        app.post(app.generation, "status", "Speaking")
        app.drain()
        self.assertFalse(c.find_withtag("spinner"))
        long_answer = "Fire Resist +20%. " * 110
        app.post(app.generation, "reply", long_answer)
        app.drain()
        self.assertFalse(c.find_withtag("spoken"))
        for word in long_answer.split():
            app.post(app.generation, "spoken", word)
        app.post(app.generation, "done")
        app.drain()
        self.assertFalse(c.find_withtag("replay"))
        self.assertLessEqual(c.bbox("spoken")[3], 67)
        self.assertLessEqual(len(panel.lines), 2)
        self.assertEqual(root.winfo_height(), 124)
        panel.menu.invoke("Last answer…")
        dialogs = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
        self.assertEqual(len(dialogs), 1)
        dialogs[0].destroy()
        panel.menu.invoke("Settings…")
        self.assertTrue(any(isinstance(w, tk.Toplevel) and w.title() == "Cain settings"
                            for w in root.winfo_children()))
        app.stop()
        self.assertFalse(c.find_withtag("spoken"))

    def test_microphone_choice_and_meter(self):
        from tkinter import ttk
        from cain.microphone import choose_microphone, input_index
        import numpy as np

        root = tk.Tk()
        self.addCleanup(root.destroy)
        selected = []
        devices = [{"name": "Headset", "hostapi": 0, "max_input_channels": 1},
                   {"name": "Output", "hostapi": 0, "max_input_channels": 0}]
        import sounddevice as sd
        with patch.object(sd, "query_devices", return_value=devices), \
             patch.object(sd, "query_hostapis", return_value=[{"name": "WASAPI"}]), \
             patch.object(sd, "InputStream") as stream:
            choose_microphone(root, "", selected.append)
            window = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            selector = next(w for w in window.winfo_children() if isinstance(w, ttk.Combobox))
            self.assertEqual(tuple(selector["values"]), ("Windows default", "Headset (WASAPI)"))
            selector.current(1)
            selector.event_generate("<<ComboboxSelected>>")
            root.update()
            self.assertEqual(stream.call_args.kwargs["device"], 0)
            stream.call_args.kwargs["callback"](np.array([0.2], dtype="float32"))
            root.after(120, root.quit)
            root.mainloop()
            meter = next(w for w in window.winfo_children() if isinstance(w, ttk.Progressbar))
            self.assertGreater(meter["value"], 0)
            next(w for w in window.winfo_children() if isinstance(w, ttk.Button)).invoke()
            self.assertEqual(input_index(sd, selected[0]), 0)
            with self.assertRaises(ValueError):
                input_index(sd, "Unplugged")
            self.assertTrue(stream.return_value.close.called)


if __name__ == "__main__":
    unittest.main()
